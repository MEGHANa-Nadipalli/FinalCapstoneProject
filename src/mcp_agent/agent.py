from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from src.mcp_agent.server import propose_po_expedite, query_supplier_risk, search_sla_policy

MEMORY_DIR = Path("data/processed/agent_memory")
AUDIT_LOG_PATH = Path("artifacts/ml/agent_audit_log.jsonl")


@dataclass
class SupplyChainAgent:
    session_id: str = "default_session"
    recent_turns: list[str] = field(default_factory=list)
    running_summary: str = ""
    long_term_path: Path = MEMORY_DIR / "long_term_memory.json"
    audit_path: Path = AUDIT_LOG_PATH

    def __post_init__(self) -> None:
        self.long_term_path.parent.mkdir(parents=True, exist_ok=True)
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.long_term_path.exists():
            self.long_term_path.write_text(
                json.dumps({"watched_suppliers": [], "notes": []}, indent=2),
                encoding="utf-8",
            )

    def _load_long_term(self) -> dict[str, object]:
        return json.loads(self.long_term_path.read_text(encoding="utf-8"))

    def _save_long_term(self, data: dict[str, object]) -> None:
        self.long_term_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def remember_note(self, note: str, supplier_id: str | None = None) -> None:
        mem = self._load_long_term()
        notes = list(mem.get("notes", []))
        notes.append(note)
        mem["notes"] = notes[-25:]
        if supplier_id:
            watched = list(mem.get("watched_suppliers", []))
            if supplier_id not in watched:
                watched.append(supplier_id)
            mem["watched_suppliers"] = watched
        self._save_long_term(mem)

    def _record_short_term(self, entry: str) -> None:
        self.recent_turns.append(entry)
        if len(self.recent_turns) > 6:
            dropped = self.recent_turns[:-6]
            self.recent_turns = self.recent_turns[-6:]
            self.running_summary = (self.running_summary + " | " + " ; ".join(dropped)).strip(" |")

    def _append_audit(self, event: dict[str, object]) -> None:
        with self.audit_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, default=str) + "\n")

    def ask_risk_and_sla(self, sla_question: str, limit: int = 5) -> dict[str, object]:
        risk_json = query_supplier_risk(limit=limit)
        sla_json = search_sla_policy(sla_question, top_k=3)
        mem = self._load_long_term()
        self._record_short_term(f"Q:{sla_question}")
        result = {
            "session_id": self.session_id,
            "running_summary": self.running_summary,
            "long_term_memory": mem,
            "top_risk_suppliers": json.loads(risk_json),
            "sla_references": json.loads(sla_json),
        }
        self._append_audit({"event": "read_query", "question": sla_question, "limit": limit})
        return result

    def execute_with_approval_gate(
        self,
        po_id: str,
        reason: str,
        estimated_cost_usd: float,
        approver_fn: Callable[[dict[str, object]], bool],
    ) -> dict[str, object]:
        proposal = json.loads(propose_po_expedite(po_id, reason, estimated_cost_usd))
        approved = bool(approver_fn(proposal))
        outcome = {
            "po_id": po_id,
            "estimated_cost_usd": proposal["estimated_cost_usd"],
            "approved": approved,
            "execution_status": "APPROVED_AND_QUEUED" if approved else "REJECTED_BY_GATE",
        }
        if approved:
            self.remember_note(
                f"Approved expedite for {po_id} (${estimated_cost_usd:.2f}): {reason}"
            )
        self._record_short_term(f"Action:{po_id} -> {outcome['execution_status']}")
        self._append_audit({"event": "approval_gate", **outcome})
        return outcome


if __name__ == "__main__":
    agent = SupplyChainAgent(session_id="phase4_demo")
    print(json.dumps(agent.ask_risk_and_sla("What grace days apply to SEA shipments?"), indent=2))
    print(
        json.dumps(
            agent.execute_with_approval_gate(
                po_id="PO-000100",
                reason="Port congestion escalation",
                estimated_cost_usd=1800.0,
                approver_fn=lambda _req: True,
            ),
            indent=2,
        )
    )
