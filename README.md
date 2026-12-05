# Trợ lý tra cứu tài liệu đào tạo tiếng Việt

Ứng dụng dòng lệnh dùng RAG để trả lời câu hỏi dựa trên hai PDF về đào tạo đại học. Mỗi câu trả lời có trích đoạn, tên PDF, điều, khoản và trang để người đọc kiểm chứng.

Ví dụ, với câu hỏi **“Sinh viên đăng ký lớp môn học căn cứ vào đâu?”**, trợ lý tìm được hai căn cứ: danh sách môn học được mở và điều kiện đăng ký của từng môn. Có thể đối chiếu cả hai ngay tại Điều 8, khoản 2, trang 9 của [Quy chế đào tạo Trường Đại học Thái Bình Dương](labs/2026-12-03/embeddings/pdf/quy-che-tbd.pdf).

## Chạy câu hỏi đầu tiên

Mở PowerShell tại thư mục gốc của repo. Môi trường đã dùng để chạy dự án là Windows, Python 3.13 và Ollama. Mở Ollama để API cục bộ lắng nghe ở `127.0.0.1:11434`. Lần cài đặt đầu cần mạng để tải thư viện Python, mô hình embedding và mô hình trả lời.

Nếu chưa có môi trường ảo, tạo bằng `py -3.13 -m venv .venv`. Sau đó chạy:

```powershell
.\.venv\Scripts\python -m pip install -r labs/2026-12-03/retrieval/requirements.txt
ollama pull qwen2.5:3b
.\.venv\Scripts\python labs/2026-12-03/retrieval/ask.py "Sinh viên đăng ký lớp môn học căn cứ vào đâu?"
```

Lệnh hỏi dùng [corpus có sẵn](labs/2026-12-03/embeddings/corpus.npz). Đầu ra hiển thị ba đoạn gần nhất trước, rồi đến câu trả lời và phần trích dẫn. Các nhãn `S1`, `S2`, `S3` tương ứng với thứ hạng trong lần hỏi đó. Mỗi lần chạy là một câu hỏi độc lập.

## Dữ liệu và cách truy xuất

| PDF nguồn | Phần đã đưa vào corpus |
|---|---|
| [Thông tư 17/2021/TT-BGDĐT](labs/2026-12-03/embeddings/pdf/chuan-ctdt-17-2021.pdf) | Điều 4–7 về mục tiêu, chuẩn đầu ra, chuẩn đầu vào và khối lượng học tập |
| [Quy chế đào tạo Trường Đại học Thái Bình Dương](labs/2026-12-03/embeddings/pdf/quy-che-tbd.pdf) | Điều 3, 7, 8 về chương trình, thời gian học, kế hoạch giảng dạy và đăng ký môn học |

1. **Chuẩn bị tài liệu.** pypdf đọc hai bản PDF năm 2021. Mỗi khoản tạo thành một đoạn và giữ cả trang đầu lẫn trang cuối. Mô hình `intfloat/multilingual-e5-small` mã hóa 29 đoạn thành các vector 384 chiều.
2. **Tìm bằng chứng.** Khi nhận câu hỏi, CLI mã hóa câu hỏi bằng cùng mô hình và dựng chỉ mục FAISS trong bộ nhớ. Chỉ mục lấy ba đoạn có độ tương đồng cosine cao nhất.
3. **Trả lời.** Ollama chạy `qwen2.5:3b` trên máy. Với mỗi ý trả lời, chương trình kiểm tra mã nguồn thuộc ba đoạn đã gửi và lời trích khớp với văn bản, rồi lấy vị trí trang từ corpus. Người đọc có thể dùng trích dẫn để kiểm tra ý nghĩa của câu trả lời.

Để tạo lại corpus từ PDF, chạy:

```powershell
.\.venv\Scripts\python labs/2026-12-03/embeddings/build.py
```

## Tra cứu Python Docs bằng E5 và FAISS

Chạy các lệnh PowerShell sau từ thư mục gốc. Cài gói vào môi trường Python 3.11 trở lên, rồi tải snapshot HTML tiếng Anh của Python 3.14. Lệnh tải in đường dẫn manifest và kiểm tra đủ tám module trước khi lưu.

