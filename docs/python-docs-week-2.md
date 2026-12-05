# Tuần 2 · So sánh dense và hybrid trên Python Docs

**Cấu hình mặc định cho tuần 3 là `--retriever dense`, top 3.** Dense có **9/24** câu có đáp án được chấm đúng, đủ và có lời trích chứng minh, so với **8/24** của hybrid. Hybrid giảm số lượt trả lời chứa ý thiếu căn cứ từ **12/24** xuống **10/22** và giảm p95 từ **17,782 s** xuống **15,768 s**. Chênh lệch chất lượng quyết định lựa chọn trước khi xét p95.

## Phép đo trên dev

Mỗi cấu hình chạy cùng 40 câu theo thứ tự gốc, gồm 24 câu có đáp án, 8 câu mơ hồ và 8 câu ngoài phạm vi. Chạy dense trước, hybrid sau trên cùng máy. Cả hai phiếu đã được chấm theo bốn tiêu chí và có đủ 40 mục. Điểm chấm trước được dùng lại khi câu hỏi, nội dung phản hồi, lời trích và URL khớp. Các phản hồi còn lại được đọc và chấm theo cùng tiêu chí. Phiếu dùng mã xáo thứ tự, tên cấu hình nằm trong thư mục kết quả riêng.

- **Recall@k** lấy k đoạn đầu, rồi gộp các cặp trang–anchor trùng. Với mỗi câu có đáp án, lấy tỷ lệ nguồn bắt buộc tìm được cao nhất trong các phương án nguồn chuẩn. Tử số trong bảng là tổng điểm Recall của các câu có đáp án, có thể lẻ khi chỉ tìm được một phần của một phương án. Cột đủ nguồn đếm số câu thỏa trọn ít nhất một phương án.
- **Đúng, đủ, có bằng chứng** yêu cầu trạng thái `answered` và điểm đạt trên cả độ đúng, độ đủ và khả năng lời trích chứng minh ý trả lời. Ngôn ngữ được chấm riêng.
- **Trả lời thiếu căn cứ** đếm phản hồi `answered` có ít nhất một ý quan trọng mà lời trích chỉ hỗ trợ một phần hoặc không hỗ trợ, hoặc trả lời một câu ngoài phạm vi. Mẫu số là số phản hồi `answered`. Một câu trả sai nhu cầu nhưng lời trích chứng minh điều nó thực sự nói vẫn trượt độ đúng.
- **Hỏi lại đúng** yêu cầu `needs_clarification` và câu hỏi phụ nêu đúng, đủ chi tiết còn thiếu trong tiêu chí chấm. Mẫu số là số câu mơ hồ.

| Cấu hình | Nhóm | Recall@1 | Recall@3 | Đủ nguồn @1 | Đủ nguồn @3 | Đúng, đủ, có bằng chứng | Trả lời thiếu căn cứ | Hỏi lại đúng |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Dense | Việt | 3,5/12 (29,2%) | 8/12 (66,7%) | 3/12 | 8/12 | 4/12 | 6/11 | 2/4 |
| Dense | Anh | 8,5/12 (70,8%) | 10/12 (83,3%) | 8/12 | 10/12 | 5/12 | 6/13 | 3/4 |
| **Dense** | **Tổng** | **12/24 (50,0%)** | **18/24 (75,0%)** | **11/24** | **18/24** | **9/24** | **12/24** | **5/8** |
| Hybrid | Việt | 4,5/12 (37,5%) | 8/12 (66,7%) | 4/12 | 8/12 | 4/12 | 6/10 | 1/4 |
| Hybrid | Anh | 6,5/12 (54,2%) | 10/12 (83,3%) | 6/12 | 10/12 | 4/12 | 4/12 | 3/4 |
| **Hybrid** | **Tổng** | **11/24 (45,8%)** | **18/24 (75,0%)** | **10/24** | **18/24** | **8/24** | **10/22** | **4/8** |

| Cấu hình | Nhóm | Đúng trạng thái | Đạt mọi tiêu chí áp dụng | Lỗi thực thi | Lỗi kiểm tra mã nguồn hoặc lời trích |
|---|---|---:|---:|---:|---:|
| Dense | Việt | 16/20 | 8/20 | 0/20 | 0/20 |
| Dense | Anh | 17/20 | 11/20 | 0/20 | 0/20 |
| **Dense** | **Tổng** | **33/40** | **19/40** | **0/40** | **0/40** |
| Hybrid | Việt | 15/20 | 8/20 | 0/20 | 0/20 |
| Hybrid | Anh | 16/20 | 10/20 | 0/20 | 0/20 |
| **Hybrid** | **Tổng** | **31/40** | **18/40** | **0/40** | **0/40** |

