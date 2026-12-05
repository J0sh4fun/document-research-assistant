"""Compare E5 and reranked evidence coverage on Python Docs dev questions."""
import argparse
from collections import Counter
from pathlib import Path

from rag_project.retrieval import CANDIDATE_LIMIT, CONTEXT_LIMIT, RetrievalSession, read_rows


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
    parser.add_argument("--expand-query", action="store_true",
                        help="Try short English requirements as additional E5 queries using local Ollama")
    parser.add_argument("--case", action="append", help="Restrict the dev probe to these case IDs")
    args = parser.parse_args()
    session = RetrievalSession(args.index, reranked=True)
    if args.expand_query:
        from rag_project.answer import rewrite_searches

    totals = Counter()
    results = Counter()
    for case in read_rows(DEV):
        if case["expected_status"] != "answerable":
            continue
        if args.case and case["id"] not in args.case:
            continue
        lang = case["language"]
        totals[lang] += 1
        question = case["question"]
        evidence = case["grading"]["evidence_any_of"]
        selected, trace = session.rank(question)
        candidates = trace["dense"]
        baseline = covers(candidates[:CONTEXT_LIMIT], evidence)
        candidate_hit = covers(candidates, evidence)
        final_hit = covers(selected, evidence)
        for name, hit in (("e5", baseline), ("candidates", candidate_hit), ("rerank", final_hit)):
            results[lang, name] += hit
        if baseline != final_hit or not candidate_hit:
            print(f"{case['id']} {lang}  E5@3={int(baseline)}  E5@50={int(candidate_hit)}  rerank@3={int(final_hit)}")
        if args.expand_query:
            rewrites = rewrite_searches(question)
            expanded, expanded_trace = session.rank_expanded(question, rewrites)
            union = [hit for branch in expanded_trace.values() for hit in branch]
            union_hit = covers(union, evidence)
            expanded_hit = covers(expanded, evidence)
            results[lang, "expanded_candidates"] += union_hit
            results[lang, "expanded_top3"] += expanded_hit
            print(f"{case['id']}  expanded candidates={int(union_hit)}  expanded@3={int(expanded_hit)}  "
                  f"queries={rewrites!r}  final={[row['name'] for row, _ in expanded]!r}", flush=True)
    for lang, total in sorted(totals.items()):
        print(f"{lang} ({total}): " + ", ".join(
            f"{label} {results[lang, metric]}/{total}"
            for metric, label in (("e5", "E5@3"), ("candidates", f"E5@{CANDIDATE_LIMIT}"), ("rerank", "rerank@3"))
        ))
        if args.expand_query:
            print(f"  Expanded candidates {results[lang, 'expanded_candidates']}/{total}, "
                  f"expanded@3 {results[lang, 'expanded_top3']}/{total}")


if __name__ == "__main__":
    main()
