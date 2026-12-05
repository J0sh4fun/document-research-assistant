# Chạy thử CLI hỏi đáp Python Docs

Chỉ mục `week1-audit` chứa 595 đoạn từ snapshot Python 3.14.10. Lệnh `ask` dùng tối đa ba đoạn để trả lời. Bên trong từng đoạn, CLI xếp mức độ liên quan của các câu và khối mã, rồi gắn ID và chỉ số ký tự cho bằng chứng. Ollama chọn ID trước, viết từng ý rồi kiểm tra từng ý với đoạn trích tương ứng. Python lấy lời trích nguyên văn từ đoạn nguồn bằng chỉ số ký tự. Mô hình là `qwen2.5:3b` (Q4_K_M), temperature 0 và seed 42.

CLI hỏi lại trực tiếp khi còn thiếu lựa chọn giữa tệp tạm và thư mục tạm, cách trình bày JSON hoặc cách xử lý symlink. Khi câu hỏi yêu cầu tìm hàm duyệt dần trong một module cụ thể, CLI có thể trả lời trực tiếp từ câu tài liệu xác nhận hàm trả iterator và không lưu toàn bộ kết quả đồng thời.

## Tái lập trong PowerShell

CLI và chương trình đánh giá dùng chung `rag_project.ask.ask`. Tiến trình API có thể tạo một phiên khi khởi động rồi truyền cùng phiên vào mỗi lần hỏi. E5 mã hóa câu hỏi gốc đã bỏ khoảng trắng ở hai đầu với tiền tố `query: `. Mặc định FAISS lấy ba đoạn đầu theo dense. Bước trả lời nhận câu hỏi gốc, nhận diện ngôn ngữ hoặc dùng `language` do người gọi chỉ định, rồi xử lý bằng chứng trong ba đoạn đó.

```python
from pathlib import Path
from rag_project.ask import ask
from rag_project.retrieval import RetrievalSession

session = RetrievalSession(Path("data/python-docs/indexes/week1-audit"))
reply = ask(session, "Làm sao lấy thư mục hiện tại?")
english_reply = ask(session, "Làm sao lấy thư mục hiện tại?", language="en")
```

Đặt các biến môi trường trước khi khởi động tiến trình để đổi cấu hình Ollama. `OLLAMA_URL` là URL gốc (mặc định `http://127.0.0.1:11434`), `OLLAMA_MODEL` mặc định là `qwen2.5:3b`, và `OLLAMA_TIMEOUT` là thời gian chờ mỗi yêu cầu tính bằng giây (mặc định 180). Lệnh làm nóng model khi đánh giá và các lượt sinh dùng chung cấu hình này.

