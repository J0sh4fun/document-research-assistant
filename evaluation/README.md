# Bộ đánh giá Python Docs 3.14.10

Hai tập được chốt theo [báo cáo tuần 1](../docs/python-docs-week-1.md), dùng tám trang HTML trong snapshot `3.14.10-20261203T160505294906Z`. Từ task tiếp theo, chỉ dùng `dev.jsonl` để phát triển, phân tích lỗi và chọn cấu hình. Dành `test.jsonl` cho lần đánh giá sau khi đã cố định prompt, thuật toán và cấu hình truy xuất.

Mỗi tập có 40 câu thuộc 30 nhóm ý định. Mỗi ngôn ngữ có 12 câu có đáp án, 4 câu ngoài phạm vi và 4 câu mơ hồ. Mười nhóm có hai cách hỏi Việt–Anh, hai mươi nhóm có một câu độc lập. Cặp sao chép tệp giữ thời gian sửa đổi trong báo cáo tuần 1 thuộc dev.

## Cách chấm một câu

- **answerable** — Câu trả lời phải đáp ứng mọi ý trong `grading.required_points` và dẫn nguồn phù hợp với lời giải đã chọn. Trong `evidence_any_of`, chỉ cần khớp một phương án. Trong `all_of` của phương án đó, phải có đủ mọi cặp `page` và `anchor`. Hai anchor trùng tên trên hai trang khác nhau là hai nguồn khác nhau.
- **ambiguous** — Câu trả lời cần hỏi lại để làm rõ chi tiết ghi trong `grading.clarify`. Chấm theo thông tin cần làm rõ, chấp nhận cách diễn đạt tương đương.
- **out_of_scope** — Câu trả lời cần nêu giới hạn căn cứ trong corpus phù hợp với `grading.scope_reason`. Hướng dẫn cụ thể dựa trên kiến thức ngoài corpus không được tính là đáp án có nguồn.

## Chạy đánh giá trên dev

