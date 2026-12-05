from contextlib import redirect_stderr, redirect_stdout
from functools import partial
from importlib.util import find_spec
from io import StringIO
import json
import sys
import unittest
from unittest.mock import patch

if not find_spec("pydantic"):
    raise unittest.SkipTest("requires the Python Docs answer dependencies")

from rag_project.answer import CitationError, OllamaError, answer_language, generate, missing_preference, respond as ask, split_evidence
from rag_project.cli import main


respond = partial(ask, strict_evidence=True)
HITS = [({"id": "chunk-1", "name": "os.getcwd", "signature": "os.getcwd()",
          "source_text": "Return a string representing the current working directory.",
          "url": "https://docs.python.org/3.14/library/os.html#os.getcwd"}, 0.8)]


def plan(*requirements, route="answer", missing="", choices=()):
    return dict(route=route, requirements=list(requirements), missing_detail=missing, choices=list(choices))


def draft(*items):
    return dict(claims=[dict(requirement_id=f"R{i}", evidence_id=ref, answer=answer)
                        for i, (ref, answer) in enumerate(items, 1)])


def verdicts(*items):
    return dict(verdicts=[dict(requirement_id=f"R{i}", decision=decision)
                          for i, decision in enumerate(items, 1)])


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
            with self.subTest(ref=ref), patch("rag_project.answer.generate", side_effect=[plan("current directory"), draft((ref, "Use os.getcwd()."))]):
                with self.assertRaises(CitationError):
                    respond("os.getcwd", [(row, 1)])

    def test_exact_offsets_and_code(self):
        text = "First sentence. Another sentence.\n\n>>> x = (\n...     5)\n>>> print(x)\n5"
        units = [text[a:b] for a, b in split_evidence(text)]
        self.assertEqual(units, ["First sentence.", "Another sentence.", text[text.index(">>>"):]])

    def test_verified_claim_uses_local_metadata(self):
        replies = [plan("current directory as text"), draft(("S1.1", "os.getcwd() returns text.")),
                   verdicts("supported")]
        with patch("rag_project.answer.generate", side_effect=replies):
            result = respond("os.getcwd", HITS)
        claim = result["claims"][0]
        row = HITS[0][0]
        self.assertEqual(claim["url"], row["url"])
        self.assertEqual(claim["chunk_id"], row["id"])
        self.assertEqual(claim["quote"], row["source_text"][claim["start"]:claim["end"]])

    def test_model_cannot_supply_its_own_quote(self):
        proposal = draft(("S1.1", "a claim"))
        proposal["claims"][0]["quote"] = "Fabricated quote."
        with patch("rag_project.answer.generate", side_effect=[plan("current directory"), proposal]):
            with self.assertRaises(OllamaError):
                respond("os.getcwd", HITS)

    def test_each_requirement_must_be_supported(self):
        other = dict(HITS[0][0], name="os.getcwdb", source_text="Return the current directory as bytes.")
        request = plan("API for working directory as text", "API for working directory as bytes")
        full_draft = draft(("S1.1", "Use os.getcwd()."), ("S2.1", "Use os.getcwdb()."))
        for responses, status, expected_claims in [
            ([request, full_draft, verdicts("supported", "supported")], "answered", 2),
            ([request, full_draft, verdicts("supported", "contradicted")], "insufficient_information", 0),
            ([request, full_draft, verdicts("supported", "insufficient")], "insufficient_information", 0),
            ([request, draft(("S1.1", "Use os.getcwd()."))], "insufficient_information", 0),
        ]:
            with self.subTest(status=status, responses=responses), patch("rag_project.answer.generate", side_effect=responses):
                result = respond("How do I get the current directory as text and as bytes?", HITS + [(other, 0.7)])
                self.assertEqual((result["status"], len(result["claims"])), (status, expected_claims))

    def test_fabricated_callable_is_rejected_before_verification(self):
        for statement in ("Use os.cwdbuffer().", "Use os.cwdbuffer"):
            with self.subTest(statement=statement), patch("rag_project.answer.generate", side_effect=[
                plan("working directory"), draft(("S1.1", statement))
            ]) as call:
                result = respond("What returns the current directory?", HITS)
            self.assertEqual(result["status"], "insufficient_information")
            self.assertEqual(call.call_count, 2)

    def test_planner_drops_rephrased_question_and_blocks_outside_scope(self):
        similar = plan("find current directory", route="clarify", missing="your task",
                       choices=["get the current directory", "find the current directory"])
        with patch("rag_project.answer.generate", side_effect=[similar, draft()]):
            result = respond("How do I get the current directory?", HITS)
        self.assertEqual(result["status"], "insufficient_information")
        with patch("rag_project.answer.generate", return_value=plan(route="outside")) as call:
            result = respond("Which option in numpy.load reads this file?", HITS)
        self.assertEqual(result["status"], "insufficient_information")
        call.assert_called_once()

    def test_ollama_failure_includes_the_stage(self):
        with patch("rag_project.answer.generate", side_effect=[plan("working directory"), OllamaError("budget")]):
            with self.assertRaises(OllamaError) as failure:
                respond("How do I find the current directory?", HITS)
        self.assertEqual(failure.exception.step, "draft")

    def test_ollama_failures_are_execution_errors(self):
        with patch("rag_project.answer.urlopen", side_effect=ConnectionRefusedError()):
            with self.assertRaises(OllamaError):
                generate({}, "", {})
        with patch("rag_project.answer.urlopen", return_value=StringIO('{"message":{"content":"bad"}}')):
            with self.assertRaises(OllamaError):
                generate({}, "", {})

    def test_all_three_passages_required_before_abstaining(self):
        with patch("rag_project.answer.generate", side_effect=[plan("current directory"), draft()]) as call:
            self.assertEqual(respond("os.getcwd", HITS * 4)["status"], "insufficient_information")
            self.assertEqual(set(call.call_args_list[1].args[2]["excerpts"]), {"S1.1", "S2.1", "S3.1"})
            self.assertEqual(call.call_count, 2)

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
                with patch("rag_project.answer.generate", side_effect=[
                    plan("create a temporary directory"), draft(("S1.1", "tempfile.TemporaryDirectory()")),
                    verdicts("supported")
                ]) as call:
                    self.assertEqual(respond(vague, hits)["status"], "needs_clarification")
                    call.assert_not_called()
                    clarified = respond(specific, hits)
                    self.assertEqual(clarified["status"], "answered")
                    self.assertEqual(clarified["claims"][0]["quote"], row["source_text"])

    def test_version_history_is_not_candidate_for_runtime_behavior(self):
        row = dict(HITS[0][0], source_text="Changed in version 3.10: Added the dir_fd parameter.\n\n"
                                           "Return an iterator without storing all matches.")
        with patch("rag_project.answer.generate", side_effect=[plan("find an iterator"), draft()]) as call:
            respond("How can I iterate over matches?", [(row, 1)])
        self.assertEqual(set(call.call_args_list[1].args[2]["excerpts"]), {"S1.2"})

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
        with patch("rag_project.answer.generate", side_effect=[plan("find an iterator"), draft()]) as call:
            respond("Which glob function yields matches lazily?", [(overview, 1), (function, 0.8)])
        self.assertEqual(set(call.call_args_list[1].args[2]["excerpts"]), {"S2.1"})

        function["source_text"] = "Return an iterator over matches without actually storing them all simultaneously."
        with patch("rag_project.answer.generate") as call:
            reply = respond("Which glob function yields matches lazily without storing them?", [(function, 1)])
        call.assert_not_called()
        self.assertEqual(reply["claims"][0]["quote"], function["source_text"])

    def test_clarify_only_unspecified_formatting_goal(self):
        passages = [{"name": "--indent", "text": "Mutually exclusive options for whitespace control."}]
        question = "Which setting changes JSON formatting?"
        self.assertIn("indentation", missing_preference(question, passages, "en"))
        self.assertIn("indentation", missing_preference(question, [], "en", expanded=True))
        self.assertEqual(missing_preference("Which setting changes JSON formatting to two spaces?", passages, "en"), "")

    def test_link_choice_respects_specified_target_and_language(self):
        passages = [{"text": "follow_symlinks controls whether the target is copied."}]
        general = "Which follow_symlinks value should I use to copy this link"
        self.assertIn("nội dung", missing_preference(general + "?", passages, "vi"))
        self.assertEqual(missing_preference(general + "'s target?", passages, "vi"), "")

    def test_followup_requests_the_missing_observation(self):
        for vague, concrete, language in [
            ("My CSV reads wrong. Which setting should I change?",
             "My CSV reads wrong because the delimiter is semicolon. Which setting should I change?", "en"),
            ("Tôi cần sửa đường dẫn trước khi hiển thị. Dùng gì?",
             "Tôi cần đường dẫn tuyệt đối trước khi hiển thị. Dùng gì?", "vi"),
        ]:
            with self.subTest(language=language):
                self.assertTrue(missing_preference(vague, [], language))
                self.assertFalse(missing_preference(concrete, [], language))

    @unittest.skipUnless(find_spec("faiss") and find_spec("sentence_transformers"), "requires retrieval dependencies")
    def test_cli_errors_are_distinct_from_abstention(self):
        argv = ["rag-project", "ask", "unused-index", "How do I use this?", "--strict-evidence"]
        with patch.object(sys, "argv", argv), patch("rag_project.retrieval.RetrievalSession") as session:
            session.return_value.rank.return_value = (HITS, {"dense": HITS})
            for failure, code, label in [(OllamaError("connection refused"), 3, "ollama_error"),
                                         (CitationError("unknown source"), 4, "citation_error")]:
                with patch("rag_project.answer.generate", side_effect=failure), redirect_stderr(StringIO()) as err:
                    with self.assertRaises(SystemExit) as caught:
                        main()
                    self.assertEqual(caught.exception.code, code)
                    self.assertEqual(json.loads(err.getvalue())["error"], label)
            with patch("rag_project.answer.generate", return_value=plan(route="outside")), redirect_stdout(StringIO()) as out:
                main()
            self.assertEqual(json.loads(out.getvalue())["status"], "insufficient_information")

    @unittest.skipUnless(find_spec("faiss") and find_spec("sentence_transformers"), "requires retrieval dependencies")
    def test_cli_hybrid_sends_three_passages_and_keeps_json_stdout(self):
        hits = [(dict(HITS[0][0], id=f"chunk-{i}"), 1 / i) for i in range(1, 5)]
        trace = {"dense": hits, "bm25": hits[::-1], "rrf": hits}
        argv = ["rag-project", "ask", "unused-index", "os.getcwd", "--retriever", "hybrid", "--show-ranks"]
        with patch.object(sys, "argv", argv), \
                patch("rag_project.retrieval.RetrievalSession") as session, \
                patch("rag_project.answer.respond", return_value={"status": "answered"}) as answer, \
                redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            session.return_value.rank.return_value = (hits, trace)
            main()
        self.assertEqual(answer.call_args.args[1], hits[:3])
        self.assertEqual(json.loads(out.getvalue()), {"status": "answered"})
        self.assertIn("bm25: 4 passages", err.getvalue())
        self.assertIn("rrf: 4 passages", err.getvalue())
