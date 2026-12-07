from datetime import datetime, timezone
from typing import Any
from app.schemas.policy_schema import PolicyConfiguration
from app.services.llm_service import extract_policy_with_llm
from app.tools.policy_tools import (
    retrieve_document_evidence,
    validate_policy_configuration,
)


def _log_step(agent_name: str, status: str, summary: str, details: Any = None) -> dict[str, Any]:
    """Creates a structured execution trace entry for observability."""
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent": agent_name,
        "status": status,
        "summary": summary,
        "details": details,
    }


def run_requirement_analysis_agent(
    document_name: str,
    combined_text: str,
    provider_override: str | None = None,
) -> dict[str, Any]:
    """
    Agent 1: Requirement Analysis Agent
    Reads extracted document text and identifies structured insurance requirements
    with page citations.
    """
    extracted_config = extract_policy_with_llm(
        document_name=document_name,
        combined_text=combined_text,
        provider_override=provider_override,
    )
    summary = (
        f"Analyzed '{document_name}' ({extracted_config.product_type}): found "
        f"{len(extracted_config.coverages)} coverages, "
        f"{len(extracted_config.eligibility_rules)} eligibility rules, "
        f"{len(extracted_config.exclusions)} exclusions, and "
        f"{len(extracted_config.business_rules)} business rules."
    )
    return {
        "extracted_config": extracted_config,
        "trace": _log_step("RequirementAnalysisAgent", "completed", summary),
    }


def run_rag_research_agent(
    config: PolicyConfiguration,
    document_name: str,
) -> dict[str, Any]:
    """
    Agent 2: RAG Research Agent
    Verifies extracted coverages and rules against ChromaDB chunks to detect
    unsupported or hallucinated claims.
    """
    evidence_report: list[dict[str, Any]] = []
    unverified_items: list[str] = []

    # Verify each coverage against indexed document chunks
    for cov in config.coverages:
        claim = f"{cov.coverage_name} ({cov.coverage_id}) limit {cov.limit} deductible {cov.deductible}"
        verification = retrieve_document_evidence(
            claim_text=claim,
            document_name=document_name,
            min_similarity=0.30,
        )
        evidence_report.append(
            {
                "item_id": cov.coverage_id,
                "item_type": "coverage",
                "status": verification["status"],
                "best_match": verification.get("best_match"),
            }
        )
        if not verification["evidence_found"]:
            unverified_items.append(f"Coverage '{cov.coverage_name}' could not be verified in RAG index.")

    # Verify eligibility, exclusion, and business rules
    all_rules = config.eligibility_rules + config.exclusions + config.business_rules
    for rule in all_rules:
        verification = retrieve_document_evidence(
            claim_text=rule.description,
            document_name=document_name,
            min_similarity=0.30,
        )
        evidence_report.append(
            {
                "item_id": rule.rule_id,
                "item_type": rule.category,
                "status": verification["status"],
                "best_match": verification.get("best_match"),
            }
        )
        if not verification["evidence_found"]:
            unverified_items.append(f"Rule '{rule.rule_id}' could not be verified in RAG index.")

    summary = (
        f"Verified {len(evidence_report)} items against RAG store; "
        f"{len(unverified_items)} unverified item(s)."
    )
    return {
        "evidence_report": evidence_report,
        "unverified_items": unverified_items,
        "trace": _log_step("RAGResearchAgent", "completed", summary),
    }


def run_configuration_agent(
    extracted_config: PolicyConfiguration,
    unverified_items: list[str],
) -> dict[str, Any]:
    """
    Agent 3: Insurance Configuration Agent
    Produces the candidate PolicyConfiguration object and merges any RAG
    traceability warnings into missing_information without inventing data.
    """
    candidate = extracted_config.model_copy(deep=True)
    for warning in unverified_items:
        if warning not in candidate.missing_information:
            candidate.missing_information.append(warning)

    candidate.validation_status = "pending_review"
    summary = (
        f"Assembled PolicyConfiguration '{candidate.product_id}' v{candidate.version} "
        f"with {len(candidate.missing_information)} flagged note(s)."
    )
    return {
        "draft_config": candidate,
        "trace": _log_step("InsuranceConfigurationAgent", "completed", summary),
    }


def run_validation_agent(config: PolicyConfiguration) -> dict[str, Any]:
    """
    Agent 4: Validation Agent
    Executes deterministic underwriting, financial-bound, and traceability checks.
    """
    validation_result = validate_policy_configuration(config)
    updated_config = config.model_copy(deep=True)
    updated_config.validation_status = "valid" if validation_result["is_valid"] else "failed"

    summary = (
        f"Validation {'PASSED' if validation_result['is_valid'] else 'FAILED'} "
        f"({len(validation_result['errors'])} errors, "
        f"{len(validation_result['warnings'])} warnings, "
        f"human_approval_required={validation_result['requires_human_approval']})."
    )
    return {
        "validated_config": updated_config,
        "validation_report": validation_result,
        "trace": _log_step("ValidationAgent", "completed", summary, validation_result),
    }


def run_correction_agent(
    config: PolicyConfiguration,
    validation_report: dict[str, Any],
) -> dict[str, Any]:
    """
    Agent 5: Correction Agent
    Repairs deterministic rule violations (such as deductible > 10% of limit)
    and explicitly flags the adjusted field as an AI system proposal requiring human sign-off.
    """
    repaired_config = config.model_copy(deep=True)
    applied_fixes: list[str] = []

    for error in validation_report.get("errors", []):
        code = error.get("code")
        field = error.get("field", "")

        if code in ("DEDUCTIBLE_EXCEEDS_LIMIT", "DEDUCTIBLE_RATIO_VIOLATION"):
            # Extract coverage_id from 'coverages.<ID>.deductible'
            parts = field.split(".")
            if len(parts) >= 2:
                target_id = parts[1]
                for cov in repaired_config.coverages:
                    if cov.coverage_id == target_id and cov.limit is not None:
                        old_ded = cov.deductible
                        # Cap deductible at the 10% underwriting rule maximum
                        cov.deductible = round(cov.limit * 0.10, 2)
                        cov.is_system_proposal = True
                        cov.assumption_note = (
                            f"Auto-corrected deductible from ${old_ded:,.2f} to ${cov.deductible:,.2f} "
                            "to comply with the 10% maximum deductible rule."
                        )
                        applied_fixes.append(cov.assumption_note)

    summary = f"Applied {len(applied_fixes)} targeted correction(s)."
    return {
        "corrected_config": repaired_config,
        "applied_fixes": applied_fixes,
        "trace": _log_step("CorrectionAgent", "completed", summary, applied_fixes),
    }


def run_human_review_agent(
    config: PolicyConfiguration,
    validation_report: dict[str, Any],
) -> dict[str, Any]:
    """
    Agent 6: Human Review Agent
    Prepares the human-in-the-loop review packet whenever high-risk limits,
    AI-proposed corrections, or unresolved validation errors exist.
    """
    reasons = list(validation_report.get("approval_reasons", []))
    if not validation_report.get("is_valid", True):
        reasons.append("Configuration still has unresolved validation errors after retries.")

    needs_review = len(reasons) > 0
    review_packet = {
        "requires_approval": needs_review,
        "reasons": reasons,
        "product_id": config.product_id,
        "proposed_configuration": config.model_dump(),
    }
    summary = (
        f"Human review {'REQUIRED' if needs_review else 'NOT REQUIRED'} "
        f"({len(reasons)} trigger reason(s))."
    )
    return {
        "review_packet": review_packet,
        "trace": _log_step("HumanReviewAgent", "completed", summary),
    }