```powershell
.\.venv\Scripts\python -m pip install -e ".[retrieval]"
.\.venv\Scripts\rag-project snapshot
```

Dùng manifest vừa in hoặc chọn snapshot đã lưu. Ví dụ dưới đây dùng snapshot của báo cáo tuần 1. Chọn một đường dẫn đầu ra mới cho mỗi lần dựng. Khi phiên bản mô hình E5 đã có trong cache, một lệnh sẽ đọc HTML, trích mục, chia đoạn, mã hóa và lưu chỉ mục FAISS hoàn toàn ngoại tuyến. Trên máy mới, chạy lần đầu có mạng và bỏ `--offline` để tải mô hình.

```powershell
$manifest = "data/python-docs/snapshots/3.14.10-20261203T160505294906Z/manifest.json"
$index = "data/python-docs/indexes/week1-audit"
.\.venv\Scripts\rag-project build-index $manifest --output $index --offline
```

Thư mục bản dựng chứa `items.jsonl`, `chunks.jsonl`, `index.faiss` và `metadata.json`. Lệnh `search` nạp lại bản dựng, in ba đoạn tiếng Anh cùng điểm và URL nguồn. Tùy chọn `--rank-of` báo thêm hạng đầu tiên của tên API trong toàn bộ chỉ mục.

```powershell
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\rag-project search $index "Làm sao sao chép tệp và cố giữ thời gian sửa đổi?" --offline --rank-of shutil.copy2
.\.venv\Scripts\rag-project search $index "How do I copy a file and try to preserve its modification time?" --offline --rank-of shutil.copy2
.\.venv\Scripts\python evaluation/audit_python_docs.py $manifest $index
```

Xem [báo cáo tuần 1](docs/python-docs-week-1.md) để đối chiếu nguồn, số liệu và giới hạn của lần kiểm tra.

### Hỏi đáp Python Docs

Mở Ollama với mô hình `qwen2.5:3b` đã tải. Chạy `ask` với cùng chỉ mục và câu hỏi như `search`. Cờ `--offline` dùng bản E5 trong cache. Quá trình sinh câu trả lời gọi Ollama cục bộ ở `127.0.0.1:11434`.

```powershell
$env:PYTHONUTF8 = "1"
$index = "data/python-docs/indexes/week1-audit"
.\.venv\Scripts\rag-project ask $index "Làm sao lấy thư mục làm việc hiện tại dưới dạng đối tượng Path?" --offline
.\.venv\Scripts\rag-project ask $index "pathlib.Path.cwd" --language en --offline
```

`ask` tự chọn tiếng Việt hoặc tiếng Anh theo câu hỏi. Đầu vào chỉ có tên API mặc định dùng tiếng Việt. `--language vi|en` ghi đè lựa chọn đó. Khi thành công, stdout chứa một đối tượng JSON, mã thoát bằng 0.

| `status` | Cách đọc kết quả |
|---|---|
| `answered` | Mỗi phần tử của `claims` chứa một ý trả lời và bằng chứng gồm `source_id`, `chunk_id`, `evidence_id`, lời trích tiếng Anh và URL có anchor. `start` và `end` là chỉ số ký tự để lấy lại lời trích từ `source_text` của đoạn. |
| `needs_clarification` | `message` chứa câu hỏi làm rõ, `claims` rỗng. |
| `insufficient_information` | Ba đoạn truy xuất chưa đủ căn cứ để trả lời, `claims` rỗng. |

Chương trình đánh giá cần kiểm tra mã thoát trước khi đọc `status`. Lỗi dịch vụ hoặc phản hồi sai cấu trúc có mã 3 (`ollama_error`). ID bằng chứng nằm ngoài các câu nguồn đã gửi hoặc nguồn thiếu anchor có mã 4 (`citation_error`). Hai loại lỗi này ghi JSON vào stderr. Python lấy lời trích từ đoạn nguồn theo ID. Các ý do Ollama viết được kiểm tra mức độ liên quan và căn cứ trước khi xuất. Dùng `search` để kiểm tra các đoạn tiếng Anh theo thứ hạng. [Lệnh và kết quả chạy thật trên dev](docs/python-docs-ask.md)

