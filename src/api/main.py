from __future__ import annotations

import os
import random
import re
import time
from collections import defaultdict, deque
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field, ValidationError

from src.mcp_agent.agent import SupplyChainAgent
from src.ml.llm_structured_classifier import DelayRiskAssessment, _heuristic_fallback
from src.observability.tracing import trace_span
from src.rag.sla_rag import SlaHybridRag
from src.security.guardrails import sanitize_and_check_input

RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "60"))
RATE_LIMIT_WINDOW_SEC = int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60"))
_client_hits: dict[str, deque[float]] = defaultdict(deque)

app = FastAPI(title="Supply Chain Risk Intelligence API", version="1.0.0")
from src.api.pipeline_routes import router as pipeline_router

app.include_router(pipeline_router)
_rag: SlaHybridRag | None = None
_agent: SupplyChainAgent | None = None


def _get_rag() -> SlaHybridRag:
    global _rag
    if _rag is None:
        _rag = SlaHybridRag()
    return _rag


def _get_agent() -> SupplyChainAgent:
    global _agent
    if _agent is None:
        _agent = SupplyChainAgent(session_id="api_session")
    return _agent


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    q = _client_hits[client_ip]
    while q and (now - q[0]) > RATE_LIMIT_WINDOW_SEC:
        q.popleft()
    if len(q) >= RATE_LIMIT_REQUESTS:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again shortly.")
    q.append(now)
    return await call_next(request)


def _generate_with_backoff_and_fallback(
    prompt: str, shipment_payload: dict[str, object]
) -> DelayRiskAssessment:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return _heuristic_fallback(shipment_payload)

    client = genai.Client(api_key=api_key)
    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    base_delay = 0.5

    for model_name in models:
        for attempt in range(3):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        response_mime_type="application/json",
                        response_json_schema=DelayRiskAssessment.model_json_schema(),
                    ),
                )
                return DelayRiskAssessment.model_validate_json(resp.text or "{}")
            except (
                genai_errors.APIError,
                ValidationError,
                RuntimeError,
                ValueError,
                OSError,
            ):
                sleep_sec = base_delay * (2**attempt) + random.uniform(0.0, 0.25)
                time.sleep(sleep_sec)

    return _heuristic_fallback(shipment_payload)


def _fallback_rag_answer(question: str, chunks: list[dict[str, object]]) -> str:
    """Question-aware structured fallback when Gemini is unavailable."""
    q_low = question.lower()
    tokens = [
        t
        for t in re.findall(r"[a-z0-9_]+", q_low)
        if len(t) > 2
        and t
        not in {
            "what",
            "are",
            "the",
            "for",
            "with",
            "from",
            "that",
            "this",
            "how",
            "when",
            "why",
            "does",
            "apply",
            "rule",
            "rules",
            "policy",
            "policies",
        }
    ]

    matched_points: list[str] = []
    citations: list[str] = []
    seen: set[str] = set()

    for item in chunks:
        chunk_id = str(item.get("chunk_id", "policy"))
        text = str(item.get("text", "")).strip()
        if chunk_id not in citations:
            citations.append(chunk_id)

        for line in text.splitlines():
            cleaned = re.sub(r"^#+\s*|\*\*|[-*]\s+|\d+\.\s+", "", line).strip()
            if not cleaned or cleaned in seen:
                continue
            c_low = cleaned.lower()
            if any(tok in c_low for tok in tokens):
                seen.add(cleaned)
                matched_points.append(f"- {cleaned} `[{chunk_id}]`")

    if not matched_points and chunks:
        for item in chunks[:2]:
            chunk_id = str(item.get("chunk_id", "policy"))
            text = str(item.get("text", "")).strip()
            for line in text.splitlines():
                cleaned = re.sub(r"^#+\s*|\*\*|[-*]\s+|\d+\.\s+", "", line).strip()
                if (
                    cleaned
                    and not cleaned.lower().startswith("carrier sla")
                    and cleaned not in seen
                ):
                    seen.add(cleaned)
                    matched_points.append(f"- {cleaned} `[{chunk_id}]`")
                    break

    if not matched_points:
        return (
            f'I couldn\'t find a specific policy rule matching **"{question}"** in the indexed '
            "SLA documents. Try asking about grace days, `SEA`/`AIR`/`ROAD`/`RAIL` modes, "
            "`PORT_CONGESTION`, `CUSTOMS_HOLD`, `SLA_TIER1` in-full rules, or expedite approvals."
        )

    cite_str = ", ".join(f"`{c}`" for c in citations[:3])
    body = "\n".join(matched_points[:4])
    return (
        f'Regarding **"{question}"**, here is what the SLA guidelines indicate:\n\n'
        f"{body}\n\n"
        f"**Sources:** {cite_str}"
    )


