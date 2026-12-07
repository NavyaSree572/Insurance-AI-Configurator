import json
import os
import shutil
import uuid
from typing import Any, Literal, Optional
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.db import (
    ApprovalAuditRecord,
    DocumentRecord,
    PolicyConfigRecord,
    export_configuration_pdf,
    get_db,
    init_db,
)
from app.schemas.policy_schema import PolicyConfiguration
from app.services.llm_service import extract_policy_with_llm
from app.services.pdf_service import extract_text_from_pdf
from app.tools.policy_tools import compare_configuration_versions, export_configuration_json
from app.workflows.configurator_graph import build_configurator_graph, get_sqlite_checkpointer

# Initialize SQLite relational tables on startup
init_db()

app = FastAPI(
    title="Autonomous Insurance Policy Configurator",
    description="Enterprise Agentic AI Insurance Product Configuration & Validation System",
    version="1.0.0",
)

# Enable CORS so our React/TypeScript frontend can call these APIs
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Shared LangGraph checkpointer and compiled graph
checkpointer = get_sqlite_checkpointer()
configurator_graph = build_configurator_graph(checkpointer)


class HumanApprovalRequest(BaseModel):
    action: Literal["approve", "reject", "modify"]
    reviewer: str = "Senior Underwriter"
    notes: Optional[str] = None
    modified_config: Optional[dict[str, Any]] = None


@app.get("/")
def home():
    return {
        "message": "Insurance AI Configurator is running!",
        "status": "success",
    }


@app.get("/health")
def health_check():
    return {
        "application": "Insurance AI Configurator",
        "status": "healthy",
    }


@app.get("/api/dashboard")
def get_dashboard_metrics(db: Session = Depends(get_db)):
    """Returns real-time metrics computed directly from SQLite database records."""
    docs = db.query(DocumentRecord).all()
    configs = db.query(PolicyConfigRecord).all()
    audits = db.query(ApprovalAuditRecord).order_by(ApprovalAuditRecord.timestamp.desc()).limit(10).all()

    unique_products = len({c.product_id for c in configs})
    pending_approvals = sum(1 for c in configs if c.approval_status == "pending")
    validation_failures = sum(1 for c in configs if c.validation_status == "failed")

    return {
        "total_products": unique_products,
        "documents_processed": len(docs),
        "configurations_generated": len(configs),
        "pending_approvals": pending_approvals,
        "validation_failures": validation_failures,
        "recent_activity": [
            {
                "id": a.id,
                "thread_id": a.thread_id,
                "product_id": a.product_id,
                "version": a.version,
                "action": a.action,
                "reviewer": a.reviewer,
                "notes": a.notes,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None,
            }
            for a in audits
        ],
    }


@app.get("/api/documents")
def list_documents(db: Session = Depends(get_db)):
    """Lists all uploaded insurance requirement documents."""
    docs = db.query(DocumentRecord).order_by(DocumentRecord.uploaded_at.desc()).all()
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "total_pages": d.total_pages,
            "chunks_indexed": d.chunks_indexed,
            "status": d.status,
            "uploaded_at": d.uploaded_at.isoformat() if d.uploaded_at else None,
        }
        for d in docs
    ]


