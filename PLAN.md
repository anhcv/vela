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
| Apply brand | Catalog **16.272 brand trong pool allowed**; **19 tài khoản**; API creator xác minh live; **190 application** (2 approved, 187 submitted, 1 declined), **177 partnership record**, **1 affiliate link**; dashboard tĩnh + live; keepalive giữ phiên. **0 quota còn lại** (chờ 07/12). Xem [brand-apply.md](docs/brand-apply.md). |
| Ads và bot | Có trình đối soát file chuẩn hóa, Telegram console và tổng hợp ngày tùy chọn. Kiểm thử local. Chưa kết nối MCC, API model hoặc Telegram thật, chưa bật campaign, chưa cài tác vụ thường trú. |
| Instagram → Collabs | Đã tự động hóa cho `0002`–`0005` và backfill `0001`: mua token, nhập cookie, chuyển Instagram professional, cấp quyền Collabs, dừng ở `waitlist_ineligible`. Xem [handoff](handoffs/2026-11-30-instagram-automation.md). Đã tách thành tool gọi riêng và runner không dùng model: [runtime](docs/automation-runtime.md). |
| Thử nghiệm kinh doanh | Cần một mẫu hồ sơ thật, offer cho phép kênh dự kiến, bằng chứng quyền dùng hồ sơ và mức lỗ tối đa. Các con số 1.000 tài khoản/ngày và 10.000 hồ sơ/ngày là giả thuyết công suất. |

## Thứ tự tiếp tục

- Khi Anh giao một dải mới, tiếp tục Shopify trial → Collabs → `waiting_social` theo [quy trình chuẩn](docs/operations.md#quy-trình-chuẩn-cho-lô-identity). Tiếp tục từ checkpoint của từng ID, dùng dữ liệu đã duyệt và cấp GPM profile nếu còn thiếu.
- Instagram giai đoạn 1 đã xong cho `0001`–`0005`. Xác minh email Shopify vẫn theo dõi riêng.
- Apply brand: pilot đã xong (`0002` × Ambered Ember, PENDING). Bước tiếp theo: chờ duyệt để `ap_sync` + `vela links` lấy link; chạy thêm brand còn quota (9 lượt); đặt lịch `ap_keepalive --due` và `ap_run --all` khi mở lô 50 account/ngày; chốt cooldown recycle declined (30/60/90 ngày).

**Sau mốc Instagram**

1. Chốt một chương trình, thị trường, quyền Google Ads/brand bidding/direct link, mức chia hoa hồng và trần rủi ro. Đối chiếu một bộ mẫu đã ẩn danh từ form tới payout. Kiểm thời gian cho mỗi hồ sơ và tỷ lệ có link.
2. Kiểm thử DeepSeek và Gemini cùng tập form. Ghi độ đúng, thời gian người sửa, USD/bản đạt. Chọn model sau khi có số đo.
3. Chọn console cố định hoặc Hermes để nhận lệnh Telegram trên máy luôn bật. Kiểm thử nhận tin từ xa, restart trước khi login, backup/restore và quyền dừng theo [runbook](docs/operations.md).
4. Thử một lứa Ads trong giới hạn do Anh chọn. Trước hết nhập export hoặc nối MCC chỉ đọc, đối soát cùng kỳ với commission, sau đó mới thiết kế ghi Ads có duyệt, giới hạn ngân sách và đọc lại trạng thái. Chỉ tăng lứa khi lãi sau điều chỉnh, dòng tiền và lượng việc thủ công đạt yêu cầu.



