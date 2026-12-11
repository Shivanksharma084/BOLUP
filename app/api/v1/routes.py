"""API v1 routes for Bol UP."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from datetime import datetime
import base64
import time
import uuid

from app.db.session import get_db_session
from app.models import (
    CaseRecord,
    CaseStatus,
    ChannelType,
    DialectType,
    IntentType,
    TranscriptEntry,
    ToolCall,
    PensionRecord,
    PensionStatus,
    GrievanceDraft,
    GrievanceStatus,
    IssueCode,
)
from app.core.dependencies import get_db, get_pagination_params, PaginationParams

router = APIRouter()


# --- Pydantic Models ---


class PensionStatusResponse(BaseModel):
    phone: str
    name: str
    scheme: str
    status: str
    reason: Optional[str] = None
    months_pending: int


class GrievanceDraftRequest(BaseModel):
    phone: str
    issue_code: str
    months: int


class GrievanceDraftResponse(BaseModel):
    draft_text: str
    draft_id: str


class GrievanceSubmitRequest(BaseModel):
    draft_id: str
    confirmed: bool = False


class GrievanceSubmitResponse(BaseModel):
    case_id: str
    status: str


class SchemeSearchRequest(BaseModel):
    query: str


class SchemeSearchResult(BaseModel):
    scheme_id: str
    name: str
    description: str
    eligibility: str
    amount: str
    source: str


class SchemeSearchResponse(BaseModel):
    results: List[SchemeSearchResult]


class CaseCreateRequest(BaseModel):
    channel: ChannelType
    phone_number: Optional[str] = None
    dialect: DialectType = DialectType.UNKNOWN
    dialect_confidence: Optional[float] = None


class CaseResponse(BaseModel):
    case_id: str
    channel: str
    dialect: str
    dialect_confidence: Optional[float] = None
    status: str
    intent: Optional[str] = None
    intent_confidence: Optional[float] = None
    confirmed: bool
    handoff_requested: bool
    created_at: datetime
    updated_at: datetime


class TranscriptEntryResponse(BaseModel):
    role: str
    text: str
    asr_confidence: Optional[float] = None
    dialect: Optional[str] = None
    intent: Optional[str] = None
    intent_confidence: Optional[float] = None
    created_at: datetime


class ToolCallResponse(BaseModel):
    name: str
    arguments: dict
    result: Optional[dict] = None
    error: Optional[str] = None
    created_at: datetime


class CaseDetailResponse(CaseResponse):
    transcript: List[TranscriptEntryResponse] = []
    tool_calls: List[ToolCallResponse] = []


class CaseListResponse(BaseModel):
    cases: List[CaseResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# Mock data for schemes (matching mock_gov service)
MOCK_SCHEMES = {
    "old_age_pension": {
        "name": "Old Age Pension Scheme",
        "description": "Monthly pension for citizens aged 60+ below poverty line",
        "eligibility": "Age 60+, BPL card holder, resident of UP",
        "amount": "1000/month",
        "source": "Social Welfare Dept, Govt of UP",
    },
    "widow_pension": {
        "name": "Widow Pension Scheme",
        "description": "Monthly pension for widows below poverty line",
        "eligibility": "Widow, age 18+, BPL card holder, resident of UP",
        "amount": "1000/month",
        "source": "Social Welfare Dept, Govt of UP",
    },
    "disability_pension": {
        "name": "Disability Pension Scheme",
        "description": "Monthly pension for persons with disability 40%+",
        "eligibility": "Disability certificate 40%+, BPL card holder, resident of UP",
        "amount": "1000/month",
        "source": "Social Welfare Dept, Govt of UP",
    },
    "kisan_samman_nidhi": {
        "name": "PM Kisan Samman Nidhi",
        "description": "Income support for small and marginal farmers",
        "eligibility": "Farmer with cultivable land up to 2 hectares",
        "amount": "6000/year in 3 installments",
        "source": "Ministry of Agriculture, Govt of India",
    },
}


# --- Health & Root ---


@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "bolup-api", "version": "1.0.0"}


# --- Pension Endpoints ---


@router.get("/pension/status", response_model=PensionStatusResponse)
async def get_pension_status(
    phone: str = Query(..., description="Phone number of the pensioner"),
    db: AsyncSession = Depends(get_db),
):
    """Get pension status for a given phone number."""
    result = await db.execute(select(PensionRecord).where(PensionRecord.phone == phone))
    pension = result.scalar_one_or_none()
    if not pension:
        raise HTTPException(
            status_code=404, detail="Pension record not found for this phone number"
        )

    return PensionStatusResponse(
        phone=pension.phone,
        name=pension.name,
        scheme=pension.scheme.value,
        status=pension.status.value,
        reason=pension.reason.value if pension.reason else None,
        months_pending=pension.months_pending,
    )


# --- Grievance Endpoints ---


@router.post("/grievance/draft", response_model=GrievanceDraftResponse)
async def draft_grievance(
    request: GrievanceDraftRequest,
    db: AsyncSession = Depends(get_db),
):
    """Draft a grievance for the given issue."""
    draft_id = f"GRF-{uuid.uuid4().hex[:8].upper()}"

    issue_descriptions = {
        "PENSION_DELAY": f"Pension not received for {request.months} months",
        "PENSION_REJECTED": "Pension application rejected without valid reason",
        "AMOUNT_INCORRECT": "Incorrect pension amount credited",
        "DOCUMENT_LOST": "Documents submitted but not processed",
        "OTHER": "Other pension-related issue",
    }

    issue_text = issue_descriptions.get(request.issue_code, f"Issue: {request.issue_code}")
    draft_text = f"Grievance Draft:\nPhone: {request.phone}\nIssue: {issue_text}\nMonths pending: {request.months}\n\nShall I file this grievance?"

    # Save to database
    grievance = GrievanceDraft(
        draft_id=draft_id,
        phone=request.phone,
        issue_code=IssueCode(request.issue_code)
        if request.issue_code in [e.value for e in IssueCode]
        else IssueCode.OTHER,
        months=request.months,
        draft_text=draft_text,
        status=GrievanceStatus.DRAFT,
    )
    db.add(grievance)
    await db.commit()

    return GrievanceDraftResponse(draft_text=draft_text, draft_id=draft_id)


@router.post("/grievance/submit", response_model=GrievanceSubmitResponse)
async def submit_grievance(
    request: GrievanceSubmitRequest,
    db: AsyncSession = Depends(get_db),
):
    """Submit a grievance draft (requires confirmation)."""
    if not request.confirmed:
        raise HTTPException(
            status_code=400,
            detail="Grievance submission requires explicit confirmation (confirmed=true)",
        )

    result = await db.execute(
        select(GrievanceDraft).where(GrievanceDraft.draft_id == request.draft_id)
    )
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(status_code=404, detail="Grievance draft not found")

    if draft.status != GrievanceStatus.DRAFT:
        raise HTTPException(status_code=400, detail="Grievance already submitted or cancelled")

    case_id = f"BUP-{uuid.uuid4().hex[:6].upper()}"
    draft.status = GrievanceStatus.SUBMITTED
    draft.submitted_at = datetime.utcnow()
    draft.confirmed_at = datetime.utcnow()

    await db.commit()

    return GrievanceSubmitResponse(case_id=case_id, status="SUBMITTED")


# --- Scheme Search Endpoints ---


@router.post("/schemes/search", response_model=SchemeSearchResponse)
async def search_scheme_docs(request: SchemeSearchRequest):
    """Search for government schemes matching the query."""
    query = request.query.lower()
    results = []

    for scheme_id, scheme in MOCK_SCHEMES.items():
        if (
            query in scheme_id.lower()
            or query in scheme["name"].lower()
            or query in scheme["description"].lower()
            or query in scheme["eligibility"].lower()
        ):
            results.append(SchemeSearchResult(scheme_id=scheme_id, **scheme))

    return SchemeSearchResponse(results=results)


@router.get("/schemes/{scheme_id}", response_model=SchemeSearchResult)
async def get_scheme_details(scheme_id: str):
    """Get details of a specific scheme."""
    if scheme_id not in MOCK_SCHEMES:
        raise HTTPException(status_code=404, detail="Scheme not found")
    return SchemeSearchResult(scheme_id=scheme_id, **MOCK_SCHEMES[scheme_id])


# --- Case Management Endpoints ---


@router.post("/cases", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
async def create_case(
    request: CaseCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create a new case record."""
    case_id = f"BUP-{uuid.uuid4().hex[:6].upper()}"
    case = CaseRecord(
        case_id=case_id,
        channel=request.channel,
        dialect=request.dialect,
        dialect_confidence=request.dialect_confidence,
        phone_number=request.phone_number,
        status=CaseStatus.IN_PROGRESS,
    )
    db.add(case)
    await db.commit()
    await db.refresh(case)

    return CaseResponse(
        case_id=case.case_id,
        channel=case.channel.value,
        dialect=case.dialect.value,
        dialect_confidence=case.dialect_confidence,
        status=case.status.value,
        intent=case.intent.value if case.intent else None,
        intent_confidence=case.intent_confidence,
        confirmed=case.confirmed,
        handoff_requested=case.handoff_requested,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


@router.get("/cases", response_model=CaseListResponse)
async def list_cases(
    pagination: PaginationParams = Depends(get_pagination_params),
    channel: Optional[ChannelType] = Query(None),
    status_filter: Optional[CaseStatus] = Query(None, alias="status"),
    dialect: Optional[DialectType] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List cases with filters and pagination."""
    query = select(CaseRecord)

    if channel:
        query = query.where(CaseRecord.channel == channel)
    if status_filter:
        query = query.where(CaseRecord.status == status_filter)
    if dialect:
        query = query.where(CaseRecord.dialect == dialect)

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()

    # Get paginated results
    query = (
        query.order_by(CaseRecord.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    result = await db.execute(query)
    cases = result.scalars().all()

    return CaseListResponse(
        cases=[
            CaseResponse(
                case_id=c.case_id,
                channel=c.channel.value,
                dialect=c.dialect.value,
                dialect_confidence=c.dialect_confidence,
                status=c.status.value,
                intent=c.intent.value if c.intent else None,
                intent_confidence=c.intent_confidence,
                confirmed=c.confirmed,
                handoff_requested=c.handoff_requested,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
            for c in cases
        ],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        total_pages=(total + pagination.page_size - 1) // pagination.page_size,
    )


@router.get("/cases/{case_id}", response_model=CaseDetailResponse)
async def get_case(case_id: str, db: AsyncSession = Depends(get_db)):
    """Get detailed case information including transcript and tool calls."""
    result = await db.execute(select(CaseRecord).where(CaseRecord.case_id == case_id))
    case = result.scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")

    # Get transcript
    transcript_result = await db.execute(
        select(TranscriptEntry)
        .where(TranscriptEntry.case_id == case.id)
        .order_by(TranscriptEntry.created_at)
    )
    transcript_entries = transcript_result.scalars().all()

    # Get tool calls
    tool_calls_result = await db.execute(
        select(ToolCall).where(ToolCall.case_id == case.id).order_by(ToolCall.created_at)
    )
    tool_calls = tool_calls_result.scalars().all()

    return CaseDetailResponse(
        case_id=case.case_id,
        channel=case.channel.value,
        dialect=case.dialect.value,
        dialect_confidence=case.dialect_confidence,
        status=case.status.value,
        intent=case.intent.value if case.intent else None,
        intent_confidence=case.intent_confidence,
        confirmed=case.confirmed,
        handoff_requested=case.handoff_requested,
        created_at=case.created_at,
        updated_at=case.updated_at,
        transcript=[
            TranscriptEntryResponse(
                role=t.role,
                text=t.text,
                asr_confidence=t.asr_confidence,
                dialect=t.dialect,
                intent=t.intent,
                intent_confidence=t.intent_confidence,
                created_at=t.created_at,
            )
            for t in transcript_entries
        ],
        tool_calls=[
            ToolCallResponse(
                name=tc.name,
                arguments=tc.arguments,
                result=tc.result,
                error=tc.error,
                created_at=tc.created_at,
            )
            for tc in tool_calls
        ],
    )


@router.patch("/cases/{case_id}/status")
async def update_case_status(
    case_id: str,
    status: CaseStatus,
    db: AsyncSession = Depends(get_db),
):
    """Update case status."""
    result = await db.execute(select(CaseRecord).where(CaseRecord.case_id == case_id))
    case = result.scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")

    case.status = status
    if status == CaseStatus.COMPLETED:
        case.completed_at = datetime.utcnow()
    case.updated_at = datetime.utcnow()
    await db.commit()

    return {"case_id": case_id, "status": status.value}


@router.patch("/cases/{case_id}/confirm")
async def confirm_case(
    case_id: str,
    confirmed: bool = True,
    db: AsyncSession = Depends(get_db),
):
    """Confirm or unconfirm a case (for grievance submission)."""
    result = await db.execute(select(CaseRecord).where(CaseRecord.case_id == case_id))
    case = result.scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")

    case.confirmed = confirmed
    case.updated_at = datetime.utcnow()
    await db.commit()

    return {"case_id": case_id, "confirmed": confirmed}


@router.post("/cases/{case_id}/handoff")
async def request_handoff(
    case_id: str,
    reason: str,
    db: AsyncSession = Depends(get_db),
):
    """Request human handoff for a case."""
    result = await db.execute(select(CaseRecord).where(CaseRecord.case_id == case_id))
    case = result.scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")

    case.handoff_requested = True
    case.handoff_reason = reason
    case.status = CaseStatus.HANDOFF
    case.updated_at = datetime.utcnow()
    await db.commit()

    return {"case_id": case_id, "handoff_requested": True, "reason": reason}


# --- Transcript Endpoints ---


@router.post("/cases/{case_id}/transcript", response_model=TranscriptEntryResponse)
async def add_transcript_entry(
    case_id: str,
    role: str,
    text: str,
    asr_confidence: Optional[float] = None,
    dialect: Optional[str] = None,
    intent: Optional[str] = None,
    intent_confidence: Optional[float] = None,
    db: AsyncSession = Depends(get_db),
):
    """Add a transcript entry to a case."""
    result = await db.execute(select(CaseRecord).where(CaseRecord.case_id == case_id))
    case = result.scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")

    from app.core.middleware import PrivacyMiddleware

    entry = TranscriptEntry(
        case_id=case.id,
        role=role,
        text=PrivacyMiddleware.redact_transcript(text),
        asr_confidence=asr_confidence,
        dialect=dialect,
        intent=intent,
        intent_confidence=intent_confidence,
    )
    db.add(entry)
    case.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(entry)

    return TranscriptEntryResponse(
        role=entry.role,
        text=entry.text,
        asr_confidence=entry.asr_confidence,
        dialect=entry.dialect,
        intent=entry.intent,
        intent_confidence=entry.intent_confidence,
        created_at=entry.created_at,
    )


# --- Tool Call Endpoints ---


@router.post("/cases/{case_id}/tool-calls", response_model=ToolCallResponse)
async def add_tool_call(
    case_id: str,
    name: str,
    arguments: dict,
    result: Optional[dict] = None,
    error: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Add a tool call record to a case."""
    res = await db.execute(select(CaseRecord).where(CaseRecord.case_id == case_id))
    case = res.scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")

    tool_call = ToolCall(
        case_id=case.id, name=name, arguments=arguments, result=result, error=error
    )
    db.add(tool_call)
    case.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(tool_call)

    return ToolCallResponse(
        name=tool_call.name,
        arguments=tool_call.arguments,
        result=tool_call.result,
        error=tool_call.error,
        created_at=tool_call.created_at,
    )


from app.api.v1.voice import router as voice_router

router.include_router(voice_router)
