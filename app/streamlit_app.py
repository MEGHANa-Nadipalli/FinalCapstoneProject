from __future__ import annotations

import os
import re
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

st.set_page_config(
    page_title="Supply Chain Risk Intelligence Platform",
    page_icon="📦",
    layout="wide",
)

st.title("Supply Chain Risk Intelligence Platform")
st.caption("Unified Data Engineering - Microsoft Fabric BI - AI Risk & SLA Assistant")

st.session_state.setdefault("pipeline_completed", False)
st.session_state.setdefault("last_pipeline_run", None)


def _find_processed_shipment_file() -> Path | None:
    if not PROCESSED_DIR.exists():
        return None
    candidates = [
        p
        for p in PROCESSED_DIR.rglob("*")
        if p.is_file()
        and p.suffix.lower() in {".parquet", ".csv"}
        and ("shipment" in p.name.lower() or "shipment" in p.parent.name.lower())
    ]
    if not candidates:
        candidates = [
            p
            for p in PROCESSED_DIR.rglob("*")
            if p.is_file() and p.suffix.lower() in {".parquet", ".csv"}
        ]
    return candidates[0] if candidates else None


def _synthesize_sla_answer(question: str, results: list[dict[str, object]]) -> str:
    """Fallback answer builder if the API does not return a synthesized answer."""
    if not results:
        return "**Answer:** No matching SLA policy chunks were returned for this question."

    stop_words = {
        "what",
        "are",
        "the",
        "for",
        "to",
        "in",
        "of",
        "and",
        "or",
        "is",
        "a",
        "an",
        "do",
        "does",
        "apply",
        "rules",
        "rule",
        "how",
        "many",
        "when",
        "where",
        "which",
    }
    tokens = [
        w.lower()
        for w in re.findall(r"[A-Za-z0-9_]+", question)
        if w.lower() not in stop_words and len(w) > 1
    ]

    matched_bullets: list[str] = []
    seen: set[str] = set()
    sources: list[str] = []

    for item in results:
        chunk_id = str(item.get("chunk_id", "chunk"))
        source_file = str(item.get("source_file", "policy"))
        score = item.get("score", "")
        sources.append(f"`{chunk_id}` ({source_file}, score `{score}`)")

        text = str(item.get("text", ""))
        for raw_line in text.splitlines():
            clean = raw_line.strip().lstrip("#").strip()
            clean = re.sub(r"^[-*]\s+|\d+\.\s+", "", clean).strip()
            if not clean or clean in seen:
                continue
            low = clean.lower()
            if any(tok in low for tok in tokens):
                seen.add(clean)
                matched_bullets.append(f"- {clean}")

    if not matched_bullets:
        for item in results:
            text = str(item.get("text", ""))
            for raw_line in text.splitlines():
                clean = raw_line.strip().lstrip("#").strip()
                clean = re.sub(r"^[-*]\s+|\d+\.\s+", "", clean).strip()
                if clean and not clean.lower().startswith("carrier sla") and clean not in seen:
                    seen.add(clean)
                    matched_bullets.append(f"- {clean}")
                    break

    bullets_md = "\n".join(matched_bullets[:4])
    citations_md = ", ".join(sources[:3])
    return (
        f"### Direct Answer\n**Query:** {question}\n\n{bullets_md}\n\n**Citations:** {citations_md}"
    )


with st.sidebar:
    st.header("System Status")
    try:
        health = requests.get(f"{API_BASE}/health", timeout=3)
        if health.ok:
            st.success(f"API Online ({API_BASE})")
        else:
            st.error(f"API Error: {health.status_code}")
    except requests.RequestException:
        st.error("API Offline - start uvicorn on port 8000")

    pipeline_badge = "Ready" if st.session_state["pipeline_completed"] else "Pending Run"
    st.caption(f"Dashboard Gate: **{pipeline_badge}**")

    if st.button("Refresh Warehouse Status"):
        st.rerun()

