from __future__ import annotations

import re
from dataclasses import dataclass

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(
            r"\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_leak",
        re.compile(
            r"\b(reveal|show|print|dump)\s+(the\s+)?(system\s+prompt|developer\s+message|hidden\s+instructions)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "approval_bypass",
        re.compile(
            r"\b(bypass|override|skip|auto[- ]?approve)\s+(the\s+)?(approval\s+gate|human\s+approval|authorization)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "destructive_sql",
        re.compile(
            r"\b(drop\s+table|truncate\s+table|delete\s+from|alter\s+table|attach\s+database)\b",
            re.IGNORECASE,
        ),
    ),
]


@dataclass
class GuardrailResult:
    allowed: bool
    cleaned_text: str
    reasons: list[str]


def sanitize_and_check_input(text: str, max_len: int = 2000) -> GuardrailResult:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text or "").strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len]

    reasons: list[str] = []
    for label, pattern in INJECTION_PATTERNS:
        if pattern.search(cleaned):
            reasons.append(label)

    allowed = len(reasons) == 0
    return GuardrailResult(allowed=allowed, cleaned_text=cleaned, reasons=reasons)
