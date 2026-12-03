# Chuẩn bị tài liệu và tạo embedding tiếng Việt

Mục tiêu là biến một khoản trong PDF thành một vector và từ vector tìm lại đúng khoản, kể cả khi nội dung vắt sang trang kế tiếp. Bộ thực hành dùng hai bản PDF năm 2021 và trích bảy điều sau đây.

| PDF trong thư mục pdf | Phạm vi trích | Nguồn tải |
|---|---|---|
| chuan-ctdt-17-2021.pdf | Điều 4–7 về mục tiêu, chuẩn đầu ra, chuẩn đầu vào và khối lượng học tập | [Thông tư 17/2021/TT-BGDĐT, bản lưu tại TUEBA](https://tueba.edu.vn/uploads/2021/Thong-tu-17-2021-TT-BGDDT-1834969545.pdf) |
| quy-che-tbd.pdf | Điều 3, 7, 8 về chương trình, thời gian học, kế hoạch giảng dạy và đăng ký môn học | [Quy chế đào tạo của Trường Đại học Thái Bình Dương](https://tbd.edu.vn/wp-content/uploads/2024/05/Quy-che-dao-tao-dai-hoc_TBD_theo_TT08.pdf) |

## Chạy từ thư mục gốc rag-project

```powershell
.\.venv\Scripts\python -m pip install -r labs/2026-12-03/embeddings/requirements.txt
.\.venv\Scripts\python labs/2026-12-03/embeddings/build.py
```

Lần đầu cần tải mô hình Hugging Face hoặc dùng bản đã có trong cache. Khi đã có đủ mô hình, có thể đặt `$env:HF_HUB_OFFLINE='1'` trước khi chạy. Hai PDF nguồn đã nằm trong thư mục bài tập.

## Cách đọc kết quả

1. pypdf đọc từng trang. Chương trình ghép các dòng trong cùng một khoản, giữ các điểm a, b, c cùng câu dẫn và lưu cả trang bắt đầu lẫn trang kết thúc. Số trang tính từ 1 trong trình xem PDF.
2. Mỗi đầu vào cho E5 bắt đầu bằng `passage: `, tiếp theo là tên tài liệu, tiêu đề điều và nguyên văn đã chuẩn hóa khoảng trắng. Chương trình kiểm tra giới hạn token trước khi mã hóa.
3. Tệp `corpus.npz` chứa `passages` (các chuỗi JSON), `vectors` (ma trận float32) và `model`. Hàng thứ i của ma trận thuộc đoạn thứ i. Mỗi đoạn có mã, tên PDF, tên tài liệu, tiêu đề điều, số khoản, phạm vi trang và nội dung.
4. Câu hỏi thử được mã hóa riêng với tiền tố `query: `. Tích vô hướng của hai vector đã chuẩn hóa bằng độ tương đồng cosine. Script in mã của đoạn gần nhất để kiểm tra nhanh trước khi xây chỉ mục ở tuần 3.

Đọc đoạn đầu cùng kích thước vector từ thư mục gốc:

```powershell
.\.venv\Scripts\python -c "import json,numpy as np; d=np.load('labs/2026-12-03/embeddings/corpus.npz'); print(json.loads(d['passages'][0])); print(d['vectors'].shape)"
```

Tài liệu học: [pypdf – Extract Text from a PDF](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) · [Multilingual E5 Small – model card và quy ước tiền tố](https://huggingface.co/intfloat/multilingual-e5-small).
