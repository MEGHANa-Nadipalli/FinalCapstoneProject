from __future__ import annotations

import json
import logging
from pathlib import Path

import duckdb
from mcp.server.mcpserver import MCPServer

from src.rag.sla_rag import SlaHybridRag

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("supply_chain_mcp")

DB_PATH = Path("data/processed/supply_chain.duckdb")
mcp = MCPServer("supply-chain-risk-tools")
_rag_instance: SlaHybridRag | None = None


def _get_rag() -> SlaHybridRag:
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = SlaHybridRag()
    return _rag_instance


@mcp.tool()
def query_supplier_risk(limit: int = 10) -> str:
    """Return top suppliers ordered by lowest OTIF rate and highest average delay variance."""
    sql = """
    SELECT
        ds.supplier_id,
        ds.supplier_name,
        ds.region,
        ds.tier,
        COUNT(fs.shipment_id) AS shipments,
        ROUND(100.0 * AVG(CASE WHEN fs.is_otif THEN 1.0 ELSE 0.0 END), 2) AS otif_pct,
        ROUND(AVG(fs.schedule_variance_days), 2) AS avg_variance_days,
        SUM(CASE WHEN fs.damage_flag THEN 1 ELSE 0 END) AS damaged_shipments
    FROM main_marts.fact_shipments fs
    LEFT JOIN main_marts.dim_supplier ds ON fs.supplier_key = ds.supplier_key
    GROUP BY 1, 2, 3, 4
    ORDER BY otif_pct ASC, avg_variance_days DESC
    LIMIT ?
    """
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = con.execute(sql, [limit]).fetchall()
        cols = [d[0] for d in con.description]
    return json.dumps([dict(zip(cols, r, strict=True)) for r in rows], default=str)


@mcp.tool()
def search_sla_policy(question: str, top_k: int = 3) -> str:
    """Search and rerank SLA policy chunks relevant to a supply chain question."""
    hits = _get_rag().retrieve_and_rerank(question, top_k=top_k)
    return json.dumps(hits)


@mcp.tool()
def propose_po_expedite(po_id: str, reason: str, estimated_cost_usd: float) -> str:
    """Prepare a PO expedite or hold proposal that requires human approval before execution."""
    payload = {
        "status": "PENDING_APPROVAL",
        "requires_approval": True,
        "po_id": po_id,
        "reason": reason,
        "estimated_cost_usd": round(float(estimated_cost_usd), 2),
    }
    return json.dumps(payload)


if __name__ == "__main__":
    logger.info("Starting MCP server 'supply-chain-risk-tools'")
    mcp.run(transport="stdio")
