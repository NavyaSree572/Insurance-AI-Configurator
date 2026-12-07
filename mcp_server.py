import json
from typing import Any
from mcp.server.fastmcp import FastMCP
from app.schemas.policy_schema import PolicyConfiguration
from app.tools.policy_tools import (
    retrieve_document_evidence,
    search_policy_documents,
    validate_policy_configuration,
)

# Initialize a standard Model Context Protocol (MCP) server
mcp = FastMCP("InsurancePolicyConfiguratorMCP")


@mcp.tool()
def mcp_search_policy_documents(
    query: str,
    top_k: int = 3,
    document_name: str | None = None,
) -> str:
    """
    Searches indexed insurance product specification PDFs via ChromaDB semantic RAG
    and returns matching passages with document names, page numbers, and similarity scores.
    """
    results = search_policy_documents(
        query=query,
        top_k=top_k,
        document_name=document_name,
    )
    return json.dumps(results, indent=2)


@mcp.tool()
def mcp_retrieve_document_evidence(
    claim_text: str,
    document_name: str | None = None,
    min_similarity: float = 0.35,
) -> str:
    """
    Verifies whether an insurance policy rule, coverage limit, or exclusion is backed
    by verbatim evidence in the uploaded specification documents.
    """
    verification = retrieve_document_evidence(
        claim_text=claim_text,
        document_name=document_name,
        min_similarity=min_similarity,
    )
    return json.dumps(verification, indent=2)


@mcp.tool()
def mcp_validate_policy_configuration(policy_json: str) -> str:
    """
    Validates a JSON PolicyConfiguration payload against underwriting financial limits,
    deductible ratios (<= 10%), and source-citation traceability rules.
    """
    payload: dict[str, Any] = json.loads(policy_json)
    config = PolicyConfiguration.model_validate(payload)
    report = validate_policy_configuration(config)
    return json.dumps(report, indent=2)


if __name__ == "__main__":
    # Runs over standard stdio transport for MCP-compatible hosts
    mcp.run(transport="stdio")