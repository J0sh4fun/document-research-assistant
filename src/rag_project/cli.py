"""Command-line entry point for the Python Docs corpus."""
import argparse
import json
from pathlib import Path
import sys

from .python_docs.snapshot import collect


def print_rank_trace(label, hits):
    print(f"{label}: {len(hits)} passages", file=sys.stderr)
    for rank, (row, score) in enumerate(hits, 1):
        print(f"  {rank:2}. {score:.6f}  {row['id']}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(prog="rag-project")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("snapshot", help="Download and validate the Python Docs snapshot")
    extract_parser = commands.add_parser("extract", help="Extract anchored records from a saved snapshot")
    extract_parser.add_argument("manifest", type=Path)
    extract_parser.add_argument("--output", type=Path, help="Default: items.jsonl beside the manifest")
    chunk_parser = commands.add_parser("chunk", help="Split extracted items into token-limited E5 passages")
    chunk_parser.add_argument("items", type=Path)
    chunk_parser.add_argument("--output", type=Path, required=True)
    build = commands.add_parser("build-index", help="Build a FAISS index from a saved HTML snapshot")
    build.add_argument("manifest", type=Path)
    build.add_argument("--output", required=True, type=Path, help="New index directory")
    search = commands.add_parser("search", help="Print the top three English source passages")
    search.add_argument("index", type=Path)
    search.add_argument("question")
    ask = commands.add_parser("ask", help="Answer from the top three English passages using local Ollama")
    ask.add_argument("index", type=Path)
    ask.add_argument("question")
    ask.add_argument("--language", choices=("vi", "en"), help="Override the answer language")
    search.add_argument("--rank-of", metavar="NAME", help="Report the first matching API in the selected ranking")
    for command in (search, ask):
        command.add_argument("--retriever", choices=("dense", "hybrid"), default="dense",
                             help="Use E5/FAISS alone or fuse E5 with BM25")
        command.add_argument("--show-ranks", action="store_true", help="Print branch rankings to stderr")
        command.add_argument("--rerank", action="store_true", help="Apply definition-based reranking to dense retrieval")
    for command in (build, search, ask):
        command.add_argument("--offline", action="store_true", help="Use only locally cached model files")
    args = parser.parse_args()
    if args.command == "snapshot":
        print(collect(Path("data/python-docs/snapshots")).resolve())
    elif args.command == "extract":
        from .python_docs.extract import extract

        output = args.output or args.manifest.with_name("items.jsonl")
        counts = extract(args.manifest, output)
        for module, count in counts.items():
            print(f"{module}: {count}")
        print(f"{sum(counts.values())} records -> {output.resolve()}")
    elif args.command == "chunk":
        from .python_docs.chunk import chunk_file

        counts, longest, limit = chunk_file(args.items, args.output)
        for module, count in sorted(counts.items()):
            print(f"{module}: {count}")
        print(f"{sum(counts.values())} chunks, max {longest}/{limit} tokens, 0 over limit")
        print(args.output.resolve())
    else:
        if args.offline:
            import os
            os.environ["HF_HUB_OFFLINE"] = "1"
        from .retrieval import build_index, search_index

        if args.command == "build-index":
            meta = build_index(args.manifest, args.output)
            print(f"{meta['count']} passages, {meta['dimension']} dimensions -> {args.output.resolve()}")
            return

        if not args.question.strip():
            parser.error("Supply a non-empty question")
        if args.rerank and args.retriever == "hybrid":
            parser.error("--rerank requires --retriever dense")
        from .retrieval import CANDIDATE_LIMIT, CONTEXT_LIMIT, HYBRID_LIMIT, rank_hybrid, rerank

        rank_of = getattr(args, "rank_of", None)
        if args.retriever == "hybrid":
            ranking = rank_hybrid(args.index, args.question)
            hits = ranking.fused
            if args.show_ranks:
                print_rank_trace("dense", ranking.dense)
                print_rank_trace("bm25", ranking.bm25)
                label = "rrf" if ranking.bm25 else "dense fallback"
                print_rank_trace(label, hits)
        elif args.rerank:
            candidates = search_index(args.index, args.question, limit=CANDIDATE_LIMIT)
            hits = rerank(args.question, candidates, limit=CANDIDATE_LIMIT)
            if args.show_ranks:
                print_rank_trace("dense", candidates)
                print_rank_trace("reranked", hits)
        else:
            limit = HYBRID_LIMIT if args.show_ranks else CONTEXT_LIMIT
            hits = search_index(args.index, args.question, full=bool(rank_of), limit=limit)
            if args.show_ranks:
                print_rank_trace("dense", hits if rank_of else hits[:HYBRID_LIMIT])

        if args.command == "ask":
            from .answer import CitationError, OllamaError, respond

            try:
                result = respond(args.question, hits[:CONTEXT_LIMIT], args.language)
            except (OllamaError, CitationError) as exc:
                citation = isinstance(exc, CitationError)
                print(json.dumps({"error": "citation_error" if citation else "ollama_error",
                                  "detail": str(exc)}), file=sys.stderr)
                raise SystemExit(4 if citation else 3) from exc
            utf8_output = (sys.stdout.encoding or "").lower() in {"utf-8", "utf8"}
            print(json.dumps(result, ensure_ascii=not utf8_output))
        else:
            for rank, (row, score) in enumerate(hits[:CONTEXT_LIMIT], 1):
                print(f"{rank}. {score:.6f}  {row['name']}  (part {row['part']})")
                print(row["source_text"])
                print(row["url"], end="\n\n")
            if rank_of:
                rank = next((i for i, (row, _) in enumerate(hits, 1) if row["name"] == rank_of), None)
                print(f"{rank_of}: {rank or 'not found'} / {len(hits)}")


if __name__ == "__main__":
    main()
