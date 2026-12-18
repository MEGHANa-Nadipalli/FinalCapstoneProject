# AGENTS.md — Supply Chain Delay & Supplier Risk Intelligence Platform

## Mission & Scope
Build a modular, reproducible platform for tracking supply chain delays, supplier risk, OTIF performance, SLA compliance, and risk-mitigation recommendations across:
- **Priority 1:** BI Data Engineering (`CF01`–`CF08`, `DE01`–`DE12`) via Pandas, Pandera, DuckDB, `dbt`, orchestration, and Streamlit.
- **Priority 2:** Microsoft Fabric (`FB01`–`FB12`) using a compact Medallion Lakehouse/Warehouse, Direct Lake semantic model, DAX, RLS, governance, and performance tuning.
- **Priority 3:** AI/ML & GenAI (`AI01`–`AI12`) using `scikit-learn`, Pydantic structured outputs, hybrid SLA RAG, MCP tools, LangGraph/ReAct agent, evals, security guardrails, Langfuse tracing, and FastAPI + Docker.

## Hard Constraints
1. **Fabric Free Trial Guardrails:** Keep sample datasets compact (`~2,000–10,000` rows across core tables), avoid heavy unthrottled Spark loops, pause/release compute when idle, and keep Git + DuckDB/`dbt`/Docker as the source of truth. Run heavy LLM/RAG/agent/evaluation workloads externally in Python/FastAPI/Docker.
2. **Modular & Testable Execution:** Implement changes in small, isolated modules with explicit inputs/outputs and acceptance criteria. Run `ruff` and `pytest` after every code change.
3. **Data Integrity & Reproducibility:** Never overwrite `data/raw/` in place after initial generation. Seed all random generators (`seed=42`) and write deterministic outputs to `data/interim/` and `data/processed/`.
4. **Documentation Sync:** Update `README.md`, `docs/data_dictionary.md`, and this `AGENTS.md` whenever schemas, CLI commands, API contracts, or Fabric objects change.

## Local Tooling & Commands
- Package/env manager: `uv` with Python `3.11` (`uv run ...`)
- Lint & format check: `uv run ruff check . && uv run ruff format --check .`
- Unit & validation tests: `uv run pytest -q`
- Phase 1 pipeline run: `uv run python -m src.data.generate_synthetic && uv run python -m src.data.clean_data && uv run python -m src.data.validate_schema`

## Coding Conventions
- Use type hints, `pathlib.Path`, and `Pydantic` (`BaseModel` / `BaseSettings`) for configuration and contracts.
- Keep functions focused, side-effect free where practical, and log key row counts and null/anomaly rates instead of silent drops.