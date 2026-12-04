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
    else:
        from .python_docs.chunk import chunk_file

        counts, longest, limit = chunk_file(args.items, args.output)
        for module, count in sorted(counts.items()):
            print(f"{module}: {count}")
        print(f"{sum(counts.values())} chunks, max {longest}/{limit} tokens, 0 over limit")
        print(args.output.resolve())


if __name__ == "__main__":
    main()
