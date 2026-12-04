# ĐẶC TẢ NGHIỆP VỤ & BỘ DỮ LIỆU THỰC HÀNH MODULE 1 (PYTHON FOR DATA ENGINEERING)

**Hệ thống:** GlobalMart Vietnam — Đối soát Đơn hàng, Khách hàng & Thanh toán Đa kênh  
**Phạm vi áp dụng:** Xuyên suốt Module 1 (Buổi 04 đến Buổi 08)

---

## 1. Bối cảnh nghiệp vụ

GlobalMart vận hành nền tảng thương mại điện tử đa kênh (`WEB`, `APP_IOS`, `APP_ANDROID`, `SHOPEE`, `TIKTOK`). Hằng ngày, hệ thống phát sinh hàng chục nghìn đơn hàng, giao dịch thanh toán qua nhiều cổng (`VNPAY`, `MOMO`, `ZALOPAY`, `STRIPE_CARD`, `BANK_TRANSFER`) và nhật ký ứng dụng (application logs).

Phòng Data Engineering cần xây dựng một **Mini ETL Pipeline bằng Python thuần** (chưa sử dụng database hoặc framework phân tán) nhằm:
1. Làm sạch, chuẩn hóa và kiểm định tính hợp lệ của dữ liệu thô từ nhiều định dạng (`CSV`, `JSONL`, `TXT`, `LOG`).
2. Hợp nhất thông tin đơn hàng với danh mục sản phẩm, hồ sơ khách hàng và danh sách tài khoản bị hạn chế (blacklist).
3. Đối soát doanh thu giữa hệ thống đơn hàng (`orders_raw.csv`) và sự kiện thanh toán thực tế (`payment_events.jsonl`) để phát hiện sai lệch tài chính.
4. Đảm bảo chương trình chạy **đúng luồng nghiệp vụ** và **tối ưu thời gian thực thi / bộ nhớ** khi quy mô dữ liệu tăng lớn.

---

## 2. Cấu trúc thư mục & Từ điển dữ liệu (`raw_data/`)

| Tệp dữ liệu | Định dạng | Quy mô | Mô tả & Các trường chính |
| :--- | :---: | ---: | :--- |
| `products.csv` | CSV | 2.000 dòng | Danh mục sản phẩm: `product_id`, `sku`, `product_name`, `category`, `unit_price_vnd`, `cost_price_vnd`, `tax_rate`, `is_active` |
| `customers.csv` | CSV | 15.000 dòng | Hồ sơ khách hàng: `customer_id`, `full_name`, `phone`, `email`, `city`, `tier`, `registered_at` |
| `blacklist_customers.txt` | Text | 1.500 dòng | Danh sách mỗi dòng 1 `customer_id` thuộc diện nghi ngờ gian lận / bị khóa giao dịch |
| `orders_raw.csv` | CSV | 50.000 dòng | Dữ liệu đơn hàng thô (có bản ghi gửi lặp do cơ chế retry webhook): `order_id`, `customer_id`, `product_id`, `quantity`, `unit_price`, `discount_pct`, `order_timestamp`, `status`, `channel`, `coupon_code` |
| `payment_events.jsonl` | JSON Lines | 29.978 dòng | Sự kiện thanh toán từ các cổng (mỗi dòng là 1 đối tượng JSON): `event_id`, `order_id`, `paid_amount`, `payment_status`, `paid_at`, `gateway`, `raw_note` |
| `gateway_app.log` | Log | 15.000 dòng | Nhật ký máy chủ cổng giao dịch: timestamp, mức độ (`INFO`/`WARN`/`ERROR`), `ip`, `endpoint`, `order_id`, `status`, `latency_ms`, `msg` |

---

## 3. Quy tắc nghiệp vụ bắt buộc (Business Rules)

1. **Chuẩn hóa định dạng:**
   - Giá tiền (`unit_price`) phải được làm sạch về số nguyên VND (`int`) hoặc kiểu `Decimal` chính xác (không để sai số dấu phẩy động khi tính tổng doanh thu lớn).
   - Tên danh mục (`category`), thành phố (`city`) và họ tên (`full_name`) phải loại bỏ khoảng trắng thừa và chuẩn hóa viết hoa/thường nhất quán.
   - Số điện thoại hợp lệ tại Việt Nam chuẩn hóa về định dạng 10 chữ số bắt đầu bằng `0` (ví dụ: `+84 912 345 678` → `0912345678`).
