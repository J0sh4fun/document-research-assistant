"""Run the Python Docs ask pipeline and prepare an independent grading sheet."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import partial
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
from random import SystemRandom
from textwrap import indent
from time import perf_counter
from urllib.parse import unquote, urldefrag


DEV = Path(__file__).with_name("dev.jsonl")
STATUS = {
    "answerable": "answered",
    "ambiguous": "needs_clarification",
    "out_of_scope": "insufficient_information",
}


def load_questions(path):
    raw = path.read_bytes()
    cases = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("The question set must contain unique question IDs")
    for case in cases:
        if (case["expected_status"] not in STATUS or case["language"] not in {"vi", "en"}
                or not case["question"].strip() or not case["intent_group"].strip()):
            raise ValueError(f"Invalid question record: {case['id']}")
        if case["expected_status"] == "answerable":
            options = case["grading"]["evidence_any_of"]
            if not options or any(not route["all_of"] for route in options):
                raise ValueError(f"No gold source route for {case['id']}")
    return cases, sha256(raw).hexdigest()


def recall_at(hits, alternatives, k):
    """Take the best fraction of distinct gold sources covered by the first k chunks."""
    retrieved = set()
    for row, _ in hits[:k]:
        url = urldefrag(row["url"])
        if url.fragment:
            retrieved.add((url.url, unquote(url.fragment)))
    routes = [{(source["page"], source["anchor"]) for source in route["all_of"]} for route in alternatives]
    return max(len(retrieved & route) / len(route) for route in routes)


def verify_answer(reply, hits, expected_status):
    """Verify projected citation fields independently of the generation pipeline."""
    status = reply.get("status")
    claims = reply.get("claims", [])
    sources = {f"S{i}": row for i, (row, _) in enumerate(hits, 1)}
    errors = []
    if (status == "answered") != bool(claims):
        errors.append("answered status must have claims and other statuses must have none")
    for number, claim in enumerate(claims, 1):
        source_id = claim.get("source_id")
        row = sources.get(source_id)
        if not row:
            errors.append(f"claim {number}: unknown source ID")
            continue
        if row["id"] != claim.get("chunk_id") or row["url"] != claim.get("url"):
            errors.append(f"claim {number}: chunk ID or URL does not match source")
        prefix, _, suffix = claim.get("evidence_id", "").partition(".")
        if prefix != source_id or not suffix.isdecimal() or int(suffix) < 1:
            errors.append(f"claim {number}: evidence ID does not belong to source")
        start, end = claim.get("start"), claim.get("end")
        quote = claim.get("quote")
        text = row["source_text"]
        if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text)
                or not isinstance(quote, str) or not quote.strip() or text[start:end] != quote):
            errors.append(f"claim {number}: quote does not match source offsets")
    return {"status_ok": status == expected_status, "citations_ok": not errors if claims or errors else None,
            "citation_errors": errors}


def ranked_rows(hits, include_text=False):
    return [
        dict(rank=rank, chunk_id=row["id"], url=row["url"], name=row["name"], score=score,
             **({"text": row["source_text"]} if include_text else {}))
        for rank, (row, score) in enumerate(hits, 1)
    ]


def evaluate_case(case, ask):
    started = perf_counter()
    stage = "retrieval"
    hits = []
    trace = {}
    answer = None
    error = None
    checks = None
    elapsed = dict(retrieval=None, answer=None, verification=None)

    def retrieved(context, rankings):
        nonlocal hits, trace, stage, before
        hits, trace = context, rankings
        elapsed["retrieval"] = perf_counter() - before
        stage = "answer"
        before = perf_counter()

    try:
        before = perf_counter()
        answer = ask(case["question"], on_retrieved=retrieved)
        elapsed[stage] = perf_counter() - before
        stage = "verification"
        before = perf_counter()
        checks = verify_answer(answer, hits, STATUS[case["expected_status"]])
        elapsed[stage] = perf_counter() - before
    except Exception as exc:
        # A failed question should not discard the remaining measurements.
        elapsed[stage] = perf_counter() - before
        error = dict(stage=stage, type=type(exc).__name__, detail=str(exc))
        if step := getattr(exc, "step", None):
            error["step"] = step
    options = case["grading"].get("evidence_any_of")
    recall = {f"at_{k}": recall_at(hits, options, k) for k in (1, 3)} if options else None
    elapsed["total"] = perf_counter() - started
    return dict(case=case, expected_status=STATUS[case["expected_status"]], answer=answer,
                retrieved=ranked_rows(hits, include_text=True),
                rankings={label: ranked_rows(rows) for label, rows in trace.items()},
                recall=recall, checks=checks, error=error, seconds=elapsed)


def latency(values):
    ordered = sorted(value for value in values if value is not None)
    if not ordered:
        return dict(count=0, p50=None, p95=None)
    return dict(count=len(ordered), p50=ordered[ceil(0.50 * len(ordered)) - 1],
                p95=ordered[ceil(0.95 * len(ordered)) - 1])


def summarize(records):
    groups = {"all": records, **{lang: [r for r in records if r["case"]["language"] == lang] for lang in ("vi", "en")}}
    by_language = {}
    intents = defaultdict(list)
    for record in records:
        intents[record["case"]["intent_group"]].append(record)
    pairs = [group for group in intents.values() if len(group) == 2
             and {record["case"]["language"] for record in group} == {"vi", "en"}
             and all(record["recall"] is not None for record in group)]
    for lang, rows in groups.items():
        scored = [r["recall"] for r in rows if r["recall"] is not None]
        summary = dict(questions=len(rows), answerable=len(scored),
                       status_ok=sum(bool(r["checks"] and r["checks"]["status_ok"]) for r in rows),
                       invalid_citations=sum(bool(r["checks"] and r["checks"]["citation_errors"]) for r in rows),
                       execution_errors=sum(r["error"] is not None for r in rows))
        for k in (1, 3):
            values = [score[f"at_{k}"] for score in scored]
            summary[f"recall_at_{k}"] = sum(values) / len(values) if values else None
            summary[f"complete_at_{k}"] = values.count(1)
        by_language[lang] = summary
    return dict(
        by_language=by_language,
        bilingual_pairs=dict(total=len(pairs), complete_at_3=sum(
            all(record["recall"]["at_3"] == 1 for record in group) for group in pairs)),
        errors_by_stage_and_type=dict(Counter(
            "/".join(filter(None, (r["error"]["stage"], r["error"].get("step"), r["error"]["type"])))
            for r in records if r["error"])),
        latency_s={stage: latency([r["seconds"][stage] for r in records])
                   for stage in ("retrieval", "answer", "verification", "total")},
        direct_api_cost=dict(currency="USD", amount=0, backend="local Ollama"),
    )


def write_manual_sheet(path, records):
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write("# Phiếu chấm thủ công\n\n"
                     "Mỗi tiêu chí chấm đạt, một phần, không đạt hoặc không áp dụng. "
                     "Với câu cần làm rõ hoặc ngoài phạm vi, chấm theo tiêu chí tương ứng. "
                     "Đánh dấu hiệu lực bằng chứng là không áp dụng cho phản hồi không đưa ra khẳng định.\n")
        for row in sorted(records, key=lambda record: record["review_id"]):
            case, reply = row["case"], row["answer"]
            grading = case["grading"]
            stream.write(f"\n## {row['review_id']}\n\n{case['question']}\n\n"
                         f"Ngôn ngữ mong đợi `{case['language']}`. Trạng thái mong đợi `{row['expected_status']}`.\n\n")
            if "required_points" in grading:
                for point in grading["required_points"]:
                    stream.write(f"- {point}\n")
                for route in grading["evidence_any_of"]:
                    links = ", ".join(f"{ref['page']}#{ref['anchor']}" for ref in route["all_of"])
                    stream.write(f"- Phương án nguồn chuẩn cần đủ các mục sau. {links}\n")
            else:
                stream.write(grading.get("clarify") or grading["scope_reason"])
            stream.write("\n\n**Phản hồi**\n\n")
            if reply:
                stream.write(f"`{reply['status']}`\n\n")
                if reply["message"]:
                    stream.write(indent(reply["message"], "    ") + "\n\n")
                for claim in reply["claims"]:
                    claim_block = f"{claim['answer']}\n{claim['quote']}\n{claim['url']}"
                    stream.write(indent(claim_block, "    ") + "\n\n")
            else:
                stream.write("Lỗi thực thi, không có phản hồi để chấm.\n\n")
            stream.write("- Độ đúng\n- Độ đủ\n- Ngôn ngữ\n- Lời trích chứng minh ý trả lời\n- Ghi chú\n")


def format_summary(summary):
    def formatted(value):
        return "—" if value is None else f"{value:.3f}"

    rows = [
        "# Tổng hợp đánh giá\n",
        "| Nhóm | Số câu | Có đáp án | Recall@1 | Recall@3 | Đủ nguồn @1 | Đủ nguồn @3 | Đúng trạng thái | Lỗi thực thi | Lỗi xác minh nguồn |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for lang, row in summary["by_language"].items():
        rows.append(f"| {lang} | {row['questions']} | {row['answerable']} | {formatted(row['recall_at_1'])} "
                    f"| {formatted(row['recall_at_3'])} | {row['complete_at_1']} | {row['complete_at_3']} "
                    f"| {row['status_ok']} | {row['execution_errors']} | {row['invalid_citations']} |")
    pairs = summary["bilingual_pairs"]
    rows += ["", f"Cặp song ngữ có đủ nguồn trong top 3 ở cả hai câu **{pairs['complete_at_3']}/{pairs['total']}**.",
             f"Khởi động **{summary['startup_s']['total']:.3f} giây**. Phí API trực tiếp **0 USD**.", "",
             "| Bước sau khởi động | Số mẫu | p50 (giây) | p95 (giây) |", "|---|---:|---:|---:|"]
    for stage, row in summary["latency_s"].items():
        rows.append(f"| {stage} | {row['count']} | {formatted(row['p50'])} | {formatted(row['p95'])} |")
    if summary["errors_by_stage_and_type"]:
        rows += ["", "## Lỗi thực thi", ""]
        rows.extend(f"- `{key}` ({count})" for key, count in summary["errors_by_stage_and_type"].items())
    return "\n".join(rows) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("--questions", type=Path, default=DEV, help="Question JSONL, defaults to dev")
    parser.add_argument("--output", type=Path, required=True, help="New run output directory")
    parser.add_argument("--retriever", choices=("dense", "hybrid"), default="dense")
    parser.add_argument("--rerank", action="store_true")
    parser.add_argument("--strict-evidence", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.rerank and args.retriever != "dense":
        parser.error("--rerank requires --retriever dense")
    if args.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
    cases, questions_hash = load_questions(args.questions)
    review_order = list(cases)
    SystemRandom().shuffle(review_order)
    review_ids = {case["id"]: f"Q{rank:03d}" for rank, case in enumerate(review_order, 1)}

    start = perf_counter()
    from rag_project.answer import warm_answer_model
    from rag_project.ask import ask
    from rag_project.retrieval import (BM25_B, BM25_K1, CANDIDATE_LIMIT, CONTEXT_LIMIT, HYBRID_LIMIT,
                                       RRF_K, RetrievalSession, encode)

    session = RetrievalSession(args.index, args.retriever, reranked=args.rerank)
    encode(session.encoder, ["query: warmup"])
    retrieval_ready = perf_counter()
    answer_model = warm_answer_model()
    ask_question = partial(ask, session, strict_evidence=args.strict_evidence)
    answer_ready = perf_counter()
    startup = dict(encoder_and_index=retrieval_ready - start, answer_model=answer_ready - retrieval_ready,
                   total=answer_ready - start)
    metadata = dict(
        started_at=datetime.now(timezone.utc).isoformat(), corpus=session.metadata,
        index=str(args.index.resolve()), questions=str(args.questions.resolve()), questions_sha256=questions_hash,
        answer_model=answer_model, retriever=args.retriever, rerank=args.rerank, offline=args.offline,
        strict_evidence=args.strict_evidence,
        context_limit=CONTEXT_LIMIT, definition_candidates=CANDIDATE_LIMIT,
        hybrid_candidates_per_branch=HYBRID_LIMIT, rrf_k=RRF_K, bm25_k1=BM25_K1, bm25_b=BM25_B,
    )
    args.output.mkdir(parents=True, exist_ok=False)
    records = []
    with (args.output / "results.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
        for number, case in enumerate(cases, 1):
            record = evaluate_case(case, ask_question)
            record["review_id"] = review_ids[case["id"]]
            records.append(record)
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            status = record["error"]["type"] if record["error"] else record["answer"]["status"]
            print(f"{number:02d}/{len(cases)} {case['id']} {status} ({record['seconds']['total']:.2f} s)", flush=True)
    summary = summarize(records)
    summary.update(metadata=metadata, startup_s=startup)
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    table = format_summary(summary)
    (args.output / "summary.md").write_text(table, encoding="utf-8")
    write_manual_sheet(args.output / "manual-grading.md", records)
    print(f"\n{table}\n{args.output.resolve()}")


if __name__ == "__main__":
    main()
