"""Vercel serverless entrypoint for Bol UP."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("VERCEL", "1")

import httpx  # noqa: E402
from mock_gov.main import app as mock_gov_app  # noqa: E402
from app.services.agent_core import ToolExecutor  # noqa: E402


class _InProcessMockGovExecutor(ToolExecutor):
    """Route mock_gov calls in-process on Vercel serverless."""

    async def _check_pension(self, params, context):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=mock_gov_app), base_url="http://mock-gov"
        ) as client:
            resp = await client.get("/pension/status", params={"phone": params["phone"]})
            if resp.status_code == 200:
                return resp.json()
            raise Exception(f"Pension check failed: {resp.text}")

    async def _file_grievance(self, params, context):
        if not params.get("confirmed", False):
            raise ValueError("submit_grievance rejected: confirmed=false")
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=mock_gov_app), base_url="http://mock-gov"
        ) as client:
            draft_resp = await client.post(
                "/grievance/draft",
                json={
                    "phone": params["phone"],
                    "issue_code": params["issue_code"],
                    "months": params.get("months") or 0,
                },
            )
            if draft_resp.status_code not in (200, 201):
                raise Exception(f"Grievance draft failed: {draft_resp.text}")
            draft_id = draft_resp.json()["draft_id"]
            submit_resp = await client.post(
                "/grievance/submit", json={"draft_id": draft_id, "confirmed": True}
            )
            if submit_resp.status_code in (200, 201):
                return submit_resp.json()
            raise Exception(f"Grievance submit failed: {submit_resp.text}")

    async def _list_schemes(self, params, context):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=mock_gov_app), base_url="http://mock-gov"
        ) as client:
            resp = await client.post(
                "/schemes/search", json={"query": params.get("query", "pension")}
            )
            if resp.status_code == 200:
                return resp.json()
            raise Exception(f"Schemes list failed: {resp.text}")


import app.services.agent_core as _agent_core  # noqa: E402

_agent_core.ToolExecutor = _InProcessMockGovExecutor  # type: ignore[misc]

from app.main import app  # noqa: E402, F401
