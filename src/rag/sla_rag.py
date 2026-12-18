from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path

import chromadb
from rank_bm25 import BM25Okapi

SLA_DOCS_DIR = Path("data/sla_docs")
CHROMA_DIR = Path("data/processed/chroma_sla")
COLLECTION_NAME = "sla_policies"


@dataclass
class Chunk:
    chunk_id: str
    source_file: str
    text: str


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


def _hash_embedding(text: str, dim: int = 128) -> list[float]:
    vec = [0.0] * dim
    tokens = _tokenize(text)
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] % 2 == 0) else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def chunk_documents(
    docs_dir: Path = SLA_DOCS_DIR, chunk_size: int = 320, overlap: int = 60
) -> list[Chunk]:
    docs_dir.mkdir(parents=True, exist_ok=True)
    chunks: list[Chunk] = []
    step = max(1, chunk_size - overlap)

    for path in sorted(docs_dir.glob("*")):
        if path.suffix.lower() not in {".md", ".txt"}:
            continue
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            continue
        idx = 0
        for start in range(0, len(content), step):
            piece = content[start : start + chunk_size].strip()
            if not piece:
                continue
            chunk_id = f"{path.stem}_c{idx:03d}"
            chunks.append(Chunk(chunk_id=chunk_id, source_file=path.name, text=piece))
            idx += 1
    return chunks


class SlaHybridRag:
    def __init__(self, docs_dir: Path = SLA_DOCS_DIR, chroma_dir: Path = CHROMA_DIR) -> None:
        self.chunks = chunk_documents(docs_dir)
        self._by_id = {c.chunk_id: c for c in self.chunks}
        self._tokenized = [_tokenize(c.text) for c in self.chunks]
        self._bm25 = BM25Okapi(self._tokenized) if self._tokenized else None

        chroma_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(chroma_dir))
        self.collection = client.get_or_create_collection(name=COLLECTION_NAME)
        self._index_chunks()

    def _index_chunks(self) -> None:
        current_ids = [c.chunk_id for c in self.chunks]
        current_id_set = set(current_ids)

        existing = self.collection.get()
        existing_ids = list(existing.get("ids") or [])
        stale_ids = [eid for eid in existing_ids if eid not in current_id_set]
        if stale_ids:
            self.collection.delete(ids=stale_ids)

        if not self.chunks:
            return

        docs = [c.text for c in self.chunks]
        metas = [{"source_file": c.source_file, "chunk_id": c.chunk_id} for c in self.chunks]
        embs = [_hash_embedding(c.text) for c in self.chunks]
        self.collection.upsert(ids=current_ids, documents=docs, metadatas=metas, embeddings=embs)

    def retrieve_and_rerank(self, query: str, top_k: int = 3) -> list[dict[str, object]]:
        if not self.chunks:
            return []

        rrf_scores: dict[str, float] = {c.chunk_id: 0.0 for c in self.chunks}
        k_rrf = 60.0

        if self._bm25 is not None:
            bm25_scores = self._bm25.get_scores(_tokenize(query))
            bm25_ranked = sorted(
                zip([c.chunk_id for c in self.chunks], bm25_scores, strict=True),
                key=lambda item: item[1],
                reverse=True,
            )
            for rank, (cid, _) in enumerate(bm25_ranked, start=1):
                if cid in rrf_scores:
                    rrf_scores[cid] += 1.0 / (k_rrf + rank)

        vec_res = self.collection.query(
            query_embeddings=[_hash_embedding(query)], n_results=min(top_k * 2, len(self.chunks))
        )
        vec_ids = (vec_res.get("ids") or [[]])[0]
        for rank, cid in enumerate(vec_ids, start=1):
            if cid in rrf_scores:
                rrf_scores[cid] += 1.0 / (k_rrf + rank)

        query_terms = set(_tokenize(query))
        reranked: list[dict[str, object]] = []
        for cid, base_score in rrf_scores.items():
            chunk = self._by_id.get(cid)
            if chunk is None:
                continue
            chunk_terms = set(_tokenize(chunk.text))
            overlap_bonus = 0.05 * len(query_terms & chunk_terms)
            final_score = round(base_score + overlap_bonus, 6)
            reranked.append(
                {
                    "chunk_id": chunk.chunk_id,
                    "source_file": chunk.source_file,
                    "score": final_score,
                    "text": chunk.text,
                }
            )

        reranked.sort(key=lambda item: float(item["score"]), reverse=True)
        return reranked[:top_k]


if __name__ == "__main__":
    rag = SlaHybridRag()
    hits = rag.retrieve_and_rerank("What are grace days for SEA and SLA_TIER1 fill rate?", top_k=3)
    for h in hits:
        print(h)
