# Truy xuất và trả lời có dẫn nguồn

Chạy từ thư mục gốc của rag-project bằng PowerShell. Cần bộ dữ liệu corpus ở embeddings, môi trường Python và Ollama đang chạy với mô hình qwen2.5:3b.

```powershell
.\.venv\Scripts\python -m pip install -r labs/2026-12-03/retrieval/requirements.txt
ollama pull qwen2.5:3b
.\.venv\Scripts\python labs/2026-12-03/retrieval/ask.py "Sinh viên đăng ký lớp môn học căn cứ vào đâu?"
```

Script mặc định đọc [corpus](../embeddings/corpus.npz). Có thể thêm `--corpus DUONG_DAN_NPZ` để chọn corpus cùng định dạng. Nếu cần tạo lại dữ liệu, xem [bài embeddings](../embeddings/README.md). Khi mô hình E5 đã có trong cache, có thể đặt `$env:HF_HUB_OFFLINE='1'` để chạy ngoại tuyến.

## Theo dõi một câu hỏi

1. Nạp các vector và tạo chỉ mục FAISS IndexFlatIP trong bộ nhớ. Dùng mô hình ghi trong corpus để mã hóa câu hỏi với tiền tố `query: `. Các vector đều có độ dài 1 nên tích vô hướng cho điểm cosine.
2. In ba đoạn có điểm cao nhất kèm mã đoạn, tên PDF, điều, khoản và trang. Nhãn S1–S3 chỉ có nghĩa trong lần hỏi hiện tại.
3. Gửi câu hỏi và các đoạn này cho Ollama. Mỗi ý trả lời phải có mã nguồn và phần văn bản trích dẫn. Chương trình kiểm tra mã thuộc tập đã gửi và trích dẫn xuất hiện trong đoạn đó, rồi lấy vị trí PDF từ metadata. Để kiểm tra ý nghĩa, đọc câu trả lời cạnh trích dẫn.
4. Khi mô hình trả danh sách ý rỗng, chương trình báo thiếu thông tin. Hãy thử câu hỏi về lệ phí cấp lại thẻ sinh viên để quan sát ba đoạn gần nhất ngay cả khi chúng không chứa đáp án.

Tài liệu học: [FAISS – Getting started](https://github.com/facebookresearch/faiss/wiki/Getting-started) · [Hugging Face – Semantic search with FAISS](https://huggingface.co/learn/llm-course/chapter5/6).

Tuần 4 bổ sung trường hợp câu hỏi có nhiều cách hiểu. Trợ lý có thể hỏi lại để xác định phạm vi trước khi đưa ra đáp án. Xem [bảng kiểm thử](../../../docs/evaluation-report.md).