2. **Khử trùng lặp (Deduplication):**
   - Mỗi `order_id` có thể xuất hiện nhiều lần trong `orders_raw.csv` do hệ thống gửi lại webhook.
   - Quy tắc bắt buộc: Chỉ giữ lại **bản ghi có `order_timestamp` mới nhất** (Last-Write-Wins) để phản ánh đúng trạng thái cuối cùng của đơn hàng.
3. **Kiểm định tính hợp lệ đơn hàng (`validate_order`):**
   - `quantity` phải là số nguyên dương (`> 0`).
   - `discount_pct` phải nằm trong đoạn `[0.0, 1.0]`.
   - `order_timestamp` phải là ngày giờ hợp lệ và không vượt quá năm hiện hành (`<= 2026-12-31`).
   - `customer_id` phải tồn tại trong `customers.csv` và không nằm trong `blacklist_customers.txt`.
   - Đơn hàng không đạt bất kỳ điều kiện nào không được xóa âm thầm mà phải tách sang danh sách lỗi (Quarantine) kèm lý do cụ thể.
4. **Công thức doanh thu thuần (Net Revenue):**
   - Chỉ tính trên các đơn hàng hợp lệ có trạng thái cuối cùng `status == "PAID"`.
   - `net_amount = round(quantity * unit_price * (1 - discount_pct))`.
5. **Quy tắc đối soát thanh toán (Payment Reconciliation):**
   - Mọi sự kiện thời gian (`paid_at`) phải quy đổi về cùng múi giờ chuẩn Việt Nam (`UTC+7`).
   - Phát hiện và phân loại 3 nhóm bất thường:
     - **Missing Payment:** Đơn hàng hợp lệ có `status == "PAID"` nhưng không có giao dịch `SUCCESS` trong `payment_events.jsonl`.
     - **Double Charge:** Một `order_id` có từ 2 giao dịch `SUCCESS` trở lên.
     - **Amount Mismatch:** Tổng tiền đã thanh toán thực tế khác với `net_amount` của đơn hàng.

---

## 4. Lộ trình bài toán xuyên suốt Module 1 (Buổi 04 – Buổi 08)

| Buổi | Chủ đề trong chương trình | Nhiệm vụ kỹ thuật trên bộ dữ liệu GlobalMart |
| :---: | :--- | :--- |
| **Buổi 04** | Python 1: Nền tảng | Làm sạch giá trị `unit_price`, kiểm tra ép kiểu `bool("false")`, tính toán doanh thu với `float` vs `Decimal`/`int` và định dạng báo cáo bằng `f-string`. |
| **Buổi 05** | Python 2: Chuỗi & Cấu trúc dữ liệu | Chuẩn hóa chuỗi (`city`, `category`, `phone`); thực hiện lọc `blacklist`, Join 50.000 đơn hàng với 15.000 khách hàng & 2.000 sản phẩm; khử trùng lặp theo `order_timestamp` mới nhất. Đo và so sánh thời gian thực thi giữa các cấu trúc dữ liệu (`list` vs `set` vs `dict`). |
| **Buổi 06** | Python 3: Điều kiện, Vòng lặp & Hàm | Xây dựng hàm `validate_order()` chuẩn luồng, tách lỗi bằng `try/except`, đảm bảo tính cô lập trạng thái hàm (không rò rỉ dữ liệu giữa các lần gọi), tổng hợp báo cáo theo nhóm (`category`, `city`, `channel`). |
| **Buổi 07** | Python 4: File, Thư viện & Module | Đọc streaming tệp `payment_events.jsonl` xử lý an toàn dòng JSON hỏng; chuẩn hóa múi giờ `UTC` / `+07:00` bằng `datetime`; thực hiện đối soát thanh toán và ghi nhật ký chuẩn bằng `logging`; tách dự án thành các module độc lập. |
| **Buổi 08** | Python 5: Mini ETL hoàn chỉnh | Dùng `Regex` (biên dịch trước `re.compile`) trích xuất lỗi & độ trễ từ `gateway_app.log`; đóng gói kiến trúc OOP (`Extractor`, `Transformer`, `Loader`); tìm Top-10 sản phẩm/khách hàng hiệu quả (`heapq`); hỗ trợ tham số dòng lệnh bằng `argparse`. |
