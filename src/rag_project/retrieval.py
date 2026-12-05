"""Search a shared Python Docs corpus with E5/FAISS and optional BM25."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import file_digest
import json
from math import log1p
import re
import shutil
from uuid import uuid4

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from .python_docs.chunk import MODEL, REVISION, chunk_file
from .python_docs.definitions import TEMP_DIRECTORY_DEFINITION, TEMP_CLEANUP_DEFINITION, MANUAL_CLEANUP, requested_definitions
from .python_docs.extract import extract


CANDIDATE_LIMIT = 50
CONTEXT_LIMIT = 3
HYBRID_LIMIT = 30
RRF_K = 60
BM25_K1 = 1.5
BM25_B = 0.75
WORD = re.compile(r"\w+(?:\.\w+)*")

Hit = tuple[dict, float]


@dataclass
class HybridRanking:
    dense: list[Hit]
    bm25: list[Hit]
    fused: list[Hit]


class RetrievalSession:
    """Keep the verified index, encoder and optional lexical index for a run."""

    def __init__(self, directory, retriever="dense", *, reranked=False):
        if retriever not in {"dense", "hybrid"} or (reranked and retriever != "dense"):
            raise ValueError("Definition reranking requires dense retrieval")
        self.index_data = load_index(directory)
        self.metadata, rows, _ = self.index_data
        self.encoder = load_encoder(self.metadata["model"], self.metadata["revision"])
        self.retriever = retriever
        self.reranked = reranked
        self.lexical = BM25Index(rows) if retriever == "hybrid" else None

    def rank(self, question, *, full=False, trace=False):
        if self.lexical is not None:
            ranking = hybrid_rank(self.index_data, question, self.lexical, self.encoder)
            label = "rrf" if ranking.bm25 else "dense fallback"
            return ranking.fused, {"dense": ranking.dense, "bm25": ranking.bm25, label: ranking.fused}
        if self.reranked:
            candidates = dense_rank(self.index_data, question, CANDIDATE_LIMIT, encoder=self.encoder)
            hits = rerank(question, candidates, limit=CANDIDATE_LIMIT)
            return hits, {"dense": candidates, "reranked": hits}
        limit = HYBRID_LIMIT if trace else CONTEXT_LIMIT
        hits = dense_rank(self.index_data, question, limit, full=full, encoder=self.encoder)
        return hits, {"dense": hits}

    def rank_expanded(self, question, requirements):
        """Reserve a context slot for each independent requirement when possible."""
        original = dense_rank(self.index_data, question, CANDIDATE_LIMIT, encoder=self.encoder)
        queries = list(dict.fromkeys(req.strip() for req in requirements
                                    if req.strip() and req.strip().casefold() != question.strip().casefold()))
        aspects = [dense_rank(self.index_data, req, CANDIDATE_LIMIT, encoder=self.encoder)
                   for req in queries[:4]]
        trace = {"dense": original, **{f"requirement_{i}": hits for i, hits in enumerate(aspects, 1)}}
        return select_aspect_hits(rerank(question, original, CANDIDATE_LIMIT), aspects), trace


def select_aspect_hits(original, aspects):
    # Reserve one hit per query, while allowing the same passage to serve several
    # requirements without consuming another context slot.
    hits = {}
    for ranking in aspects:
        if ranking:
            row, score = ranking[0]
            hits.setdefault(row["url"], (row, score))
    for row, score in original:
        if len(hits) >= CONTEXT_LIMIT:
            break
        hits.setdefault(row["url"], (row, score))
    return list(hits.values())[:CONTEXT_LIMIT]


@lru_cache(maxsize=1)
def load_encoder(name, revision):
    return SentenceTransformer(name, revision=revision)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def encode(model, texts):
    vectors = model.encode(texts, normalize_embeddings=True, batch_size=8,
                           convert_to_numpy=True, show_progress_bar=False)
    vectors = np.ascontiguousarray(vectors, dtype=np.float32)
    if vectors.ndim != 2 or len(vectors) != len(texts) or not np.allclose(np.linalg.norm(vectors, axis=1), 1):
        raise ValueError("Expected one normalized vector per input")
    return vectors


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def load_index(directory):
    meta = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    chunks, binary = directory / "chunks.jsonl", directory / "index.faiss"
    if digest(chunks) != meta["chunks_sha256"] or digest(binary) != meta["index_sha256"]:
        raise ValueError("FAISS index or ordered passages differ from build metadata")
    rows = read_rows(chunks)
    index = faiss.read_index(str(binary))
    if not (0 < len(rows) == index.ntotal == meta["count"] and index.d == meta["dimension"]
            and index.metric_type == faiss.METRIC_INNER_PRODUCT):
        raise ValueError("Index shape or metric differs from corpus metadata")
    return meta, rows, index


def build_index(manifest, output):
    if output.exists():
        raise FileExistsError(f"Choose a new build directory: {output}")
    source = json.loads(manifest.read_text(encoding="utf-8"))
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.parent / f".build-{uuid4().hex}"
    staging.mkdir()
    try:
        items, chunks = staging / "items.jsonl", staging / "chunks.jsonl"
        extract(manifest, items)
        chunk_file(items, chunks)
        rows = read_rows(chunks)
        model = SentenceTransformer(MODEL, revision=REVISION)
        vectors = encode(model, [row["embedding_text"] for row in rows])
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        binary = staging / "index.faiss"
        faiss.write_index(index, str(binary))
        meta = dict(corpus="python-docs", snapshot=manifest.parent.name,
                    python_version=source["python_version"], archive_sha256=source["sha256"],
                    model=MODEL, revision=REVISION, count=len(rows), dimension=index.d,
                    chunks_sha256=digest(chunks), index_sha256=digest(binary))
        (staging / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        load_index(staging)
        staging.rename(output)
        return meta
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def search_index(directory, question, full=False, *, limit=CONTEXT_LIMIT):
    return dense_rank(load_index(directory), question, limit, full=full)


def dense_rank(index_data, question, limit, *, full=False, encoder=None):
    if not question.strip():
        raise ValueError("Supply a non-empty question")
    if limit < 1:
        raise ValueError("Candidate limit must be positive")
    meta, rows, index = index_data
    model = encoder if encoder is not None else load_encoder(meta["model"], meta["revision"])
    query = encode(model, ["query: " + question.strip()])
    if query.shape[1] != index.d:
        raise ValueError("Query dimension differs from the index")
    scores, positions = index.search(query, len(rows) if full else min(limit, len(rows)))
    return [(rows[pos], float(score)) for pos, score in zip(positions[0], scores[0])]


def lexical_tokens(text):
    """Keep lowercase words, dotted identifiers and their individual components."""
    for word in WORD.findall(text.casefold()):
        yield word
        if "." in word:
            yield from word.split(".")


class BM25Index:
    def __init__(self, rows):
        fields = ("module", "name", "signature", "source_text")
        self.rows = rows
        self.counts = [Counter(lexical_tokens(" ".join(row[field] or "" for field in fields))) for row in rows]
        lengths = [sum(counts.values()) for counts in self.counts]
        average = (sum(lengths) / len(rows) if rows else 0) or 1
        self.norms = [BM25_K1 * (1 - BM25_B + BM25_B * length / average) for length in lengths]
        frequency = Counter(term for counts in self.counts for term in counts)
        self.weights = {term: log1p((len(rows) - df + 0.5) / (df + 0.5)) for term, df in frequency.items()}

    def rank(self, question, limit=HYBRID_LIMIT):
        terms = set(lexical_tokens(question)) & self.weights.keys()
        if not terms:
            return []
        scores = []
        for row, norm, counts in zip(self.rows, self.norms, self.counts):
            score = sum(self.weights[term] * count * (BM25_K1 + 1) / (count + norm)
                        for term, count in counts.items() if term in terms)
            if score:
                scores.append((row, score))
        return sorted(scores, key=lambda hit: hit[1], reverse=True)[:limit]


def bm25_rank(rows, question, limit=HYBRID_LIMIT):
    return BM25Index(rows).rank(question, limit)


def fuse_rankings(dense, bm25):
    """Add reciprocal-rank contributions by chunk ID. Ties favor dense order."""
    if not bm25:
        return list(dense[:HYBRID_LIMIT])
    scores = Counter()
    rows = {}
    for branch in (dense, bm25):
        seen = set()
        for rank, (row, _) in enumerate(branch[:HYBRID_LIMIT], 1):
            key = row["id"]
            if key in seen:
                continue
            seen.add(key)
            scores[key] += 1 / (RRF_K + rank)
            rows.setdefault(key, row)
    return [(rows[key], score) for key, score in scores.most_common()]


def rank_hybrid(directory, question):
    data = load_index(directory)
    return hybrid_rank(data, question, BM25Index(data[1]))


def hybrid_rank(data, question, lexical, encoder=None):
    if len({row["id"] for row in lexical.rows}) != len(lexical.rows):
        raise ValueError("Hybrid retrieval requires unique chunk IDs")
    dense = dense_rank(data, question, HYBRID_LIMIT, encoder=encoder)
    bm25 = lexical.rank(question)
    return HybridRanking(dense=dense, bm25=bm25, fused=fuse_rankings(dense, bm25))


def rerank(question, candidates, limit=CONTEXT_LIMIT):
    """Prefer API definitions satisfying an explicit request, then preserve E5 order."""
    definitions = requested_definitions(question)
    prefer_managed_directory = TEMP_DIRECTORY_DEFINITION in definitions and not MANUAL_CLEANUP.search(question)
    named = set(re.findall(r"\b[a-zA-Z_]\w*(?:\.\w+)+", question)) if definitions else set()

    def match_count(row):
        if row["kind"] not in {"function", "method", "class"}:
            return 0
        if row["name"] in named or row["name"].split(".", 1)[-1] in named:
            return 3
        opening = " ".join(row["source_text"].split("\n\n", 1)[0].split())
        if not any(pattern.search(opening) for pattern in definitions):
            return 0
        return 2 if prefer_managed_directory and TEMP_CLEANUP_DEFINITION.search(opening) else 1

    ranked = sorted(candidates, key=lambda hit: match_count(hit[0]), reverse=True)
    selected = {}
    for row, score in ranked:
        selected.setdefault(row["url"], (row, score))
        if len(selected) == limit:
            break
    return list(selected.values())


def retrieve_for_answer(directory, question):
    candidates = search_index(directory, question, limit=CANDIDATE_LIMIT)
    return rerank(question, candidates)
