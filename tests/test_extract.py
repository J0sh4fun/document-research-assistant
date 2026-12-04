from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rag_project.python_docs.extract import page_records


HTML = """<html lang="en"><title>Example — Python 3.14.10 documentation</title>
<main><section id="module-pathlib"><h1>Guide</h1><nav>Menu</nav><p>Guide text.</p>
<dl class="py class"><dt id="pathlib.Path">Path</dt><dd><p>Class text.</p>
<dl class="py method"><dt id="pathlib.Path.example">Path.example(x)</dt>
<dt>Path.example()</dt><dd><p>Method <em>text</em>.</p>
<pre>if x:
    do(x)
</pre></dd></dl></dd></dl></section></main></html>"""


class ExtractTest(unittest.TestCase):
    def records(self, html):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pathlib.html"
            path.write_text(html, encoding="utf-8")
            return list(page_records(path, "pathlib", "3.14.10"))

    def test_ownership_signatures_and_code(self):
        guide, cls, method = self.records(HTML)
        self.assertEqual(guide["content"], "Guide text.")
        self.assertEqual(cls["content"], "Class text.")
        self.assertEqual(method["content"], "Method text.\n\nif x:\n    do(x)")
        self.assertEqual(method["signature"], "Path.example(x)\nPath.example()")
        self.assertTrue(method["url"].endswith("/pathlib.html#pathlib.Path.example"))

    def test_option_and_labeled_paragraph_have_their_own_sources(self):
        children = ('<p id="flags">Flags for this command.</p>'
                    '<dl class="std option"><dt id="sort">--sort</dt>'
                    '<dd><p>Sort the keys.</p></dd></dl>')
        guide, _, _, flags, option = self.records(HTML.replace("</section>", children + "</section>"))
        self.assertEqual(guide["content"], "Guide text.")
        self.assertEqual((flags["anchor"], flags["content"]), ("flags", "Flags for this command."))
        self.assertEqual((option["anchor"], option["content"]), ("sort", "Sort the keys."))

    def test_duplicate_anchor(self):
        with self.assertRaisesRegex(ValueError, "duplicate anchor"):
            self.records(HTML.replace("</main>", '<i id="pathlib.Path"></i></main>'))
