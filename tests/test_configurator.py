import os
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
import sqlite3

from app.agents.insurance_agents import run_correction_agent, run_validation_agent
from app.rag.rag_service import InsuranceRAGService, chunk_page_text
from app.schemas.policy_schema import CoverageConfig, PolicyConfiguration, SourceReference
from app.services.pdf_service import extract_text_from_pdf
from app.tools.policy_tools import compare_configuration_versions, validate_policy_configuration
from app.workflows.configurator_graph import build_configurator_graph
from main import app
from sample_documents.generate_sample_pdf import create_demo_motor_pdf

client = TestClient(app)


@pytest.fixture(scope="session")
def sample_pdf_path(tmp_path_factory):
    pdf_file = tmp_path_factory.mktemp("docs") / "test_motor_spec.pdf"
    create_demo_motor_pdf(str(pdf_file))
    return str(pdf_file)


def test_pdf_extraction_preserves_page_numbers(sample_pdf_path):
    result = extract_text_from_pdf(sample_pdf_path)
    assert result["total_pages"] == 2
    assert result["pages"][0]["page_number"] == 1
    assert result["pages"][1]["page_number"] == 2
    assert "AUTO-DEMO-001" in result["combined_text"]


def test_rag_chunking_and_retrieval(sample_pdf_path, tmp_path):
    extraction = extract_text_from_pdf(sample_pdf_path)
    chunks = chunk_page_text(extraction["pages"][0]["text"], page_number=1, document_name="test.pdf")
    assert len(chunks) >= 1
    assert chunks[0]["metadata"]["page_number"] == 1

    rag = InsuranceRAGService(persist_directory=str(tmp_path / "chroma_test"))
    stats = rag.index_extracted_document(extraction)
    assert stats["chunks_indexed"] >= 2

    matches = rag.retrieve_evidence("senior underwriter approval", top_k=2)
    assert len(matches) >= 1
    assert matches[0]["page_number"] == 2


def test_validation_and_self_correction_loop():
    # Create a configuration that intentionally violates the 10% deductible rule ($80k deductible on $500k limit)
    bad_config = PolicyConfiguration(
        product_id="TEST-001",
        product_name="Test Motor Plan",
        product_type="Motor Insurance",
        coverages=[
            CoverageConfig(
                coverage_id="COLLISION",
                coverage_name="Collision Coverage",
                mandatory=True,
                limit=500000.0,
                deductible=80000.0,  # 16% > 10% allowed!
                premium=4500.0,
                source_reference=SourceReference(document="spec.pdf", page=1, quote="Collision quote"),
            )
        ],
    )

    val1 = run_validation_agent(bad_config)
    assert val1["validation_report"]["is_valid"] is False
    assert val1["validation_report"]["errors"][0]["code"] == "DEDUCTIBLE_RATIO_VIOLATION"

    # Run Correction Agent to auto-repair deductible to 10% ($50,000)
    corr = run_correction_agent(val1["validated_config"], val1["validation_report"])
    repaired = corr["corrected_config"]
    assert repaired.coverages[0].deductible == 50000.0
    assert repaired.coverages[0].is_system_proposal is True

    # Re-validate repaired configuration
    val2 = run_validation_agent(repaired)
    assert val2["validation_report"]["is_valid"] is True
    assert val2["validation_report"]["requires_human_approval"] is True


def test_langgraph_workflow_and_hitl_resume(sample_pdf_path):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    graph = build_configurator_graph(checkpointer)

    thread_cfg = {"configurable": {"thread_id": "pytest-thread-1"}}
    res = graph.invoke(
        {"file_path": sample_pdf_path, "provider_override": "mock"},
        config=thread_cfg,
    )
    assert res["workflow_status"] == "completed"
    assert res["current_config"]["approval_status"] == "approved"


def test_version_diff_and_fastapi_health():
    diff = compare_configuration_versions({"version": "1.0", "limit": 500000}, {"version": "1.1", "limit": 600000})
    assert diff["has_changes"] is True
    assert diff["change_count"] == 2

    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"