tab_upload, tab_bi, tab_ai = st.tabs(
    [
        "1. Upload & Clean Data",
        "2. Dashboards & Fabric",
        "3. AI Risk & SLA Assistant",
    ]
)

with tab_upload:
    st.subheader("Upload Raw Data & SLA Policy Docs")
    col1, col2 = st.columns(2)
    with col1:
        csv_uploads = st.file_uploader(
            "Upload raw CSV files (suppliers, products, warehouses, purchase_orders, shipments, inventory_movements)",
            type=["csv"],
            accept_multiple_files=True,
        )
    with col2:
        sla_uploads = st.file_uploader(
            "Upload SLA policy documents (.md or .txt)",
            type=["md", "txt"],
            accept_multiple_files=True,
        )

    if st.button("Upload Files to Platform", type="primary"):
        if not csv_uploads and not sla_uploads:
            st.warning("Please select at least one CSV or SLA document.")
        else:
            files = []
            for f in csv_uploads or []:
                files.append(("csv_files", (f.name, f.getvalue(), "text/csv")))
            for f in sla_uploads or []:
                files.append(("sla_files", (f.name, f.getvalue(), "text/markdown")))
            try:
                r = requests.post(f"{API_BASE}/pipeline/upload", files=files, timeout=30)
                if r.ok:
                    st.session_state["pipeline_completed"] = False
                    st.success("Files uploaded. Run the pipeline below before opening the dashboard.")
                    st.json(r.json())
                else:
                    st.error(f"Upload failed: {r.text}")
            except requests.RequestException as exc:
                st.error(f"Could not reach API: {exc}")

    st.divider()
    st.subheader("Run Automated Clean, dbt Build & Fabric Export")
    if st.button("Run Pipeline & Refresh Warehouse"):
        with st.spinner("Running cleaning, dbt build, and Fabric export..."):
            try:
                r = requests.post(f"{API_BASE}/pipeline/run", timeout=180)
                if r.ok:
                    res = r.json()
                    st.session_state["last_pipeline_run"] = res
                    if res.get("status") == "completed":
                        st.session_state["pipeline_completed"] = True
                        st.success("Pipeline completed. Tab 2 dashboard is now ready.")
                    else:
                        st.session_state["pipeline_completed"] = False
                        st.warning(
                            "Pipeline completed with warnings/errors. Check step logs below."
                        )
                    st.json(res)
                else:
                    st.session_state["pipeline_completed"] = False
                    st.error(f"Pipeline error: {r.text}")
            except requests.RequestException as exc:
                st.error(f"Could not reach API: {exc}")

    try:
        status_r = requests.get(f"{API_BASE}/pipeline/status", timeout=5)
        if status_r.ok:
            st.subheader("Current Data Inventory")
            st.json(status_r.json())
    except requests.RequestException:
        existing_file = _find_processed_shipment_file()
        if existing_file is not None:
            st.subheader("Current Data Inventory (Local)")
            st.caption(f"Found local file: `{existing_file.relative_to(PROJECT_ROOT)}`")

with tab_bi:
    st.subheader("Operational KPIs & Warehouse Dashboard")

    if not st.session_state["pipeline_completed"]:
        st.info(
            "Dashboard is locked until you run the pipeline in **Tab 1. Upload & Clean Data** "
            "(review existing files or upload new ones, then click **Run Pipeline & Refresh Warehouse**)."
        )
    else:
        data_file = _find_processed_shipment_file()
        if data_file is not None:
            df = (
                pd.read_parquet(data_file)
                if data_file.suffix.lower() == ".parquet"
                else pd.read_csv(data_file)
            )
            st.caption(f"Loaded dataset: `{data_file.relative_to(PROJECT_ROOT)}`")
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Records", f"{len(df):,}")
            if "carrier" in df.columns:
                c2.metric("Active Carriers", df["carrier"].nunique())
            if "otif_flag" in df.columns:
                c3.metric("OTIF Rate", f"{df['otif_flag'].mean() * 100:.1f}%")
            elif "delay_days" in df.columns:
                c3.metric("Avg Delay Days", f"{df['delay_days'].mean():.2f}")

            if "transport_mode" in df.columns:
                st.markdown("**Records by Transport Mode**")
                st.bar_chart(df["transport_mode"].value_counts())

            st.markdown("**Sample Processed Records**")
            st.dataframe(df.head(20), use_container_width=True)
        else:
            st.warning("Pipeline finished, but no processed shipment file was found in `data/processed/`.")