Cả hai đủ nguồn trong top 3 ở cả hai câu cho **4/6** cặp song ngữ có đáp án. Lỗi kiểm tra tự động bằng 0 chỉ xác nhận mã nguồn và lời trích nguyên văn. Số lượt thiếu căn cứ ở bảng đầu đến từ chấm nội dung.

| Thời gian sau khởi động (giây) | Mẫu mỗi cấu hình | Dense p50 | Dense p95 | Hybrid p50 | Hybrid p95 |
|---|---:|---:|---:|---:|---:|
| Toàn lượt, Việt | 20 | 6,073 | 16,032 | 3,105 | 14,734 |
| Toàn lượt, Anh | 20 | 7,926 | 19,903 | 6,704 | 15,891 |
| Toàn lượt, tổng | 40 | 7,926 | 17,782 | 5,860 | 15,768 |
| Riêng truy xuất | 40 | 0,023 | 0,029 | 0,027 | 0,033 |
| Riêng trả lời | 40 | 7,896 | 17,758 | 5,830 | 15,735 |

Khởi động mất **29,960 s** với dense và **11,354 s** với hybrid. Ollama đã được dùng ở lượt dense trước khi bắt đầu hybrid, nên thời gian này không dùng để suy ra chênh lệch khởi động lạnh. Phí API trực tiếp là **0 USD mỗi lượt 40 câu**.

## Các khác biệt giữa hai cấu hình

Thứ tự hoặc thành phần top 3 khác ở **34/40** câu. Nội dung, trạng thái, URL hoặc lời trích thay đổi ở **18/40** câu. Chấm tay cho điểm khác ở **12/40** câu. Những thay đổi làm dịch chuyển số câu đúng, đủ và có bằng chứng là hybrid đạt thêm dev-021 nhưng mất dev-012 và dev-025.

| Hiện tượng | Câu | Quan sát |
|---|---|---|
| Thiếu nguồn chuẩn trong top 3 | dev-004, dev-009 | Cả hai chế độ bỏ sót lần lượt `csv.DictReader` và mục lớp `TemporaryDirectory`. Dense trả nhầm API, hybrid từ chối. Hai lượt từ chối giảm khẳng định thiếu căn cứ dù vẫn bỏ lỡ câu có đáp án. |
| Lấy mục gần chủ đề nhưng sai thao tác | dev-010 | Hybrid lấy mục `TemporaryDirectory.cleanup` và trả cách dọn thủ công. Lời trích chứng minh thao tác đó, còn câu hỏi cần cơ chế dọn tự động khi thoát `with`. |
| Tìm lại hoặc đánh rơi đúng mục | dev-021, dev-025 | Hybrid đưa `Path.cwd` lên hạng 2 và trả lời đúng dev-021. Ở dev-025, hybrid đánh rơi `Path.read_bytes` khỏi top 3 và trả nhầm `Path.open`, vốn trả đối tượng tệp. |
| Sinh hoặc chọn trích đoạn sai dù đã lấy đúng mục | dev-007, dev-012, dev-026, dev-029, dev-031 | Cả hai lấy đủ cặp `json.dump` và `json.dumps` ở dev-007 nhưng dẫn câu về khóa JSON. Hybrid từ chối dev-012 dù `BytesIO.getbuffer` đứng đầu. Hybrid có `StringIO` ở dev-026 nhưng bỏ bước tua đến cuối bộ đệm, dùng `followlinks` thay vì sửa `dirnames` ở dev-029, và đưa ra hai ý mâu thuẫn về `copystat` và `copy2` ở dev-031. |
| Xử lý trạng thái và câu hỏi phụ | dev-014, dev-019, dev-035, dev-037 | Cả hai gán API của `csv` cho `pandas.read_csv` ở dev-014. Hybrid ít hơn một câu hỏi lại đúng vì dev-019 bị từ chối. Hybrid nhận diện đúng câu ngoài phạm vi PyArrow ở dev-035. Dev-037 có nhãn hỏi lại ở cả hai cấu hình, nhưng đều thiếu yêu cầu một dòng CSV mẫu và kết quả thực tế/mong muốn. |
| Thay đổi chi tiết nhưng giữ mức chất lượng | dev-022, dev-023, dev-024, dev-028 | Hybrid nêu đúng `os.scandir` ở dev-022 nhưng phần trả lời chưa nói rõ iterator gồm các `DirEntry`. Hai cấu hình cùng đạt ở dev-023 và dev-024. Ở dev-028, cả hai nêu lúc chuyển dữ liệu xuống đĩa nhưng bỏ ý lưu trong bộ nhớ ban đầu khỏi câu trả lời. |

## Đọc lại ví dụ copy2

