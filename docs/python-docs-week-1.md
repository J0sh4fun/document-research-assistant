# Tuần 1 · Kiểm tra corpus Python Docs

Ngày 04/12/2026, CLI đã dựng ngoại tuyến **537 mục, 595 đoạn và 595 vector 384 chiều** từ tám trang HTML tiếng Anh của Python **3.14.10**. Hai tiến trình tìm kiếm độc lập đã nạp lại chỉ mục sau khi tiến trình dựng kết thúc. `pathlib.Path.copy` đứng đầu cho cả hai câu hỏi về sao chép tệp. API mục tiêu `shutil.copy2` xếp hạng 41 với câu tiếng Việt và hạng 10 với câu tiếng Anh.

## Bản dựng và kiểm tra tự động

Đầu vào là snapshot đã lưu `3.14.10-20261203T160505294906Z`, SHA-256 của ZIP là `9dc1b0a1fd22a6cb3a8434d9af94d249f88126a722666d247f5b8baf7738793e`. Lệnh tải thật cũng tạo thành công snapshot riêng `3.14.10-20261204T094116200302Z`. Hai ZIP có cùng phiên bản nhưng khác mã băm. Các số liệu dưới đây đều thuộc snapshot ngày 03/12.

Lệnh `build-index --offline` ghi vào thư mục mới `data/python-docs/indexes/week1-audit/`. Mô hình là `intfloat/multilingual-e5-small` ở revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`. SHA-256 của `chunks.jsonl` là `baf0c7786207c338d99202bdace272be45afa0f9e54c48747fef3122bfe59b6d`. [Lệnh tái lập trong README](../README.md#tra-cứu-python-docs-bằng-e5-và-faiss)

| Module | Mục | Đoạn |
|---|---:|---:|
| csv | 28 | 30 |
| glob | 6 | 7 |
| io | 84 | 88 |
| json | 31 | 39 |
| os | 246 | 277 |
| pathlib | 92 | 98 |
| shutil | 34 | 38 |
| tempfile | 16 | 18 |
| **Tổng** | **537** | **595** |

- **Nguồn.** Cả tám HTML khớp từng byte với thành viên tương ứng trong ZIP. Cả 537 URL có đúng tên miền, đường dẫn, phiên bản nhánh và đúng một anchor trong trang của module. Tất cả 595 đoạn kế thừa đúng URL và metadata của mục.
- **Nội dung.** Có 0 URL mục trùng, 0 ID đoạn trùng và 0 đoạn rỗng hoặc chỉ chứa khoảng trắng. Ghép từng lát văn bản theo thứ tự khôi phục đủ nội dung của cả 537 mục, bao gồm thụt lề và xuống dòng.
- **Embedding.** Đã dựng lại đầu vào có tiền tố `passage:`, đối chiếu SHA-256 và đếm lại bằng tokenizer của revision đã ghim, gồm cả token đặc biệt. Đoạn dài nhất có 512 token, số đoạn vượt 512 là 0.
- **Chỉ mục.** Đã nạp lại FAISS, kiểm tra mã băm của chỉ mục và danh sách đoạn theo thứ tự, số chiều và số vector. Toàn bộ 595 vector đọc lại có chuẩn L2 xấp xỉ 1. Bộ kiểm thử chạy đạt 7/7. [Mã kiểm tra toàn corpus](../evaluation/audit_python_docs.py)

## Lỗi gán nội dung và tám mẫu đọc trực tiếp

Trong bản trước, bảy mô tả tùy chọn và đối số CLI của `json` nằm dưới URL chung của “Command-line options”. Anchor cha hợp lệ nhưng không chỉ tới tùy chọn được mô tả. Hai đoạn có nhãn riêng trong `csv` và `os` cũng bị gộp vào mục cha. Bộ trích xuất nay lấy anchor của từng định nghĩa tùy chọn và của đoạn văn có nhãn trực tiếp dưới section. Các ID chỉ mục Sphinx dạng `index-*` vẫn thuộc nội dung bao quanh. Sau khi sửa, chạy lại từ HTML cho thêm 9 mục và 9 đoạn so với bản trước (528 mục, 586 đoạn).

Đối chiếu dùng cặp **trang HTML và anchor** cho từng mẫu. Chẳng hạn, cả trang `glob` và trang `tempfile` đều có anchor `examples`. Bảng ghi các chi tiết đã đọc ở phần tử nguồn và đối chiếu với JSONL sau khi sửa.

| Module và mục nguồn | Đối chiếu nội dung | Token mỗi đoạn |
|---|---|---:|
| [csv.DictReader](https://docs.python.org/3.14/library/csv.html#csv.DictReader) | Lớp ánh xạ từng hàng thành dict theo fieldnames. Khối ví dụ mở names.csv, tạo DictReader và duyệt hàng giữ đúng thụt lề. | 490 |
| [glob · Examples](https://docs.python.org/3.14/library/glob.html#examples) | Tiêu đề và ví dụ khớp trang glob. Mẫu `./[0-9].*` trả về hai đường dẫn có tiền tố `./`. | 337 |
| [io.BytesIO.getbuffer](https://docs.python.org/3.14/library/io.html#io.BytesIO.getbuffer) | Phương thức trả về view đọc/ghi. Sau phép gán vào `view[2:4]`, ví dụ cho kết quả `b'ab56ef'`. | 139 |
| [json · --sort-keys](https://docs.python.org/3.14/library/json.html#cmdoption-json-sort-keys) | Mô tả sắp xếp khóa theo bảng chữ cái và mốc 3.5 thuộc đúng tùy chọn. Bản sau sửa dùng anchor ở thẻ dt của tùy chọn. | 33 |
| [os · cờ của unshare](https://docs.python.org/3.14/library/os.html#os-unshare-clone-flags) | Đoạn văn có nhãn riêng giải thích các cờ tùy hệ thống và dẫn tới unshare(2). Bản sau sửa trỏ tới chính đoạn này. | 57 |
| [pathlib.Path.cwd](https://docs.python.org/3.14/library/pathlib.html#pathlib.Path.cwd) | Phương thức lớp trả về Path cho thư mục làm việc hiện tại. Lời gọi và kết quả PosixPath trong ví dụ cùng thuộc mô tả này. | 71 |
| [shutil.copytree](https://docs.python.org/3.14/library/shutil.html#shutil.copytree) | Đầu mục mô tả sao chép cây thư mục và dùng copy2 cho tệp. Đoạn hai bắt đầu tại tham số copy_function. Hai đoạn chung URL, ghép lại đúng thứ tự. | 476, 368 |
| [tempfile.TemporaryDirectory](https://docs.python.org/3.14/library/tempfile.html#tempfile.TemporaryDirectory) | Mô tả lớp nói về tạo thư mục an toàn và dọn khi kết thúc context. Mô tả thao tác dọn tường minh nằm ở mục phương thức cleanup riêng. | 336 |

## Truy xuất Việt và Anh

Hai câu chạy nguyên văn trong tiến trình mới bằng `search --offline --rank-of shutil.copy2`. Hạng tính trên 595 đoạn theo điểm tích vô hướng của vector chuẩn hóa.

| Hạng | “Làm sao sao chép tệp và cố giữ thời gian sửa đổi?” | “How do I copy a file and try to preserve its modification time?” |
|---:|---|---|
| 1 | pathlib.Path.copy · 0.825491 | pathlib.Path.copy · 0.885063 |
| 2 | Copying, moving and deleting · 0.814501 | shutil.copy · 0.869988 |
| 3 | os.timerfd_settime · 0.805031 | os.utime · 0.858042 |
| **shutil.copy2** | **41/595** | **10/595** |

Hạng 1 ở cả hai lần có bằng chứng về `preserve_metadata` và thời gian sửa đổi. Với tiếng Việt, hạng 2 chỉ chứa tiêu đề nhóm và hạng 3 nói về timer. Với tiếng Anh, hạng 2 nêu rõ metadata mà `copy()` giữ được và dẫn người đọc sang `copy2()`. Các kết quả này cho thấy chất lượng của top 3 còn khác nhau giữa hai cách hỏi.

## Hồi quy PDF và giới hạn kiểm tra

CLI cũ `labs/2026-12-03/retrieval/ask.py` chạy với corpus mặc định `embeddings/corpus.npz` và câu “Sinh viên đăng ký lớp môn học căn cứ vào đâu?”. Nó trả về ba đoạn, hạng đầu là `quy-che-tbd-d8-k2` (0.897). Ollama trả lời gồm danh sách môn học được mở và điều kiện đăng ký, kèm trích dẫn S1 tại Điều 8, khoản 2, trang 9. Lần đầu môi trường cô lập chặn kết nối tới Ollama. Chạy lại với quyền truy cập dịch vụ cục bộ đã hoàn tất cả truy xuất lẫn trả lời.

Kiểm tra ngữ nghĩa thủ công bao phủ tám mẫu sau sửa. Các mục còn lại đã qua kiểm tra cấu trúc và đối chiếu đoạn tự động, chưa được chấm nội dung từng mục. URL đã được đối chiếu với HTML lưu trong ZIP để tái lập ngoại tuyến, chưa kiểm tra HTTP từng URL trên website hiện hành. Hai truy vấn Python Docs và một câu PDF là các phép thử đầu cuối cụ thể. Tuần này chưa đo chất lượng truy xuất trên bộ câu hỏi độc lập, chưa chạy lại toàn bộ đánh giá PDF và chưa thử cài trên máy sạch không có model trong cache.
