import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


@unittest.skipUnless(all(importlib.util.find_spec(pkg) for pkg in ("faiss", "sentence_transformers")),
                     "requires retrieval dependencies")
class ReloadTest(unittest.TestCase):
    def test_answer_rerank_promotes_matching_definition_and_groups_anchors(self):
        from rag_project.retrieval import CANDIDATE_LIMIT, retrieve_for_answer

        def hit(name, source_text, score, kind="function"):
            return (dict(name=name, source_text=source_text, kind=kind,
                         url=f"https://docs.python.org/3.14/library/tempfile.html#{name}"), score)

        candidates = [
            hit("tempfile.gettempdir", "Return the name of the directory used for temporary files.", 0.9),
            hit("tempfile.TemporaryFile", "Return a file-like object used for temporary storage.", 0.88, "class"),
            hit("tempfile.TemporaryFile", "The current position starts at zero.", 0.84, "class"),
            hit("tempfile.TemporaryDirectory", "This class securely creates a temporary directory.", 0.8, "class"),
        ]
        with patch("rag_project.retrieval.search_index", return_value=candidates) as search:
            for question in ("I need a temporary directory to hold files.", "Tôi cần một thư mục tạm để chứa nhiều tệp."):
                with self.subTest(question=question):
                    hits = retrieve_for_answer(Path("index"), question)
                    search.assert_called_with(Path("index"), question, limit=CANDIDATE_LIMIT)
                    self.assertEqual(hits, [candidates[3], candidates[0], candidates[1]])

    def test_return_type_distinguishes_path_cwd_from_other_directory_operations(self):
        from rag_project.retrieval import rerank

        hits = [
            (dict(name="os.chdir", kind="function", url="os#chdir",
                  source_text="Change the current working directory."), 0.9),
            (dict(name="os.getcwd", kind="function", url="os#getcwd",
                  source_text="Return a string representing the current directory."), 0.89),
            (dict(name="pathlib.Path.cwd", kind="method", url="pathlib#Path.cwd",
                  source_text="Return a new path object representing the current directory."), 0.8),
        ]
        question = "Làm sao lấy thư mục làm việc hiện tại dưới dạng đối tượng Path?"
        self.assertEqual(rerank(question, hits)[0], hits[2])
        self.assertEqual(rerank("How do I change the current working directory?", hits)[0], hits[0])

    def test_index_positions_and_reordered_passages(self):
        import faiss
        import numpy as np
        from rag_project.retrieval import digest, load_index

        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            binary = directory / "index.faiss"
            chunks = directory / "chunks.jsonl"
            vectors = np.eye(2, dtype=np.float32)
            index = faiss.IndexFlatIP(2)
            index.add(vectors)
            faiss.write_index(index, str(binary))
            lines = ['{"id":"first"}', '{"id":"second"}']
            chunks.write_text("\n".join(lines), encoding="utf-8")
            metadata = dict(count=2, dimension=2, chunks_sha256=digest(chunks), index_sha256=digest(binary))
            (directory / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
            _, rows, loaded = load_index(directory)
            _, positions = loaded.search(vectors[1:], 1)
            self.assertEqual(rows[positions[0, 0]]["id"], "second")
            chunks.write_text("\n".join(reversed(lines)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ordered passages"):
                load_index(directory)
