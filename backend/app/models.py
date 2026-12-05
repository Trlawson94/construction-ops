from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, LargeBinary, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base

def now(): return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(24), default='estimator') # org_admin, pm, field_hand, plus legacy roles

class ReportingLine(Base):
    __tablename__ = 'reporting_lines'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)
    parent_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    organization_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'), index=True)


class Project(Base):
    __tablename__ = 'projects'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    client_name: Mapped[str] = mapped_column(String(150))
    client_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    site_address: Mapped[str] = mapped_column(String(500), default='')
    description: Mapped[str] = mapped_column(Text, default='')
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    quotes: Mapped[list['Quote']] = relationship(back_populates='project')

class ProjectMember(Base):
    __tablename__ = 'project_members'
    __table_args__ = (UniqueConstraint('project_id','user_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id'))
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    role: Mapped[str] = mapped_column(String(24), default='estimator')

class CustomField(Base):
    __tablename__ = 'custom_fields'
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id'), index=True)
    key: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(120))
    field_type: Mapped[str] = mapped_column(String(20), default='text') # text, number, boolean
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint('project_id','key'),)

class InventoryColumns:
    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    unit: Mapped[str] = mapped_column(String(24), default='each')
    unit_cost: Mapped[float] = mapped_column(Numeric(14,4), default=0)
    quantity_on_hand: Mapped[float] = mapped_column(Numeric(14,4), default=0)
    reorder_point: Mapped[float] = mapped_column(Numeric(14,4), default=0)

class InventoryItem(InventoryColumns, Base):
    __tablename__ = 'inventory_items'
    __table_args__ = (UniqueConstraint('sku'),)


class OrganizationInventoryItem(InventoryColumns, Base):
    __tablename__ = 'organization_inventory_items'
    __table_args__ = (UniqueConstraint('organization_id', 'sku'),)
    organization_id: Mapped[int] = mapped_column(ForeignKey('users.id'))


class FieldSubmission(Base):
    __tablename__ = 'field_submissions'
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id'), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default='pending')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SubmissionImage(Base):
    __tablename__ = 'submission_images'
    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey('field_submissions.id'), index=True)
    media_type: Mapped[str] = mapped_column(String(24))
    data: Mapped[bytes] = mapped_column(LargeBinary)


class Quote(Base):
    __tablename__ = 'quotes'
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id'), index=True)
    quote_number: Mapped[str] = mapped_column(String(50), unique=True)
    status: Mapped[str] = mapped_column(String(24), default='draft') # draft, sent, accepted, rejected
    scope_notes: Mapped[str] = mapped_column(Text, default='')
    line_items: Mapped[list] = mapped_column(JSON, default=list)
    custom_values: Mapped[dict] = mapped_column(JSON, default=dict)
    pricing: Mapped[dict] = mapped_column(JSON, default=dict) # snapshot of calculation
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    project: Mapped[Project] = relationship(back_populates='quotes')

class VendorRFQ(Base):
    __tablename__ = 'vendor_rfqs'
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id'))
    quote_id: Mapped[int] = mapped_column(ForeignKey('quotes.id'))
    vendor_name: Mapped[str] = mapped_column(String(150))
    vendor_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default='draft')
    items: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class ContextNote(Base):
    __tablename__ = 'context_notes'
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id'))
    author_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    category: Mapped[str] = mapped_column(String(60), default='general')
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
