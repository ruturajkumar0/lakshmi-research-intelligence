"""Systematic Review Studio routes: strategies, multi-DB import, deduplication, screening, PRISMA, CSV/RIS."""
import csv
import io
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ReviewProject, ReviewRecord, ScreeningDecision, User
from ..providers import secondary
from ..providers.base import normalize_doi, normalize_title_key
from ..security import get_current_user
from ..services.analytics import sanitize_csv_cell

router = APIRouter(prefix="/api/v1/reviews", tags=["Systematic Review Studio"])


class ProjectCreateReq(BaseModel):
    title: str = Field(..., min_length=3, max_length=500)
    research_question: str = Field(..., min_length=5)
    population: str = ""
    intervention: str = ""
    comparator: str = ""
    outcome: str = ""
    inclusion_criteria: str = ""
    exclusion_criteria: str = ""


class ImportSearchReq(BaseModel):
    query: str = Field(..., min_length=2)
    providers: list[str] = Field(default_factory=lambda: ["openalex", "europepmc", "crossref"])
    per_provider: int = Field(10, ge=1, le=25)


class ScreenReq(BaseModel):
    stage: str = Field(..., pattern="^(title_abstract|full_text)$")
    decision: str = Field(..., pattern="^(include|exclude|maybe)$")
    reason: str = ""
    notes: str = ""
    resolve_conflict: bool = False


class ExtractionReq(BaseModel):
    study_design: str = ""
    sample_size: str = ""
    population: str = ""
    intervention: str = ""
    key_outcome: str = ""
    risk_of_bias: str = ""
    notes: str = ""


