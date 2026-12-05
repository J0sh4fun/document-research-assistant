"""Compare E5 and reranked evidence coverage on Python Docs dev questions."""
import argparse
from collections import Counter
from pathlib import Path

from rag_project.retrieval import CANDIDATE_LIMIT, CONTEXT_LIMIT, read_rows, rerank, search_index


DEV = Path(__file__).with_name("dev.jsonl")


def covers(hits, alternatives):
    urls = {row["url"] for row, _ in hits}
    return any(
        all(f"{source['page']}#{source['anchor']}" in urls for source in route["all_of"])
        for route in alternatives
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    args = parser.parse_args()
    totals = Counter()
    results = Counter()
    for case in read_rows(DEV):
        if case["expected_status"] != "answerable":
            continue
        lang = case["language"]
        totals[lang] += 1
        question = case["question"]
        evidence = case["grading"]["evidence_any_of"]
        candidates = search_index(args.index, question, limit=CANDIDATE_LIMIT)
        selected = rerank(question, candidates)
        baseline = covers(candidates[:CONTEXT_LIMIT], evidence)
        candidate_hit = covers(candidates, evidence)
        final_hit = covers(selected, evidence)
        for name, hit in (("e5", baseline), ("candidates", candidate_hit), ("rerank", final_hit)):
            results[lang, name] += hit
        if baseline != final_hit or not candidate_hit:
            print(f"{case['id']} {lang}  E5@3={int(baseline)}  E5@50={int(candidate_hit)}  rerank@3={int(final_hit)}")
    for lang, total in sorted(totals.items()):
        print(f"{lang} ({total}): " + ", ".join(
            f"{label} {results[lang, metric]}/{total}"
            for metric, label in (("e5", "E5@3"), ("candidates", "E5@50"), ("rerank", "rerank@3"))
        ))


if __name__ == "__main__":
    main()
