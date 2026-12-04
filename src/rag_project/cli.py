"""Command-line entry point for the Python Docs corpus."""
import argparse
from pathlib import Path

from .python_docs.snapshot import collect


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
    search.add_argument("--rank-of", metavar="NAME", help="Also report the first matching name in the full ranking")
    for command in (build, search):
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
        else:
            hits = search_index(args.index, args.question, full=bool(args.rank_of))
            for rank, (row, score) in enumerate(hits[:3], 1):
                print(f"{rank}. {score:.6f}  {row['name']}  (part {row['part']})")
                print(row["source_text"])
                print(row["url"], end="\n\n")
            if args.rank_of:
                rank = next((i for i, (row, _) in enumerate(hits, 1) if row["name"] == args.rank_of), None)
                print(f"{args.rank_of}: {rank or 'not found'} / {len(hits)}")


if __name__ == "__main__":
    main()
