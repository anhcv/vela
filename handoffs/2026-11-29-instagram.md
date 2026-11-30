# Handoff · Kết nối Instagram cho identity 0001

Cập nhật 30/11/2026. Điểm vào phiên mới là [AGENTS.md](../AGENTS.md). Xem [checkpoint hiện hành](../docs/status.md).

## Trạng thái bàn giao

| Hạng mục | Kết quả đã xác nhận |
|---|---|
| GPM | Đã gắn `0001` với `VELA-SHOPIFY-0001`. Giữ profile và các tab đã có. |
| Shopify `0001` | Đã tạo tài khoản và thấy trang quản trị. Đã nhận thư đúng alias và mở link xác minh một lần. Admin mở được nhưng chưa thấy xác nhận rõ, nên `email_verify_pending`. |
| Collabs `0001` | Đã dùng cùng tài khoản Shopify, chạy onboarding từ CSV và thấy **Connect your social accounts**. Checkpoint `waiting_social`. Chưa nối Instagram. |
| `0002`–`0005` | Đã tới `waiting_social` trên live. Email Shopify ở `email_verify_pending`. `0004` hoàn tất sau khi tải lại Collabs trong cùng profile. |
| Chọn sở thích | `0001` hoàn tất onboarding trước khi đổi sang 5 mục mỗi nhóm. Bản mới mở **View more**, ưu tiên CSV rồi bổ sung theo thứ tự hiển thị. Đã xác nhận 5 mục mỗi nhóm trên `0002`–`0005`. |

## Bắt đầu phiên Instagram

1. Từ thư mục repo, chạy `python scripts/shopify_signup.py status --identity 1`. Tìm đúng profile và tab Collabs hiện có. Nếu UI đã khác checkpoint, đối chiếu trước khi bấm. Lệnh `collabs` hiện dừng tại `waiting_social`; bước IG chưa có script triển khai.
2. Xác định handle Instagram mà Anh muốn kết nối và quyền sử dụng tài khoản đó. Nếu cần đăng nhập, MFA hoặc cấp quyền, để chủ tài khoản thực hiện trên giao diện chính thức. Kiểm tra tài khoản đang được chọn trước khi cấp quyền.
3. Từ tab Collabs, mở luồng **Connect** cho Instagram. Giữ các tab khác nguyên trạng. Khi OAuth trả về, xác nhận Collabs hiển thị Instagram đã kết nối và đúng handle. Nếu tài khoản đã nối sẵn, đối chiếu handle trước khi quyết định cần thao tác thêm.
4. Ghi tối thiểu `identity_id`, tên profile, mốc giờ, trạng thái và nguồn xác nhận từ UI. Giữ handle thực trong bản ghi local nếu cần. Nếu bị chặn hoặc UI chưa xác nhận, ghi đúng bước và thông báo đã làm sạch. Chỉ cập nhật checklist và plan sau khi xác nhận kết quả.

## Ranh giới đợt thử

- Một Instagram cho `0001`. Kiểm tra email Shopify là nhánh riêng. Chỉ xử lý trong phiên Instagram nếu nó chặn bước IG.
- `waiting_social` nghĩa là đã đến màn hình kết nối. Mốc này không phải `ig_connected`. Chưa có kho trạng thái riêng cho IG, nên phiên sau có thể ghi kết quả cục bộ trước khi quyết định cần bổ sung schema hay CLI.
- Phạm vi phiên là kết nối và xác nhận handle. Nộp hồ sơ merchant, lấy affiliate link và Google Ads nằm ở các mốc sau.

## Vị trí cần biết

- Checkpoint và mapping profile ở `.local/vela-identities.sqlite3`. Onboarding đọc `data/final_identity_list.csv`. Không đưa các dòng identity, thông tin xác thực hoặc nội dung thư vào handoff.
- Luồng Shopify/Gmail ở `scripts/shopify_signup.py`, nhận diện màn hình Collabs ở `scripts/collabs_onboarding.py`. Xem [runbook](../docs/operations.md) nếu cần chạy lại chẩn đoán.
