import json
from importlib.util import find_spec
from pathlib import Path
import unittest
from unittest.mock import patch

if not all(find_spec(pkg) for pkg in ("faiss", "sentence_transformers", "pydantic")):
    raise unittest.SkipTest("requires the Python Docs retrieval and answer dependencies")

import faiss
import numpy as np

from rag_project.ask import ask
from rag_project.python_docs.chunk import MODEL, REVISION
from rag_project.retrieval import RetrievalSession, load_encoder


class AskTest(unittest.TestCase):
    def test_dense_questions_share_resources_and_use_original_language_for_retrieval(self):
        question_vi = "Làm sao đọc một dòng?"
        question_en = "How do I read a line?"
        quote = "Read one line from the stream."
        rows = [dict(id=f"chunk-{i}", name=f"io.stream{i}", signature=None,
                     url=f"io.html#stream{i}", source_text=quote) for i in range(4)]
        index = faiss.IndexFlatIP(2)
        index.add(np.array([[1, 0], [0.8, 0.6], [0, 1], [-1, 0]], dtype=np.float32))
        data = (dict(model=MODEL, revision=REVISION), rows, index)
        load_encoder.cache_clear()
        self.addCleanup(load_encoder.cache_clear)
        replies = [
            {"evidence_ids": ["S1.1"], "clarification_options": []},
            {"answer": "Đọc một dòng từ luồng."},
            {"reason": "The excerpt says one line.", "decision": "complete"},
            {"evidence_ids": [], "clarification_options": ["read text", "read bytes"]},
            {"evidence_ids": [], "clarification_options": []},
        ]
        with patch("rag_project.retrieval.load_index", return_value=data) as load, \
                patch("rag_project.retrieval.SentenceTransformer") as constructor, \
                patch("rag_project.answer.ollama_request", side_effect=[
                    {"message": {"content": json.dumps(reply)}} for reply in replies
                ]) as chat:
            encoder = constructor.return_value
            encoder.encode.side_effect = lambda texts, **kwargs: np.tile([1, 0], (len(texts), 1))
            session = RetrievalSession(Path("index"))
            answered = ask(session, question_vi)
            clarified = ask(session, question_en)
            insufficient = ask(session, question_vi, language="en")

        load.assert_called_once_with(Path("index"))
        constructor.assert_called_once_with(MODEL, revision=REVISION)
        queries = [c.args[0] for c in encoder.encode.call_args_list if len(c.args[0]) == 1]
        self.assertEqual(queries, [["query: " + q] for q in (question_vi, question_en, question_vi)])
        self.assertEqual((answered["status"], answered["language"]), ("answered", "vi"))
        claim, = answered["claims"]
        self.assertEqual((claim["chunk_id"], claim["quote"]), ("chunk-0", quote))
        self.assertEqual((clarified["status"], clarified["language"]), ("needs_clarification", "en"))
        self.assertEqual(clarified["message"], "Do you want read text or read bytes?")
        self.assertEqual((insufficient["status"], insufficient["language"]), ("insufficient_information", "en"))
        self.assertEqual(insufficient["claims"], [])
        first_prompt = json.loads(chat.call_args_list[0].args[1]["messages"][1]["content"])
        self.assertEqual(list(first_prompt["excerpts"]), ["S1.1", "S2.1", "S3.1"])
        self.assertIn("English", chat.call_args.args[1]["messages"][0]["content"])
