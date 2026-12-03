"""Build page-cited Vietnamese passages and normalized E5 embeddings."""
import json
from pathlib import Path
import re

import numpy as np
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent
MODEL = "intfloat/multilingual-e5-small"
# Selected complete articles. Page numbers are physical PDF pages, starting at 1.
SOURCES = [
    ("chuan-ctdt-17-2021.pdf", "Thông tư 17/2021/TT-BGDĐT", range(4, 7), {4, 5, 6, 7}),
    ("quy-che-tbd.pdf", "Quy chế đào tạo của Trường Đại học Thái Bình Dương", range(6, 10), {3, 7, 8}),
]


def passages(filename, title, pages, selected):
    reader = PdfReader(ROOT / "pdf" / filename)
    rows = []
    article = None
    current = None
    seen = set()
    for page_no in pages:
        lines = reader.pages[page_no - 1].extract_text().splitlines()
        for raw in lines:
            line = " ".join(raw.split())
            if not line or line.isdecimal():
                continue
            heading = re.match(r"^Điều (\d+)\.\s", line)
            if heading:
                article = int(heading[1])
                section = line
                current = None
                continue
            if article not in selected:
                continue
            clause = re.match(r"^(\d+)\.\s", line)
            if clause:
                seen.add(article)
                current = dict(id=f"{Path(filename).stem}-d{article}-k{clause[1]}",
                               document=title, file=filename, section=section,
                               clause=int(clause[1]), page_start=page_no, page_end=page_no,
                               text=line)
                rows.append(current)
            elif current is not None:
                current["text"] += " " + line
                current["page_end"] = page_no
            else:
                raise ValueError(f"Unexpected article introduction: {section}: {line}")
    if seen != selected:
        raise ValueError(f"Missing articles in {filename}: {selected - seen}")
    return rows


def main():
    rows = [row for source in SOURCES for row in passages(*source)]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate passage IDs")
    model = SentenceTransformer(MODEL)
    texts = [f"passage: {r['document']} — {r['section']}\n{r['text']}" for r in rows]
    for row, text in zip(rows, texts):
        if len(model.tokenizer.encode(text)) > model.max_seq_length:
            raise ValueError(f"Passage exceeds model token limit: {row['id']}")
    vectors = model.encode(texts, normalize_embeddings=True, batch_size=4).astype("float32")
    if vectors.shape != (len(rows), 384) or not np.allclose(np.linalg.norm(vectors, axis=1), 1):
        raise ValueError("Invalid embedding matrix")
    query = "Sinh viên đăng ký lớp môn học như thế nào?"
    query_vector = model.encode("query: " + query, normalize_embeddings=True)
    scores = vectors @ query_vector
    best = int(scores.argmax())
    # One archive keeps row metadata and vector positions together on rebuild.
    target = ROOT / "corpus.npz"
    temporary = target.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, vectors=vectors, passages=np.array(
        [json.dumps(r, ensure_ascii=False) for r in rows]), model=MODEL)
    temporary.replace(target)
    print(f"{len(rows)} passages, shape={vectors.shape}")
    print(query, rows[best]["id"], round(float(scores[best]), 3))


if __name__ == "__main__":
    main()

