import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from rag_project.python_docs import snapshot


class SnapshotTest(unittest.TestCase):
    def test_incorrect_module_preserves_previous_snapshot(self):
        fixture = Path(__file__).parent / "fixtures/python_docs/module.html"
        template = fixture.read_text(encoding="utf-8")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            listing = root / "download.html"
            listing.write_text(template.replace("</body>",
                '<a href="archives/python-3.14-docs-html.zip">ZIP</a></body>'), encoding="utf-8")
            package = root / "source.zip"

            def download(url, timeout):
                return (listing if url == snapshot.DOWNLOAD else package).open("rb")

            with patch.object(snapshot, "urlopen", download):
                for valid in (True, False):
                    with ZipFile(package, "w") as bundle:
                        for module in snapshot.MODULES:
                            label = "os" if module == "csv" and not valid else module
                            bundle.writestr(f"library/{module}.html", template.replace("MODULE", label))
                    if valid:
                        manifest = snapshot.collect(root / "snapshots")
                        original = manifest.read_bytes()
                    else:
                        with self.assertRaisesRegex(ValueError, "csv"):
                            snapshot.collect(root / "snapshots")
                self.assertEqual(list((root / "snapshots").iterdir()), [manifest.parent])
                self.assertEqual(manifest.read_bytes(), original)
                for module, path in json.loads(original)["modules"].items():
                    self.assertEqual((manifest.parent / path).read_text(encoding="utf-8"),
                                     template.replace("MODULE", module))