| Truy vấn | Hạng mục riêng `shutil.copy2` theo dense | Hạng BM25 | Hạng sau hybrid | Chấm chất lượng trả lời |
|---|---:|---:|---:|---|
| dev-001, Việt | 41/595 | 0 kết quả | Ngoài 30 ứng viên, dùng dense | Cả hai đạt |
| dev-002, Anh | 10/595 | 1/30 | 4/44 | Cả hai đạt |

Câu hỏi chỉ yêu cầu sao chép tệp và cố giữ mtime. `Path.copy(..., preserve_metadata=True)` ở top 3 đáp ứng nhu cầu và cả hai chế độ dẫn đúng câu mô tả giới hạn hỗ trợ của nền tảng. Ở tiếng Anh, cả hai còn nêu `shutil.copy2()` qua lời giới thiệu trong mục `shutil.copy`. Phương án đủ nguồn khi chấm là `Path.copy`. Nếu chỉ chấm phương án `shutil.copy2`, tiêu chí nguồn yêu cầu cả `shutil.copy2` và `shutil.copystat`. Hạng riêng của `copy2` vì thế là chỉ số chẩn đoán hữu ích cho truy vấn tìm đúng API, trong khi kết quả chấm theo nhu cầu thực tế hòa **2/2** ở mỗi cấu hình.

## Cấu hình và tái lập

| Thành phần | Giá trị cố định |
|---|---|
| Snapshot | Python `3.14.10`, `3.14.10-20261203T160505294906Z`, 595 đoạn |
| E5 và FAISS | `intfloat/multilingual-e5-small` revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`, `IndexFlatIP`, 384 chiều |
| Ollama | `0.40.21`, `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b` |
| Sinh | `temperature=0`, `seed=42`, `num_ctx=8192`, `num_predict=768`, timeout 180 giây |
| Prompt và luồng trả lời | Cùng `answer.py`, SHA-256 `e5d2aedccf6f16dbb719d216fbae4f9c38d2d867d6c3169da544acb2dbf04b3f` |
| Dense và hybrid | Cùng top 3. Hybrid lấy 30 ứng viên mỗi nhánh, BM25 `k1=1.5`, `b=0.75`, RRF `k=60`. Cả hai lượt tắt `--rerank`. |
| Máy và môi trường | Cùng máy Windows build `26300`, Intel Core i7-9850H, 12 luồng logic, Python `3.13.5`, `sentence-transformers 5.7.0`, `faiss-cpu 1.16.0`, `torch 2.15.0` |
| SHA-256 của dev | `1548e571832a4d6a700b4be0b6d2f00a26861b5f966e32f7d7f9847968e04173` |
| SHA-256 của chunks | `baf0c7786207c338d99202bdace272be45afa0f9e54c48747fef3122bfe59b6d` |
| SHA-256 của FAISS | `44f5f29b24b3251d663e2e59d4af4e09b182184515a1e928fdd3210e88a29c5b` |

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONHASHSEED = '0'
$env:HF_HUB_DISABLE_PROGRESS_BARS = '1'
$index = 'data/python-docs/indexes/week1-audit'
foreach ($mode in 'dense','hybrid') {
    .\.venv\Scripts\python.exe evaluation/evaluate.py $index --offline --retriever $mode --output "data/python-docs/evaluation/week2-repro/$mode"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
Get-FileHash evaluation/test.jsonl -Algorithm SHA256
```

Kết quả từng câu, phiếu đã chấm và metadata của lượt này nằm ở `data/python-docs/evaluation/week2/dense/` và `data/python-docs/evaluation/week2/hybrid/`. Nhật ký điểm chấm theo ID câu nằm ở `data/python-docs/evaluation/week2/manual-results.json`.

SHA-256 của `evaluation/test.jsonl` sau thí nghiệm là `bf343e16101e3b96adbb5b52fbaff7d9494760a913590c1046b032515b3d8eb0`, trùng giá trị Task 1 tại commit `2548485`. Tập test chỉ được đọc để tính mã băm.

## Hạn chế

Dev gồm 40 câu thuộc 30 nhóm ý định, trên tám module. Các biến thể song ngữ có liên quan với nhau, nên không xem 40 câu như 40 mẫu độc lập khi suy rộng. Chênh lệch chất lượng quyết định là một câu có đáp án. Chấm tay dựa trên rubric và một lượt đối chiếu, chưa đo độ đồng thuận giữa người chấm. Độ trễ đến từ một lượt tuần tự trên một máy, với dense chạy trước hybrid. Các mẫu phụ thuộc vào độ dài phản hồi và số lần gọi Ollama. Kết luận chọn mặc định áp dụng cho cấu hình và tập dev đã ghi ở trên.
