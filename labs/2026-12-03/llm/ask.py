"""Hỏi đáp trên một đoạn quy chế minh họa qua API Ollama cục bộ."""

import argparse
import json
import sys
from typing import Literal
from urllib.error import URLError
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict


SOURCE = "Sinh viên nộp đơn phúc khảo tại Phòng Đào tạo trong vòng 7 ngày kể từ ngày công bố điểm."
UNKNOWN = "Chưa đủ thông tin trong tài liệu"
EXAMPLES = [
    "Sinh viên nộp đơn phúc khảo ở đâu và trong thời hạn bao lâu?",
    "Lệ phí phúc khảo là bao nhiêu tiền?",
]


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answer: str
    source_ids: list[Literal["S1"]]


def ask(question: str) -> Answer:
    instructions = (
        "Bạn là trợ lý tra cứu. Chỉ dùng đoạn S1. Nếu S1 trả lời đầy đủ câu hỏi, "
        "chép nguyên văn câu chứa đáp án vào answer, bắt đầu từ chữ Sinh viên. "
        "Chỉ ghi mã S1 trong source_ids thành [\"S1\"]. "
        f"Nếu thiếu dữ kiện, đặt answer đúng bằng «{UNKNOWN}» (không có dấu ngoặc), "
        "và source_ids thành []. Không suy đoán."
    )
    payload = {
        "model": "qwen2.5:3b",
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": f"[S1] {SOURCE}\n\nCâu hỏi: {question}"},
        ],
        "format": Answer.model_json_schema(),
        "options": {"temperature": 0, "seed": 42},
        "stream": False,
    }
    request = Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=180) as response:
        content = json.load(response)["message"]["content"]
    result = Answer.model_validate_json(content)
    if result.answer == UNKNOWN and result.source_ids == []:
        return result
    if result.answer == SOURCE and result.source_ids == ["S1"]:
        return result
    raise ValueError(f"Câu trả lời hoặc nguồn không khớp quy tắc trích nguyên câu: {result}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", help="Bỏ trống để chạy hai câu kiểm chứng.")
    question = parser.parse_args().question
    print(f"[S1] {SOURCE}")
    for index, prompt in enumerate([question] if question else EXAMPLES):
        print(f"\n{prompt}", flush=True)
        result = ask(prompt)
        print(result.model_dump_json(indent=2))
        if not question and result.source_ids != (["S1"] if index == 0 else []):
            raise ValueError("Mô hình chọn sai cách trả lời cho câu kiểm chứng.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (URLError, TimeoutError, KeyError, ValueError) as exc:
        sys.exit(f"Lỗi khi gọi hoặc kiểm tra phản hồi Ollama: {exc}")
