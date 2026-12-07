import json
import os
from dataclasses import dataclass
from typing import Any, Callable
from app.rag.rag_service import InsuranceRAGService
from app.schemas.policy_schema import PolicyConfiguration


@dataclass
class MCPCompatibleTool:
    """
    Represents a self-describing, MCP-compatible tool contract with JSON Schema
    inputs and a deterministic Python handler.
    """
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[..., Any]

    def to_mcp_descriptor(self) -> dict[str, Any]:
        """Returns the standard Model Context Protocol (MCP) tool definition."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }

    def invoke(self, **kwargs: Any) -> Any:
        return self.handler(**kwargs)


# Shared lazy singleton for the RAG service
_rag_service: InsuranceRAGService | None = None


def get_rag_service() -> InsuranceRAGService:
    global _rag_service
    if _rag_service is None:
        _rag_service = InsuranceRAGService()
    return _rag_service


def search_policy_documents(
    query: str,
    top_k: int = 3,
    document_name: str | None = None,
) -> list[dict[str, Any]]:
    """
    Tool 1: Searches indexed insurance requirement documents via semantic RAG.
    """
    rag = get_rag_service()
    return rag.retrieve_evidence(
        query=query,
        top_k=top_k,
        document_filter=document_name,
    )


def retrieve_document_evidence(
    claim_text: str,
    document_name: str | None = None,
    min_similarity: float = 0.35,
) -> dict[str, Any]:
    """
    Tool 2: Verifies whether a specific policy requirement or rule is backed by
    actual text in the uploaded insurance documents (Hallucination Guardrail).
    """
    matches = search_policy_documents(
        query=claim_text,
        top_k=2,
        document_name=document_name,
    )
    strong_matches = [m for m in matches if m["similarity_score"] >= min_similarity]

    if not strong_matches:
        return {
            "evidence_found": False,
            "status": "EVIDENCE_NOT_FOUND",
            "top_matches": matches,
        }

    return {
        "evidence_found": True,
        "status": "VERIFIED",
        "best_match": strong_matches[0],
        "all_matches": strong_matches,
    }


def validate_policy_configuration(config: PolicyConfiguration) -> dict[str, Any]:
    """
    Tool 3: Runs deterministic business-rule, financial-bound, and traceability checks
    on a PolicyConfiguration object.
    """
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    requires_human_approval = False
    approval_reasons: list[str] = []

    if not config.coverages:
        errors.append(
            {
                "field": "coverages",
                "code": "MISSING_COVERAGES",
                "message": "Policy configuration must contain at least one coverage.",
            }
        )

    for cov in config.coverages:
        # Rule 1: Deductible must never exceed coverage limit
        if cov.limit is not None and cov.deductible is not None:
            if cov.deductible > cov.limit:
                errors.append(
                    {
                        "field": f"coverages.{cov.coverage_id}.deductible",
                        "code": "DEDUCTIBLE_EXCEEDS_LIMIT",
                        "message": f"{cov.coverage_name}: Deductible (${cov.deductible:,.2f}) cannot exceed coverage limit (${cov.limit:,.2f}).",
                    }
                )
            # Rule 2: Standard underwriting guardrail — deductible <= 10% of limit
            elif cov.limit > 0 and cov.deductible > (0.10 * cov.limit):
                errors.append(
                    {
                        "field": f"coverages.{cov.coverage_id}.deductible",
                        "code": "DEDUCTIBLE_RATIO_VIOLATION",
                        "message": f"{cov.coverage_name}: Deductible (${cov.deductible:,.2f}) exceeds 10% of limit (${cov.limit:,.2f}).",
                    }
                )

        # Rule 3: Mandatory coverages missing financial amounts trigger warnings
        if cov.mandatory and (cov.limit is None or cov.premium is None):
            warnings.append(
                {
                    "field": f"coverages.{cov.coverage_id}",
                    "code": "INCOMPLETE_MANDATORY_COVERAGE",
                    "message": f"Mandatory coverage '{cov.coverage_name}' is missing limit or premium.",
                }
            )

        # Rule 4: Traceability guardrail — non-proposal items must cite a source
        if not cov.is_system_proposal and cov.source_reference is None:
            errors.append(
                {
                    "field": f"coverages.{cov.coverage_id}.source_reference",
                    "code": "UNTRACEABLE_COVERAGE",
                    "message": f"Coverage '{cov.coverage_name}' has no document source citation.",
                }
            )

        # Rule 5: High-value exposure trigger (> $750,000 limit) requires human approval
        if cov.limit is not None and cov.limit > 750000:
            requires_human_approval = True
            approval_reasons.append(
                f"High-value coverage '{cov.coverage_name}' has limit ${cov.limit:,.2f} (> $750,000 threshold)."
            )

        if cov.is_system_proposal:
            requires_human_approval = True
            approval_reasons.append(
                f"Coverage '{cov.coverage_name}' contains an AI-proposed assumption requiring review."
            )

    if config.missing_information:
        requires_human_approval = True
        approval_reasons.append(
            f"Document has {len(config.missing_information)} missing/ambiguous item(s) flagged."
        )

    is_valid = len(errors) == 0
    return {
        "is_valid": is_valid,
        "errors": errors,
        "warnings": warnings,
        "requires_human_approval": requires_human_approval,
        "approval_reasons": approval_reasons,
    }


def compare_configuration_versions(
    old_config: dict[str, Any],
    new_config: dict[str, Any],
) -> dict[str, Any]:
    """
    Tool 4: Computes field-level differences between two policy configuration versions
    for audit history and human approval screens.
    """
    changes: list[dict[str, Any]] = []
    all_keys = sorted(set(old_config.keys()) | set(new_config.keys()))

    for key in all_keys:
        old_val = old_config.get(key)
        new_val = new_config.get(key)
        if old_val != new_val:
            changes.append(
                {
                    "field": key,
                    "before": old_val,
                    "after": new_val,
                }
            )

    return {
        "has_changes": len(changes) > 0,
        "change_count": len(changes),
        "changes": changes,
    }


def export_configuration_json(
    config: PolicyConfiguration,
    output_dir: str = "exports",
) -> str:
    """
    Tool 5: Exports an approved PolicyConfiguration to a formatted JSON artifact on disk.
    """
    os.makedirs(output_dir, exist_ok=True)
    file_path = os.path.join(output_dir, f"{config.product_id}_v{config.version}.json")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(config.model_dump_json(indent=2))
    return file_path


# Registry of MCP-compatible tools available to agents
TOOL_REGISTRY: dict[str, MCPCompatibleTool] = {
    "search_policy_documents": MCPCompatibleTool(
        name="search_policy_documents",
        description="Semantic search across indexed insurance requirement PDFs.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "default": 3},
                "document_name": {"type": "string"},
            },
            "required": ["query"],
        },
        handler=search_policy_documents,
    ),
    "retrieve_document_evidence": MCPCompatibleTool(
        name="retrieve_document_evidence",
        description="Verify whether a policy claim is supported by source document evidence.",
        input_schema={
            "type": "object",
            "properties": {
                "claim_text": {"type": "string"},
                "document_name": {"type": "string"},
            },
            "required": ["claim_text"],
        },
        handler=retrieve_document_evidence,
    ),
    "validate_policy_configuration": MCPCompatibleTool(
        name="validate_policy_configuration",
        description="Validate a PolicyConfiguration against underwriting and traceability rules.",
        input_schema={"type": "object", "properties": {"config": {"type": "object"}}, "required": ["config"]},
        handler=validate_policy_configuration,
    ),
}