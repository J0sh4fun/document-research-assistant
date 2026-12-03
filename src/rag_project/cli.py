"""Command-line entry point for the Python Docs corpus."""
import argparse
from pathlib import Path

from .python_docs.snapshot import collect


def main():
    parser = argparse.ArgumentParser(prog="rag-project")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("snapshot", help="Download and validate the Python Docs snapshot")
    parser.parse_args()
    print(collect(Path("data/python-docs/snapshots")).resolve())


if __name__ == "__main__":
    main()
