"""Semantic retrieval ranking — TF-IDF cosine similarity, pure Python.

Why not a neural embedding model? Render free tier is 512 MB; a sentence
transformer (torch + weights) would blow the memory budget and cold-start
time, and a hosted embeddings API would break the zero-cost constraint.
TF-IDF cosine over title+content gives genuine semantic-ish ranking
(term importance weighted by corpus rarity) in-process, zero cost, zero
dependencies, microseconds per source. The interface (rank_sources ->
relevance_score 0-100) is model-agnostic: swapping in pgvector/neural
embeddings later changes this file only.
"""
import math
import re
from collections import Counter

from app.embeddings import embed, cosine as emb_cosine
from app.models import Source

_STOP = set(
    "a an the and or of to in on for with is are was were be been being "
    "what which who whom how when where why does do did can could should "
    "would will shall may might must have has had having it its this that "
    "these those as at by from into about over under more most other some "
    "such no nor not only own same so than too very".split()
)
_TOKEN = re.compile(r"[a-z0-9][a-z0-9\-]{1,}")


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def _tfidf_vectors(docs: list[list[str]]) -> list[dict[str, float]]:
    n = len(docs)
    df: Counter = Counter()
    for doc in docs:
        df.update(set(doc))
    vectors = []
    for doc in docs:
        tf = Counter(doc)
        vec = {
            term: (1 + math.log(count))
            * (math.log((n + 1) / (df[term] + 1)) + 1.0)
            for term, count in tf.items()
        }
        vectors.append(vec)
    return vectors


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(w * b.get(t, 0.0) for t, w in a.items())
    na = math.sqrt(sum(w * w for w in a.values()))
    nb = math.sqrt(sum(w * w for w in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def rank_sources(sources: list[Source], queries: list[str]) -> list[Source]:
    """Score each source by max TF-IDF cosine vs any query (question +
    sub-questions), set relevance_score (0-100), return sorted desc.
    Stable for equal scores (original order preserved)."""
    if not sources:
        return sources
    docs = [tokenize(f"{s.title} {s.title} {s.content}") for s in sources]
    query_docs = [tokenize(q) for q in queries if q.strip()]
    if not query_docs:
        return sources
    vectors = _tfidf_vectors(docs + query_docs)
    doc_vecs, query_vecs = vectors[: len(docs)], vectors[len(docs):]
    q_embs=[embed(q) for q in queries if q.strip()]
    for source, vec in zip(sources, doc_vecs):
        tfidf = max(_cosine(vec, qv) for qv in query_vecs)
        emb = max(0.0, max(emb_cosine(embed(f"{source.title} {source.content}"), qe) for qe in q_embs))
        source.semantic_score = round(emb * 100, 1)
        # Hybrid retrieval: sparse TF-IDF (exact terms) + dense embedding
        source.relevance_score = round((0.55*tfidf + 0.45*emb) * 100, 1)
    return sorted(sources, key=lambda s: -s.relevance_score)
