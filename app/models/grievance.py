"""Grievance model for Bol UP."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import String, Text, DateTime, Enum as SQLEnum, Index, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class GrievanceStatus(str, Enum):
    """Grievance processing status."""

    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class IssueCode(str, Enum):
    """Standard issue codes for grievances."""

    PENSION_DELAY = "PENSION_DELAY"
    PENSION_REJECTED = "PENSION_REJECTED"
    AMOUNT_INCORRECT = "AMOUNT_INCORRECT"
    DOCUMENT_LOST = "DOCUMENT_LOST"
    OTHER = "OTHER"


class GrievanceDraft(Base):
    """Grievance draft before submission."""

    __tablename__ = "grievance_drafts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    draft_id: Mapped[str] = mapped_column(String(50), unique=True, index=True)  # GRF-XXXXXXXX
    case_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("case_records.id"), nullable=True, index=True
    )
    phone: Mapped[str] = mapped_column(String(20), index=True)
    issue_code: Mapped[IssueCode] = mapped_column(SQLEnum(IssueCode), default=IssueCode.OTHER)
    months: Mapped[int] = mapped_column(default=0)
    draft_text: Mapped[str] = mapped_column(Text)
    status: Mapped[GrievanceStatus] = mapped_column(
        SQLEnum(GrievanceStatus), default=GrievanceStatus.DRAFT, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    __table_args__ = (Index("ix_grievance_drafts_phone_status", "phone", "status"),)