```powershell
$env:PYTHONUTF8 = '1'
$index = 'data/python-docs/indexes/week1-audit'
$cases = Get-Content -Encoding utf8 evaluation/dev.jsonl | ConvertFrom-Json
$ids = 'dev-001','dev-002','dev-005','dev-006','dev-015','dev-016','dev-017','dev-018','dev-019','dev-020','dev-023','dev-038'
foreach ($case in $cases) {
    if ($case.id -in $ids) {
        $case.id
        .\.venv\Scripts\rag-project.exe ask $index $case.question --offline
        "exit=$LASTEXITCODE"
    }
}
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Kết quả CLI trước khi sửa bước chọn bằng chứng

| ID | Trạng thái thực tế | Đối chiếu nội dung |
|---|---|---|
| dev-001 (vi) | `insufficient_information` | Câu sao chép giữ mtime có đáp án từ `Path.copy` ở hạng đầu theo báo cáo tuần 1. Mô hình đã bỏ sót bằng chứng. |
| dev-002 (en) | `citation_error`, mã 4 | Cùng ý định về mtime. Lời trích đề xuất cho `os.utime` không xuất hiện nguyên văn ở S3. CLI xuất lỗi xác minh và không trả claim. |
| dev-005 (vi) | `answered` | Có `glob.iglob` với bằng chứng đúng ở S2. Ý bổ sung về `glob.glob` ở S1 trích lịch sử thêm tham số, không chứng minh việc duyệt dần. |
| dev-006 (en) | `answered` | Trả `glob.iglob`; lời trích ở S3 giải thích iterator cho các kết quả mà không lưu tất cả đồng thời. Phần trả lời chỉ nêu tên API. |
| dev-015 (vi), dev-016 (en) | `insufficient_information` | Cả hai trả thông báo thiếu căn cứ đúng ngôn ngữ, không tạo claim cho thao tác khôi phục phiên bản S3 bằng boto3. |
| dev-019 (vi), dev-020 (en) | `needs_clarification` | Cả hai hỏi người dùng muốn thay đổi thụt lề, khoảng trắng giữa các phần tử hay thứ tự khóa trong JSON. Ba lựa chọn khớp tiêu chí dev. |
| dev-038 (en) | `needs_clarification` | Hỏi “Do you want to copy the link itself or the contents of its target?”, đúng chi tiết quyết định giá trị `follow_symlinks`. |

Ví dụ ở dev-006, S3 trích nguyên câu “Return an iterator which yields the same values as glob() without actually storing them all simultaneously.” URL từ metadata là [glob.iglob](https://docs.python.org/3.14/library/glob.html#glob.iglob).

Lệnh `rag-project search $index "glob.iglob" --offline --rank-of glob.iglob` in ba kết quả `glob.iglob`, `glob.glob`, `pathlib.Path.rglob`, với hạng của API đích là 1/595. Bộ kiểm thử tự động chạy đạt 16/16.

## Lỗi quan sát trong quá trình phát triển

- Một bản thử gọi thêm Ollama để xét lại ý định sau khi sinh lời giải. Bản này hỏi lại các yêu cầu đã rõ ở dev-001, 007, 011 và 031. Với dev-017/018, nó cũng bỏ sót lựa chọn giữa tệp tạm và thư mục tạm. Bước gọi bổ sung đã được gỡ.
- Lần đầu môi trường cô lập chặn kết nối loopback với WinError 10013. CLI ghi `ollama_error` vào stderr và thoát mã 3. Các lượt tiếp theo có quyền truy cập dịch vụ cục bộ.
- Một lượt ban đầu với dev-015 hết thời gian chờ Ollama (180 giây, mã 3). Luồng cuối giới hạn độ dài sinh ở 768 token cho mỗi lần gọi.
- Ở lượt thử với dev-023, mô hình viết lại câu mô tả `None` của `csv.writer` với chữ hoa và dấu chấm khác nguồn. CLI trả `citation_error` (mã 4). Với dev-038, một lời trích ghép sai xuống dòng cũng bị từ chối.
- Ở bản chỉ gọi mô hình một lần, câu mơ hồ về JSON có lúc trả thẳng các tùy chọn định dạng. Một lần hỏi thư mục hiện tại nhận được lời trích có thật về `PurePath` nhưng sai ý. Kiểm tra chuỗi xác nhận xuất xứ, còn độ liên quan và mức độ chứng minh ý trả lời cần đối chiếu với tiêu chí chấm.

## Kết quả sau khi sửa bước chọn bằng chứng

| Câu dev | Trạng thái quan sát | Đối chiếu |
|---|---|---|
| dev-001, dev-002 | `answered` | Cả hai dẫn `Path.copy` ở S1, nêu `preserve_metadata=True` và điều kiện nền tảng hỗ trợ. Bản Anh còn dẫn lời khuyên dùng `copy2()` trong mục `shutil.copy`. |
| dev-005, dev-006 | `answered` | Cả hai chỉ trả `glob.iglob()`, lần lượt dẫn S2 và S3. Lời trích xác nhận iterator và việc không giữ tất cả kết quả cùng lúc. |
| dev-015, dev-016 | `insufficient_information` | Cả hai trả thông báo thiếu bằng chứng về boto3. Một lượt phát triển từng chạm giới hạn lặp token khi yêu cầu mô hình viết ý từ nguồn đã bị loại. Lượt xác nhận cuối trả mã 0 cho cả hai. |
| dev-017, dev-018 | `needs_clarification` | Hỏi cần một tệp tạm hay một thư mục để chứa nhiều tệp, đúng cả hai ngôn ngữ. |
| dev-019, dev-020, dev-038 | `needs_clarification` | Hỏi đúng lựa chọn về định dạng JSON hoặc sao chép symlink. |
| dev-023 | `answered` | Trích liền hai câu trong mục `csv.writer`, chứng minh `None` thành chuỗi rỗng và phép biến đổi không đảo ngược. |

Khi có mục `tempfile.TemporaryDirectory` trong ngữ cảnh, kiểm thử xác nhận việc nói rõ cần thư mục sẽ chuyển từ hỏi lại sang trả lời có nguồn. Hai truy vấn tự nhiên bổ sung chi tiết cần thư mục vẫn không đưa mục API này vào top 3 của chỉ mục tuần 1. Tương tự, truy vấn dev-021 thiếu mục `Path.cwd` trong top 3. Các trường hợp đó cần xem lại ở bước truy xuất.

Kết quả trên là kiểm tra các ca hồi quy đã chọn trong dev. Bộ kiểm thử tự động đạt 21/21.

## Xếp hạng lại 50 ứng viên

Các kết quả phần này dùng `--rerank`. Cờ này bật xếp hạng theo định nghĩa API trên dense. So sánh dense mặc định với hybrid được ghi ở [thí nghiệm A/B](python-docs-hybrid.md).

Trên chỉ mục tuần 1, `ask` lấy 50 ứng viên theo E5 rồi ưu tiên các định nghĩa API khớp thao tác, đối tượng và kiểu kết quả trong câu hỏi. Với yêu cầu tạo thư mục tạm thông thường, mục mô tả API dùng được với context manager được ưu tiên. Các ứng viên cùng URL và anchor dùng chung một vị trí, sau đó ba đoạn đầu được chuyển sang luồng trả lời. Với câu chỉ hỏi cách lấy thư mục hiện tại dưới dạng `Path` hoặc cách tạo thư mục tạm, CLI có thể dùng trực tiếp tên API trong metadata khi câu định nghĩa chứng minh thao tác.

```powershell
$env:PYTHONUTF8 = '1'
$env:HF_HUB_OFFLINE = '1'
$index = 'data/python-docs/indexes/week1-audit'
.\.venv\Scripts\python.exe evaluation/evaluate_retrieval.py $index
$questions = @(
    'Tôi cần một thư mục tạm để chứa nhiều tệp. Nên tạo cái nào?'
    'I need temporary storage for multiple files in a temporary directory. What should I create?'
    'Làm sao lấy thư mục làm việc hiện tại dưới dạng đối tượng Path?'
)
foreach ($question in $questions) {
    .\.venv\Scripts\rag-project.exe search $index $question --offline --rerank
    .\.venv\Scripts\rag-project.exe ask $index $question --offline --rerank
}
```

Một câu được tính là tìm đủ nguồn khi các URL trong nhóm bằng chứng thỏa toàn bộ một phương án của tiêu chí chấm. Bảng đo trên 24 câu có đáp án trong dev.

| Ngôn ngữ | E5 top 3 | E5 top 50 | Sau xếp hạng lại top 3 |
|---|---:|---:|---:|
| Việt | 8/12 | 11/12 | 10/12 |
| Anh | 10/12 | 12/12 | 11/12 |
| Tổng | 18/24 | 23/24 | 21/24 |

Dev-009, dev-010 và dev-021 có đủ nguồn sau khi xếp hạng lại. `shutil.disk_usage` của dev-027 nằm ngoài top 50, nên bản này chưa giải quyết được truy vấn đó. Luồng hiện tại dùng một truy vấn E5 cho mỗi câu hỏi.

Ba lượt `ask` trong đoạn lệnh đều trả `answered` với mã thoát 0. Hai câu về thư mục tạm dẫn S1 tại `tempfile.html#tempfile.TemporaryDirectory` và giữ nguyên câu định nghĩa lớp. Dev-021 dẫn S1 tại `pathlib.html#pathlib.Path.cwd` và trả đúng tên phương thức. Ở lượt thử trước khi dùng tên API từ metadata, câu Việt về thư mục tạm từng chạm giới hạn đầu ra của Ollama, và dev-021 từng sinh tên phương thức sai dù đã tìm được nguồn.
