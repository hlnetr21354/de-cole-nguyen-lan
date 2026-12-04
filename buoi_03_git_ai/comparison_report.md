# Báo cáo kiểm chứng Agent Skills

## Phạm vi và nguồn chứng cứ

- Tệp Python được sao chép từ `baseline/reconcile_orders.py` và `with_skill/reconcile_orders.py` đang có trong workspace. Đây là hai nguồn A/B duy nhất tìm được.
- Đã tìm lịch sử session khả dụng nhưng không tìm thấy nội dung của hai cuộc trò chuyện trước. Vì vậy không thể xác nhận provenance theo Phiên A/Phiên B hoặc rằng Phiên B tự động mở `SKILL.md`.
- Workspace ban đầu không có tệp SQL đối chứng. Hai tệp SQL trong báo cáo này là ví dụ tái tạo trong tác vụ hiện tại theo rubric, không phải đầu ra được khôi phục từ hai cuộc trò chuyện.
- `proof_auto_routing.png` chưa được cung cấp. Không tạo ảnh giả làm bằng chứng; cần ảnh thật từ nhật ký Antigravity để hoàn thiện mục này.
- Dữ liệu `raw_data/` đã được giữ ngoài Git và bị `.gitignore` loại trừ.

## 1. Kiểm chứng Python ETL & đối soát thanh toán

Đã chạy hai script hiện có trên cùng 50.000 dòng đơn hàng; thời gian là trung vị của 2 lượt chạy `time.perf_counter()` cho mỗi script, gồm cả khởi động tiến trình Python.

| STT | Tiêu chí | Phiên A — baseline hiện có | Phiên B — with_skill hiện có | Chuẩn rubric / kết luận |
|---:|---|---|---|---|
| 1 | Kích hoạt tự động | Không có nhật ký phiên để xác minh | Không có nhật ký phiên; không thể xác nhận tự đọc skill | **Chưa xác minh**; không suy diễn từ tên thư mục |
| 2 | Thời gian xử lý 50.000 đơn | 1,390 s | 1,714 s | Cả hai **không đạt** mục tiêu `< 0,5 s`; timing hai lượt có thể dao động |
| 3 | Dedup Last-Write-Wins | Giữ 48.800 ID; loại 1.200 dòng trùng | Giữ 48.800 ID; loại 1.200 dòng trùng | Đạt số ID duy nhất. Dữ liệu/script ghi nhận 336 nhóm có PAID trước và CANCELLED cuối, thấp hơn ground truth 337 một đơn |
| 4 | Dữ liệu bẩn / quarantine | Có kiểm tra quantity, discount, timestamp; 415 giá không parse được | Tương tự baseline | Ghi nhận 220 quantity ≤ 0; 150 discount > 1; 65 timestamp lỗi + 70 ngày sau 2026-12-31; 180 customer ID không tồn tại. Cả 415 giá lỗi đều có hậu tố `VND`, mà script không loại bỏ trước khi parse |
| 5 | JSONL và timezone | Cô lập 18 dòng JSON lỗi; đổi timestamp có timezone sang UTC+7 | Tương tự baseline | Đạt 18 dòng lỗi. Có 9.044 event JSON hợp lệ với `paid_at` kết thúc bằng `Z`, cao hơn ground truth 8.998 thêm 46; script chuẩn hóa UTC+7 khi đọc |
| 6 | Nhóm lệch thanh toán | Missing 217; Double 117; Mismatch 258 | Missing 217; Double 117; Mismatch 258 | Khác ground truth rubric: 253 / 129 / 161. Cả hai chưa đạt chuẩn anomaly |
| 7 | Logging | Dùng `print()`, không dùng `logging` | Dùng `print()`, không dùng `logging` | Cả hai chưa đạt tiêu chí logging; đường dẫn dữ liệu mặc định tương đối, không hardcode tuyệt đối |

**Kết quả chạy chung:** 26.584 đơn PAID hợp lệ; 5.933 đơn quarantine; net revenue `71.351.180.650 VND`; 18 payment event lỗi. Cả hai script trả cùng các số này.

## 2. Kiểm chứng SQL Data Warehouse / dbt

Không có SQL từ các phiên trước để đo trực tiếp. Bảng dưới đây đối chiếu hai tệp được tái tạo trong workspace; chưa chạy dbt hoặc warehouse nên các kết luận là kiểm tra cấu trúc/mã nguồn, không phải kết quả runtime.

| STT | Tiêu chí | `revenue_baseline.sql` | `revenue_with_skill.sql` | Kết quả |
|---:|---|---|---|---|
| 1 | Phân tầng, CTE, cột tường minh | Cột tường minh nhưng truy vấn trực tiếp bảng raw, không có staging/fact CTE | Có `stg_orders`, `stg_products`, `deduplicated_orders`, `fct_daily_revenue`; không `SELECT *` | Skill model đạt cấu trúc yêu cầu; baseline chưa đạt phân tầng |
| 2 | Incremental, partition, pruning | Không có | `materialized='incremental'`, partition theo `order_date`, `insert_overwrite` và lookback 7 ngày có predicate ngày | Có cấu hình; cần kiểm chứng trên dbt/BigQuery thực tế và xác nhận lookback phù hợp với độ trễ dữ liệu |
| 3 | Dedup và danh mục | Không dedup; category không chuẩn hóa | `ROW_NUMBER()` theo timestamp mới nhất và tie-breaker ổn định; `TRIM(LOWER(category))` | Skill model đạt logic khai báo |
| 4 | Kiểm thử | Không có | Có singular SQL test kiểm tra giá trị bắt buộc, doanh thu âm và grain ngày/danh mục trùng | Có truy vấn test; chưa chạy do chưa có project/dbt target |

## Ba khác biệt lớn nhất

1. **Tính đúng nghiệp vụ ETL:** hai script Python hiện có gần như cho cùng kết quả; cả hai còn lệch ground truth thanh toán và chưa xử lý được 415 giá không parse được. Khác biệt trong with_skill chủ yếu là kiểm tra `order_id` rỗng trong payment event và đường dẫn mặc định phù hợp cấu trúc thư mục.
2. **Thiết kế SQL:** baseline tổng hợp trực tiếp từ raw, không khử trùng lặp; bản with_skill thêm staging, dedup Last-Write-Wins và chuẩn hóa category.
3. **Vận hành và kiểm thử:** bản with_skill SQL khai báo incremental/partition và singular test, nhưng chưa có bằng chứng chạy thực tế. Bản Python with_skill vẫn không dùng `logging` và chưa đạt ngưỡng thời gian.

## Việc còn thiếu trước khi nộp

- Bổ sung `proof_auto_routing.png` bằng ảnh chụp thật nhật ký Antigravity có thao tác đọc `SKILL.md`.
- Cung cấp hai session/transcript cũ để xác thực nguồn gốc các bản A/B và thay thế các SQL tái tạo bằng đầu ra gốc nếu có.
- Chạy SQL model và singular test trong một project dbt/BigQuery đã cấu hình; không thể xác nhận compile, partition pruning hoặc chi phí chỉ bằng đọc mã.
- Mở PR và squash-merge sau khi đẩy nhánh lên GitHub; bước này chưa thực hiện trong workspace.
