from datetime import datetime
from sqlalchemy.orm import Session
from database.models import SourceRegistry, SourceIngestionRun


def register_source(
    db: Session,
    source_id: str,
    name: str,
    source_url: str,
    vintage: str,
    licence: str,
    description: str,
):
    existing = db.query(SourceRegistry).filter_by(source_id=source_id).first()
    if not existing:
        existing = SourceRegistry(
            source_id=source_id,
            name=name,
            source_url=source_url,
            vintage=vintage,
            licence=licence,
            description=description,
        )
        db.add(existing)
        db.commit()
    return existing


def start_ingestion_run(db: Session, source_id: str, notes: str = "") -> SourceIngestionRun:
    run = SourceIngestionRun(source_id=source_id, status="running", notes=notes)
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def complete_ingestion_run(
    db: Session, run: SourceIngestionRun, rows_ingested: int, rows_failed: int = 0, status: str = "completed"
):
    run.completed_at = datetime.utcnow()
    run.rows_ingested = rows_ingested
    run.rows_failed = rows_failed
    run.status = status
    db.commit()
