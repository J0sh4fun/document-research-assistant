"""Audit the frozen Python Docs splits offline against the week-one snapshot."""
from collections import Counter, defaultdict
from hashlib import file_digest
import json
from pathlib import Path
from zipfile import ZipFile

from rag_project.python_docs.extract import page_records
from rag_project.python_docs.snapshot import MODULES


HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE.parent / "data/python-docs/snapshots/3.14.10-20261203T160505294906Z"
ARCHIVE_HASH = "9dc1b0a1fd22a6cb3a8434d9af94d249f88126a722666d247f5b8baf7738793e"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def snapshot_sources():
    archive = SNAPSHOT / "source.zip"
    require(digest(archive) == ARCHIVE_HASH, "Wrong snapshot archive")
    sources = {}
    with ZipFile(archive) as bundle:
        for module in MODULES:
            member = f"library/{module}.html"
            matches = [name for name in bundle.namelist() if name == member or name.endswith("/" + member)]
            local = SNAPSHOT / member
            require(len(matches) == 1 and bundle.read(matches[0]) == local.read_bytes(), member)
            for record in page_records(local, module, "3.14.10"):
                page, anchor = record["url"].split("#")
                sources[page, anchor] = module
    return sources


def validate(split, sources, ids, questions):
    rows = [json.loads(line) for line in (HERE / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]
    counts = Counter()
    groups = defaultdict(list)
    modules = set()
    for row in rows:
        key, lang, status = row["id"], row["language"], row["expected_status"]
        question = " ".join(row["question"].casefold().split())
        require(key and key not in ids and question and question not in questions, f"Duplicate/empty ID or question: {key}")
        ids.add(key)
        questions.add(question)
        require(row["intent_group"].strip(), f"Missing intent: {key}")
        groups[row["intent_group"]].append(row)
        counts[lang, status] += 1
        grade = row["grading"]
        if status == "answerable":
            require(grade["required_points"] and all(p.strip() for p in grade["required_points"]), key)
            require(grade["evidence_any_of"], key)
            for route in grade["evidence_any_of"]:
                require(route["all_of"], key)
                for ref in route["all_of"]:
                    pair = ref["page"], ref["anchor"]
                    require(pair in sources, f"{key}: unknown HTML reference {pair}")
                    modules.add(sources[pair])
        else:
            field = {"ambiguous": "clarify", "out_of_scope": "scope_reason"}[status]
            require(grade[field].strip(), key)
    expected = {"answerable": 12, "ambiguous": 4, "out_of_scope": 4}
    require(counts == {(lang, s): n for lang in ("vi", "en") for s, n in expected.items()}, split)
    require(modules == set(MODULES), f"{split}: module coverage")
    require(Counter(map(len, groups.values())) == {1: 20, 2: 10}, f"{split}: group sizes")
    for intent, variants in groups.items():
        if len(variants) == 2:
            a, b = variants
            require(a["language"] != b["language"] and a["expected_status"] == b["expected_status"]
                    and a["grading"] == b["grading"], intent)
    return set(groups)


if __name__ == "__main__":
    sources = snapshot_sources()
    ids, questions = set(), set()
    dev = validate("dev", sources, ids, questions)
    test = validate("test", sources, ids, questions)
    require(not dev & test, f"Shared intents: {dev & test}")
    for name in ("dev.jsonl", "test.jsonl"):
        print(f"{digest(HERE / name)}  {name}")
