# Hướng dẫn cài app tuyển dụng High Five (bản 5)

Bạn chỉ cài **một lần**, mất khoảng 40 phút. **Hãy làm trên máy tính.**
Tải file `talent-finder.zip` mình gửi về rồi giải nén. Bên trong có 7 file:
`app.py`, `core.py`, `store.py`, `outreach.py`, `worker.py`, `config.py`, `requirements.txt`.

> Tên nút trên các trang web có thể hơi khác. Bạn cứ tìm nút có ý nghĩa tương tự là được.

---

## Phần 1 – Lấy các key (mỗi key copy dán tạm vào Notes)

| # | Key | Bắt buộc? | Cách lấy |
|---|---|---|---|
| 1 | **SERPER_API_KEY** | Bắt buộc | serper.dev → Sign up → menu **API Key** → Copy. Có 2.500 lượt miễn phí. |
| 2 | **GEMINI_API_KEY** | Rất nên có | aistudio.google.com → **Get API key** → **Create API key** → Copy. |
| 3 | **DATABASE_URL** | Rất nên có | Xem 1a bên dưới. |
| 4 | **GMAIL_ADDRESS** + **GMAIL_APP_PASSWORD** | Cần cho sequence email, đọc reply, báo cáo | Xem 1b bên dưới. |
| 5 | CONTACTOUT_API_KEY | Tuỳ chọn, trả phí | Gói API của ContactOut phải liên hệ họ để báo giá. Dùng khi cần tra **SĐT**. |

**1a. DATABASE_URL (nơi lưu job, ứng viên, báo cáo – miễn phí)**
1. Vào **neon.com** → **Sign up** bằng Google.
2. Tạo project: đặt tên `highfive`, Region chọn **Singapore** → **Create**.
3. Bấm **Connect** → copy chuỗi bắt đầu bằng `postgresql://…`. Đó là DATABASE_URL.

**1b. Gmail**
1. Vào **myaccount.google.com** → **Security** → bật **2-Step Verification**.
2. Vào **myaccount.google.com/apppasswords** → đặt tên `highfive` → **Create** → copy mã 16 ký tự. Đó là GMAIL_APP_PASSWORD.
3. Bật IMAP cho Gmail: mở Gmail → ⚙️ → **See all settings** → tab **Forwarding and POP/IMAP** → **Enable IMAP** → Save.

---

## Phần 2 – Đưa code lên GitHub

**Nếu chưa có repo:** vào github.com → **+** → **New repository** → đặt tên `tim-ung-vien` → chọn **Private** → **Create**.

1. Vào repo → **Add file** → **Upload files** → kéo **7 file** vào → **Commit changes**. Nếu có file cũ trùng tên, file mới sẽ thay file cũ.
2. Tạo file chạy tự động:
   - Bấm **Add file** → **Create new file**.
   - Ô tên file gõ chính xác: `.github/workflows/auto.yml`
   - Mở file `auto.yml` trong thư mục `.github/workflows` của file zip, copy toàn bộ nội dung dán vào → **Commit changes**.
   - Trên Mac, thư mục bắt đầu bằng dấu chấm bị ẩn. Bấm Cmd + Shift + . để hiện ra.

## Phần 3 – Đưa app lên web (Streamlit)

1. Vào **share.streamlit.io** → **Create app** → chọn repo `tim-ung-vien`, Branch `main`, Main file `app.py`.
   - Nếu đã có app từ bản cũ: vào app → ⋮ → **Settings** → **Secrets**.
2. Mở **Advanced settings** → ô **Secrets** → dán đoạn dưới, thay bằng key của bạn. Không có key nào thì xoá dòng đó.

```
SERPER_API_KEY = "..."
GEMINI_API_KEY = "..."
DATABASE_URL = "postgresql://..."
GMAIL_ADDRESS = "ban@gmail.com"
GMAIL_APP_PASSWORD = "mã 16 ký tự"
APP_PASSWORD = "mật khẩu vào app"
```

3. Bấm **Deploy** (hoặc **Save** nếu đang sửa app cũ). Vào trang **⚙️ Cài đặt** trong app để xem kết nối nào đã bật ✅.

## Phần 4 – Cho app tự chạy mỗi giờ (gửi sequence, đọc reply, báo cáo thứ Hai)

1. Trên GitHub, vào repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**.
2. Tạo 5 secret, tên phải đúng y hệt: `DATABASE_URL`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `GEMINI_API_KEY`, `SERPER_API_KEY`.
3. Vào tab **Actions** → nếu được hỏi thì bấm bật → chọn **Tu dong gui sequence va bao cao** → **Run workflow** để chạy thử. Thấy dấu ✅ xanh là xong.

Từ giờ app tự chạy mỗi giờ từ 8h đến 18h, thứ Hai đến thứ Bảy. Sáng thứ Hai, báo cáo tuần được gửi vào email của bạn.
Chưa làm phần này cũng được: vào trang **🏠 Hôm nay** bấm **▶️ Chạy ngay** mỗi sáng là đủ.

---

## Dùng hằng ngày (khoảng 15–20 phút)

**1. Tạo job (1 phút):** vào **🔎 Tìm & duyệt** → chọn "➕ Job mới" → dán JD + ghi chú → **Tạo job & tìm người**.
App tự đọc JD và lập danh sách 12–20 **công ty mục tiêu** (đối thủ, công ty cùng ngành/công nghệ) giống cách headhunter săn người. Sau đó app tìm trên Google/LinkedIn, GitHub và kho ứng viên cũ của bạn, chấm điểm, rồi soạn sẵn sequence 4 bước theo mẫu của bạn.

