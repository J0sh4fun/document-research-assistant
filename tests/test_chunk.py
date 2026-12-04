from hashlib import sha256
import unittest

from rag_project.python_docs.chunk import passages, split_source


class ChunkTest(unittest.TestCase):
    def test_paragraph_and_code_boundaries(self):
        source = "First paragraph.\n\nif x:\n    run(x)\n\nLast paragraph."
        parts = list(split_source(source, "prefix:", len, 26))
        self.assertEqual([part for _, part in parts],
                         ["First paragraph.\n\n", "if x:\n    run(x)\n\n", "Last paragraph."])

    def test_short_item_and_oversize_single_word(self):
        item = dict(module="io", name="io.open", kind="function", signature="open(path)",
                    python_version="3.14.10", anchor="io.open", url="https://docs.python.org/3.14/library/io.html#io.open")
        for source, expected_parts in [("abc", 1), ("x" * 80, 4)]:
            rows = list(passages(dict(item, content=source), len, 58))
            self.assertEqual(len(rows), expected_parts)
            self.assertEqual("".join(r["source_text"] for r in rows), source)
            for row in rows:
                text = row["embedding_text"]
                self.assertEqual(text, "passage: io | io.open\nopen(path)\n" + row["source_text"])
                self.assertEqual(row["sha256"], sha256(text.encode()).hexdigest())
                self.assertLessEqual(row["token_count"], 58)
