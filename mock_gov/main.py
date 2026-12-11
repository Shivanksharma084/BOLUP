"""
Mock Government Service API for Bol UP
Provides mock endpoints for pension status, grievance filing, and scheme search.
"""
import uuid
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

app = FastAPI(title="Mock Government Service", version="1.0.0")

# Mock pension database
MOCK_PENSION_DB = {
    "9000000001": {
        "phone": "9000000001",
        "name": "Ramdei Devi",
        "scheme": "old_age_pension",
        "status": "HELD",
        "reason": "BANK_VERIFICATION_PENDING",
        "months_pending": 3
    },
    "9000000002": {
        "phone": "9000000002",
        "name": "Shyamlal Yadav",
        "scheme": "widow_pension",
        "status": "ACTIVE",
        "reason": None,
        "months_pending": 0
    },
    "9000000003": {
        "phone": "9000000003",
        "name": "Phoolmati Devi",
        "scheme": "disability_pension",
        "status": "REJECTED",
        "reason": "DOCUMENTS_INCOMPLETE",
        "months_pending": 0
    },
}

# Mock grievance storage
MOCK_GRIEVANCES = {}

# Mock scheme documents
MOCK_SCHEMES = {
    "old_age_pension": {
        "name": "Old Age Pension Scheme",
        "description": "Monthly pension for citizens aged 60+ below poverty line",
        "eligibility": "Age 60+, BPL card holder, resident of UP",
        "amount": "1000/month",
        "source": "Social Welfare Dept, Govt of UP"
    },
    "widow_pension": {
        "name": "Widow Pension Scheme",
        "description": "Monthly pension for widows below poverty line",
        "eligibility": "Widow, age 18+, BPL card holder, resident of UP",
        "amount": "1000/month",
        "source": "Social Welfare Dept, Govt of UP"
    },
    "disability_pension": {
        "name": "Disability Pension Scheme",
        "description": "Monthly pension for persons with disability 40%+",
        "eligibility": "Disability certificate 40%+, BPL card holder, resident of UP",
        "amount": "1000/month",
        "source": "Social Welfare Dept, Govt of UP"
    },
    "kisan_samman_nidhi": {
        "name": "PM Kisan Samman Nidhi",
        "description": "Income support for small and marginal farmers",
        "eligibility": "Farmer with cultivable land up to 2 hectares",
        "amount": "6000/year in 3 installments",
        "source": "Ministry of Agriculture, Govt of India"
    }
}


# Pydantic Models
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
    results: list[SchemeSearchResult]


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


# Endpoints
@app.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="healthy", service="mock-gov", version="1.0.0")


@app.get("/pension/status", response_model=PensionStatusResponse)
async def get_pension_status(phone: str = Query(..., description="Phone number of the pensioner")):
    """Get pension status for a given phone number."""
    if phone not in MOCK_PENSION_DB:
        raise HTTPException(status_code=404, detail="Pension record not found for this phone number")
    return PensionStatusResponse(**MOCK_PENSION_DB[phone])


@app.post("/grievance/draft", response_model=GrievanceDraftResponse)
async def draft_grievance(request: GrievanceDraftRequest):
    """Draft a grievance for the given issue."""
    draft_id = f"GRF-{uuid.uuid4().hex[:8].upper()}"

    issue_descriptions = {
        "PENSION_DELAY": f"Pension not received for {request.months} months",
        "PENSION_REJECTED": "Pension application rejected without valid reason",
        "AMOUNT_INCORRECT": "Incorrect pension amount credited",
        "DOCUMENT_LOST": "Documents submitted but not processed",
        "OTHER": "Other pension-related issue"
    }

    issue_text = issue_descriptions.get(request.issue_code, f"Issue: {request.issue_code}")
    draft_text = f"Grievance Draft:\nPhone: {request.phone}\nIssue: {issue_text}\nMonths pending: {request.months}\n\nShall I file this grievance?"

    MOCK_GRIEVANCES[draft_id] = {
        "draft_id": draft_id,
        "phone": request.phone,
        "issue_code": request.issue_code,
        "months": request.months,
        "draft_text": draft_text,
        "status": "DRAFT",
        "created_at": datetime.utcnow().isoformat()
    }

    return GrievanceDraftResponse(draft_text=draft_text, draft_id=draft_id)


@app.post("/grievance/submit", response_model=GrievanceSubmitResponse)
async def submit_grievance(request: GrievanceSubmitRequest):
    """Submit a grievance draft (requires confirmation)."""
    if not request.confirmed:
        raise HTTPException(status_code=400, detail="Grievance submission requires explicit confirmation (confirmed=true)")

    if request.draft_id not in MOCK_GRIEVANCES:
        raise HTTPException(status_code=404, detail="Grievance draft not found")

    draft = MOCK_GRIEVANCES[request.draft_id]
    if draft["status"] != "DRAFT":
        raise HTTPException(status_code=400, detail="Grievance already submitted or cancelled")

    case_id = f"BUP-{uuid.uuid4().hex[:6].upper()}"
    draft["status"] = "SUBMITTED"
    draft["case_id"] = case_id
    draft["submitted_at"] = datetime.utcnow().isoformat()

    return GrievanceSubmitResponse(case_id=case_id, status="SUBMITTED")


@app.post("/schemes/search", response_model=SchemeSearchResponse)
async def search_scheme_docs(request: SchemeSearchRequest):
    """Search for government schemes matching the query."""
    query = request.query.lower()
    results = []

    for scheme_id, scheme in MOCK_SCHEMES.items():
        if (query in scheme_id.lower() or
            query in scheme["name"].lower() or
            query in scheme["description"].lower() or
            query in scheme["eligibility"].lower()):
            results.append(SchemeSearchResult(scheme_id=scheme_id, **scheme))

    return SchemeSearchResponse(results=results)


@app.get("/schemes/{scheme_id}", response_model=SchemeSearchResult)
async def get_scheme_details(scheme_id: str):
    """Get details of a specific scheme."""
    if scheme_id not in MOCK_SCHEMES:
        raise HTTPException(status_code=404, detail="Scheme not found")
    return SchemeSearchResult(scheme_id=scheme_id, **MOCK_SCHEMES[scheme_id])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)