`search` và `ask` mặc định dùng `--retriever dense` với thứ hạng E5 + FAISS của tuần 1. Dùng `--retriever hybrid` để hợp nhất 30 ứng viên dense và tối đa 30 ứng viên BM25 bằng RRF, rồi lấy ba đoạn đầu. Khi BM25 không có kết quả, hybrid dùng thứ hạng dense. Cờ `--show-ranks` ghi ID đoạn, hạng và điểm của từng nhánh vào stderr. [Tham số và kết quả A/B](docs/python-docs-hybrid.md)

`--rerank` là tùy chọn riêng của dense trên cả hai lệnh. Nó xếp hạng lại tối đa 50 ứng viên theo định nghĩa API rồi giữ ba đoạn có URL và anchor khác nhau. Chạy `python evaluation/evaluate_retrieval.py $index` để so sánh độ phủ nguồn trên dev của dense và biến thể `--rerank`. Dùng `HF_HUB_OFFLINE=1` trong môi trường của tiến trình khi chạy đánh giá hoàn toàn ngoại tuyến.

## Đánh giá

Bộ thử phát triển có 6 câu có đáp án, 2 câu ngoài phạm vi và 2 câu mơ hồ. Trong lượt chạy đã ghi nhận, cả 6 câu có đáp án đều tìm đúng đoạn ở hạng đầu và dẫn đúng trang. Sau khi bổ sung hai quy tắc hỏi lại về bậc đào tạo và phạm vi tín chỉ, kết quả tăng từ **8/10 lên 10/10 trên cùng bộ câu hỏi**. Những chủ đề hoặc cách diễn đạt khác cần được đánh giá riêng. [Bảng kết quả từng câu](docs/evaluation-report.md)

Chạy lại bộ thử bằng lệnh dưới đây. Script ghi ba mã đoạn truy xuất, phản hồi và trích dẫn vào tệp do `--output` chỉ định. Mỗi lần chạy sẽ ghi đè tệp đích. Để chấm, so kết quả với [câu hỏi, đáp án và trang nguồn](labs/2026-12-03/evaluation/cases.json).

```powershell
.\.venv\Scripts\python labs/2026-12-03/evaluation/evaluate.py --output docs/local-results.json
```

Hai lượt chạy dùng trong báo cáo được lưu tại [evaluation-baseline.json](docs/evaluation-baseline.json) và [evaluation-results.json](docs/evaluation-results.json).

## Demo trong 3–5 phút

- **Đúng nguồn:** chạy câu hỏi đăng ký môn học ở trên, mở PDF trang 9 và đối chiếu câu trả lời với khoản 2.
- **Thiếu thông tin:** thay câu hỏi bằng “Lệ phí cấp lại thẻ sinh viên là bao nhiêu đồng?”. Quan sát ba đoạn truy xuất và thông báo thiếu căn cứ để trả lời.
- **Cần làm rõ:** thử “Điều kiện đầu vào là gì?”. Sau khi trợ lý hỏi lại về bậc học, chạy một câu đầy đủ như “Theo Thông tư 17, chuẩn đầu vào đại học yêu cầu tốt nghiệp trình độ nào?”.

## Tổ chức mã nguồn

Các bài thực hành nằm trong `labs/YYYY-MM-DD/<chủ-đề>/`. Báo cáo và kết quả chạy nằm trong `docs/`.

| Thư mục | Điểm bắt đầu |
|---|---|
| `llm/` | [Bài gọi Ollama với một đoạn nguồn cố định](labs/2026-12-03/llm/README.md) |
| `embeddings/` | [Hướng dẫn đọc PDF và tạo corpus](labs/2026-12-03/embeddings/README.md) |
| `retrieval/` | [Hướng dẫn chạy trợ lý với FAISS và Ollama](labs/2026-12-03/retrieval/README.md) |
| `evaluation/` | [Chương trình chạy bộ câu thử qua cùng luồng truy xuất và trả lời](labs/2026-12-03/evaluation/evaluate.py) |