def _generate_rag_answer(question: str, chunks: list[dict[str, object]]) -> str:
    """Generate a clear, conversational, grounded answer using Gemini with fallback."""
    if not chunks:
        return _fallback_rag_answer(question, chunks)

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return _fallback_rag_answer(question, chunks)

    context_blocks = []
    for idx, item in enumerate(chunks, start=1):
        chunk_id = str(item.get("chunk_id", f"chunk_{idx}"))
        source_file = str(item.get("source_file", "carrier_sla_policies.md"))
        score = item.get("score", "")
        text = str(item.get("text", "")).strip()
        context_blocks.append(
            f"[Excerpt {idx} | chunk_id={chunk_id} | source={source_file} | score={score}]\n{text}"
        )

    prompt = (
        "You are an experienced Supply Chain Risk & SLA Assistant helping operations leads make "
        "clear, practical decisions.\n"
        "Answer the user's question directly, naturally, and in a well-structured way tailored to "
        "their exact question—do NOT repeat generic boilerplate if a specific rule or mode applies.\n"
        "Use ONLY facts supported by the provided SLA policy excerpts. Do not invent numbers or policies.\n"
        "If the excerpts don't cover part of the question, state clearly what is in the policy vs. what isn't.\n"
        "Format your response cleanly with:\n"
        "1. A direct 1-2 sentence answer right at the top.\n"
        "2. Short bullet points with exact thresholds/conditions and inline chunk citations like [carrier_sla_policies_c000].\n\n"
        f"User Question: {question}\n\n"
        "Retrieved SLA Policy Excerpts:\n\n" + "\n\n".join(context_blocks)
    )

    client = genai.Client(api_key=api_key)
    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    base_delay = 0.4

    for model_name in models:
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(temperature=0.3),
                )
                generated = (resp.text or "").strip()
                if generated:
                    return generated
            except (
                genai_errors.APIError,
                ValidationError,
                RuntimeError,
                ValueError,
                OSError,
            ):
                sleep_sec = base_delay * (2**attempt) + random.uniform(0.0, 0.2)
                time.sleep(sleep_sec)

    return _fallback_rag_answer(question, chunks)


class RiskScoreRequest(BaseModel):
    shipment_id: str
    carrier: str
    transport_mode: str
    delay_reason_clean: str = "NONE"
    damage_flag: bool = False
    rolling_10_otif_pct: float = Field(default=85.0, ge=0.0, le=100.0)
    notes: str = ""


class RagQueryRequest(BaseModel):
    question: str
    top_k: int = Field(default=3, ge=1, le=8)


class AgentStepRequest(BaseModel):
    question: str
    po_id: str | None = None
    reason: str = "Delay escalation"
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    approved: bool = False
    action_type: Literal["read_only", "propose_expedite"] = "read_only"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/risk/score")
def score_risk(req: RiskScoreRequest) -> dict[str, object]:
    guard = sanitize_and_check_input(req.notes)
    if not guard.allowed:
        raise HTTPException(status_code=400, detail={"blocked_reasons": guard.reasons})

    payload = req.model_dump()
    payload["notes"] = guard.cleaned_text
    with trace_span("api.risk.score", {"shipment_id": req.shipment_id}) as span:
        result = _generate_with_backoff_and_fallback(
            f"Assess delay risk for shipment: {payload}",
            payload,
        )
        return {"assessment": result.model_dump(), "latency_ms": span.duration_ms}


@app.post("/rag/query")
def query_rag(req: RagQueryRequest) -> dict[str, object]:
    guard = sanitize_and_check_input(req.question)
    if not guard.allowed:
        raise HTTPException(status_code=400, detail={"blocked_reasons": guard.reasons})

    with trace_span("api.rag.query", {"top_k": req.top_k}) as span:
        chunks = _get_rag().retrieve_and_rerank(guard.cleaned_text, top_k=req.top_k)
        answer = _generate_rag_answer(guard.cleaned_text, chunks)
        return {
            "answer": answer,
            "results": chunks,
            "latency_ms": span.duration_ms,
        }


@app.post("/agent/step")
def agent_step(req: AgentStepRequest) -> dict[str, object]:
    guard = sanitize_and_check_input(req.question)
    if not guard.allowed:
        raise HTTPException(status_code=400, detail={"blocked_reasons": guard.reasons})

    agent = _get_agent()
    with trace_span(
        "api.agent.step", {"action_type": req.action_type, "approved": req.approved}
    ) as span:
        read_res = agent.ask_risk_and_sla(guard.cleaned_text, limit=5)
        action_res = None
        if req.action_type == "propose_expedite":
            if not req.po_id:
                raise HTTPException(
                    status_code=422, detail="po_id is required when action_type='propose_expedite'"
                )
            action_res = agent.execute_with_approval_gate(
                po_id=req.po_id,
                reason=req.reason,
                estimated_cost_usd=req.estimated_cost_usd,
                approver_fn=lambda _proposal: req.approved,
            )
        return {
            "read_result": read_res,
            "action_result": action_res,
            "latency_ms": span.duration_ms,
        }
