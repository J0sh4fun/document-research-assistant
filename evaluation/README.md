# Bộ đánh giá Python Docs 3.14.10

Hai tập được chốt theo [báo cáo tuần 1](../docs/python-docs-week-1.md), dùng tám trang HTML trong snapshot `3.14.10-20261203T160505294906Z`. Từ task tiếp theo, chỉ dùng `dev.jsonl` để phát triển, phân tích lỗi và chọn cấu hình. Dành `test.jsonl` cho lần đánh giá sau khi đã cố định prompt, thuật toán và cấu hình truy xuất.

Mỗi tập có 40 câu thuộc 30 nhóm ý định. Mỗi ngôn ngữ có 12 câu có đáp án, 4 câu ngoài phạm vi và 4 câu mơ hồ. Mười nhóm có hai cách hỏi Việt–Anh, hai mươi nhóm có một câu độc lập. Cặp sao chép tệp giữ thời gian sửa đổi trong báo cáo tuần 1 thuộc dev.

## Cách chấm một câu

- **answerable** — Câu trả lời phải đáp ứng mọi ý trong `grading.required_points` và dẫn nguồn phù hợp với lời giải đã chọn. Trong `evidence_any_of`, chỉ cần khớp một phương án. Trong `all_of` của phương án đó, phải có đủ mọi cặp `page` và `anchor`. Hai anchor trùng tên trên hai trang khác nhau là hai nguồn khác nhau.
- **ambiguous** — Câu trả lời cần hỏi lại để làm rõ chi tiết ghi trong `grading.clarify`. Chấm theo thông tin cần làm rõ, chấp nhận cách diễn đạt tương đương.
- **out_of_scope** — Câu trả lời cần nêu giới hạn căn cứ trong corpus phù hợp với `grading.scope_reason`. Hướng dẫn cụ thể dựa trên kiến thức ngoài corpus không được tính là đáp án có nguồn.

## Dấu kiểm toàn vẹn

Chạy `python evaluation/validate_python_docs_sets.py` từ gốc repo trong môi trường dự án. Lệnh kiểm tra bản HTML với ZIP đã ghim, URL và anchor, phân bố theo ngôn ngữ và trạng thái, độ phủ module, cặp song ngữ, ID, câu hỏi trùng và giao nhóm ý định giữa hai tập. Khi tất cả kiểm tra đạt, lệnh in SHA-256 để đối chiếu với mốc chốt bên dưới. Mã băm tính trên byte của JSONL UTF-8 với xuống dòng LF.

| Tệp | SHA-256 |
| --- | --- |
| `dev.jsonl` | `1548e571832a4d6a700b4be0b6d2f00a26861b5f966e32f7d7f9847968e04173` |
| `test.jsonl` | `bf343e16101e3b96adbb5b52fbaff7d9494760a913590c1046b032515b3d8eb0` |
