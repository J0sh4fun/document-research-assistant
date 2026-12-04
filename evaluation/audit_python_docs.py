"""Check a completed index against the archived HTML and the pinned E5 tokenizer."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipFile

from bs4 import BeautifulSoup
import numpy as np
from transformers import AutoTokenizer

from rag_project.python_docs.chunk import E5_LIMIT, MODEL, REVISION
from rag_project.python_docs.snapshot import MODULES
from rag_project.retrieval import digest, load_index, read_rows


def check(condition, message):
    if not condition:
        raise ValueError(message)


def audit(manifest, build):
    source = json.loads(manifest.read_text(encoding="utf-8"))
    version = source["python_version"]
    meta, chunks, index = load_index(build)
    check((meta["model"], meta["revision"]) == (MODEL, REVISION), "Unexpected model")
    check(set(source["modules"]) == set(MODULES), "Unexpected module inventory")
    archive = manifest.parent / source["archive"]
    check(digest(archive) == source["sha256"] == meta["archive_sha256"], "Archive hash mismatch")
    check(meta["python_version"] == version and meta["snapshot"] == manifest.parent.name, "Wrong snapshot")
    ids = {}
    with ZipFile(archive) as bundle:
        for module, path in source["modules"].items():
            raw = (manifest.parent / path).read_bytes()
            members = [n for n in bundle.namelist() if n == path or n.endswith("/" + path)]
            check(len(members) == 1 and bundle.read(members[0]) == raw, path)
            page = BeautifulSoup(raw, "html.parser")
            ids[module] = Counter(t["id"] for t in page.find_all(id=True))
    items = read_rows(build / "items.jsonl")
    by_url = {row["url"]: row for row in items}
    check(len(by_url) == len(items), "Duplicate item URL")
    series = ".".join(version.split(".")[:2])
    for row in items:
        module, anchor = row["module"], row["anchor"]
        url = f"https://docs.python.org/{series}/library/{module}.html#{quote(anchor)}"
        check(row["url"] == url and ids[module][anchor] == 1 and row["python_version"] == version, url)
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION, local_files_only=True)
    ends, parts = Counter(), Counter()
    seen = set()
    longest = 0
    for row in chunks:
        key = row["url"]
        item = by_url[key]
        check(all(row[k] == item[k] for k in ("anchor", "name", "kind", "signature", "module", "python_version")), key)
        parts[key] += 1
        check(row["part"] == parts[key] and row["id"] not in seen, row["id"])
        seen.add(row["id"])
        start, end = row["source_start"], row["source_end"]
        text = row["source_text"]
        check(start == ends[key] and end == start + len(text) and text.strip()
              and text == item["content"][start:end], row["id"])
        ends[key] = end
        header = f"passage: {item['module']} | {item['name']}\n"
        if item["signature"]:
            header += item["signature"] + "\n"
        embedding = row["embedding_text"]
        check(embedding == header + text and sha256(embedding.encode()).hexdigest() == row["sha256"], row["id"])
        tokens = len(tokenizer.encode(embedding, truncation=False, add_special_tokens=True))
        check(tokens == row["token_count"] and tokens <= E5_LIMIT, row["id"])
        longest = max(longest, tokens)
    check(all(url in parts and ends[url] == len(item["content"]) for url, item in by_url.items()), "Incomplete items")
    check(np.allclose(np.linalg.norm(index.reconstruct_n(0, index.ntotal), axis=1), 1), "Vector norms")
    item_counts = Counter(r["module"] for r in items)
    chunk_counts = Counter(r["module"] for r in chunks)
    for module in sorted(MODULES):
        check(item_counts[module] > 0, module)
        print(module, item_counts[module], chunk_counts[module])
    print(f"OK: {len(items)} items, {len(chunks)} chunks, {index.ntotal} x {index.d} vectors, max {longest} tokens")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("build", type=Path)
    args = parser.parse_args()
    audit(args.manifest, args.build)
