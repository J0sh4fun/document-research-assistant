from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
import sys
import unittest
from unittest.mock import patch

if not find_spec("pydantic"):
    raise unittest.SkipTest("requires the Python Docs answer dependencies")

from rag_project.answer import CitationError, OllamaError, answer_language, generate, missing_preference, respond, split_evidence
from rag_project.cli import main


HITS = [({"id": "chunk-1", "name": "os.getcwd", "signature": "os.getcwd()",
          "source_text": "Return a string representing the current working directory.",
          "url": "https://docs.python.org/3.14/library/os.html#os.getcwd"}, 0.8)]


def chosen(*refs):
    return dict(evidence_ids=list(refs), clarification_options=[])


class AnswerTest(unittest.TestCase):
    def setUp(self):
        scorer = patch("rag_project.answer.evidence_scores", side_effect=lambda q, units: dict.fromkeys(units, 1))
        scorer.start()
        self.addCleanup(scorer.stop)

    def test_language(self):
        for question, override, expected in [
            ("How do I use os.getcwd()?", None, "en"),
            ("Xóa file?", None, "vi"),
            ("Lấy thư mục hiện tại thế nào?", None, "vi"),
            ("Which encoding handles 'tiếng Việt'?", None, "en"),
            ("What does this return?", "vi", "vi"),
            ("Làm sao đọc tệp?", "en", "en"),
            ("`os.getcwd()`", None, "vi"),
            ("os.getcwd", "en", "en"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(answer_language(question, override), expected)

    def test_wrong_passage_or_unselected_id(self):
        for ref in ("S4.1", "S1.4"):
            row = dict(HITS[0][0], source_text="One. Two. Three. Four.")
            with self.subTest(ref=ref), patch("rag_project.answer.generate", return_value=chosen(ref)):
                with self.assertRaises(CitationError):
                    respond("os.getcwd", [(row, 1)])

    def test_exact_offsets_and_code(self):
        text = "First sentence. Another sentence.\n\n>>> x = (\n...     5)\n>>> print(x)\n5"
        units = [text[a:b] for a, b in split_evidence(text)]
        self.assertEqual(units, ["First sentence.", "Another sentence.", text[text.index(">>>"):]])

    def test_verified_claim_uses_local_metadata(self):
        verdict = dict(reason="The excerpt says it returns a string.", decision="complete")
        with patch("rag_project.answer.generate", side_effect=[chosen("S1.1"), {"answer": "os.getcwd() returns text."}, verdict]):
            result = respond("os.getcwd", HITS)
        claim = result["claims"][0]
        row = HITS[0][0]
        self.assertEqual(claim["url"], row["url"])
        self.assertEqual(claim["chunk_id"], row["id"])
        self.assertEqual(claim["quote"], row["source_text"][claim["start"]:claim["end"]])

    def test_model_cannot_supply_its_own_quote(self):
        proposal = {"answer": "a claim", "quote": "Fabricated quote."}
        with patch("rag_project.answer.generate", side_effect=[chosen("S1.1"), proposal]):
            with self.assertRaises(OllamaError):
                respond("os.getcwd", HITS)

    def test_filter_individual_claims_and_abstain_if_none_survive(self):
        other = dict(HITS[0][0], name="os.listdir", source_text="Return a list of names.")
        bad = dict(reason="The excerpt describes listing names.", decision="unsupported")
        good = dict(reason="The excerpt describes the return value.", decision="partial")
        for first, status, count in [(good, "answered", 1), (bad, "insufficient_information", 0)]:
            responses = [chosen("S1.1", "S2.1"), {"answer": "Use os.getcwd()."}, first,
                         {"answer": "Use os.listdir() to change directories."}, bad]
            with patch("rag_project.answer.generate", side_effect=responses):
                result = respond("What returns the current directory?", HITS + [(other, 0.7)])
                self.assertEqual((result["status"], len(result["claims"])), (status, count))

    def test_ollama_failures_are_execution_errors(self):
        with patch("rag_project.answer.urlopen", side_effect=ConnectionRefusedError()):
            with self.assertRaises(OllamaError):
                generate({}, "", {})
        with patch("rag_project.answer.urlopen", return_value=StringIO('{"message":{"content":"bad"}}')):
            with self.assertRaises(OllamaError):
                generate({}, "", {})

    def test_all_three_passages_required_before_abstaining(self):
        reply = chosen()
        with patch("rag_project.answer.generate", return_value=reply) as call:
            self.assertEqual(respond("os.getcwd", HITS * 4)["status"], "insufficient_information")
            self.assertEqual(set(call.call_args_list[0].args[2]["excerpts"]), {"S1.1", "S2.1", "S3.1"})
            call.assert_called_once()

    def test_temporary_storage_choice_changes_with_user_detail(self):
        row = dict(HITS[0][0], name="tempfile.TemporaryDirectory", signature="TemporaryDirectory()",
                   url="https://docs.python.org/3.14/library/tempfile.html#tempfile.TemporaryDirectory",
                   source_text="This class securely creates a temporary directory.")
        hits = [(row, 0.8)]
        for vague, specific, lang in [
            ("I need temporary storage. What should I create?", "I need a temporary directory.", "en"),
            ("Tôi cần chỗ tạm. Dùng gì?", "Tôi cần chỗ tạm là một thư mục chứa nhiều tệp.", "vi"),
        ]:
            with self.subTest(language=lang):
                verdict = dict(reason="The API creates a temporary directory.", decision="complete")
                with patch("rag_project.answer.generate", side_effect=[
                    chosen("S1.1"), {"answer": "tempfile.TemporaryDirectory()"}, verdict
                ]) as call:
                    self.assertEqual(respond(vague, hits)["status"], "needs_clarification")
                    call.assert_not_called()
                    clarified = respond(specific, hits)
                    self.assertEqual(clarified["status"], "answered")
                    self.assertEqual(clarified["claims"][0]["quote"], row["source_text"])

    def test_version_history_is_not_candidate_for_runtime_behavior(self):
        row = dict(HITS[0][0], source_text="Changed in version 3.10: Added the dir_fd parameter.\n\n"
                                           "Return an iterator without storing all matches.")
        with patch("rag_project.answer.generate", side_effect=[chosen(), {"answer": ""}]) as call:
            respond("How can I iterate over matches?", [(row, 1)])
        self.assertEqual(set(call.call_args_list[0].args[2]["excerpts"]), {"S1.2"})

    def test_exact_directory_definition_keeps_the_documented_api_name(self):
        cases = [
            ("I need a temporary directory for multiple files.", "tempfile.TemporaryDirectory", "class",
             "This class securely creates a temporary directory."),
            ("Làm sao lấy thư mục làm việc hiện tại dưới dạng đối tượng Path?", "pathlib.Path.cwd", "method",
             "Return a new path object representing the current directory."),
        ]
        for question, api, kind, definition in cases:
            row = dict(HITS[0][0], name=api, kind=kind, source_text=definition)
            with self.subTest(api=api), patch("rag_project.answer.generate") as generate_reply:
                result = respond(question, [(row, 0.8)])
                generate_reply.assert_not_called()
                self.assertEqual(result["status"], "answered")
                self.assertIn(f"{api}()", result["claims"][0]["answer"])
                self.assertEqual(result["claims"][0]["quote"], definition)

    def test_module_function_request_excludes_implementation_overview(self):
        overview = dict(HITS[0][0], name="glob overview", kind="section",
                        source_text="This is implemented with os.scandir() and fnmatch.fnmatch().")
        function = dict(HITS[0][0], name="glob.iglob", kind="function",
                        source_text="Return an iterator over matches.")
        with patch("rag_project.answer.generate", side_effect=[chosen(), {"answer": ""}]) as call:
            respond("Which glob function yields matches lazily?", [(overview, 1), (function, 0.8)])
        self.assertEqual(set(call.call_args_list[0].args[2]["excerpts"]), {"S2.1"})

        function["source_text"] = "Return an iterator over matches without actually storing them all simultaneously."
        with patch("rag_project.answer.generate") as call:
            reply = respond("Which glob function yields matches lazily without storing them?", [(function, 1)])
        call.assert_not_called()
        self.assertEqual(reply["claims"][0]["quote"], function["source_text"])

    def test_clarify_only_unspecified_formatting_goal(self):
        passages = [{"name": "--indent", "text": "Mutually exclusive options for whitespace control."}]
        question = "Which setting changes JSON formatting?"
        self.assertIn("indentation", missing_preference(question, passages, "en"))
        self.assertEqual(missing_preference(question, [], "en"), "")
        self.assertEqual(missing_preference("Which setting changes JSON formatting to two spaces?", passages, "en"), "")

    def test_link_choice_respects_specified_target_and_language(self):
        passages = [{"text": "follow_symlinks controls whether the target is copied."}]
        general = "Which follow_symlinks value should I use to copy this link"
        self.assertIn("nội dung", missing_preference(general + "?", passages, "vi"))
        self.assertEqual(missing_preference(general + "'s target?", passages, "vi"), "")

    @unittest.skipUnless(find_spec("faiss") and find_spec("sentence_transformers"), "requires retrieval dependencies")
    def test_cli_errors_are_distinct_from_abstention(self):
        argv = ["rag-project", "ask", "unused-index", "How do I use this?"]
        with patch.object(sys, "argv", argv), patch("rag_project.retrieval.search_index", return_value=HITS):
            for failure, code, label in [(OllamaError("connection refused"), 3, "ollama_error"),
                                         (CitationError("unknown source"), 4, "citation_error")]:
                with patch("rag_project.answer.generate", side_effect=failure), redirect_stderr(StringIO()) as err:
                    with self.assertRaises(SystemExit) as caught:
                        main()
                    self.assertEqual(caught.exception.code, code)
                    self.assertEqual(json.loads(err.getvalue())["error"], label)
            with patch("rag_project.answer.generate", return_value=chosen()), redirect_stdout(StringIO()) as out:
                main()
            self.assertEqual(json.loads(out.getvalue())["status"], "insufficient_information")

    @unittest.skipUnless(find_spec("faiss") and find_spec("sentence_transformers"), "requires retrieval dependencies")
    def test_cli_hybrid_sends_three_passages_and_keeps_json_stdout(self):
        from rag_project.retrieval import HybridRanking

        hits = [(dict(HITS[0][0], id=f"chunk-{i}"), 1 / i) for i in range(1, 5)]
        ranking = HybridRanking(dense=hits, bm25=hits[::-1], fused=hits)
        argv = ["rag-project", "ask", "unused-index", "os.getcwd", "--retriever", "hybrid", "--show-ranks"]
        with patch.object(sys, "argv", argv), \
                patch("rag_project.retrieval.rank_hybrid", return_value=ranking), \
                patch("rag_project.answer.respond", return_value={"status": "answered"}) as answer, \
                redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            main()
        self.assertEqual(answer.call_args.args[1], hits[:3])
        self.assertEqual(json.loads(out.getvalue()), {"status": "answered"})
        self.assertIn("bm25: 4 passages", err.getvalue())
        self.assertIn("rrf: 4 passages", err.getvalue())
