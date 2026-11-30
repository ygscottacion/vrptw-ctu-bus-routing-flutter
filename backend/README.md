# CTU Bus Routing - Backend API

Dự án Backend sử dụng **FastAPI**, **PostgreSQL**, **SQLAlchemy** & **Alembic**.

## 🛠️ Hướng Dẫn Khởi Chạy Nhanh Cho Thành Viên

### Cách 1: Sử dụng Docker Compose (Khuyên dùng)
```bash
cd backend
docker-compose up -d --build
```
Truy cập Swagger Documentation tại: `http://localhost:8000/docs`

---

### Cách 2: Khởi Chạy Local (Python Virtual Environment)

1. **Khởi tạo môi trường ảo Python:**
   ```bash
   cd backend
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # Linux/Mac:
   source venv/bin/activate
   ```

2. **Cài đặt dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Cấu hình môi trường:**
   Tạo file `.env` từ `.env.example` và điều chỉnh thông tin kết nối PostgreSQL.

4. **Chạy Migration CSDL (Alembic):**
   ```bash
   alembic revision --autogenerate -m "Initial users table"
   alembic upgrade head
   ```

5. **Chạy Server Uvicorn:**
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

---

## 🔑 Authentication Endpoints
- `POST /api/v1/auth/register`: Đăng ký tài khoản mới (Admin / Driver / Passenger)
- `POST /api/v1/auth/login`: Đăng nhập lấy Bearer Token (OAuth2 Form)
- `POST /api/v1/auth/login/json`: Đăng nhập lấy Bearer Token (JSON Body cho Mobile App)
- `GET /api/v1/auth/me`: Lấy thông tin user hiện tại (Yêu cầu Header `Authorization: Bearer <token>`)

## Chế độ thử nghiệm nhiều vé

Mặc định `TICKET_ONE_PER_RUN_LIMIT_ENABLED=false`, nên một tài khoản có thể đặt nhiều vé cho cùng ngày, ca và chiều. Để bật lại giới hạn một vé, đặt biến môi trường này thành `true`.

Trước khi chạy phiên bản mới trên cơ sở dữ liệu đã triển khai, áp dụng migration bằng `alembic upgrade head`. Nếu sau này hạ migration trong khi còn vé trùng đang hoạt động, cần hủy hoặc xử lý các vé trùng trước; migration sẽ từ chối tạo lại chỉ mục duy nhất khi các vé đó còn tồn tại.
