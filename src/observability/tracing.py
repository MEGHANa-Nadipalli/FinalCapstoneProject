from __future__ import annotations

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass
class TraceSpanRecord:
    name: str
    metadata: dict[str, object] = field(default_factory=dict)
    duration_ms: float = 0.0
    error: str | None = None


def _langfuse_enabled() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


@contextmanager
def trace_span(name: str, metadata: dict[str, object] | None = None) -> Iterator[TraceSpanRecord]:
    record = TraceSpanRecord(name=name, metadata=dict(metadata or {}))
    start = time.perf_counter()
    lf_client = None

    if _langfuse_enabled():
        try:
            from langfuse import Langfuse

            lf_client = Langfuse()
        except (ImportError, RuntimeError, ValueError, OSError):
            lf_client = None

    try:
        yield record
    except Exception as exc:
        record.error = str(exc)
        raise
    finally:
        record.duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if lf_client is not None:
            try:
                span_fn = getattr(lf_client, "start_span", None)
                if callable(span_fn):
                    span = span_fn(
                        name=name,
                        metadata={
                            **record.metadata,
                            "duration_ms": record.duration_ms,
                            "error": record.error,
                        },
                    )
                    end_fn = getattr(span, "end", None)
                    if callable(end_fn):
                        end_fn()
                flush_fn = getattr(lf_client, "flush", None)
                if callable(flush_fn):
                    flush_fn()
            except (RuntimeError, ValueError, OSError, AttributeError):
                pass
