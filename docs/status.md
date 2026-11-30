# Vela · Trạng thái hiện tại

Cập nhật 30/11/2026. Đây là nơi bàn giao mốc hiện hành. Ghi bằng chứng và bước còn chờ vào file này sau mỗi phiên có thay đổi vận hành.

## Onboarding

| Identity | Shopify | Collabs | Bằng chứng và bước còn chờ |
| --- | --- | --- | --- |
| `0001` | `email_verify_pending` | `waiting_social` | Đã thấy màn hình social trên live theo handoff. Chờ xác nhận email Shopify. Instagram đã nối tay trước phiên này — xem mục Instagram bên dưới. |
| `0002`–`0005` | `email_verify_pending` | `waiting_social` | Đã xác nhận 5 categories và 5 product types mỗi profile trên live theo bàn giao. Chờ xác nhận email Shopify. |
| `0006`–`0010` | `verified` | `waiting_social` | Cả 5 ID đã tạo Shopify account, xác thực email và dừng tại **Connect your social accounts** ngày 30/11. Bằng chứng ở mục lô bên dưới. |
| `0011`–`0020` | 8 ID `email_verify_pending`, 1 `account_click_pending`, 1 `trial_click_pending` | 8 ID `waiting_social` | Chạy bằng `sp_run` ngày 30/11 (4 lượt). `0011`, `0013`–`0019` ở `waiting_social` nhưng **chưa xác thực được email**. `0012` dừng ở bước tạo account (Shopify trả 403), `0020` chưa qua trial click. Chi tiết ở [log thử nghiệm](experiments/2026-11-30-0011-0020.md). |

Đã đọc lại cả 5 checkpoint bằng `python scripts/shopify_signup.py status --identity N`. Khi thao tác tiếp, đối chiếu thêm màn hình hiện tại trong đúng profile. Nguồn ghi nhận live ở [handoff onboarding](../handoffs/2026-11-29-api-setup-and-five-profiles.md) và [handoff Instagram](../handoffs/2026-11-29-instagram.md).

## Instagram (giai đoạn 1)

| Identity | Handle Instagram | Collabs IG | Mốc và bằng chứng |
|---|---|---|---|
| `0001` | `amitali53076` | Connected | `waitlist_ineligible`. Làm tay trước phiên này; backfill từ ảnh chụp, **chưa đối chiếu live lại**. Không có token trong kho local. |
| `0002` | `zoey.wojciechowski` | Connected | `waitlist_ineligible` lúc 14:34 30/11. Ảnh `.local/evidence/ig/0002/*collabs-waitlist.png`. Mua 1 token. |
| `0003` | `rajib29105` | Connected | `waitlist_ineligible`. Mua 2 token (token đầu bị Instagram từ chối). |
| `0004` | `mirniapatidar72691` | Connected | `waitlist_ineligible`. Category `Science & Tech`. Mua 1 token. |
| `0005` | `sarayxpatidarpebx` | Connected | `waitlist_ineligible`. Mua 2 token (token đầu bị Instagram từ chối). |

Cả 5 identity đã ở `waitlist_ineligible`: Collabs hiển thị Instagram **Connected** đúng handle và màn hình **You don't meet the requirements, yet**. Đây là hoàn tất giai đoạn tạo tài khoản Collab, không phải được duyệt chương trình.

### Lô `0011`–`0020` (30/11/2026)

| Identity | Handle Instagram | Collabs IG | Mốc |
|---|---|---|---|
| `0011` | `rajazevedo28832` | Connected | `waitlist_ineligible` |
| `0013` | `wolf.4612126` | chưa | `blocked:ui_changed` — onboarding IG không tới màn consent, 3 lượt |
| `0014` | `sadiakhan33769` | Connected | `waitlist_ineligible` |
| `0015` | `vathud6740` | Connected | `waitlist_ineligible` |
| `0016` | `pooafuwv615` | Connected | `waitlist_ineligible` |
| `0017` | `yasinlbwz424` | Connected | `waitlist_ineligible` |
| `0018` | `zrexjk3114` | Connected | `waitlist_ineligible` |
| `0019` | `goose_3963446` | chưa | `blocked:ui_changed` — tab IG trắng, không tới consent |

