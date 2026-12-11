"""Case record model for Bol UP."""

import uuid
from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any, ForwardRef
from sqlalchemy import String, Text, DateTime, Enum as SQLEnum, JSON, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


class ChannelType(str, Enum):
    """Communication channel type."""

    WEB = "web"
    PHONE = "phone"
    WHATSAPP = "whatsapp"


class DialectType(str, Enum):
    """Supported dialects."""

    HINDI = "hindi"
    BHOJPURI = "bhojpuri"
    AWADHI = "awadhi"
    BRAJ = "braj"
    BUNDELI = "bundeli"
    UNKNOWN = "unknown"


class CaseStatus(str, Enum):
    """Case processing status."""

    IN_PROGRESS = "in_progress"
    PENDING_CONFIRMATION = "pending_confirmation"
    COMPLETED = "completed"
    HANDOFF = "handoff"
    FAILED = "failed"


class IntentType(str, Enum):
    """Supported intents."""

    PENSION_STATUS = "pension_status"
    FILE_GRIEVANCE = "file_grievance"
    SCHEME_INFO = "scheme_info"
    TALK_TO_HUMAN = "talk_to_human"
    UNKNOWN = "unknown"


class TranscriptEntry(Base):
    """Individual transcript entry (user/assistant turn)."""

    __tablename__ = "transcript_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    role: Mapped[str] = mapped_column(String(20))  # user | assistant | system
    text: Mapped[str] = mapped_column(Text)
    asr_confidence: Mapped[Optional[float]] = mapped_column(nullable=True)
    dialect: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    intent: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    intent_confidence: Mapped[Optional[float]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationship
    case_record: Mapped["CaseRecord"] = relationship("CaseRecord", back_populates="transcript")


class ToolCall(Base):
    """Tool call record."""

    __tablename__ = "tool_calls"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    name: Mapped[str] = mapped_column(String(100))
    arguments: Mapped["Dict[str, Any]"] = mapped_column(JSON)
    result: Mapped["Optional[Dict[str, Any]]"] = mapped_column(JSON, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationship
    case_record: Mapped[CaseRecord] = relationship("CaseRecord", back_populates="tool_calls")


class CaseRecord(Base):
    """Main case record for each citizen interaction."""

    __tablename__ = "case_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[str] = mapped_column(
        String(50), unique=True, index=True
    )  # Human-readable: BUP-XXXXXX
    channel: Mapped[ChannelType] = mapped_column(SQLEnum(ChannelType), index=True)
    dialect: Mapped[DialectType] = mapped_column(SQLEnum(DialectType), default=DialectType.UNKNOWN)
    dialect_confidence: Mapped[Optional[float]] = mapped_column(nullable=True)
    status: Mapped[CaseStatus] = mapped_column(
        SQLEnum(CaseStatus), default=CaseStatus.IN_PROGRESS, index=True
    )
    intent: Mapped[Optional[IntentType]] = mapped_column(
        SQLEnum(IntentType), nullable=True, index=True
    )
    intent_confidence: Mapped[Optional[float]] = mapped_column(nullable=True)
    phone_number: Mapped[Optional[str]] = mapped_column(String(20), index=True, nullable=True)
    confirmed: Mapped[bool] = mapped_column(default=False)
    handoff_requested: Mapped[bool] = mapped_column(default=False)
    handoff_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    case_metadata: Mapped["Dict[str, Any]"] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Relationships
    transcript: Mapped[List["TranscriptEntry"]] = relationship(
        "TranscriptEntry", back_populates="case_record", cascade="all, delete-orphan"
    )
    tool_calls: Mapped[List["ToolCall"]] = relationship(
        "ToolCall", back_populates="case_record", cascade="all, delete-orphan"
    )

    # Indexes
    __table_args__ = (
        Index("ix_case_records_channel_created", "channel", "created_at"),
        Index("ix_case_records_phone_created", "phone_number", "created_at"),
        Index("ix_case_records_status_created", "status", "created_at"),
    )
