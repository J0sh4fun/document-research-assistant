"""Build E5 passages from exact, contiguous slices of extracted source text."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
# max_seq_length in this revision's sentence_bert_config.json
E5_LIMIT = 512


def split_source(source, prefix, count, limit):
    start = 0
    while start < len(source):
        rest = source[start:]
        if count(prefix + rest) <= limit:
            yield start, rest
            return

        # Find a fitting character boundary without decoding or normalizing the source.
        low, high = 0, len(rest)
        while low + 1 < high:
            mid = (low + high) // 2
            if count(prefix + rest[:mid]) <= limit:
                low = mid
            else:
                high = mid
        if not low:
            raise ValueError("Embedding header leaves no room for source text")

        end = low
        for separator in ("\n\n", "\n", " "):
            cut = rest.rfind(separator, 0, low) + len(separator)
            if cut >= len(separator) and rest[:cut].strip() and count(prefix + rest[:cut]) <= limit:
                end = cut
                break
        yield start, rest[:end]
        start += end


def passages(item, count, limit):
    prefix = f"passage: {item['module']} | {item['name']}\n"
    if item["signature"]:
        prefix += item["signature"] + "\n"
    source = item["content"]
    if not source or not item["url"].partition("#")[2]:
        raise ValueError(f"Missing anchored source for {item['name']}")
    metadata = {k: item[k] for k in ("module", "kind", "name", "signature", "anchor", "url", "python_version")}
    for index, (start, part) in enumerate(split_source(source, prefix, count, limit), 1):
        text = prefix + part
        length = count(text)
        if length > limit:
            raise ValueError(f"Passage exceeds {limit} tokens: {item['url']}")
        yield dict(metadata, id=f"{item['python_version']}:{item['url']}:{index}",
                   part=index, source_start=start, source_end=start + len(part), source_text=part,
                   embedding_text=text, sha256=sha256(text.encode("utf-8")).hexdigest(),
                   token_count=length)


def chunk_file(items, output):
    from transformers import AutoTokenizer

    if items.resolve() == output.resolve():
        raise ValueError("Output would overwrite source items")
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    limit = min(tokenizer.model_max_length, E5_LIMIT)

    def count(text):
        return len(tokenizer.encode(text, add_special_tokens=True, truncation=False, verbose=False))

    counts = Counter()
    longest = 0
    seen = set()
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=output.parent, delete=False)
    pending = Path(temp.name)
    try:
        with temp, items.open(encoding="utf-8") as stream:
            for line in stream:
                for row in passages(json.loads(line), count, limit):
                    if row["id"] in seen:
                        raise ValueError(f"Duplicate passage {row['id']}")
                    seen.add(row["id"])
                    temp.write(json.dumps(row, ensure_ascii=False) + "\n")
                    counts[row["module"]] += 1
                    longest = max(longest, row["token_count"])
        if not counts:
            raise ValueError("Empty input corpus")
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)
    return counts, longest, limit