6/8 ID đạt `waitlist_ineligible`, mua **8 token Instagram** (mỗi ID một token, không mua lại). `0012` và `0020` chưa tới Phase B. Token vẫn nằm trong `.local/instagram-tokens.json`; `0013` và `0019` dùng lại được, không cần mua mới.

Chạy lại/kiểm tra bằng `python scripts/ig_status.py --identity N`; chạy cả lô bằng `python scripts/ig_run.py --identities 2-5 --json` (exit 2 kèm incident nếu có identity dừng). Checkpoint nằm ở bảng `instagram_run` trong `.local/vela-identities.sqlite3`, token ở `.local/instagram-tokens.json` (git-ignore). Chi tiết và bài học live ở [handoff tự động Instagram](../handoffs/2026-11-30-instagram-automation.md), thiết kế ở [instagram-automation.md](instagram-automation.md).

## Nhận việc tiếp theo

### Lô `0006`–`0010` ngày 30/11/2026

Cả 5 ID đã hoàn tất **Shopify trial → xác thực email → onboarding Collabs** và dừng tại **Connect your social accounts**. Mỗi profile còn tab social mở; ảnh bằng chứng ở `.local/evidence/collabs/<id>-social.png`.

| Identity | Shopify | Collabs | Ghi chú |
| --- | --- | --- | --- |
| `0006`–`0009` | `verified` | `waiting_social` | Link xác minh đã mở ở lượt trước; lần mở lại báo link đã dùng, Admin không còn nhắc xác minh. Collabs đi qua **Create a passkey** bằng **Not now** rồi vào onboarding. |
| `0010` | `verified` | `waiting_social` | Lần bấm **Create account** đầu không mở Admin; form vẫn mở và chưa có thư nên đã bấm lại một lần bằng `retry-account`. Lượt sau qua thử thách Cloudflare rồi tới trial checkout; thư xác minh đến và account profile hiện **Verified**. |

Lượt này sửa script để tự bấm **Not now** ở màn hình passkey, nhận diện trang account profile là xác minh thành công, tải lại một lần khi Collabs trả shell trắng và thêm `retry-account` cho trường hợp Create account chưa mở Admin. Luồng cũng được gói thành runtime không gọi AI: `python scripts/sp_run.py --identities 6-10 --json`; chi tiết ở [shopify-runtime.md](shopify-runtime.md) và [handoff lô 0006–0010](../handoffs/2026-11-30-shopify-collabs-0006-0010.md).

Việc còn chờ: kết nối Instagram cho từng ID khi Anh giao, rồi nộp hồ sơ brand. Không đóng tab social, không reset profile.

### Điểm vào theo yêu cầu

| Khi Anh giao | Đi tới | Mốc dừng |
| --- | --- | --- |
| Một dải identity | [Runtime Shopify/Collabs](shopify-runtime.md) và [quy trình chuẩn](operations.md#quy-trình-chuẩn-cho-lô-identity) | Ghi riêng checkpoint Shopify và Collabs của từng ID. Mục tiêu của dải là `waiting_social`; chạy `python scripts/sp_run.py --identities N-M --json`. |
| Kết nối Instagram | [Thiết kế Instagram](instagram-automation.md) và [handoff tự động](../handoffs/2026-11-30-instagram-automation.md) | Collabs hiển thị **Connected** đúng handle và màn hình `waitlist_ineligible` |
| Nộp hồ sơ brand hoặc làm Ads | [Kế hoạch](../PLAN.md) và [runbook](operations.md) | Ghi bằng chứng tương ứng với bước được giao. |

Catalog, ghi hồ sơ, sổ cái và đối soát CSV đã có đường chạy local. Mốc nghiệm thu của merchant, Ads và vận hành thường trú nằm trong [checklist](vela-checklist.md). Xem [bản đồ điều hướng](navigation.md) để tìm file cần cập nhật.
