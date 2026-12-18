# Supply Chain Risk Intelligence Platform

End-to-end capstone platform combining data engineering, pipeline gating, analytics reporting, and AI-assisted SLA & delay-risk workflows.

## Architecture

- **Frontend (Streamlit):** `app/streamlit_app.py` — three-tab workspace:
  1. **Upload & Clean Data:** Upload CSV/SLA files, inspect current inventory, and run the pipeline (`pipeline_completed` gates the dashboard).
  2. **Dashboards & Fabric:** Gated KPIs, transport-mode chart, and sample processed records (plus optional local/Power BI report artifact at `reports/rpt_exec_supply_chain_overview.pbix`).
  3. **AI Risk & SLA Assistant:** RAG-backed SLA Q&A and ML shipment delay-risk scoring.
- **Backend (FastAPI):** Exposes `/health`, `/pipeline/upload`, `/pipeline/run`, `/pipeline/status`, `/rag/query`, and `/risk/score`.

## Repository Layout

- `app/streamlit_app.py` — Streamlit UI
- `data/processed/` — processed shipment/warehouse outputs
- `reports/rpt_exec_supply_chain_overview.pbix` — executive Power BI / Fabric report artifact
- `render.yaml` — Render blueprint for the FastAPI service

## Local Development

1. Start the FastAPI backend:
   ```powershell
   uvicorn app.main:app --reload --port 8001