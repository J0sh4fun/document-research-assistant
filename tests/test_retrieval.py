import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


@unittest.skipUnless(all(importlib.util.find_spec(pkg) for pkg in ("faiss", "sentence_transformers")),
                     "requires retrieval dependencies")
class ReloadTest(unittest.TestCase):
    def test_expanded_ranking_reserves_distinct_requirements_before_dense_fill(self):
        from rag_project.retrieval import select_aspect_hits

        a, b, c = [({"id": x, "url": f"page#{x}"}, 0.8) for x in "abc"]
        duplicate_a = (dict(a[0], id="another-part"), 0.99)
        self.assertEqual(select_aspect_hits([c, duplicate_a], [[a], [duplicate_a], [b]]), [a, b, c])

    def test_session_reuses_encoder_and_hybrid_index_for_each_question(self):
        import numpy as np
        from rag_project.retrieval import BM25Index, RetrievalSession

        class Index:
            d = 2

            def search(self, query, limit):
                return np.array([[0.9]]), np.array([[0]])

        rows = [dict(id="copy2", module="shutil", name="shutil.copy2",
                     signature="copy2(src, dst)", source_text="Copy file metadata.")]
        data = ({"model": "fixture", "revision": "one"}, rows, Index())
        with patch("rag_project.retrieval.load_index", return_value=data) as load, \
                patch("rag_project.retrieval.load_encoder") as encoder, \
                patch("rag_project.retrieval.BM25Index", wraps=BM25Index) as bm25, \
                patch("rag_project.retrieval.encode", return_value=np.array([[1, 0]])) as encode:
            session = RetrievalSession(Path("index"), "hybrid")
            session.rank("copy2")
            session.rank("shutil.copy2")
        load.assert_called_once()
        encoder.assert_called_once()
        bm25.assert_called_once()
        self.assertEqual(encode.call_count, 2)

    def test_rrf_counts_both_ranks_and_keeps_distinct_chunks_at_one_anchor(self):
        from rag_project.retrieval import RRF_K, fuse_rankings

        a = dict(id="a", url="shutil.html#shutil.copy2")
        b = dict(id="b", url=a["url"])
        c = dict(id="c", url="os.html#os.utime")
        fused = fuse_rankings([(b, 0.92), (a, 0.81)], [(dict(a), 14.0), (c, 12.0)])
        self.assertEqual([row["id"] for row, _ in fused], ["a", "b", "c"])
        self.assertAlmostEqual(fused[0][1], 1 / (RRF_K + 2) + 1 / (RRF_K + 1))

    def test_bm25_finds_an_api_name_and_vietnamese_without_matches_uses_dense(self):
        from rag_project.retrieval import bm25_rank, lexical_tokens, rank_hybrid

        rows = [
            dict(id="copyfile", module="shutil", name="shutil.copyfile",
                 signature="copyfile(src, dst)", source_text="Copy the contents of a file."),
            dict(id="copy2", module="shutil", name="shutil.copy2",
                 signature="copy2(src, dst)", source_text="Copy and preserve file metadata."),
            dict(id="pathcopy", module="pathlib", name="pathlib.Path.copy",
                 signature=None, source_text="Copy a file or directory."),
        ]
        self.assertEqual(list(lexical_tokens("shutil.copy2()")), ["shutil.copy2", "shutil", "copy2"])
        self.assertEqual(bm25_rank(rows, "shutil.copy2")[0][0]["id"], "copy2")
        self.assertEqual(bm25_rank(rows, "copy2")[0][0]["id"], "copy2")
        dense = [(rows[0], 0.87), (rows[2], 0.81), (rows[1], 0.8)]
        with patch("rag_project.retrieval.load_index", return_value=({}, rows, object())), \
                patch("rag_project.retrieval.dense_rank", return_value=dense):
            ranking = rank_hybrid(Path("index"), "Làm sao chép tệp và giữ thời điểm sửa đổi?")
        self.assertEqual(ranking.bm25, [])
        self.assertEqual(ranking.fused, dense)

    def test_rrf_uses_only_thirty_hits_per_branch(self):
        from rag_project.retrieval import HYBRID_LIMIT, fuse_rankings

        dense = [({"id": f"d{i}"}, 1) for i in range(HYBRID_LIMIT + 1)]
        bm25 = [({"id": f"b{i}"}, 1) for i in range(HYBRID_LIMIT + 1)]
        ranking = fuse_rankings(dense, bm25)
        self.assertEqual({row["id"] for row, _ in ranking},
                         {row["id"] for row, _ in dense[:-1] + bm25[:-1]})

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
