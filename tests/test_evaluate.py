from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.evaluate import evaluate_case, latency, load_questions, summarize, verify_answer, write_manual_sheet


PAGE_A = "https://docs.python.org/3.14/library/io.html"
PAGE_B = "https://docs.python.org/3.14/library/csv.html"
PAGE_C = "https://docs.python.org/3.14/library/json.html"
OPTIONS = [
    {"all_of": [{"page": PAGE_A, "anchor": "examples"}, {"page": PAGE_B, "anchor": "examples"}]},
    {"all_of": [{"page": PAGE_C, "anchor": "alternative"}]},
]


def hit(key, page, anchor):
    return (dict(id=key, name=anchor, url=f"{page}#{anchor}", source_text="Exact evidence."), 0.9)


A = hit("a", PAGE_A, "examples")
A_REPEAT = hit("a2", PAGE_A, "examples")
B = hit("b", PAGE_B, "examples")
C = hit("c", PAGE_C, "alternative")


def run_case(key, lang, hits, status="answerable", group="pair", error=False):
    case = dict(id=key, language=lang, intent_group=group, question=key, expected_status=status,
                grading={"evidence_any_of": OPTIONS, "required_points": ["Expected."]}
                if status == "answerable" else {"scope_reason": "Missing corpus scope."})

    def rank(_):
        if error:
            raise RuntimeError("retrieval failed")
        return hits, {"dense": hits}

    def answer(_, hits):
        if status != "answerable":
            return dict(status="insufficient_information", message="Missing.", claims=[])
        row = hits[0][0]
        claim = dict(source_id="S1", chunk_id=row["id"], url=row["url"], evidence_id="S1.1",
                     quote="Exact evidence.", start=0, end=15, answer="Answer.")
        return dict(status="answered", message="", claims=[claim])

    return evaluate_case(case, rank, answer, 3)


class EvaluationTest(unittest.TestCase):
    def test_hand_calculated_fixture(self):
        # VI needs two distinct sources at the same anchor name; the duplicate only
        # consumes one top-three slot. EN obtains the alternative at rank 1.
        records = [
            run_case("f-vi", "vi", [A, A_REPEAT, B]),
            run_case("f-en", "en", [C]),
            run_case("f-error", "vi", [], group="independent", error=True),
            run_case("f-scope", "en", [B], status="out_of_scope", group="outside"),
        ]
        summary = summarize(records)
        self.assertEqual(records[0]["recall"], {"at_1": 0.5, "at_3": 1.0})
        self.assertEqual(summary["by_language"]["vi"]["recall_at_3"], 0.5)
        self.assertEqual(summary["by_language"]["en"]["recall_at_1"], 1.0)
        self.assertEqual(summary["by_language"]["all"]["recall_at_1"], 0.5)
        self.assertAlmostEqual(summary["by_language"]["all"]["recall_at_3"], 2 / 3)
        self.assertEqual(summary["bilingual_pairs"], {"total": 1, "complete_at_3": 1})
        self.assertEqual(summary["errors_by_stage_and_type"], {"retrieval/RuntimeError": 1})
        self.assertEqual(summary["by_language"]["all"]["status_ok"], 3)
        self.assertIs(records[0]["checks"]["citations_ok"], True)
        self.assertIsNone(records[3]["checks"]["citations_ok"])
        self.assertEqual(latency([1, 2, None, 3, 4]), {"count": 4, "p50": 2, "p95": 4})

    def test_bad_quote_and_source_are_reported(self):
        result = run_case("f-vi", "vi", [A, A_REPEAT, B])
        reply = result["answer"]
        reply["claims"][0]["quote"] = "Paraphrased."
        self.assertIn("quote does not match", verify_answer(reply, [A], "answered")["citation_errors"][0])
        reply["claims"][0]["source_id"] = "S4"
        self.assertIn("unknown source ID", verify_answer(reply, [A], "answered")["citation_errors"][0])

    def test_manual_sheet_uses_review_ids_and_gold_criteria(self):
        record = run_case("f-vi", "vi", [A, A_REPEAT, B])
        record["review_id"] = "Q007"
        with TemporaryDirectory() as temp:
            sheet = Path(temp) / "manual.md"
            write_manual_sheet(sheet, [record])
            text = sheet.read_text(encoding="utf-8")
        self.assertIn("Q007", text)
        self.assertIn(PAGE_B, text)
        self.assertIn("Exact evidence.", text)
        self.assertNotIn("dense", text)
