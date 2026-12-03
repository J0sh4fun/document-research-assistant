"""Collect the official English Python 3.14 HTML documentation."""
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
from uuid import uuid4
from urllib.parse import urljoin
from urllib.request import urlopen
from zipfile import ZipFile


DOWNLOAD = "https://docs.python.org/3.14/download.html"
MODULES = ("pathlib", "os", "shutil", "tempfile", "glob", "io", "csv", "json")
VERSION = r"(3\.14\.\d+(?:(?:a|b|rc)\d+)?)"


class Page(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.title = ""
        self.in_title = False
        self.language = None
        self.links = set()
        self.module_ids = set()
        self.feed(raw.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.language = attrs.get("lang")
        elif tag == "title":
            self.in_title = True
        elif tag == "a" and attrs.get("href"):
            self.links.add(attrs["href"])
        if attrs.get("id", "").startswith("module-"):
            self.module_ids.add(attrs["id"])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data

    def version(self):
        match = re.search(r"Python " + VERSION + r" documentation$", self.title.strip())
        if not match or self.language != "en":
            raise ValueError(f"Unexpected documentation: {self.title!r} ({self.language})")
        return match[1]


def validate(archive, expected_version):
    pages = {}
    with ZipFile(archive) as bundle:
        bad = bundle.testzip()
        if bad:
            raise ValueError(f"Corrupt ZIP member: {bad}")
        names = bundle.namelist()
        for module in MODULES:
            matches = [name for name in names if re.fullmatch(
                rf"(?:[^/]+/)?library/{module}\.html", name)]
            if len(matches) != 1:
                raise ValueError(f"Expected one library page for {module}, found {matches}")
            path = matches[0]
            page = Page(bundle.read(path))
            version = page.version()
            if (version != expected_version or f"module-{module}" not in page.module_ids
                    or not page.title.startswith(f"{module} — ")):
                raise ValueError(f"Unexpected page for {module}: {page.title!r}")
            pages[module] = path
    return version, pages


def collect(snapshots):
    with urlopen(DOWNLOAD, timeout=60) as response:
        listing = Page(response.read())
    urls = {urljoin(DOWNLOAD, link) for link in listing.links}
    packages = [url for url in urls if re.fullmatch(
        r"https://docs\.python\.org/3\.14/archives/python-3\.14(?:\.\d+)?-docs-html\.zip", url)]
    if len(packages) != 1:
        raise ValueError(f"Expected one official HTML ZIP, found {packages}")

    snapshots.mkdir(parents=True, exist_ok=True)
    # Let published files inherit the source directory's Windows permissions.
    temp = snapshots / f".download-{uuid4().hex}"
    temp.mkdir()
    try:
        archive = temp / "source.zip"
        with urlopen(packages[0], timeout=120) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        return publish(temp, listing.version(), packages[0], datetime.now(timezone.utc))
    finally:
        if temp.exists():
            shutil.rmtree(temp)


def publish(staging, expected_version, source_url, downloaded_at):
    archive = staging / "source.zip"
    version, members = validate(archive, expected_version)
    with archive.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    (staging / "library").mkdir()
    pages = {}
    with ZipFile(archive) as bundle:
        for module, member in members.items():
            pages[module] = f"library/{module}.html"
            (staging / pages[module]).write_bytes(bundle.read(member))
    manifest = dict(python_version=version, source_url=source_url,
                    downloaded_at=downloaded_at.isoformat(), sha256=digest,
                    archive=archive.name, modules=pages)
    (staging / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    stamp = downloaded_at.strftime("%Y%m%dT%H%M%S%fZ")
    destination = staging.parent / f"{version}-{stamp}"
    staging.rename(destination)
    return destination / "manifest.json"
