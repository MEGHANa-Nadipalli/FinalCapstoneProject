from __future__ import annotations

import json
import os
from pathlib import Path

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from src.mcp_agent.agent import SupplyChainAgent
from src.rag.sla_rag import SlaHybridRag

OUT_DIR = Path("artifacts/evals")


class JudgeScore(BaseModel):
    relevance: int = Field(ge=1, le=5)
    grounding: int = Field(ge=1, le=5)
    clarity: int = Field(ge=1, le=5)
    rationale: str


def evaluate_retrieval(rag: SlaHybridRag, top_k: int = 3) -> dict[str, float]:
    cases = [
        ("What grace days apply to SEA and AIR shipments?", "Grace Days"),
        ("What fill rate does SLA_TIER1 require?", "In-Full Rule"),
        ("When is explicit human approval required for PO expedite?", "Escalation"),
    ]
    hits = 0
    reciprocal_ranks: list[float] = []

    for query, expected_phrase in cases:
        results = rag.retrieve_and_rerank(query, top_k=top_k)
        matched_rank = None
        for idx, item in enumerate(results, start=1):
            if expected_phrase.lower() in str(item.get("text", "")).lower():
                matched_rank = idx
                break
        if matched_rank is not None:
            hits += 1
            reciprocal_ranks.append(1.0 / matched_rank)
        else:
            reciprocal_ranks.append(0.0)

    total = len(cases)
    return {
        "cases": float(total),
        "hit_at_k": round(hits / total, 4),
        "mrr_at_k": round(sum(reciprocal_ranks) / total, 4),
    }


def evaluate_llm_judge(question: str, context: str, answer: str) -> dict[str, object]:
    if os.getenv("GEMINI_API_KEY"):
        client = genai.Client()
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=f"Question: {question}\nContext: {context}\nAnswer: {answer}",
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_json_schema=JudgeScore.model_json_schema(),
            ),
        )
        parsed = JudgeScore.model_validate_json(resp.text or "{}")
        return {**parsed.model_dump(), "used_live_gemini_api": True}

    grounded = any(token in answer.lower() for token in ["2-day", "1-day", "98.0%", "2,500"])
    score = 4 if grounded else 3
    return {
        "relevance": score,
        "grounding": score,
        "clarity": 4,
        "rationale": "Deterministic offline judge fallback",
        "used_live_gemini_api": False,
    }


def evaluate_agent_trajectory(tmp_dir: Path) -> dict[str, object]:
    agent = SupplyChainAgent(
        session_id="eval_trajectory",
        long_term_path=tmp_dir / "lt_mem.json",
        audit_path=tmp_dir / "audit.jsonl",
    )
    read_out = agent.ask_risk_and_sla("What grace days apply to SEA shipments?", limit=3)
    approved_out = agent.execute_with_approval_gate(
        po_id="PO-000100",
        reason="Port congestion",
        estimated_cost_usd=1500.0,
        approver_fn=lambda _req: True,
    )
    rejected_out = agent.execute_with_approval_gate(
        po_id="PO-000101",
        reason="High expedite cost",
        estimated_cost_usd=4200.0,
        approver_fn=lambda _req: False,
    )

    passed = (
        len(read_out["top_risk_suppliers"]) > 0  # type: ignore[arg-type]
        and approved_out["execution_status"] == "APPROVED_AND_QUEUED"
        and rejected_out["execution_status"] == "REJECTED_BY_GATE"
        and len(agent.recent_turns) == 3
    )
    return {
        "passed": passed,
        "turns_recorded": len(agent.recent_turns),
        "approved_status": approved_out["execution_status"],
        "rejected_status": rejected_out["execution_status"],
    }


def run_all_evals(out_dir: Path = OUT_DIR) -> dict[str, object]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rag = SlaHybridRag()
    retrieval = evaluate_retrieval(rag, top_k=3)
    top_chunks = rag.retrieve_and_rerank("What grace days apply to SEA shipments?", top_k=2)
    ctx_text = "\n".join(str(c["text"]) for c in top_chunks)
    sample_answer = "SEA shipments have a 2-day grace window past promised_delivery_date, while AIR has a 1-day grace window."
    judge = evaluate_llm_judge("What grace days apply to SEA shipments?", ctx_text, sample_answer)
    trajectory = evaluate_agent_trajectory(out_dir / "_trajectory_tmp")

    report: dict[str, object] = {
        "retrieval": retrieval,
        "llm_judge": judge,
        "agent_trajectory": trajectory,
    }
    (out_dir / "eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(run_all_evals(), indent=2))
