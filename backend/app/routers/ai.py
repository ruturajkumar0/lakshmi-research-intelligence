"""AI Research Intelligence routes."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..providers import openalex
from ..services import ai_assistant

router = APIRouter(prefix="/api/v1/ai", tags=["AI Research Intelligence"])


class AskReq(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    mode: str = Field("qa", pattern="^(qa|trends|gaps|topics)$")
    max_sources: int = Field(8, ge=3, le=15)


class AbstractAnalyzeReq(BaseModel):
    work_id: str | None = None
    title: str = ""
    abstract: str = ""


class CompareReq(BaseModel):
    entity_type: str = Field(..., pattern="^(authors|institutions)$")
    entity_ids: list[str] = Field(..., min_length=2, max_length=4)


@router.post("/ask")
async def ask_ai(req: AskReq, db: Session = Depends(get_db)):
    return await ai_assistant.answer_research_question(
        db, question=req.question, mode=req.mode, max_sources=req.max_sources
    )


@router.post("/analyze-abstract")
async def analyze_abstract(req: AbstractAnalyzeReq, db: Session = Depends(get_db)):
    title = req.title
    abstract = req.abstract
    work_meta = None
    if req.work_id:
        work = await openalex.get_work(db, req.work_id)
        title = work.get("title") or title
        abstract = work.get("abstract") or abstract
        work_meta = {
            "id": work.get("id"),
            "doi": work.get("doi"),
            "year": work.get("publication_year"),
            "cited_by_count": work.get("cited_by_count"),
            "has_fulltext": work.get("has_fulltext"),
        }
    if not title and not abstract:
        raise HTTPException(status_code=400, detail="Provide work_id or title/abstract text")
    analysis = ai_assistant.analyze_abstract_structure(title, abstract)
    return {
        "title": title,
        "work_metadata": work_meta,
        "analysis": analysis,
        "epistemic_notice": "Structured signals are extracted directly from the verified abstract text.",
    }


@router.post("/compare")
async def compare_entities(req: CompareReq, db: Session = Depends(get_db)):
    return await ai_assistant.compare_entities(db, req.entity_type, req.entity_ids)
