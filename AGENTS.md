# Quy chuẩn điều hướng Skill & An toàn dự án DE

## 1. Bảng định tuyến Skill bắt buộc (Routing Table)
Trước khi sinh mã cho các nhóm tác vụ sau, Agent PHẢI
đọc tệp SKILL.md tương ứng và tuân thủ đầy đủ:

- Truy vấn SQL, dbt model, tổng hợp doanh thu, staging:
  -> Đọc: .agents/skills/de-sql-warehouse/SKILL.md
- Xây dựng Python ETL, làm sạch CSV/JSON, gọi API:
  -> Đọc: .agents/skills/python-etl/SKILL.md
- Thiết kế Airflow DAG, lập lịch, backfill dữ liệu:
  -> Đọc: .agents/skills/agents/skills/authoring-dags/SKILL.md

## 2. Ràng buộc bảo mật & Kiểm định:
- Tuyệt đối không ghi cứng khóa bí mật (.env) vào mã nguồn.
