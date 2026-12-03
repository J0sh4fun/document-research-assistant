# Gọi LLM và kiểm tra câu trả lời có nguồn

Bài tập dùng một đoạn quy chế **giả định** về thủ tục phúc khảo, ký hiệu `S1`. Số ngày và nơi nộp trong ví dụ chỉ phục vụ kiểm thử. Mục tiêu là kiểm chứng câu trả lời khi đã biết đoạn nguồn. Bước tự tìm đoạn trong nhiều tài liệu sẽ được bổ sung ở các buổi sau.

## Chạy trên máy

Cần Python 3.10 trở lên, Pydantic 2 và Ollama đang chạy. Từ thư mục gốc của repo, cài phần còn thiếu rồi chạy bài tập.

```powershell
python -m pip install "pydantic>=2,<3"
ollama pull qwen2.5:3b
python labs/2026-12-03/llm/ask.py
```

Lệnh cuối gửi hai câu hỏi độc lập qua API cục bộ. Mã thoát 0 cho biết cả hai đạt yêu cầu. Để thử câu hỏi riêng, chạy:

```powershell
python labs/2026-12-03/llm/ask.py "Quy chế có nêu cách nộp đơn trực tuyến không?"
```

## Đọc một lượt gọi API

1. Đọc `payload` trong `ask.py`. Tin nhắn hệ thống nêu quy tắc trả lời. Tin nhắn người dùng mang theo câu hỏi và đoạn nguồn. Mỗi lần gọi đều gửi lại đoạn nguồn.
2. Theo dõi trường `format`. Python gửi JSON Schema của lớp `Answer` cho Ollama. Pydantic đọc phản hồi và kiểm tra kiểu dữ liệu cùng các mã nguồn hợp lệ.
3. Đối chiếu nội dung. Vì nguồn chỉ có một câu, bài tập yêu cầu trích nguyên câu hoặc báo thiếu thông tin. Hai câu thử có đáp án kỳ vọng để phát hiện trường hợp mô hình chọn sai dù JSON hợp lệ. Với câu hỏi tự nhập, người học tự đánh giá độ liên quan.

## Kết quả đã kiểm chứng với Qwen2.5 3B

| Câu hỏi | Kết quả | Nguồn |
|---|---|---|
| Sinh viên nộp đơn phúc khảo ở đâu và trong thời hạn bao lâu? | Sinh viên nộp đơn phúc khảo tại Phòng Đào tạo trong vòng 7 ngày kể từ ngày công bố điểm. | `["S1"]` |
| Lệ phí phúc khảo là bao nhiêu tiền? | Chưa đủ thông tin trong tài liệu | `[]` |

Ở lần chạy đầu, mô hình chèn nhãn `[S1]` vào đầu câu trả lời dù đã điền đúng trường nguồn. JSON hợp lệ nhưng phép so sánh với nguyên văn đã phát hiện lỗi. Sau khi làm rõ vị trí ghi mã nguồn trong prompt, cả hai câu đều đạt.

Để tự luyện, đặt lại câu hỏi đầu bằng từ khác, sau đó hỏi thêm một chi tiết còn thiếu như hình thức nộp đơn. Dự đoán kết quả trước khi chạy và so sánh với đoạn S1.

Tài liệu học: [Ollama – Structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Qwen2.5 3B – ví dụ gọi API](https://ollama.com/library/qwen2.5:3b).
