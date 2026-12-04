import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


@unittest.skipUnless(all(importlib.util.find_spec(pkg) for pkg in ("faiss", "sentence_transformers")),
                     "requires retrieval dependencies")
class ReloadTest(unittest.TestCase):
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