@app.post("/api/workflows/start")
async def start_configuration_workflow(
    file: UploadFile = File(...),
    provider: str | None = Query(
        default=None,
        description="Optional LLM provider override ('gemini' or 'mock').",
    ),
    db: Session = Depends(get_db),
):
    """
    Uploads an insurance requirement PDF, executes the multi-agent LangGraph workflow,
    persists the configuration and traces in SQLite, and pauses if human approval is required.
    """
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Invalid file format. Only PDF (.pdf) documents are supported.",
        )

    safe_filename = os.path.basename(file.filename)
    destination_path = os.path.join(UPLOAD_DIR, safe_filename)

    try:
        with open(destination_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        if os.path.getsize(destination_path) == 0:
            os.remove(destination_path)
            raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

        # Extract quick page count for document record
        pdf_preview = extract_text_from_pdf(destination_path)

        thread_id = f"wf-{uuid.uuid4().hex[:8]}"
        graph_config = {"configurable": {"thread_id": thread_id}}

        result = configurator_graph.invoke(
            {
                "file_path": destination_path,
                "provider_override": provider,
            },
            config=graph_config,
        )

        is_paused = "__interrupt__" in result
        current_cfg_dict = result["current_config"]
        cfg_obj = PolicyConfiguration.model_validate(current_cfg_dict)

        # Generate PDF report if already completed without human interrupt
        pdf_export_path = None
        json_export_path = result.get("export_path")
        if not is_paused and cfg_obj.approval_status == "approved":
            pdf_export_path = export_configuration_pdf(cfg_obj)

        # Save DocumentRecord
        doc_record = DocumentRecord(
            filename=safe_filename,
            file_path=destination_path,
            total_pages=pdf_preview["total_pages"],
            chunks_indexed=len(result.get("evidence_report", [])),
            status="processed",
        )
        db.add(doc_record)

        # Save PolicyConfigRecord
        approval_reasons = result.get("validation_report", {}).get("approval_reasons", [])
        config_record = PolicyConfigRecord(
            thread_id=thread_id,
            document_name=safe_filename,
            product_id=cfg_obj.product_id,
            product_name=cfg_obj.product_name,
            product_type=cfg_obj.product_type,
            version=cfg_obj.version,
            validation_status=cfg_obj.validation_status,
            approval_status="pending" if is_paused else cfg_obj.approval_status,
            config_json=cfg_obj.model_dump_json(),
            validation_json=json.dumps(result.get("validation_report", {})),
            traces_json=json.dumps(result.get("traces", [])),
            review_reasons_json=json.dumps(approval_reasons),
            export_json_path=json_export_path,
            export_pdf_path=pdf_export_path,
        )
        db.add(config_record)

        # Save initial Audit entry
        audit_record = ApprovalAuditRecord(
            thread_id=thread_id,
            product_id=cfg_obj.product_id,
            version=cfg_obj.version,
            action="awaiting_approval" if is_paused else "auto_approved",
            reviewer="LangGraphWorkflow",
            notes="; ".join(approval_reasons) if approval_reasons else "Passed automated checks.",
        )
        db.add(audit_record)
        db.commit()

        return {
            "status": "awaiting_approval" if is_paused else "completed",
            "thread_id": thread_id,
            "requires_human_approval": is_paused,
            "approval_reasons": approval_reasons,
            "policy_configuration": cfg_obj.model_dump(),
            "validation_report": result.get("validation_report", {}),
            "traces": result.get("traces", []),
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Workflow execution failed: {str(exc)}",
        ) from exc
    finally:
        await file.close()


@app.get("/api/configurations")
def list_configurations(db: Session = Depends(get_db)):
    """Lists all generated policy configurations from SQLite."""
    records = db.query(PolicyConfigRecord).order_by(PolicyConfigRecord.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "thread_id": r.thread_id,
            "document_name": r.document_name,
            "product_id": r.product_id,
            "product_name": r.product_name,
            "product_type": r.product_type,
            "version": r.version,
            "validation_status": r.validation_status,
            "approval_status": r.approval_status,
            "review_reasons": json.loads(r.review_reasons_json or "[]"),
            "has_json_export": bool(r.export_json_path),
            "has_pdf_export": bool(r.export_pdf_path),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in records
    ]


@app.get("/api/configurations/{thread_id}")
def get_configuration_detail(thread_id: str, db: Session = Depends(get_db)):
    """Returns full configuration details, validation report, and agent execution traces."""
    record = db.query(PolicyConfigRecord).filter(PolicyConfigRecord.thread_id == thread_id).first()
    if not record:
        raise HTTPException(status_code=404, detail=f"Configuration for thread '{thread_id}' not found.")

    return {
        "id": record.id,
        "thread_id": record.thread_id,
        "document_name": record.document_name,
        "product_id": record.product_id,
        "product_name": record.product_name,
        "product_type": record.product_type,
        "version": record.version,
        "validation_status": record.validation_status,
        "approval_status": record.approval_status,
        "policy_configuration": json.loads(record.config_json),
        "validation_report": json.loads(record.validation_json or "{}"),
        "traces": json.loads(record.traces_json or "[]"),
        "review_reasons": json.loads(record.review_reasons_json or "[]"),
        "export_json_path": record.export_json_path,
        "export_pdf_path": record.export_pdf_path,
    }


@app.post("/api/workflows/{thread_id}/approve")
def resolve_human_approval(
    thread_id: str,
    decision: HumanApprovalRequest,
    db: Session = Depends(get_db),
):
    """
    Resumes a paused LangGraph workflow after human underwriter review
    (approve, reject, or modify), updates version/audit history, and exports JSON + PDF.
    """
    record = db.query(PolicyConfigRecord).filter(PolicyConfigRecord.thread_id == thread_id).first()
    if not record:
        raise HTTPException(status_code=404, detail=f"Workflow '{thread_id}' not found.")

    old_cfg_dict = json.loads(record.config_json)
    resume_payload: dict[str, Any] = {
        "action": decision.action,
        "reviewer": decision.reviewer,
        "notes": decision.notes,
    }

    new_version = record.version
    diff_result: dict[str, Any] = {"has_changes": False, "changes": []}

    if decision.action == "modify" and decision.modified_config:
        # Increment minor version (e.g., 1.0 -> 1.1) when human edits configuration
        try:
            major, minor = record.version.split(".")
            new_version = f"{major}.{int(minor) + 1}"
        except ValueError:
            new_version = "1.1"
        decision.modified_config["version"] = new_version
        resume_payload["modified_config"] = decision.modified_config
        diff_result = compare_configuration_versions(old_cfg_dict, decision.modified_config)

    graph_config = {"configurable": {"thread_id": thread_id}}
    result = configurator_graph.invoke(Command(resume=resume_payload), config=graph_config)

    final_cfg = PolicyConfiguration.model_validate(result["current_config"])
    final_cfg.version = new_version

    json_path = None
    pdf_path = None
    if final_cfg.approval_status == "approved":
        json_path = export_configuration_json(final_cfg)
        pdf_path = export_configuration_pdf(final_cfg)

    record.version = new_version
    record.approval_status = final_cfg.approval_status
    record.validation_status = final_cfg.validation_status
    record.config_json = final_cfg.model_dump_json()
    record.traces_json = json.dumps(result.get("traces", []))
    record.export_json_path = json_path
    record.export_pdf_path = pdf_path

    audit = ApprovalAuditRecord(
        thread_id=thread_id,
        product_id=final_cfg.product_id,
        version=new_version,
        action=decision.action,
        reviewer=decision.reviewer,
        notes=decision.notes,
        diff_json=json.dumps(diff_result.get("changes", [])),
    )
    db.add(audit)
    db.commit()

    return {
        "status": "resolved",
        "thread_id": thread_id,
        "approval_status": final_cfg.approval_status,
        "version": new_version,
        "diff": diff_result,
        "export_json_path": json_path,
        "export_pdf_path": pdf_path,
        "policy_configuration": final_cfg.model_dump(),
    }


@app.get("/api/audit-logs")
def get_audit_logs(db: Session = Depends(get_db)):
    """Returns full audit and version history across all workflows."""
    logs = db.query(ApprovalAuditRecord).order_by(ApprovalAuditRecord.timestamp.desc()).all()
    return [
        {
            "id": l.id,
            "thread_id": l.thread_id,
            "product_id": l.product_id,
            "version": l.version,
            "action": l.action,
            "reviewer": l.reviewer,
            "notes": l.notes,
            "changes": json.loads(l.diff_json or "[]"),
            "timestamp": l.timestamp.isoformat() if l.timestamp else None,
        }
        for l in logs
    ]


@app.get("/api/exports/{thread_id}/{file_format}")
def download_export(
    thread_id: str,
    file_format: Literal["json", "pdf"],
    db: Session = Depends(get_db),
):
    """Downloads the exported JSON or PDF artifact for an approved configuration."""
    record = db.query(PolicyConfigRecord).filter(PolicyConfigRecord.thread_id == thread_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Configuration not found.")

    path = record.export_json_path if file_format == "json" else record.export_pdf_path
    if not path or not os.path.exists(path):
        raise HTTPException(
            status_code=400,
            detail=f"{file_format.upper()} export is not available yet (configuration must be approved first).",
        )

    media_type = "application/json" if file_format == "json" else "application/pdf"
    return FileResponse(path=path, media_type=media_type, filename=os.path.basename(path))