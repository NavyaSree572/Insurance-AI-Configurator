import operator
import sqlite3
from typing import Annotated, Any, Literal, TypedDict
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from app.agents.insurance_agents import (
    run_configuration_agent,
    run_correction_agent,
    run_human_review_agent,
    run_rag_research_agent,
    run_requirement_analysis_agent,
    run_validation_agent,
)
from app.rag.rag_service import InsuranceRAGService
from app.schemas.policy_schema import PolicyConfiguration
from app.services.pdf_service import extract_text_from_pdf
from app.tools.policy_tools import export_configuration_json

CHECKPOINT_DB_PATH = "langgraph_checkpoints.db"


class ConfiguratorState(TypedDict, total=False):
    """
    Shared state passed across all nodes in the LangGraph workflow.
    Annotated[list, operator.add] automatically appends new trace entries
    without overwriting previous agents' logs.
    """
    file_path: str
    provider_override: str | None
    document_name: str
    combined_text: str
    extracted_config: dict[str, Any]
    evidence_report: list[dict[str, Any]]
    unverified_items: list[str]
    current_config: dict[str, Any]
    previous_config: dict[str, Any] | None
    validation_report: dict[str, Any]
    retry_count: int
    max_retries: int
    review_packet: dict[str, Any]
    human_decision: dict[str, Any] | None
    export_path: str | None
    workflow_status: str
    traces: Annotated[list[dict[str, Any]], operator.add]


def node_ingest_and_index(state: ConfiguratorState) -> dict[str, Any]:
    """Node 1: Extracts PDF pages and indexes chunks into ChromaDB."""
    extraction = extract_text_from_pdf(state["file_path"])
    rag = InsuranceRAGService()
    index_stats = rag.index_extracted_document(extraction)

    return {
        "document_name": extraction["file_name"],
        "combined_text": extraction["combined_text"],
        "retry_count": 0,
        "max_retries": state.get("max_retries", 3),
        "workflow_status": "ingested",
        "traces": [
            {
                "agent": "DocumentIngestionNode",
                "status": "completed",
                "summary": f"Extracted {extraction['total_pages']} pages and indexed {index_stats['chunks_indexed']} chunks.",
            }
        ],
    }


def node_requirement_analysis(state: ConfiguratorState) -> dict[str, Any]:
    """Node 2: Runs Agent 1 (Requirement Analysis)."""
    result = run_requirement_analysis_agent(
        document_name=state["document_name"],
        combined_text=state["combined_text"],
        provider_override=state.get("provider_override"),
    )
    config_dict = result["extracted_config"].model_dump()
    return {
        "extracted_config": config_dict,
        "current_config": config_dict,
        "workflow_status": "requirements_analyzed",
        "traces": [result["trace"]],
    }


def node_rag_research(state: ConfiguratorState) -> dict[str, Any]:
    """Node 3: Runs Agent 2 (RAG Evidence Verification)."""
    cfg = PolicyConfiguration.model_validate(state["current_config"])
    result = run_rag_research_agent(
        config=cfg,
        document_name=state["document_name"],
    )
    return {
        "evidence_report": result["evidence_report"],
        "unverified_items": result["unverified_items"],
        "workflow_status": "evidence_verified",
        "traces": [result["trace"]],
    }


def node_configuration(state: ConfiguratorState) -> dict[str, Any]:
    """Node 4: Runs Agent 3 (Configuration Assembly)."""
    cfg = PolicyConfiguration.model_validate(state["extracted_config"])
    result = run_configuration_agent(
        extracted_config=cfg,
        unverified_items=state.get("unverified_items", []),
    )
    return {
        "current_config": result["draft_config"].model_dump(),
        "workflow_status": "configuration_drafted",
        "traces": [result["trace"]],
    }


def node_validation(state: ConfiguratorState) -> dict[str, Any]:
    """Node 5: Runs Agent 4 (Deterministic Underwriting & Rule Validation)."""
    cfg = PolicyConfiguration.model_validate(state["current_config"])
    result = run_validation_agent(cfg)
    return {
        "current_config": result["validated_config"].model_dump(),
        "validation_report": result["validation_report"],
        "workflow_status": "validated",
        "traces": [result["trace"]],
    }


def route_after_validation(state: ConfiguratorState) -> Literal["correction", "human_review_gate"]:
    """
    Conditional Edge: Routes to Correction Agent if validation failed AND
    retry_count < max_retries; otherwise proceeds to Human Review Gate.
    """
    report = state.get("validation_report", {})
    is_valid = report.get("is_valid", False)
    retries = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)

    if not is_valid and retries < max_retries:
        return "correction"
    return "human_review_gate"