def _get_project_or_404(db: Session, project_id: int, user: User) -> ReviewProject:
    proj = db.query(ReviewProject).filter(ReviewProject.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Review project not found")
    if proj.owner_id != user.id and user.role not in ("admin", "lead_reviewer"):
        raise HTTPException(status_code=403, detail="Access denied to this review project")
    return proj


def _compute_prisma(records: list[ReviewRecord]) -> dict[str, Any]:
    identified = len(records)
    duplicates_removed = sum(1 for r in records if r.is_duplicate)
    unique_records = [r for r in records if not r.is_duplicate]
    screened = len(unique_records)
    excluded_ta = sum(1 for r in unique_records if r.stage == "excluded" and r.final_decision == "exclude")
    full_text_assessed = sum(1 for r in unique_records if r.stage in ("full_text", "included") or (r.stage == "excluded" and any(d.stage == "full_text" for d in r.decisions)))
    included = sum(1 for r in unique_records if r.stage == "included" and r.final_decision == "include")
    conflicts = sum(1 for r in unique_records if r.has_conflict)
    return {
        "identified": identified,
        "duplicates_removed": duplicates_removed,
        "screened_title_abstract": screened,
        "excluded_title_abstract": excluded_ta,
        "full_text_assessed": full_text_assessed,
        "included_final": included,
        "conflicts_pending": conflicts,
        "disclaimer": "PRISMA 2020 flow counts are computed from reviewer decisions; LRI does not auto-certify PRISMA compliance.",
    }


@router.get("/projects")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(ReviewProject)
    if user.role not in ("admin", "lead_reviewer"):
        q = q.filter(ReviewProject.owner_id == user.id)
    projects = q.order_by(ReviewProject.updated_at.desc()).all()
    return {
        "results": [
            {
                "id": p.id,
                "title": p.title,
                "research_question": p.research_question,
                "record_count": len(p.records),
                "prisma": _compute_prisma(p.records),
                "created_at": p.created_at.isoformat(),
            }
            for p in projects
        ]
    }


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(req: ProjectCreateReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = ReviewProject(
        owner_id=user.id,
        title=req.title.strip(),
        research_question=req.research_question.strip(),
        population=req.population.strip(),
        intervention=req.intervention.strip(),
        comparator=req.comparator.strip(),
        outcome=req.outcome.strip(),
        inclusion_criteria=req.inclusion_criteria.strip(),
        exclusion_criteria=req.exclusion_criteria.strip(),
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return {"id": proj.id, "title": proj.title}


@router.get("/projects/{project_id}")
def get_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_project_or_404(db, project_id, user)
    records = db.query(ReviewRecord).filter(ReviewRecord.project_id == proj.id).order_by(ReviewRecord.id.asc()).all()
    return {
        "project": {
            "id": proj.id,
            "title": proj.title,
            "research_question": proj.research_question,
            "population": proj.population,
            "intervention": proj.intervention,
            "comparator": proj.comparator,
            "outcome": proj.outcome,
            "inclusion_criteria": proj.inclusion_criteria,
            "exclusion_criteria": proj.exclusion_criteria,
            "search_strategies": proj.search_strategies_json or [],
        },
        "prisma": _compute_prisma(records),
        "records": [
            {
                "id": r.id,
                "external_id": r.external_id,
                "doi": r.doi,
                "title": r.title,
                "abstract": r.abstract,
                "authors": r.authors_json or [],
                "publication_year": r.publication_year,
                "source_name": r.source_name,
                "source_provider": r.source_provider,
                "is_duplicate": r.is_duplicate,
                "duplicate_of_id": r.duplicate_of_id,
                "stage": r.stage,
                "final_decision": r.final_decision,
                "exclusion_reason": r.exclusion_reason,
                "has_conflict": r.has_conflict,
                "extraction": r.extraction_json or {},
                "decisions": [
                    {
                        "id": d.id,
                        "reviewer_id": d.reviewer_id,
                        "stage": d.stage,
                        "decision": d.decision,
                        "reason": d.reason,
                    }
                    for d in r.decisions
                ],
            }
            for r in records
        ],
    }


@router.post("/projects/{project_id}/import")
async def import_from_providers(
    project_id: int,
    req: ImportSearchReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proj = _get_project_or_404(db, project_id, user)
    fed = await secondary.federated_search(db, query=req.query, providers=req.providers, per_provider=req.per_provider)

    # Log reproducible search strategy
    strategies = list(proj.search_strategies_json or [])
    strategies.append({
        "query": req.query,
        "providers": req.providers,
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "raw_count": fed["raw_count"],
        "deduped_count": fed["deduplicated_count"],
    })
    proj.search_strategies_json = strategies

    existing = db.query(ReviewRecord).filter(ReviewRecord.project_id == proj.id).all()
    doi_map = {normalize_doi(r.doi): r.id for r in existing if r.doi and not r.is_duplicate}
    title_map = {normalize_title_key(r.title): r.id for r in existing if r.title and not r.is_duplicate}

    added = 0
    dups = 0
    for w in fed["results"]:
        doi = normalize_doi(w.get("doi"))
        tkey = normalize_title_key(w.get("title"))
        dup_of = (doi_map.get(doi) if doi else None) or (title_map.get(tkey) if tkey else None)

        rec = ReviewRecord(
            project_id=proj.id,
            external_id=w.get("id") or "",
            doi=doi,
            title=w.get("title") or "Untitled",
            abstract=w.get("abstract") or "",
            authors_json=[a.get("display_name") for a in (w.get("authors") or []) if a.get("display_name")],
            publication_year=w.get("publication_year"),
            source_name=(w.get("source") or {}).get("display_name"),
            source_provider=(w.get("provenance") or {}).get("provider", "openalex"),
            is_duplicate=bool(dup_of),
            duplicate_of_id=dup_of,
        )
        db.add(rec)
        db.flush()
        if dup_of:
            dups += 1
        else:
            if doi:
                doi_map[doi] = rec.id
            if tkey:
                title_map[tkey] = rec.id
            added += 1

    db.commit()
    return {"imported_unique": added, "marked_duplicates": dups, "provider_status": fed["provider_status"]}


@router.post("/records/{record_id}/screen")
def screen_record(
    record_id: int,
    req: ScreenReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(ReviewRecord).filter(ReviewRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Review record not found")
    _get_project_or_404(db, rec.project_id, user)

    dec = ScreeningDecision(
        record_id=rec.id,
        reviewer_id=user.id,
        stage=req.stage,
        decision=req.decision,
        reason=req.reason.strip(),
        notes=req.notes.strip(),
    )
    db.add(dec)
    db.flush()

    stage_decisions = [d.decision for d in rec.decisions if d.stage == req.stage]
    unique_decisions = set(stage_decisions)

    if len(unique_decisions) > 1 and not req.resolve_conflict:
        rec.has_conflict = True
    else:
        rec.has_conflict = False
        rec.final_decision = req.decision
        rec.exclusion_reason = req.reason.strip() if req.decision == "exclude" else ""
        if req.decision == "exclude":
            rec.stage = "excluded"
        elif req.stage == "title_abstract" and req.decision == "include":
            rec.stage = "full_text"
        elif req.stage == "full_text" and req.decision == "include":
            rec.stage = "included"

    db.commit()
    return {
        "record_id": rec.id,
        "stage": rec.stage,
        "final_decision": rec.final_decision,
        "has_conflict": rec.has_conflict,
    }


@router.put("/records/{record_id}/extraction")
def update_extraction(
    record_id: int,
    req: ExtractionReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(ReviewRecord).filter(ReviewRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Review record not found")
    _get_project_or_404(db, rec.project_id, user)
    rec.extraction_json = req.model_dump()
    db.commit()
    return {"record_id": rec.id, "extraction": rec.extraction_json}


@router.get("/projects/{project_id}/export/csv")
def export_review_csv(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_project_or_404(db, project_id, user)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "doi", "title", "year", "source", "provider", "is_duplicate", "stage", "final_decision", "exclusion_reason", "extraction"])
    for r in proj.records:
        writer.writerow([
            r.id,
            sanitize_csv_cell(r.doi),
            sanitize_csv_cell(r.title),
            sanitize_csv_cell(r.publication_year),
            sanitize_csv_cell(r.source_name),
            sanitize_csv_cell(r.source_provider),
            r.is_duplicate,
            r.stage,
            r.final_decision,
            sanitize_csv_cell(r.exclusion_reason),
            sanitize_csv_cell(r.extraction_json),
        ])
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="lri_review_{project_id}.csv"'},
    )


@router.get("/projects/{project_id}/export/ris")
def export_review_ris(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    proj = _get_project_or_404(db, project_id, user)
    lines = []
    for r in proj.records:
        if r.is_duplicate:
            continue
        lines.append("TY  - JOUR")
        lines.append(f"TI  - {r.title}")
        for a in (r.authors_json or []):
            lines.append(f"AU  - {a}")
        if r.publication_year:
            lines.append(f"PY  - {r.publication_year}")
        if r.source_name:
            lines.append(f"JO  - {r.source_name}")
        if r.doi:
            lines.append(f"DO  - {r.doi}")
        if r.abstract:
            lines.append(f"AB  - {r.abstract}")
        lines.append("ER  - ")
    return PlainTextResponse(
        content="\n".join(lines),
        media_type="application/x-research-info-systems",
        headers={"Content-Disposition": f'attachment; filename="lri_review_{project_id}.ris"'},
    )
