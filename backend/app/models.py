"""SQLAlchemy ORM models for Lakshmi Research Intelligence."""
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    organization = Column(String(255), default="Lakshmi Biosciences")
    role = Column(String(50), default="researcher", nullable=False)  # admin | lead_reviewer | researcher
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    collections = relationship("Collection", back_populates="owner", cascade="all, delete-orphan")
    saved_papers = relationship("SavedPaper", back_populates="owner", cascade="all, delete-orphan")
    search_history = relationship("SearchHistory", back_populates="owner", cascade="all, delete-orphan")
    alerts = relationship("ResearchAlert", back_populates="owner", cascade="all, delete-orphan")


class Collection(Base):
    __tablename__ = "collections"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    owner = relationship("User", back_populates="collections")
    papers = relationship("SavedPaper", back_populates="collection")


class SavedPaper(Base):
    __tablename__ = "saved_papers"
    __table_args__ = (UniqueConstraint("user_id", "work_id", name="uq_user_work"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    collection_id = Column(Integer, ForeignKey("collections.id", ondelete="SET NULL"), nullable=True, index=True)
    work_id = Column(String(255), nullable=False, index=True)  # e.g. W2741809807 or doi:...
    doi = Column(String(255), nullable=True, index=True)
    title = Column(Text, nullable=False)
    publication_year = Column(Integer, nullable=True)
    authors_json = Column(JSON, default=list)
    source_name = Column(String(500), nullable=True)
    cited_by_count = Column(Integer, default=0)
    is_oa = Column(Boolean, default=False)
    oa_url = Column(Text, nullable=True)
    provider = Column(String(50), default="openalex")
    notes = Column(Text, default="")
    tags_json = Column(JSON, default=list)
    metadata_json = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    owner = relationship("User", back_populates="saved_papers")
    collection = relationship("Collection", back_populates="papers")


class SearchHistory(Base):
    __tablename__ = "search_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    query_text = Column(Text, nullable=False)
    entity_type = Column(String(50), default="works", nullable=False)
    search_scope = Column(String(50), default="all", nullable=False)
    filters_json = Column(JSON, default=dict)
    result_count = Column(Integer, default=0)
    provider = Column(String(50), default="openalex")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    owner = relationship("User", back_populates="search_history")


class ResearchAlert(Base):
    __tablename__ = "research_alerts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    query_text = Column(Text, nullable=False)
    filters_json = Column(JSON, default=dict)
    frequency = Column(String(30), default="weekly", nullable=False)  # daily | weekly | monthly
    is_active = Column(Boolean, default=True, nullable=False)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    last_result_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    owner = relationship("User", back_populates="alerts")


class ProviderCache(Base):
    __tablename__ = "provider_cache"

    cache_key = Column(String(255), primary_key=True)
    provider = Column(String(50), nullable=False, index=True)
    payload_json = Column(JSON, nullable=False)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class ReviewProject(Base):
    __tablename__ = "review_projects"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(500), nullable=False)
    research_question = Column(Text, nullable=False)
    population = Column(Text, default="")
    intervention = Column(Text, default="")
    comparator = Column(Text, default="")
    outcome = Column(Text, default="")
    inclusion_criteria = Column(Text, default="")
    exclusion_criteria = Column(Text, default="")
    search_strategies_json = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    records = relationship("ReviewRecord", back_populates="project", cascade="all, delete-orphan")


class ReviewRecord(Base):
    __tablename__ = "review_records"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("review_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    external_id = Column(String(255), nullable=False)
    doi = Column(String(255), nullable=True, index=True)
    title = Column(Text, nullable=False)
    abstract = Column(Text, default="")
    authors_json = Column(JSON, default=list)
    publication_year = Column(Integer, nullable=True)
    source_name = Column(String(500), nullable=True)
    source_provider = Column(String(50), default="openalex")
    is_duplicate = Column(Boolean, default=False, nullable=False)
    duplicate_of_id = Column(Integer, nullable=True)
    stage = Column(String(50), default="title_abstract", nullable=False)  # title_abstract | full_text | included | excluded
    final_decision = Column(String(30), default="pending", nullable=False)  # pending | include | exclude
    exclusion_reason = Column(String(255), default="")
    has_conflict = Column(Boolean, default=False, nullable=False)
    extraction_json = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    project = relationship("ReviewProject", back_populates="records")
    decisions = relationship("ScreeningDecision", back_populates="record", cascade="all, delete-orphan")


class ScreeningDecision(Base):
    __tablename__ = "screening_decisions"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(Integer, ForeignKey("review_records.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    stage = Column(String(50), nullable=False)  # title_abstract | full_text
    decision = Column(String(30), nullable=False)  # include | exclude | maybe
    reason = Column(String(255), default="")
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    record = relationship("ReviewRecord", back_populates="decisions")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    resource = Column(String(255), nullable=False)
    details_json = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    jti = Column(String(64), primary_key=True)
    revoked_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