def node_correction(state: ConfiguratorState) -> dict[str, Any]:
    """Node 6: Runs Agent 5 (Self-Correction) and increments retry counter."""
    cfg = PolicyConfiguration.model_validate(state["current_config"])
    result = run_correction_agent(
        config=cfg,
        validation_report=state["validation_report"],
    )
    next_retry = state.get("retry_count", 0) + 1
    return {
        "previous_config": state["current_config"],
        "current_config": result["corrected_config"].model_dump(),
        "retry_count": next_retry,
        "workflow_status": f"corrected_attempt_{next_retry}",
        "traces": [result["trace"]],
    }


def node_human_review_gate(state: ConfiguratorState) -> dict[str, Any]:
    """
    Node 7: Runs Agent 6 (Human Review) and invokes LangGraph interrupt()
    when human sign-off is required.
    """
    cfg = PolicyConfiguration.model_validate(state["current_config"])
    result = run_human_review_agent(
        config=cfg,
        validation_report=state["validation_report"],
    )
    packet = result["review_packet"]

    if not packet["requires_approval"]:
        return {
            "review_packet": packet,
            "human_decision": {"action": "auto_approved", "reviewer": "SystemPolicy"},
            "workflow_status": "auto_approved",
            "traces": [result["trace"]],
        }

    # Pause graph execution and persist checkpoint until resumed via Command(resume=...)
    decision = interrupt(packet)

    return {
        "review_packet": packet,
        "human_decision": decision,
        "workflow_status": f"human_{decision.get('action', 'reviewed')}",
        "traces": [
            result["trace"],
            {
                "agent": "HumanReviewer",
                "status": "completed",
                "summary": f"Reviewer decision received: {decision}",
            },
        ],
    }


def node_finalize_and_export(state: ConfiguratorState) -> dict[str, Any]:
    """Node 8: Commits final approval status and exports JSON configuration artifact."""
    cfg = PolicyConfiguration.model_validate(state["current_config"])
    decision = state.get("human_decision") or {}
    action = decision.get("action", "approve")

    if action == "reject":
        cfg.approval_status = "rejected"
        return {
            "current_config": cfg.model_dump(),
            "export_path": None,
            "workflow_status": "rejected",
            "traces": [
                {
                    "agent": "ExportNode",
                    "status": "skipped",
                    "summary": "Configuration rejected by reviewer; export skipped.",
                }
            ],
        }

    # Apply any optional reviewer field overrides if provided
    if action == "modify" and isinstance(decision.get("modified_config"), dict):
        cfg = PolicyConfiguration.model_validate(decision["modified_config"])

    cfg.approval_status = "approved"
    export_path = export_configuration_json(cfg)

    return {
        "current_config": cfg.model_dump(),
        "export_path": export_path,
        "workflow_status": "completed",
        "traces": [
            {
                "agent": "ExportNode",
                "status": "completed",
                "summary": f"Approved configuration exported to '{export_path}'.",
            }
        ],
    }


def build_configurator_graph(checkpointer: SqliteSaver):
    """Compiles the complete LangGraph StateGraph with SQLite checkpointing."""
    builder = StateGraph(ConfiguratorState)

    builder.add_node("ingest_and_index", node_ingest_and_index)
    builder.add_node("requirement_analysis", node_requirement_analysis)
    builder.add_node("rag_research", node_rag_research)
    builder.add_node("configuration", node_configuration)
    builder.add_node("validation", node_validation)
    builder.add_node("correction", node_correction)
    builder.add_node("human_review_gate", node_human_review_gate)
    builder.add_node("finalize_and_export", node_finalize_and_export)

    builder.add_edge(START, "ingest_and_index")
    builder.add_edge("ingest_and_index", "requirement_analysis")
    builder.add_edge("requirement_analysis", "rag_research")
    builder.add_edge("rag_research", "configuration")
    builder.add_edge("configuration", "validation")

    builder.add_conditional_edges(
        "validation",
        route_after_validation,
        {
            "correction": "correction",
            "human_review_gate": "human_review_gate",
        },
    )
    builder.add_edge("correction", "validation")
    builder.add_edge("human_review_gate", "finalize_and_export")
    builder.add_edge("finalize_and_export", END)

    return builder.compile(checkpointer=checkpointer)


def get_sqlite_checkpointer(db_path: str = CHECKPOINT_DB_PATH) -> SqliteSaver:
    """Creates a thread-safe SQLite checkpointer for FastAPI & LangGraph."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    return SqliteSaver(conn)