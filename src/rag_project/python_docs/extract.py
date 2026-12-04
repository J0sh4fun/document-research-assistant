"""Extract anchored English documentation from a validated local snapshot."""
from collections import Counter
import json
import re
from tempfile import NamedTemporaryFile
from pathlib import Path
from urllib.parse import quote

from bs4 import BeautifulSoup, Comment, NavigableString

from .snapshot import MODULES, VERSION


HEADINGS = re.compile(r"^h[1-6]$")
BLOCKS = {"p", "div", "li", "dt", "dd", "tr", "blockquote", "caption"}
KINDS = {"function", "class", "method", "exception"}


def normalized(text):
    return " ".join(text.split())


def option_list(tag):
    return tag.name == "dl" and {"std", "option"}.issubset(tag.get("class", []))


def labeled_paragraph(tag):
    return (tag.name == "p" and tag.parent.name == "section" and tag.get("id")
            and not tag["id"].startswith("index-"))


def body(container, heading=None):
    """Render inline spans together, flushing prose at block boundaries."""
    blocks = []
    inline = []

    def flush():
        paragraph = normalized("".join(inline))
        if paragraph:
            blocks.append(paragraph)
        inline.clear()

    def visit(node):
        if isinstance(node, Comment) or node is heading:
            return
        if isinstance(node, NavigableString):
            inline.append(str(node))
            return
        if (node.name == "section" or option_list(node) or labeled_paragraph(node)
                or (node.name == "dl" and "py" in node.get("class", []))):
            return
        if node.name == "pre":
            flush()
            blocks.append(node.get_text().rstrip("\n"))
            return
        if node.name in BLOCKS or node.name == "br":
            flush()
        for child in node.children:
            visit(child)
        if node.name in {"th", "td"}:
            inline.append(" ")
        if node.name in BLOCKS:
            flush()

    for child in container.children:
        visit(child)
    flush()
    return "\n\n".join(blocks)


def entries(main):
    for tag in main.find_all(["section", "dl", "p"]):
        if tag.name == "p":
            if labeled_paragraph(tag):
                content = body(tag)
                yield tag["id"], "section", content.split(". ", 1)[0], None, content
            continue
        if option_list(tag):
            for term in tag.find_all("dt", id=True, recursive=False):
                yield (term["id"], "section", normalized(term.get_text()), None,
                       body(term.find_next_sibling("dd")))
            continue
        if tag.name == "section":
            heading = tag.find(HEADINGS, recursive=False)
            if heading and tag.get("id"):
                name = normalized(heading.get_text())
                yield tag["id"], "section", name, None, body(tag, heading) or name
            continue
        classes = tag.get("class", [])
        kind = next((value for value in classes if value in KINDS), None)
        if "py" not in classes or not kind:
            continue
        signatures = {}
        anchor = None
        for term in tag.find_all("dt", recursive=False):
            anchor = term.get("id", anchor)
            if anchor:
                signatures.setdefault(anchor, []).append(normalized(term.get_text()))
        description = tag.find("dd", recursive=False)
        if signatures and description is None:
            raise ValueError(f"Missing description for {anchor}")
        if signatures:
            content = body(description)
            for anchor, variants in signatures.items():
                yield anchor, "class" if kind == "exception" else kind, anchor, "\n".join(variants), content


def page_records(path, module, version):
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    main = soup.select_one('[role="main"], main')
    if (main is None or not main.find(id=f"module-{module}") or soup.html.get("lang") != "en"
            or not soup.title or not soup.title.get_text().endswith(f"Python {version} documentation")):
        raise ValueError(f"Unexpected module, language or version in {path}")
    ids = Counter(tag["id"] for tag in soup.find_all(id=True))
    for node in main.select("nav, [role=navigation], .headerlink, .toctree-wrapper, "
                            ".contents, script, style, .viewcode-link"):
        node.decompose()
    seen = set()
    for anchor, kind, name, signature, content in entries(main):
        if ids[anchor] != 1 or anchor in seen:
            raise ValueError(f"Missing or duplicate anchor in {path}: {anchor}")
        seen.add(anchor)
        series = ".".join(version.split(".")[:2])
        yield dict(module=module, kind=kind, name=name, signature=signature, content=content,
                   python_version=version, anchor=anchor,
                   url=f"https://docs.python.org/{series}/library/{module}.html#{quote(anchor)}")


def extract(manifest_path, output):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = manifest["python_version"]
    if set(manifest["modules"]) != set(MODULES) or not re.fullmatch(VERSION, version):
        raise ValueError("Expected a complete Python 3.14 snapshot")
    paths = {module: manifest_path.parent / manifest["modules"][module] for module in MODULES}
    inputs = [manifest_path, manifest_path.parent / manifest["archive"], *paths.values()]
    if output.resolve() in {path.resolve() for path in inputs}:
        raise ValueError("Output would overwrite a snapshot input")
    counts = Counter()
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as temp:
        pending = Path(temp.name)
    try:
        with pending.open("w", encoding="utf-8", newline="\n") as stream:
            for module in sorted(paths):
                for record in page_records(paths[module], module, version):
                    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                    counts[module] += 1
                if not counts[module]:
                    raise ValueError(f"No records for {module}")
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)
    return counts