**2. Duyệt (5–10 phút):**
- Tick **✅ Duyệt** người ưng, **❌ Bỏ** người không hợp. Ghi lý do bỏ để AI chấm những người sau chuẩn hơn.
- Bật **"Tick sẵn người ≥ 80 điểm"** để chỉ cần lướt và bỏ tick người không ưng.
- Bấm **Xác nhận**. App tự tra email/SĐT và chạy sequence:
  - **Bước 1 – ngày 0:** lời mời kết bạn LinkedIn + email giới thiệu.
  - **Bước 2 – ngày 3:** email nhắc lại.
  - **Bước 3 – ngày 7:** email nêu điểm hấp dẫn nhất của job.
  - **Bước 4 – ngày 14:** email chào kết thúc, nhờ giới thiệu bạn bè.
  - Email nhắc lại tự nằm chung chuỗi (Re:). Mỗi lần chạy tối đa 1 email/người, không dồn email. Ai trả lời là app dừng ngay.
- Kết quả chưa đúng ý? Gõ vào ô **✏️**, ví dụ "Phải có Kafka. Không lấy outsourcing", rồi Enter. App tự chỉnh tiêu chí và tìm lại.
- Trên cùng có **kế hoạch ngược**, tính từ mục tiêu **hồ sơ gửi khách**. Ví dụ với tỉ lệ mặc định:
  **Gửi KH 4 ← Gọi 16 ← Quan tâm 20 ← Reply 40 ← Liên hệ 200**.
  Nghĩa là gọi 4 người thì 1 người ok để gửi, nên muốn gửi 4 hồ sơ cần gọi 16 người, và cứ thế tính ngược lên.
  **Hãy vào ⚙️ Cài đặt nhập tỉ lệ thật của bạn** (% reply, % quan tâm, % được gọi, % gửi KH sau khi gọi). Khi đủ dữ liệu, app tự dùng số thật.

**3. Trang 🏠 Hôm nay (5–10 phút):**
- **Tiến độ mục tiêu** từng job: đã gửi khách bao nhiêu/4 hồ sơ, còn cần duyệt bao nhiêu người.
- **💬 Cần bạn xử lý:** những người đã trả lời email, AI đã đoán sẵn họ có quan tâm hay không. Mỗi người có các nút:
  - **📞 Đã gọi** sau khi gọi screen.
  - **📤 Đã gửi KH** khi gửi hồ sơ cho khách. Đây là con số mục tiêu.
  - **👎** nếu không hợp.
- **🔗 Kết bạn LinkedIn:** tối đa 15 người/ngày. Bấm copy lời nhắn → **Mở profile** → Connect → Add a note → dán → Send → quay lại bấm ✅.

**4. Trang 👥 Pipeline:** đổi giai đoạn ứng viên (Phỏng vấn, Offer, Nhận việc…) → **Lưu**. Báo cáo lấy số liệu từ đây.
Ứng viên trả lời trên LinkedIn thì bạn tự chuyển sang "Quan tâm" hoặc "Đã reply" tại đây.

**5. Trang 📊 Báo cáo tuần:** xem từng job theo tuần, gồm:
- Đạt hay chưa đạt mục tiêu.
- Phễu: tìm được → duyệt → liên hệ → reply → quan tâm → **đã gọi** → **gửi KH** → phỏng vấn → offer → nhận việc.
- Tỉ lệ chuyển đổi, kênh và nguồn nào hiệu quả, thời gian trả lời, lý do bỏ ứng viên.
- Nút **🤖 AI phân tích & đề xuất tuần tới**, và nút tải Excel.

**6. Trang ⚙️ Cài đặt:**
- Đổi mục tiêu, số email/lời mời mỗi ngày.
- Sửa sequence tin nhắn cho từng job, hoặc bấm "AI viết lại từ JD".
- Đóng job khi xong.

## Lưu ý quan trọng

- **LinkedIn:** app **không** tự bấm gửi lời mời, vì LinkedIn cấm công cụ tự động và có thể khoá tài khoản. Nên giữ dưới 15–20 lời mời/ngày. Nếu bạn đã đủ 30.000 kết nối, LinkedIn không cho gửi lời mời mới, cần xoá bớt kết nối cũ trước.
- **Email:** mỗi ngày tối đa 40 email (chỉnh trong Cài đặt) để Gmail không đánh dấu spam.
- **Email/SĐT tra được** có thể sai người, nên hãy liếc lại trước khi gọi điện.
- **Dữ liệu ứng viên** là dữ liệu cá nhân: chỉ dùng cho tuyển dụng, và xoá khi ứng viên yêu cầu.

## Lỗi thường gặp

| Hiện tượng | Cách sửa |
|---|---|
| Thanh bên báo "Chưa có DATABASE_URL" | Thêm DATABASE_URL vào Secrets (phần 1a và phần 3) |
| Không gửi được email | Kiểm tra mật khẩu ứng dụng Gmail (phần 1b), đúng tên `GMAIL_APP_PASSWORD` |
| Không thấy ai trả lời dù họ đã trả lời | Bật IMAP trong Gmail (phần 1b bước 3) |
| GitHub Actions báo ❌ | Vào Actions → bấm lần chạy lỗi → xem dòng đỏ. Thường do thiếu hoặc sai tên secret (phần 4) |
| App "ngủ" | Bấm nút đánh thức, đợi khoảng 1 phút. Dữ liệu vẫn còn nhờ Neon |
