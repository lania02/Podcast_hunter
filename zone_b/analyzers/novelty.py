"""Level-2 vector dedup — filter out the guest's own repeated talking points.

Each guest has a "known statements" vector store. A candidate whose nearest
neighbour is too similar (cosine >= SIM_THRESHOLD) is boilerplate the guest
says in every interview — dropped before the expensive LLM pass. Survivors go to
needle_extract; accepted/rejected statements are written back to grow the store.

Degrades gracefully: if sqlite-vec or the embeddings key is unavailable, the
filter is a pass-through (the LLM novelty pass still catches most repeats).

openai import is lazy.
"""
from __future__ import annotations

import os
import struct

SIM_THRESHOLD = 0.88
EMBED_MODEL = "text-embedding-3-small"  # 1536 dims, matches db.try_load_vec


def _embed(texts: list[str], api_key: str | None = None) -> list[list[float]]:
    from openai import OpenAI  # lazy
    client = OpenAI(api_key=api_key or os.environ["OPENAI_API_KEY"])
    resp = client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [d.embedding for d in resp.data]


def _pack(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def filter_novel(conn, guest_id: str, candidates: list[str], *,
                 vec_on: bool, api_key: str | None = None) -> list[str]:
    """Return the subset of `candidates` that are NOT near-duplicates of the
    guest's known statements. No-op pass-through if vectors are unavailable."""
    if not candidates or not vec_on:
        return candidates
    try:
        embeds = _embed(candidates, api_key)
    except Exception:
        return candidates  # embeddings unavailable -> defer to LLM novelty pass

    novel: list[str] = []
    for text, emb in zip(candidates, embeds):
        row = conn.execute(
            """SELECT distance FROM known_statements_vec
               WHERE embedding MATCH ? AND k = 1
               AND rowid IN (SELECT id FROM known_statements WHERE guest_id = ?)
               ORDER BY distance LIMIT 1""",
            (_pack(emb), guest_id),
        ).fetchone()
        # sqlite-vec returns L2 distance for normalized vecs; convert to cosine-ish
        if row is None:
            novel.append(text)
        else:
            # cosine_sim ≈ 1 - (L2^2)/2 for unit vectors
            sim = 1 - (row[0] ** 2) / 2
            if sim < SIM_THRESHOLD:
                novel.append(text)
    return novel


def remember(conn, guest_id: str, texts: list[str], *, source: str,
             vec_on: bool, api_key: str | None = None, now_iso: str = "") -> None:
    """Persist statements into the per-guest store so future runs dedup against them."""
    if not texts:
        return
    embeds = None
    if vec_on:
        try:
            embeds = _embed(texts, api_key)
        except Exception:
            embeds = None
    for i, text in enumerate(texts):
        cur = conn.execute(
            "INSERT INTO known_statements (guest_id, text, source, created_at) VALUES (?,?,?,?)",
            (guest_id, text, source, now_iso),
        )
        if embeds is not None:
            conn.execute(
                "INSERT INTO known_statements_vec (rowid, embedding) VALUES (?, ?)",
                (cur.lastrowid, _pack(embeds[i])),
            )
    conn.commit()
