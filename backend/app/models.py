from datetime import datetime, timezone
from sqlalchemy import String, Text, DateTime, JSON, Boolean, ForeignKey, Numeric, Uuid, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base

SCHEMA = "vv_engine"
def utcnow(): return datetime.now(timezone.utc)

class Persona(Base):
    __tablename__ = "personas"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    slug: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    profile: Mapped[dict] = mapped_column(JSON, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False)

class Run(Base):
    __tablename__ = "simulation_runs"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    target_url: Mapped[str] = mapped_column(String, nullable=False)
    target_environment: Mapped[str] = mapped_column(String, nullable=False)
    mode: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class SimulationSession(Base):
    __tablename__ = "simulation_sessions"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    run_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey(f"{SCHEMA}.simulation_runs.id"))
    persona_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey(f"{SCHEMA}.personas.id"))
    session_status: Mapped[str] = mapped_column(String, nullable=False)
    journey: Mapped[list] = mapped_column(JSON, nullable=False)
    friction_points: Mapped[list] = mapped_column(JSON, nullable=False)
    conversion_intent: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class Finding(Base):
    __tablename__ = "simulation_findings"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    run_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey(f"{SCHEMA}.simulation_runs.id"))
    session_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey(f"{SCHEMA}.simulation_sessions.id"), nullable=True)
    category: Mapped[str] = mapped_column(String, nullable=False)
    severity: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    page_url: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Numeric(4,3), nullable=True)
    evidence_type: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class Approval(Base):
    __tablename__ = "change_proposals"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    run_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey(f"{SCHEMA}.simulation_runs.id"), nullable=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_diff: Mapped[dict] = mapped_column(JSON, nullable=False)
    target_environment: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    approved_by: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class WebsiteImport(Base):
    __tablename__ = "website_imports"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    submitted_url: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_origin: Mapped[str] = mapped_column(Text, nullable=False)
    verification_token: Mapped[str] = mapped_column(String(100), nullable=False)
    verification_method: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class WebsiteSnapshot(Base):
    __tablename__ = "website_snapshots"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    website_import_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey(f"{SCHEMA}.website_imports.id"), nullable=False)
    version: Mapped[int] = mapped_column(nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    report: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class AnalyticsConnection(Base):
    __tablename__ = "workspace_analytics_connections"
    __table_args__ = (
        UniqueConstraint("workspace_id", "provider", name="uq_workspace_analytics_provider"),
        {"schema": SCHEMA},
    )
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    ga4_property_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    gsc_site_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_property_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    credential_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    connection_status: Mapped[str] = mapped_column(String(30), nullable=False, default="connected")
    granted_scopes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    connected_by: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_export_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnalyticsOAuthState(Base):
    __tablename__ = "analytics_oauth_states"
    __table_args__ = {"schema": SCHEMA}
    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
