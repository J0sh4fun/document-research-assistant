# Thử nghiệm dense và hybrid trên cặp copy2

Thử nghiệm dùng hai truy vấn nguyên văn từ báo cáo tuần 1, cũng là dev-001 và dev-002. Cả hai nhánh dùng 595 đoạn tiếng Anh của chỉ mục `week1-audit` từ snapshot `3.14.10-20261203T160505294906Z`. Bản thử dùng truy vấn gốc và chế độ mặc định của từng retriever.

## Tham số

| Thành phần | Giá trị |
|---|---|
| Dense (A) | `intfloat/multilingual-e5-small` tại revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`, vector chuẩn hóa 384 chiều, `FAISS IndexFlatIP` |
| BM25 (nhánh từ khóa của B) | `k1=1.5`, `b=0.75`, IDF dương theo `log1p((N - df + 0.5)/(df + 0.5))`. Mỗi từ khóa khác nhau của truy vấn đóng góp một lần. |
| Dữ liệu BM25 | Tên module, tên API, chữ ký và `source_text`, ghép theo thứ tự này. Token dùng `casefold` và giữ cả định danh có dấu chấm lẫn từng thành phần. |
| Hybrid (B) | Tối đa 30 ứng viên mỗi nhánh. Cộng `1/(60 + rank)` theo ID đoạn, với hạng bắt đầu từ 1. Khi bằng điểm, ưu tiên thứ tự dense, sau đó thứ tự BM25. BM25 rỗng thì dùng thứ tự và điểm dense. |
| Đoạn xuất ra | 3 |
| SHA-256 của `chunks.jsonl` | `baf0c7786207c338d99202bdace272be45afa0f9e54c48747fef3122bfe59b6d` |

## Lệnh tái lập

```powershell
$env:PYTHONUTF8 = '1'
$index = 'data/python-docs/indexes/week1-audit'
$cases = Get-Content -Encoding utf8 evaluation/dev.jsonl | Select-Object -First 2 | ConvertFrom-Json
foreach ($case in $cases) {
    foreach ($mode in 'dense','hybrid') {
        $case.id
        .\.venv\Scripts\rag-project.exe search $index $case.question --offline --retriever $mode --show-ranks --rank-of shutil.copy2
        .\.venv\Scripts\rag-project.exe ask $index $case.question --offline --retriever $mode
    }
}
```

## Thứ hạng thực tế

| Truy vấn | Hạng của `shutil.copy2` theo dense | Hạng BM25 | Hạng đầu ra hybrid |
|---|---:|---:|---:|
| dev-001 (vi) | 41/595 | 0 kết quả khớp | Ngoài 30 ứng viên, dùng dense |
| dev-002 (en) | 10/595 | 1/30 | 4/44 |

| Chế độ | Truy vấn | Top 3 theo thứ tự |
|---|---|---|
| Dense | vi | `pathlib.Path.copy`, `Copying, moving and deleting`, `os.timerfd_settime` |
| Hybrid | vi | `pathlib.Path.copy`, `Copying, moving and deleting`, `os.timerfd_settime` |
| Dense | en | `pathlib.Path.copy`, `shutil.copy`, `os.utime` |
| Hybrid | en | `shutil.copy`, `pathlib.Path.copy`, `os.utime` |

Với câu tiếng Anh, đoạn `shutil.copy2` có điểm RRF `0.030679`, tổng của đóng góp hạng 10 dense và hạng 1 BM25. Nó tăng sáu hạng nhưng vẫn nằm ngoài ba đoạn gửi cho `ask`. Với câu tiếng Việt, BM25 không có đoạn khớp, và top 3 cùng điểm ở hai chế độ khớp kết quả tuần 1.

Với truy vấn đối chứng chỉ gồm `shutil.copy2`, đoạn API đứng hạng 1 ở dense, BM25 và RRF.

Cả bốn lượt `ask` trả `answered` với mã thoát 0. Hai lượt tiếng Việt dẫn cùng định nghĩa `Path.copy` ở S1. Hai lượt tiếng Anh cũng dùng định nghĩa này, ở S1 với dense và S2 với hybrid, đồng thời dẫn lời giới thiệu `copy2()` trong mục `shutil.copy`. Định nghĩa riêng của `shutil.copy2` vẫn nằm ngoài top 3 ở cả hai chế độ.
