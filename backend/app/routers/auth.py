"""Authentication, Security (Lockout, Logout Revocation, Forgot/Reset Password), Collections, Saved Papers, History, and Alerts."""
import hashlib
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import AuditLog, Collection, PasswordResetToken, ResearchAlert, RevokedToken, SavedPaper, SearchHistory, User
from ..providers import openalex
from ..security import (
    bearer_scheme,
    create_access_token,
    decode_token,
    get_current_user,
    hash_password,
    validate_password_strength,
    verify_password,
)

settings = get_settings()
router = APIRouter(prefix="/api/v1", tags=["Workspace & Auth"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_FAILED_LOGINS: dict[str, deque[float]] = defaultdict(deque)
LOCKOUT_MAX_ATTEMPTS = 5
LOCKOUT_WINDOW_SECONDS = 300


def _check_lockout(email: str) -> None:
    now = time.monotonic()
    q = _FAILED_LOGINS[email]
    while q and q[0] < now - LOCKOUT_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= LOCKOUT_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait 5 minutes or reset your password.",
        )


def _record_audit(db: Session, action: str, resource: str, user_id: int | None = None, details: dict | None = None) -> None:
    db.add(AuditLog(user_id=user_id, action=action, resource=resource, details_json=details or {}))


class RegisterReq(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    organization: str = "Lakshmi Biosciences"


class LoginReq(BaseModel):
    email: str
    password: str


class ForgotPasswordReq(BaseModel):
    email: str


class ResetPasswordReq(BaseModel):
    email: str
    reset_code: str = Field(..., min_length=6, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class ChangePasswordReq(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


class CollectionReq(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""


class SavePaperReq(BaseModel):
    work_id: str
    doi: str | None = None
    title: str
    publication_year: int | None = None
    authors: list[str] = Field(default_factory=list)
    source_name: str | None = None
    cited_by_count: int = 0
    is_oa: bool = False
    oa_url: str | None = None
    provider: str = "openalex"
    collection_id: int | None = None
    notes: str = ""
    tags: list[str] = Field(default_factory=list)


class AlertReq(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    query_text: str = Field(..., min_length=1)
    filters: dict[str, Any] = Field(default_factory=dict)
    frequency: str = Field("weekly", pattern="^(daily|weekly|monthly)$")


def _user_dict(u: User) -> dict[str, Any]:
    return {
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "organization": u.organization,
        "role": u.role,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterReq, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address")
    pw_err = validate_password_strength(req.password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = User(
        email=email,
        full_name=req.full_name.strip(),
        organization=req.organization.strip(),
        role="researcher",
        password_hash=hash_password(req.password),
    )
    db.add(user)
    db.flush()
    _record_audit(db, "REGISTER", f"user:{user.id}", user_id=user.id, details={"email": email})
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": _user_dict(user)}


@router.post("/auth/login")
def login(req: LoginReq, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    _check_lockout(email)
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(req.password, user.password_hash):
        _FAILED_LOGINS[email].append(time.monotonic())
        _record_audit(db, "LOGIN_FAILED", f"email:{email}", user_id=user.id if user else None)
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")

    _FAILED_LOGINS.pop(email, None)
    _record_audit(db, "LOGIN_SUCCESS", f"user:{user.id}", user_id=user.id)
    db.commit()
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": _user_dict(user)}


@router.post("/auth/logout")
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if credentials:
        payload = decode_token(credentials.credentials)
        jti = payload.get("jti")
        if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
            db.add(RevokedToken(jti=jti))
    _record_audit(db, "LOGOUT", f"user:{user.id}", user_id=user.id)
    db.commit()
    return {"logged_out": True}


@router.post("/auth/forgot-password")
def forgot_password(req: ForgotPasswordReq, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    dev_code = None
    if user:
        raw_code = secrets.token_urlsafe(12)
        token_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
            )
        )
        _record_audit(db, "PASSWORD_RESET_REQUEST", f"user:{user.id}", user_id=user.id)
        db.commit()
        if settings.environment == "development":
            dev_code = raw_code

    resp: dict[str, Any] = {
        "message": "If an account exists for that email, a 15-minute password reset code has been issued."
    }
    if dev_code:
        resp["dev_reset_code"] = dev_code
    return resp


@router.post("/auth/reset-password")
def reset_password(req: ResetPasswordReq, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    pw_err = validate_password_strength(req.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid reset code or email")

    token_hash = hashlib.sha256(req.reset_code.strip().encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    rec = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used.is_(False),
        )
        .first()
    )
    if not rec:
        raise HTTPException(status_code=400, detail="Invalid or already used reset code")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="Reset code has expired")

    rec.used = True
    user.password_hash = hash_password(req.new_password)
    _FAILED_LOGINS.pop(email, None)
    _record_audit(db, "PASSWORD_RESET_COMPLETE", f"user:{user.id}", user_id=user.id)
    db.commit()
    return {"reset": True, "message": "Password updated successfully. You can now sign in."}


@router.post("/auth/change-password")
def change_password(
    req: ChangePasswordReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(req.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    pw_err = validate_password_strength(req.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)
    user.password_hash = hash_password(req.new_password)
    _record_audit(db, "PASSWORD_CHANGE", f"user:{user.id}", user_id=user.id)
    db.commit()
    return {"changed": True}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return _user_dict(user)


@router.get("/collections")
def list_collections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cols = db.query(Collection).filter(Collection.user_id == user.id).order_by(Collection.created_at.desc()).all()
    return {
        "results": [
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "paper_count": len(c.papers),
                "created_at": c.created_at.isoformat(),
            }
            for c in cols
        ]
    }


@router.post("/collections", status_code=status.HTTP_201_CREATED)
def create_collection(req: CollectionReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    col = Collection(user_id=user.id, name=req.name.strip(), description=req.description.strip())
    db.add(col)
    db.commit()
    db.refresh(col)
    return {"id": col.id, "name": col.name, "description": col.description, "paper_count": 0}


@router.get("/saved-papers")
def list_saved_papers(
    collection_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(SavedPaper).filter(SavedPaper.user_id == user.id)
    if collection_id is not None:
        q = q.filter(SavedPaper.collection_id == collection_id)
    items = q.order_by(SavedPaper.created_at.desc()).all()
    return {
        "results": [
            {
                "id": p.id,
                "work_id": p.work_id,
                "doi": p.doi,
                "title": p.title,
                "publication_year": p.publication_year,
                "authors": p.authors_json or [],
                "source_name": p.source_name,
                "cited_by_count": p.cited_by_count,
                "is_oa": p.is_oa,
                "oa_url": p.oa_url,
                "provider": p.provider,
                "collection_id": p.collection_id,
                "notes": p.notes,
                "tags": p.tags_json or [],
                "created_at": p.created_at.isoformat(),
            }
            for p in items
        ]
    }


@router.post("/saved-papers", status_code=status.HTTP_201_CREATED)
def save_paper(req: SavePaperReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    existing = db.query(SavedPaper).filter(SavedPaper.user_id == user.id, SavedPaper.work_id == req.work_id).first()
    if existing:
        existing.collection_id = req.collection_id
        existing.notes = req.notes
        existing.tags_json = req.tags
        db.commit()
        return {"id": existing.id, "work_id": existing.work_id, "updated": True}

    paper = SavedPaper(
        user_id=user.id,
        collection_id=req.collection_id,
        work_id=req.work_id,
        doi=req.doi,
        title=req.title,
        publication_year=req.publication_year,
        authors_json=req.authors,
        source_name=req.source_name,
        cited_by_count=req.cited_by_count,
        is_oa=req.is_oa,
        oa_url=req.oa_url,
        provider=req.provider,
        notes=req.notes,
        tags_json=req.tags,
    )
    db.add(paper)
    db.commit()
    db.refresh(paper)
    return {"id": paper.id, "work_id": paper.work_id, "updated": False}


@router.delete("/saved-papers/{paper_id}")
def delete_saved_paper(paper_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    paper = db.query(SavedPaper).filter(SavedPaper.id == paper_id, SavedPaper.user_id == user.id).first()
    if not paper:
        raise HTTPException(status_code=404, detail="Saved paper not found")
    db.delete(paper)
    db.commit()
    return {"deleted": True}


@router.get("/history")
def get_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(SearchHistory)
        .filter(SearchHistory.user_id == user.id)
        .order_by(SearchHistory.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "results": [
            {
                "id": r.id,
                "query_text": r.query_text,
                "entity_type": r.entity_type,
                "search_scope": r.search_scope,
                "filters": r.filters_json or {},
                "result_count": r.result_count,
                "provider": r.provider,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/alerts")
def list_alerts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(ResearchAlert).filter(ResearchAlert.user_id == user.id).order_by(ResearchAlert.created_at.desc()).all()
    return {
        "results": [
            {
                "id": a.id,
                "name": a.name,
                "query_text": a.query_text,
                "filters": a.filters_json or {},
                "frequency": a.frequency,
                "is_active": a.is_active,
                "last_checked_at": a.last_checked_at.isoformat() if a.last_checked_at else None,
                "last_result_count": a.last_result_count,
            }
            for a in rows
        ]
    }


@router.post("/alerts", status_code=status.HTTP_201_CREATED)
def create_alert(req: AlertReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    alert = ResearchAlert(
        user_id=user.id,
        name=req.name.strip(),
        query_text=req.query_text.strip(),
        filters_json=req.filters,
        frequency=req.frequency,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return {"id": alert.id, "name": alert.name}


@router.post("/alerts/{alert_id}/run")
async def run_alert(alert_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    alert = db.query(ResearchAlert).filter(ResearchAlert.id == alert_id, ResearchAlert.user_id == user.id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    res = await openalex.search_works(db, query=alert.query_text, filters=alert.filters_json or {}, sort="publication_date:desc", per_page=10)
    alert.last_checked_at = datetime.now(timezone.utc)
    alert.last_result_count = res.get("total", 0)
    db.commit()
    return {"alert_id": alert.id, "total": alert.last_result_count, "latest_works": res.get("results", [])}


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    alert = db.query(ResearchAlert).filter(ResearchAlert.id == alert_id, ResearchAlert.user_id == user.id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    db.delete(alert)
    db.commit()
    return {"deleted": True}
