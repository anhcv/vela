# Vela · Kế hoạch triển khai

Khởi tạo 27/11/2026. File này ghi mục tiêu, quyết định và thứ tự triển khai. Checkpoint hiện hành ở [trạng thái Vela](docs/status.md).

## Mục tiêu

Xây luồng affiliate chạy lặp lại trên nhiều mạng và mở rộng các offer, kênh bán có lợi nhuận đã đo được.

## Quyết định và giới hạn đã chốt

Ngày 28/11/2026, đã chọn Shopify Collabs và Google Ads. Anh đã có MCC. Trần thử Ads 20 triệu VND, bid mục tiêu thử 500–800 đồng, mức lỗ ngày còn mở. Thị trường bán hàng và ngành hàng đầu tiên chưa chốt. Proxy Mỹ được đề xuất cho trình duyệt không xác định thị trường bán hàng.

## Nền tảng đã có

| Mốc | Tình trạng và bằng chứng nghiệm thu |
|---|---|
| Hiểu hệ thống mentor | Đã có [tài liệu tham chiếu](docs/collabs-agent-reference.md) theo tiến trình, dữ liệu, lỗi và các chi tiết chưa xác minh. |
| Lõi nghiệp vụ local | Python + SQLite schema 7; nhập catalog thật 18.992 URL duy nhất, bổ sung GID/store/category/policy, nhập lại thêm 0. Có đăng ký creator + mapping identity, brand slot một account, recycle, lịch sử sự kiện, đếm theo lứa, ghi hoa hồng/hoàn/chi phí/payout. |
| AI theo form | Có bản offline, rule layer và hai adapter API tùy chọn. `ap_draft` đã chạy DeepSeek thật cho pilot, kiểm style/shape trước khi lưu. |
| Apply brand | Catalog **16.272 brand trong pool allowed**; **29 tài khoản**; **290 application** (3 approved, 286 submitted, 1 declined), **275 partnership record**, **1 affiliate link**; dashboard tĩnh + live; keepalive giữ phiên. **0 quota còn lại** cho 29 account (chờ 07/12). Xem [brand-apply.md](docs/brand-apply.md). |
| Ads và bot | Có trình đối soát file chuẩn hóa, Telegram console và tổng hợp ngày tùy chọn. Kiểm thử local. Chưa kết nối MCC, API model hoặc Telegram thật, chưa bật campaign, chưa cài tác vụ thường trú. |
| Instagram → Collabs | **29/40** đã nối IG: `0001`–`0019`, `0021`–`0030`. 11 ID còn lại chờ token Clonefbig. Đã tách thành tool gọi riêng, runner không dùng model, watchdog + health gate: [runtime](docs/automation-runtime.md). |
| Thử nghiệm kinh doanh | Cần một mẫu hồ sơ thật, offer cho phép kênh dự kiến, bằng chứng quyền dùng hồ sơ và mức lỗ tối đa. Các con số 1.000 tài khoản/ngày và 10.000 hồ sơ/ngày là giả thuyết công suất. |

## Kế hoạch triển khai hiện tại (01/12/2026)

### Giai đoạn A — đóng 0001–0040 (cần Anh nạp Clonefbig)

1. Nạp số dư Clonefbig; mua **11 token** cho `0020`, `0031`–`0040` (mua theo lô 3–5, chạy hết rồi mua tiếp).
2. Chạy IG cho 11 ID, sync creator, nộp **10 application/account** (110 app) → tổng **400 application**.
3. Xử lý `0034`/`0035`: còn 405 trial; thử lại sau cooldown, nếu vẫn lỗi cần người mở profile.
4. Nghiệm thu: 40/40 `waiting_social`, 40/40 IG `waitlist_ineligible`, 400 application, 0 mua token trùng.

Lệnh chuỗi:

```powershell
python scripts/chain_run.py --identities 20,31-40 --stages instagram,apply --commit --workers 2 --json
python scripts/sp_run.py --identities 34,35 --workers 1 --json
```

### Giai đoạn B — vòng quota tuần (07/12)

1. Chờ cửa sổ 7 ngày trượt; chạy `ap_keepalive --due` định kỳ để giữ phiên.
2. `ap_recycle` declined 7 ngày / pending 14 ngày; mỗi account 10 application/tuần.
3. Mục tiêu tuần: 40 account × 10 = **400 application/tuần**; đo tỷ lệ approve/link.

### Giai đoạn C — mở 50 account/ngày

1. Chỉ mở thêm khi Clonefbig đủ số dư và proxy có thêm hard session (hiện ~8–10).
2. Giữ N=2 cho onboarding; AP có thể 3 worker (HTTP) sau khi đo.
3. Đặt Task Scheduler cho `chain_run`/keepalive; theo dõi RAM (đỉnh ~19,8 GB khi 20+ browser), incident và tỷ lệ token chết.
4. Không tăng N=3 onboarding trước khi có bằng chứng proxy/RAM ổn định.

### Nguyên tắc cố định

- Một brand một account; brand approved bỏ qua vĩnh viễn; restricted ngoài pool apply.
- Không reset profile, không tạo profile mới để retry; ID kẹt người dùng `needs_human`.
- AI chỉ dùng cho draft free-text và đọc incident; mọi bước lặp chạy tool Python.

**Sau mốc Instagram**

1. Chốt một chương trình, thị trường, quyền Google Ads/brand bidding/direct link, mức chia hoa hồng và trần rủi ro. Đối chiếu một bộ mẫu đã ẩn danh từ form tới payout. Kiểm thời gian cho mỗi hồ sơ và tỷ lệ có link.
2. Kiểm thử DeepSeek và Gemini cùng tập form. Ghi độ đúng, thời gian người sửa, USD/bản đạt. Chọn model sau khi có số đo.
3. Chọn console cố định hoặc Hermes để nhận lệnh Telegram trên máy luôn bật. Kiểm thử nhận tin từ xa, restart trước khi login, backup/restore và quyền dừng theo [runbook](docs/operations.md).
4. Thử một lứa Ads trong giới hạn do Anh chọn. Trước hết nhập export hoặc nối MCC chỉ đọc, đối soát cùng kỳ với commission, sau đó mới thiết kế ghi Ads có duyệt, giới hạn ngân sách và đọc lại trạng thái. Chỉ tăng lứa khi lãi sau điều chỉnh, dòng tiền và lượng việc thủ công đạt yêu cầu.



