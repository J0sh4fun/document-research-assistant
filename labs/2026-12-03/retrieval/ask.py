"""Hỏi đáp có dẫn nguồn trên corpus của tuần 2."""
import argparse
import json
from pathlib import Path
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen

import faiss
import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from sentence_transformers import SentenceTransformer

DEFAULT_CORPUS = Path(__file__).resolve().parents[1] / "embeddings" / "corpus.npz"


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answer: str = Field(min_length=1)
    source_id: str
    quote: str = Field(min_length=1)


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    has_direct_answer: bool
    claims: list[Claim]


def retrieve(question, path):
    with np.load(path, allow_pickle=False) as data:
        passages = [json.loads(item) for item in data["passages"]]
        vectors = data["vectors"]
        model_name = str(data["model"].item())
    if vectors.ndim != 2 or len(vectors) != len(passages) or not passages:
        raise ValueError("Corpus thiếu đoạn hoặc không khớp số vector.")
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1):
        raise ValueError("Vector trong corpus cần được chuẩn hóa.")
    encoder = SentenceTransformer(model_name)
    query = encoder.encode(["query: " + question], normalize_embeddings=True)
    if vectors.shape[1] != query.shape[1]:
        raise ValueError("Số chiều của vector câu hỏi khác với corpus.")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    scores, positions = index.search(query, min(3, len(passages)))
    return [(passages[i], float(s)) for i, s in zip(positions[0], scores[0])]


def citation(row):
    pages = str(row["page_start"])
    if row["page_end"] != row["page_start"]:
        pages += f"–{row['page_end']}"
    return f"{row['file']}, {row['section']}, khoản {row['clause']}, trang {pages}"


def chat(schema, instructions, user_input):
    payload = {"model": "qwen2.5:3b", "format": schema, "stream": False,
               "options": {"temperature": 0, "seed": 42},
               "messages": [{"role": "system", "content": instructions},
                            {"role": "user", "content": json.dumps(
                                user_input, ensure_ascii=False)}]}
    request = Request("http://127.0.0.1:11434/api/chat", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        return json.load(response)["message"]["content"]


def respond(question, sources):
    schema = Reply.model_json_schema()
    schema["$defs"]["Claim"]["properties"]["source_id"]["enum"] = list(sources)
    context = [{"source_id": key, "title": row["document"], "section": row["section"],
                "text": row["text"]} for key, row in sources.items()]
    instructions = (
        "Trả lời câu hỏi bằng tiếng Việt dựa vào các đoạn cung cấp. "
        "Trước tiên đặt has_direct_answer bằng true chỉ khi đoạn nguồn chứa đáp án trực tiếp. Nếu không có đáp án, đặt false và claims=[]. Không tạo claim để nói rằng thông tin còn thiếu. Tách các ý thành claims. Mỗi ý có answer, source_id và quote. "
        "quote là cụm từ hoặc câu chép chính xác từ text, đủ để chứng minh ý trả lời. "
        "Chỉ đưa ra ý trả lời trực tiếp câu hỏi. Nếu thiếu bằng chứng, trả claims rỗng."
    )
    reply = Reply.model_validate_json(chat(schema, instructions, {"passages": context, "question": question}))
    if not reply.has_direct_answer or not reply.claims:
        return Reply(has_direct_answer=False, claims=[])
    for claim in reply.claims:
        row = sources.get(claim.source_id)
        quote = " ".join(claim.quote.split())
        if not row or not quote or quote not in " ".join(row["text"].split()):
            raise ValueError("Không xác minh được trích dẫn do mô hình trả về.")
    return reply


def follow_up(question, sources):
    """Resolve the two scope distinctions represented in this small corpus."""
    words = " ".join(question.casefold().split())
    sections = " ".join(row["section"].casefold() for row in sources.values())
    levels = ("đại học", "thạc sĩ", "tiến sĩ", "bậc 7", "bậc 8")
    if "đầu vào" in words and "chuẩn đầu vào" in sections and not any(level in words for level in levels):
        return "Bạn muốn hỏi chuẩn đầu vào của bậc đại học, thạc sĩ hay tiến sĩ?"
    scope = ("học kỳ", "học kì", "chương trình", "toàn khóa", "song ngành", "đơn ngành", *levels)
    if "tín chỉ" in words and "khối lượng học tập" in sections and not any(term in words for term in scope):
        return "Bạn hỏi số tín chỉ đăng ký trong một học kỳ hay tổng số tín chỉ của một chương trình cụ thể?"
    return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    args = parser.parse_args()
    question = args.question.strip()
    if not question:
        parser.error("Câu hỏi đang trống.")
    sources = {}
    print("Các đoạn truy xuất")
    for rank, (row, score) in enumerate(retrieve(question, args.corpus), 1):
        key = f"S{rank}"
        sources[key] = row
        print(f"[{key}] {score:.3f} | {row['id']} | {citation(row)}\n{row['text']}\n", flush=True)
    reply = respond(question, sources)
    print("Câu trả lời")
    if not reply.claims:
        print(follow_up(question, sources) or "Chưa đủ thông tin trong tài liệu.")
    for claim in reply.claims:
        print(f"{claim.answer} [{claim.source_id}]")
        print(f"  {citation(sources[claim.source_id])}\n  “{claim.quote}”")


if __name__ == "__main__":
    try:
        main()
    except (OSError, URLError, KeyError, ValueError) as exc:
        sys.exit(f"Lỗi khi tra cứu: {exc}")