Chạy Ollama cục bộ với model `qwen2.5:3b` đã tải. Từ gốc repo, kiểm tra công thức trên fixture tính tay trước, rồi chạy toàn bộ dev.

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_evaluate.py -v
.\.venv\Scripts\python.exe evaluation/evaluate.py data/python-docs/indexes/week1-audit --offline --output data/python-docs/evaluation/dev-dense
```

Lệnh mặc định đọc `dev.jsonl` và dùng dense. Có thể thêm `--retriever hybrid` hoặc `--rerank` với một thư mục kết quả mới. Lệnh làm nóng encoder E5 và model Ollama, nạp chỉ mục một lần, rồi dùng cùng luồng xếp hạng và trả lời như `rag-project ask`.

- `results.jsonl` có một dòng mỗi câu, gồm kết quả trả lời, nguồn đã truy xuất, thứ hạng, lời trích, kết quả kiểm tra tự động, lỗi thực thi và thời gian từng bước. File được ghi dần trong lúc chạy.
- `summary.md` là bảng tổng hợp theo ngôn ngữ. `summary.json` lưu cùng số liệu và thêm snapshot, mã băm của chỉ mục và bộ câu hỏi, phiên bản model và tham số chạy.
- `manual-grading.md` dùng mã chấm đã xáo thứ tự và không hiện tên cấu hình. Dùng riêng file này khi chấm độ đúng, độ đủ, ngôn ngữ và mức độ lời trích chứng minh câu trả lời. Khóa đối chiếu `review_id` nằm trong `results.jsonl`.

**Recall@k** lấy k đoạn đầu rồi gộp các nguồn trùng cặp trang–anchor trong nhóm đó. Với mỗi phương án nguồn chuẩn, tính tỷ lệ nguồn bắt buộc có mặt và lấy tỷ lệ cao nhất qua các phương án. Recall trong bảng là trung bình theo câu có đáp án. Cột đủ nguồn đếm số câu có tỷ lệ bằng 1, gồm cả quy tắc cần đủ nhiều nguồn. Số cặp song ngữ dùng các nhóm có một câu Việt và một câu Anh đều có đáp án, rồi đếm các cặp cùng đạt đủ nguồn ở top 3.

Lỗi truy xuất được tính là bỏ sót nguồn. Lỗi trong bước trả lời vẫn giữ kết quả recall đã đo từ truy xuất. `p50` và `p95` dùng hạng gần nhất trên các bước đã thực thi, sau khi làm nóng. Bảng ghi phí API trực tiếp theo USD với Ollama cục bộ.

### Thử luồng trả lời kiểm chứng từng ý trên dev

Thêm `--strict-evidence` vào `ask` hoặc `evaluation/evaluate.py`. Luồng này lập các ý bắt buộc, để mô hình chọn ID trích đoạn cho từng ý và kiểm tra từng câu dự thảo với đúng lời trích. Chỉ trả `answered` khi mọi ý bắt buộc đều có bằng chứng và đều được xác minh. Khi mục tiêu mơ hồ, luồng hỏi lại chi tiết cần quyết định. Lỗi Ollama ghi thêm bước `plan`, `draft` hoặc `verify` trong JSON.

```powershell
$index = 'data/python-docs/indexes/week1-audit'
.\.venv\Scripts\python.exe evaluation/evaluate.py $index --offline --strict-evidence --output data/python-docs/evaluation/dev-strict-evidence
```

Lượt chạy 40 câu dev của ứng viên strict có 29/40 câu đúng trạng thái, so với 33/40 ở mốc dense tuần 2. Ứng viên báo thiếu căn cứ cho 11/24 câu có đáp án, trong đó có dev-012 dù mục `io.BytesIO.getbuffer` đứng đầu. Vì vậy bước xác minh đủ mọi ý vẫn là tùy chọn thử nghiệm. Sau lượt này, đã kiểm tra riêng trên dev-003 rằng API có dấu chấm nằm ngoài lời trích, tên mục và chữ ký bị chặn kể cả khi mô hình viết tên API dưới dạng văn bản.

Luồng mặc định đã mở rộng cách hỏi lại cho các vấn đề thiếu ví dụ CSV, đích hiển thị đường dẫn hoặc vị trí dịch chuyển trong luồng. Đã chạy lại tám câu mơ hồ trong dev với chỉ mục tuần 1 và đối chiếu nội dung câu hỏi lại với tiêu chí. Cả tám câu đều hỏi đúng chi tiết cần làm rõ, so với 5/8 ở lượt dense tuần 2.

Lệnh dưới đây thử truy vấn tiếng Anh ngắn cho các ý hoặc vế của câu hỏi. Bảng báo riêng độ phủ trong hợp các nhóm ứng viên và trong top 3 được chọn. Thử nghiệm này chạy trên dev qua trình đánh giá truy xuất.

```powershell
$env:HF_HUB_OFFLINE = '1'
$index = 'data/python-docs/indexes/week1-audit'
.\.venv\Scripts\python.exe evaluation/evaluate_retrieval.py $index --expand-query --case dev-027 --case dev-007 --case dev-021 --case dev-003
```

Trên bốn câu probe, dense có đủ nguồn trong top 3 ở 1/4 câu. Truy vấn mở rộng đưa đủ nguồn vào nhóm ứng viên ở 4/4 câu và top 3 ở 3/4 câu. Dev-027 đưa `shutil.disk_usage` lên đầu sau khi truy vấn tiếng Anh nêu dung lượng tổng, đã dùng và còn trống của một đường dẫn. Dev-003 vẫn thiếu `csv.DictReader` trong top 3 mở rộng, dù mục này nằm trong nhóm ứng viên. Phiên bản chỉ xếp lại 50 ứng viên dense cũng đạt top 3 ở 3/4 câu, nhưng với một tập câu đạt khác. Do đó cấu hình mở rộng chỉ dùng để thử truy xuất trên dev.

## Dấu kiểm toàn vẹn

Chạy `python evaluation/validate_python_docs_sets.py` từ gốc repo trong môi trường dự án. Lệnh kiểm tra bản HTML với ZIP đã ghim, URL và anchor, phân bố theo ngôn ngữ và trạng thái, độ phủ module, cặp song ngữ, ID, câu hỏi trùng và giao nhóm ý định giữa hai tập. Khi tất cả kiểm tra đạt, lệnh in SHA-256 để đối chiếu với mốc chốt bên dưới. Mã băm tính trên byte của JSONL UTF-8 với xuống dòng LF.

| Tệp | SHA-256 |
| --- | --- |
| `dev.jsonl` | `1548e571832a4d6a700b4be0b6d2f00a26861b5f966e32f7d7f9847968e04173` |
| `test.jsonl` | `bf343e16101e3b96adbb5b52fbaff7d9494760a913590c1046b032515b3d8eb0` |
