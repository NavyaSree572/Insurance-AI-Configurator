from typing import Literal, Optional
from pydantic import BaseModel, Field


class SourceReference(BaseModel):
    """
    Tracks the exact document location where a rule or coverage was found.
    Prevents hallucinations by forcing every extracted item to cite its source.
    """
    document: str = Field(description="Name of the source PDF/document file.")
    page: int = Field(ge=1, description="1-based page number where this information appears.")
    quote: str = Field(description="Exact short snippet from the document supporting this item.")


class CoverageConfig(BaseModel):
    """
    Represents a single insurance coverage item (e.g., Collision, Third-Party Liability).
    """
    coverage_id: str = Field(description="Uppercase identifier code, e.g., COLLISION or TP_LIABILITY.")
    coverage_name: str = Field(description="Human-readable name of the coverage.")
    mandatory: bool = Field(default=True, description="True if mandatory, False if optional.")
    enabled: bool = Field(default=True, description="Whether this coverage is active by default.")
    limit: Optional[float] = Field(default=None, ge=0, description="Maximum payout limit in currency units.")
    deductible: Optional[float] = Field(default=None, ge=0, description="Out-of-pocket deductible amount.")
    premium: Optional[float] = Field(default=None, ge=0, description="Base annual premium amount.")
    is_system_proposal: bool = Field(
        default=False,
        description="True ONLY if a value was missing in the document and proposed by AI.",
    )
    assumption_note: Optional[str] = Field(
        default=None,
        description="Explanation if any field was missing or inferred from ambiguous text.",
    )
    source_reference: Optional[SourceReference] = Field(
        default=None,
        description="Exact document and page reference supporting this coverage.",
    )


class PolicyRule(BaseModel):
    """
    Represents an eligibility criterion, exclusion, or business validation rule.
    """
    rule_id: str = Field(description="Unique identifier such as ELIG-001, EXCL-001, or RULE-001.")
    category: Literal["eligibility", "exclusion", "business_rule"] = Field(
        description="Type of insurance rule."
    )
    description: str = Field(description="Clear statement of the rule or condition.")
    is_system_proposal: bool = Field(default=False)
    source_reference: Optional[SourceReference] = Field(default=None)


class PolicyConfiguration(BaseModel):
    """
    Master structured insurance product configuration schema.
    Designed to support Motor, Property, Life, or Workers' Compensation products.
    """
    product_id: str = Field(description="Product identifier code from the spec, e.g., AUTO-DEMO-001.")
    product_name: str = Field(description="Official name of the insurance product.")
    product_type: str = Field(description="Insurance line, e.g., Motor Insurance, Property Insurance.")
    version: str = Field(default="1.0", description="Configuration version string.")
    coverages: list[CoverageConfig] = Field(default_factory=list)
    eligibility_rules: list[PolicyRule] = Field(default_factory=list)
    exclusions: list[PolicyRule] = Field(default_factory=list)
    business_rules: list[PolicyRule] = Field(default_factory=list)
    missing_information: list[str] = Field(
        default_factory=list,
        description="List of important insurance details missing or unclear in the source document.",
    )
    validation_status: Literal["pending_review", "valid", "failed"] = Field(default="pending_review")
    approval_status: Literal["pending", "approved", "rejected"] = Field(default="pending")