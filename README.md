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

## Thu thập nguồn Python Docs

Chạy từ thư mục gốc với Python 3.11 trở lên. Lệnh đọc liên kết ZIP HTML tiếng Anh trên [trang tải Python 3.14](https://docs.python.org/3.14/download.html), kiểm tra toàn vẹn gói và đối chiếu phiên bản, tiêu đề, mã module của cả tám trang trước khi cập nhật manifest.

```powershell
.\.venv\Scripts\python -m pip install -e .
.\.venv\Scripts\rag-project snapshot
```

Lệnh in đường dẫn `data/python-docs/snapshots/<snapshot-id>/manifest.json`. Để đọc ngoại tuyến, mở tệp HTML theo đường dẫn trong `modules`, tính từ thư mục chứa manifest. Trường `archive` trỏ tới gói ZIP gốc trong cùng thư mục. Mỗi snapshot có phiên bản và thời điểm tải riêng. Thư mục `data/` được Git bỏ qua.

## Trích xuất mục Python Docs

Sau khi cài gói bằng `pip install -e .`, truyền đường dẫn manifest mà lệnh `snapshot` đã in ra. Ví dụ với snapshot cục bộ đầu tiên:

```powershell
.\.venv\Scripts\rag-project extract data/python-docs/snapshots/3.14.10-20261203T160505294906Z/manifest.json
```

Lệnh đọc HTML ngoại tuyến và ghi `items.jsonl` cạnh manifest. Có thể chỉ định tệp đích bằng `--output`. Mỗi dòng chứa module, loại mục (`kind`), tên hoặc tiêu đề, chữ ký, nội dung, phiên bản Python, anchor gốc và URL. Kết quả xếp theo tên module rồi theo thứ tự xuất hiện trong trang. Mỗi phương thức có mô tả riêng. Các biến thể chữ ký dùng chung anchor nằm trên các dòng riêng trong trường `signature`. Lệnh báo số mục từng module sau khi kiểm tra xong cả tám trang.

## Chia đoạn cho multilingual-e5-small

Cài tokenizer và chạy trên JSONL của snapshot đã trích:

```powershell
.\.venv\Scripts\python -m pip install -e ".[chunk]"
$snapshotId = "3.14.10-20261203T160505294906Z"
.\.venv\Scripts\rag-project chunk "data/python-docs/snapshots/$snapshotId/items.jsonl" --output "data/python-docs/indexes/$snapshotId-e5/chunks.jsonl"
```

Mỗi dòng giữ `source_text` nguyên văn để trích dẫn. Các vị trí ký tự `source_start` và `source_end` đánh dấu khoảng từ đầu đến trước vị trí cuối trong nội dung mục. Ghép các đoạn theo `part` sẽ khôi phục nguyên văn, kể cả xuống dòng và thụt lề. ID gồm phiên bản, URL có anchor và số thứ tự đoạn tính từ 1.

`embedding_text` là đầu vào E5 hoàn chỉnh, gồm tiền tố `passage: `, module, tên API hoặc tiêu đề, chữ ký nếu có và nội dung nguồn. `sha256` băm UTF-8 của chính trường này. Tokenizer đếm cả token đặc biệt với giới hạn 512 token. Lệnh dùng phiên bản tokenizer cố định và có thể chạy ngoại tuyến khi phiên bản đó đã có trong cache.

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
