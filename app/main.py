"""FastAPI application — Provenance Guard API."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .pipeline import classify
from .rate_limit import RateLimitExceeded, check_rate_limit
from .storage import store

app = FastAPI(title="Provenance Guard", version="1.0.0")


# ── Request / response models ─────────────────────────────────────────────────

class SubmitRequest(BaseModel):
    content: str = Field(..., min_length=1, description="Text content to classify")
    creator_id: str | None = Field(None, description="Optional creator identifier")


class SignalOut(BaseModel):
    name: str
    score: float
    detail: str


class SubmitResponse(BaseModel):
    id: int
    verdict: str
    raw_score: float
    confidence: float
    label: str
    signals: list[SignalOut]
    status: str


class AppealRequest(BaseModel):
    reasoning: str = Field(..., min_length=10, description="Why you believe this classification is wrong")


class AppealResponse(BaseModel):
    submission_id: int
    status: str
    message: str


class AuditLogEntry(BaseModel):
    id: int
    created_at: str
    verdict: str
    raw_score: float
    confidence: float
    label: str
    status: str
    signals: list[SignalOut]
    content_excerpt: str
    appeals: list[dict]


# ── Exception handlers ────────────────────────────────────────────────────────

@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={
            "error": "rate_limit_exceeded",
            "scope": exc.scope,
            "retry_after_seconds": round(exc.retry_after, 1),
        },
        headers={"Retry-After": str(int(exc.retry_after) + 1)},
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.post("/submissions", response_model=SubmitResponse, status_code=201)
async def submit_content(body: SubmitRequest, request: Request):
    """Classify a piece of text and return attribution result + transparency label."""
    client_key = request.client.host if request.client else "unknown"
    check_rate_limit(client_key)

    try:
        result = classify(body.content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    sub = store.create(body.content, result)
    return SubmitResponse(
        id=sub.id,
        verdict=result.verdict,
        raw_score=result.raw_score,
        confidence=result.confidence,
        label=result.label,
        signals=[SignalOut(name=s.name, score=s.score, detail=s.detail) for s in result.signals],
        status=sub.status,
    )


@app.get("/submissions/{submission_id}", response_model=SubmitResponse)
async def get_submission(submission_id: int):
    """Retrieve a previously classified submission."""
    sub = store.get(submission_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="submission not found")
    r = sub.result
    return SubmitResponse(
        id=sub.id,
        verdict=r.verdict,
        raw_score=r.raw_score,
        confidence=r.confidence,
        label=r.label,
        signals=[SignalOut(name=s.name, score=s.score, detail=s.detail) for s in r.signals],
        status=sub.status,
    )


@app.post("/submissions/{submission_id}/appeal", response_model=AppealResponse)
async def submit_appeal(submission_id: int, body: AppealRequest):
    """Contest a classification. Status changes to 'under_review'; appeal is logged."""
    sub = store.get(submission_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="submission not found")

    store.add_appeal(submission_id, body.reasoning)
    return AppealResponse(
        submission_id=submission_id,
        status="under_review",
        message=(
            "Your appeal has been recorded and the content is now marked for "
            "human review. You will be contacted if the classification changes."
        ),
    )


@app.get("/log", response_model=list[AuditLogEntry])
async def get_audit_log():
    """Return all classification decisions including signals and appeals."""
    entries = []
    for sub in store.all_entries():
        r = sub.result
        entries.append(
            AuditLogEntry(
                id=sub.id,
                created_at=sub.created_at,
                verdict=r.verdict,
                raw_score=r.raw_score,
                confidence=r.confidence,
                label=r.label,
                status=sub.status,
                signals=[SignalOut(name=s.name, score=s.score, detail=s.detail) for s in r.signals],
                content_excerpt=sub.content[:120] + ("..." if len(sub.content) > 120 else ""),
                appeals=[
                    {"reasoning": a.reasoning, "submitted_at": a.submitted_at}
                    for a in sub.appeals
                ],
            )
        )
    return entries
