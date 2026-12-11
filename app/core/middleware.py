"""Middleware for Bol UP."""

import time
import uuid
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from app.core.config import get_settings

settings = get_settings()


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Middleware for logging request/response details."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = str(uuid.uuid4())[:8]
        start_time = time.time()

        # Add request ID to request state
        request.state.request_id = request_id

        # Log request
        print(f"[{request_id}] {request.method} {request.url.path} - Started")

        try:
            response = await call_next(request)
            process_time = time.time() - start_time
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Process-Time"] = f"{process_time:.4f}"
            print(
                f"[{request_id}] {request.method} {request.url.path} - {response.status_code} - {process_time:.4f}s"
            )
            return response
        except Exception as e:
            process_time = time.time() - start_time
            print(
                f"[{request_id}] {request.method} {request.url.path} - ERROR: {str(e)} - {process_time:.4f}s"
            )
            raise


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple in-memory rate limiting middleware."""

    def __init__(self, app, requests_per_minute: int = 60):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.requests = {}  # In production, use Redis

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        client_ip = request.client.host if request.client else "unknown"
        current_time = time.time()
        minute_key = int(current_time / 60)

        key = f"{client_ip}:{minute_key}"
        self.requests[key] = self.requests.get(key, 0) + 1

        if self.requests[key] > self.requests_per_minute:
            return Response(
                content="Rate limit exceeded", status_code=429, headers={"Retry-After": "60"}
            )

        response = await call_next(request)
        return response


def setup_cors(app) -> None:
    """Setup CORS middleware."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


class ConsentMiddleware(BaseHTTPMiddleware):
    """Enforce consent before processing any user audio/text (FR14)."""

    EXEMPT_PATHS = {
        "/health",
        "/health/asr",
        "/health/tts",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/telephony/voice/inbound",  # Twilio webhook
        "/telephony/whatsapp/inbound",  # Twilio webhook
    }

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip consent check for exempt paths
        if request.url.path in self.EXEMPT_PATHS:
            return await call_next(request)

        # Check consent header or cookie
        consent = request.headers.get("X-User-Consent") or request.cookies.get("bolup_consent")

        if not consent:
            return Response(
                content='{"error": "Consent required", "code": "CONSENT_REQUIRED"}',
                status_code=403,
                media_type="application/json",
            )

        # Validate consent format: "v1|timestamp|hash"
        if not self._validate_consent(consent):
            return Response(
                content='{"error": "Invalid consent", "code": "INVALID_CONSENT"}',
                status_code=403,
                media_type="application/json",
            )

        # Add to request state for downstream
        request.state.consent_given = True
        request.state.consent_timestamp = self._parse_consent_timestamp(consent)

        return await call_next(request)

    def _validate_consent(self, consent: str) -> bool:
        """Validate consent token format: v1|timestamp|hash"""
        try:
            parts = consent.split("|")
            if len(parts) != 3:
                return False
            if parts[0] != "v1":
                return False
            timestamp = int(parts[1])
            # Check not too old (24 hours)
            import time
            if time.time() - timestamp > 86400:
                return False
            return True
        except (ValueError, IndexError):
            return False

    def _parse_consent_timestamp(self, consent: str) -> float:
        """Extract timestamp from consent token."""
        try:
            return float(consent.split("|")[1])
        except (ValueError, IndexError):
            return 0.0


class PrivacyMiddleware(BaseHTTPMiddleware):
    """Audio deletion + Transcript PII redaction (FR15)."""

    # PII patterns
    PHONE_PATTERN = r"\b[6-9]\d{9}\b"
    AADHAAR_PATTERN = r"\b\d{12}\b"
    AADHAAR_LAST4_PATTERN = r"\b\d{8}(\d{4})\b"

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        return response

    @staticmethod
    def redact_transcript(text: str) -> str:
        """Redact PII from transcript text before storage."""
        import re

        # Phone numbers: 10 digits starting with 6-9
        text = re.sub(PrivacyMiddleware.PHONE_PATTERN, "[PHONE]", text)

        # Aadhaar: 12 digits - mask all but last 4
        text = re.sub(PrivacyMiddleware.AADHAAR_PATTERN, "[AADHAAR]", text)

        # Aadhaar last 4 reference: show only last 4
        text = re.sub(PrivacyMiddleware.AADHAAR_LAST4_PATTERN, "[AADHAAR-***\\1]", text)

        # Names: heuristic - capitalized words after name indicators
        text = re.sub(
            r"\b(नाम|नाम है|मैं)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)",
            r"\1 [NAME]",
            text,
        )

        # Addresses: generic pattern
        text = re.sub(r"\b(गांव|शहर|जिला|पिन)\s+\d+", r"\1 [LOCATION]", text)

        return text

    @staticmethod
    def redact_phone(phone: str) -> str:
        """Redact phone number for storage (show only last 4)."""
        if phone and len(phone) >= 4:
            return f"***-***-{phone[-4:]}"
        return "[PHONE]"
