"""Pension record model for Bol UP."""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import String, Text, DateTime, Enum as SQLEnum, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class PensionStatus(str, Enum):
    """Pension status values."""

    ACTIVE = "ACTIVE"
    HELD = "HELD"
    REJECTED = "REJECTED"
    PENDING = "PENDING"
    CLOSED = "CLOSED"


class HoldReason(str, Enum):
    """Reasons for pension hold."""

    BANK_VERIFICATION_PENDING = "BANK_VERIFICATION_PENDING"
    DOCUMENTS_INCOMPLETE = "DOCUMENTS_INCOMPLETE"
    LIFE_CERTIFICATE_DUE = "LIFE_CERTIFICATE_DUE"
    ADDRESS_VERIFICATION = "ADDRESS_VERIFICATION"
    OTHER = "OTHER"


class SchemeType(str, Enum):
    """Pension scheme types."""

    OLD_AGE_PENSION = "old_age_pension"
    WIDOW_PENSION = "widow_pension"
    DISABILITY_PENSION = "disability_pension"
    FARMER_PENSION = "farmer_pension"


class PensionRecord(Base):
    """Mock pension record (mirrors mock government service)."""

    __tablename__ = "pension_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    scheme: Mapped[SchemeType] = mapped_column(SQLEnum(SchemeType), index=True)
    status: Mapped[PensionStatus] = mapped_column(
        SQLEnum(PensionStatus), default=PensionStatus.PENDING, index=True
    )
    reason: Mapped[Optional[HoldReason]] = mapped_column(SQLEnum(HoldReason), nullable=True)
    months_pending: Mapped[int] = mapped_column(default=0)
    last_updated: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (Index("ix_pension_records_scheme_status", "scheme", "status"),)
