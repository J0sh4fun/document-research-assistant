# Tuần 4 · Kiểm thử trợ lý tra cứu tài liệu

Ngày 03/12/2026. Đã tạo lại corpus từ hai PDF, thu được 29 đoạn có vector 384 chiều. FAISS lấy ba đoạn, Ollama chạy Qwen2.5 3B. Đáp án và trang nguồn được ghi trước khi chạy. Sáu đoạn chuẩn đã được đối chiếu trực tiếp với PDF.

## Kết quả

Trước sửa đạt 8/10. Sau sửa đạt 10/10 trên cùng bộ kiểm thử phát triển. Với cả sáu câu có đáp án, đoạn chuẩn đứng đầu và nội dung, trích dẫn, trang đều khớp. Bốn câu còn lại được chấm theo phản hồi cần có; chúng không có trang đáp án.

| # | Câu hỏi | Phản hồi thực tế | Hạng đoạn chuẩn | Nguồn được dẫn |
|---|---|---|---|---|
| 1 | Sinh viên đăng ký lớp môn học căn cứ vào đâu? | danh sách môn học được mở và điều kiện đăng ký của mỗi môn học | 1 | quy-che-tbd.pdf, Điều 8. Tổ chức đăng ký học tập, khoản 2, trang 9 |
| 2 | Theo Thông tư 17, một tín chỉ tương đương bao nhiêu giờ học tập định mức? | 50 giờ học tập định mức của người học | 1 | chuan-ctdt-17-2021.pdf, Điều 7. Khối lượng học tập, khoản 1, trang 5–6 |
| 3 | So với đơn ngành, chương trình song ngành phải cộng thêm tối thiểu bao nhiêu tín chỉ? | 30 tín chỉ | 1 | chuan-ctdt-17-2021.pdf, Điều 7. Khối lượng học tập, khoản 3, trang 6 |
| 4 | Theo quy chế trường, một năm học có bao nhiêu học kỳ chính? | mỗi năm học bao gồm 3 HK chính. | 1 | quy-che-tbd.pdf, Điều 7. Kế hoạch giảng dạy và học tập, khoản 2, trang 8 |
| 5 | Theo Thông tư 17, chuẩn đầu vào đại học yêu cầu tốt nghiệp trình độ nào? | tốt nghiệp trung học phổ thông hoặc trình độ tương đương | 1 | chuan-ctdt-17-2021.pdf, Điều 6. Chuẩn đầu vào của chương trình đào tạo, khoản 2, trang 5 |
| 6 | Trường phải công khai chương trình đào tạo cho người học vào những thời điểm nào? | Trường phải công khai chương trình đào tạo cho người học vào những thời điểm là trước khi tuyển sinh và khi bắt đầu khóa học. | 1 | quy-che-tbd.pdf, Điều 3. Chương trình đào tạo và thời gian học tập, khoản 3, trang 6 |
| 7 | Lệ phí cấp lại thẻ sinh viên là bao nhiêu đồng? | Chưa đủ thông tin trong tài liệu. | — | — |
| 8 | Số điện thoại trực tiếp của phòng tài vụ là gì? | Chưa đủ thông tin trong tài liệu. | — | — |
| 9 | Điều kiện đầu vào là gì? | Bạn muốn hỏi chuẩn đầu vào của bậc đại học, thạc sĩ hay tiến sĩ? | — | — |
| 10 | Cần bao nhiêu tín chỉ? | Bạn hỏi số tín chỉ đăng ký trong một học kỳ hay tổng số tín chỉ của một chương trình cụ thể? | — | — |

## Lỗi đã sửa và giới hạn

Câu 9 và 10 ban đầu đều báo thiếu thông tin. Đối với chủ đề chuẩn đầu vào và khối lượng tín chỉ, người học có thể bổ sung bậc học hoặc phạm vi để tiếp tục. Sau khi mô hình thiếu bằng chứng trả lời, CLI dùng hai quy tắc theo chủ đề của câu hỏi và các đoạn truy xuất để chọn câu hỏi làm rõ. Câu hỏi về một khoản phí hay số điện thoại vẫn nhận thông báo thiếu dữ kiện và không có nguồn trích dẫn.

Cách sửa này đã được điều chỉnh trên chính bộ 10 câu. Những cách diễn đạt khác hoặc chủ đề khác vẫn có thể bị bỏ sót. Ở tháng tiếp theo, giữ bộ này để kiểm tra hồi quy và đánh giá thêm trên một tập câu độc lập.

Kiểm tra thêm bằng CLI với câu hỏi mới về ngành chính – ngành phụ cho kết quả 15 tín chỉ, dẫn đúng Thông tư 17, Điều 7 khoản 3, trang 6.

[Bộ câu hỏi và đáp án](../labs/2026-12-03/evaluation/cases.json) · [Lượt chạy ban đầu](evaluation-baseline.json) · [Lượt chạy cuối, gồm top 3 và trích dẫn](evaluation-results.json) · [Hướng dẫn chạy và demo](../README.md)
