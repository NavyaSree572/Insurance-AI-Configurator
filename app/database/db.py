import json
import os
from datetime import datetime, timezone
from typing import Any
from dotenv import load_dotenv
from fpdf import FPDF
from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.schemas.policy_schema import PolicyConfiguration

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./insurance_configurator.db")

# SQLite requires check_same_thread=False when shared across FastAPI threads
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class DocumentRecord(Base):
    """Stores metadata for uploaded insurance requirement documents."""
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    total_pages = Column(Integer, default=0)
    chunks_indexed = Column(Integer, default=0)
    status = Column(String(50), default="indexed")
    uploaded_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class PolicyConfigRecord(Base):
    """Stores generated and approved policy configurations with version tracking."""
    __tablename__ = "policy_configurations"

    id = Column(Integer, primary_key=True, index=True)
    thread_id = Column(String(100), unique=True, index=True, nullable=False)
    document_name = Column(String(255), nullable=False)
    product_id = Column(String(100), index=True, nullable=False)
    product_name = Column(String(255), nullable=False)
    product_type = Column(String(100), nullable=False)
    version = Column(String(20), default="1.0")
    validation_status = Column(String(50), default="pending_review")
    approval_status = Column(String(50), default="pending")
    config_json = Column(Text, nullable=False)
    validation_json = Column(Text, default="{}")
    traces_json = Column(Text, default="[]")
    review_reasons_json = Column(Text, default="[]")
    export_json_path = Column(String(500), nullable=True)
    export_pdf_path = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class ApprovalAuditRecord(Base):
    """Immutable audit log for workflow transitions, human approvals, and version diffs."""
    __tablename__ = "approval_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    thread_id = Column(String(100), index=True, nullable=False)
    product_id = Column(String(100), index=True, nullable=False)
    version = Column(String(20), nullable=False)
    action = Column(String(50), nullable=False)  # created, approved, rejected, modified
    reviewer = Column(String(100), default="System")
    notes = Column(Text, nullable=True)
    diff_json = Column(Text, default="[]")
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))


def init_db() -> None:
    """Creates all database tables if they do not exist yet."""
    Base.metadata.create_all(bind=engine)


def get_db():
    """FastAPI dependency yielding a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _safe_pdf_text(text: str) -> str:
    """Converts Unicode punctuation to Latin-1-safe equivalents for FPDF built-in fonts."""
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
    }
    for src, target in replacements.items():
        text = text.replace(src, target)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def export_configuration_pdf(config: PolicyConfiguration, output_dir: str = "exports") -> str:
    """
    Generates a formatted, human-readable PDF report summarizing an approved
    PolicyConfiguration along with its source citations.
    """
    os.makedirs(output_dir, exist_ok=True)
    pdf_path = os.path.join(output_dir, f"{config.product_id}_v{config.version}.pdf")

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    width = pdf.epw  # Full effective printable page width

    pdf.set_font("Helvetica", "B", 16)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(width, 10, _safe_pdf_text(f"Insurance Policy Configuration Report: {config.product_id}"), wrapmode="CHAR")

    pdf.set_font("Helvetica", "", 11)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        width,
        7,
        _safe_pdf_text(f"Product Name: {config.product_name} | Type: {config.product_type} | Version: {config.version}"),
        wrapmode="CHAR",
    )
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        width,
        7,
        _safe_pdf_text(f"Validation: {config.validation_status.upper()} | Approval: {config.approval_status.upper()}"),
        wrapmode="CHAR",
    )
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 13)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(width, 8, "1. Coverages & Financial Terms", wrapmode="CHAR")
    pdf.set_font("Helvetica", "", 10)
    for cov in config.coverages:
        src = f"{cov.source_reference.document} (p.{cov.source_reference.page})" if cov.source_reference else "System Proposal"
        line = _safe_pdf_text(
            f"- {cov.coverage_name} [{cov.coverage_id}] | Mandatory: {cov.mandatory} | "
            f"Limit: ${cov.limit or 0:,.2f} | Deductible: ${cov.deductible or 0:,.2f} | "
            f"Premium: ${cov.premium or 0:,.2f} | Source: {src}"
        )
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(width, 6, line, wrapmode="CHAR")
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 13)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(width, 8, "2. Eligibility Rules, Exclusions & Business Rules", wrapmode="CHAR")
    pdf.set_font("Helvetica", "", 10)
    for rule in config.eligibility_rules + config.exclusions + config.business_rules:
        src = f"p.{rule.source_reference.page}" if rule.source_reference else "Proposal"
        line = _safe_pdf_text(f"- [{rule.category.upper()}] {rule.rule_id}: {rule.description} ({src})")
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(width, 6, line, wrapmode="CHAR")

    pdf.output(pdf_path)
    return pdf_path