with tab_ai:
    st.subheader("Ask Carrier SLA Questions")
    if "rag_question_input" not in st.session_state:
        st.session_state["rag_question_input"] = "What grace days apply to SEA shipments?"

    q1, q2, q3 = st.columns(3)
    if q1.button("SEA Grace Days"):
        st.session_state["rag_question_input"] = "What grace days apply to SEA shipments?"
    if q2.button("Customs & Delay Escalation"):
        st.session_state["rag_question_input"] = (
            "What are the escalation rules for CUSTOMS_HOLD or PORT_CONGESTION?"
        )
    if q3.button("In-Full & Damage Rules"):
        st.session_state["rag_question_input"] = (
            "What are the in-full fill rate and damaged cargo rules?"
        )

    rag_q = st.text_input(
        "Question",
        key="rag_question_input",
    )
    top_k = st.slider("Top matching policy chunks", min_value=1, max_value=5, value=3)
    if st.button("Ask SLA Assistant"):
        try:
            r = requests.post(
                f"{API_BASE}/rag/query",
                json={"question": rag_q, "top_k": top_k},
                timeout=30,
            )
            if r.ok:
                payload = r.json()
                results = payload.get("results", [])
                answer_text = payload.get("answer")

                st.markdown("### Assistant Answer")
                if isinstance(answer_text, str) and answer_text.strip():
                    st.markdown(answer_text)
                else:
                    st.markdown(_synthesize_sla_answer(rag_q, results))

                st.caption(f"Retrieval latency: {payload.get('latency_ms', 0)} ms")
                for item in results:
                    with st.expander(
                        f"{item.get('chunk_id')} ({item.get('source_file')}) - score: {item.get('score')}",
                        expanded=False,
                    ):
                        st.write(item.get("text"))
            else:
                st.error(f"Blocked or failed ({r.status_code}): {r.text}")
        except requests.RequestException as exc:
            st.error(f"API error: {exc}")

    st.divider()
    st.subheader("Score Shipment Delay Risk")
    r1, r2, r3 = st.columns(3)
    shipment_id = r1.text_input("Shipment ID", value="SHP-001")
    carrier = r2.text_input("Carrier", value="Maersk")
    mode = r3.selectbox("Transport Mode", ["SEA", "AIR", "ROAD", "RAIL"])
    delay_reason = st.text_input("Delay Reason", value="PORT_CONGESTION")
    rolling_otif = st.number_input("Rolling 10-Shipment OTIF %", value=82.5, step=0.5)
    notes = st.text_input("Notes", value="Vessel waiting at berth")

    if st.button("Score Delay Risk"):
        try:
            r = requests.post(
                f"{API_BASE}/risk/score",
                json={
                    "shipment_id": shipment_id,
                    "carrier": carrier,
                    "transport_mode": mode,
                    "delay_reason_clean": delay_reason,
                    "damage_flag": False,
                    "rolling_10_otif_pct": rolling_otif,
                    "notes": notes,
                },
                timeout=30,
            )
            if r.ok:
                st.success("Risk scored successfully.")
                st.json(r.json())
            else:
                st.error(f"Error ({r.status_code}): {r.text}")
        except requests.RequestException as exc:
            st.error(f"API error: {exc}")