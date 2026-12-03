"""Chạy bộ câu thử qua cùng hàm truy xuất và trả lời dùng trong CLI."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "retrieval"))
import ask


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8-sig"))
    observations = []
    for case in cases:
        question = case["question"]
        print(f"{case['id']}. {question}", flush=True)
        rows = ask.retrieve(question, ask.DEFAULT_CORPUS)
        sources = {f"S{i}": row for i, (row, _) in enumerate(rows, 1)}
        observation = {"id": case["id"], "top3": [r["id"] for r, _ in rows]}
        try:
            reply = ask.respond(question, sources)
            observation["reply"] = reply.model_dump()
            if not reply.claims:
                observation["follow_up"] = ask.follow_up(question, sources)
            observation["citations"] = [ask.citation(sources[c.source_id]) for c in reply.claims]
        except (ValueError, KeyError, OSError) as exc:
            observation["error"] = str(exc)
        observations.append(observation)
    args.output.write_text(json.dumps(observations, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
