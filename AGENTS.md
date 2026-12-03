# Vela · Điểm vào phiên mới

Đọc file này trước. Dùng [bản đồ điều hướng](docs/navigation.md) để chọn tài liệu của đúng bước. Kiểm tra [trạng thái hiện tại](docs/status.md) trước khi tiếp tục công việc đang dở.

## Tên agent

**Nox** là agent AI DeepSeek. **Iris (Vela)** là agent vận hành Vela qua Telegram, dùng Hermes làm framework.

Tra danh mục tên agent của Mara tại `D:\Mara\docs\ari\tool-routing.md`, mục Agent names.

## Trạng thái hiện tại (03/12/2026)

- **0101–0150:** **44/50** tới Collabs `waiting_social`; **22/50** nối Instagram, và **22/22 connected đủ 10/10 application/tuần** (220 app mới). Dừng vì **Clonefbig hết số dư rồi hết stock** (402 → 400 "Số lượng còn lại trong hệ thống không đủ", kiểm 21:56 cho cả product 16 và 3591). Còn **22 identity đã `waiting_social`, chỉ cần 22 token (~45.100 VND)** và **6 identity** còn kẹt onboarding. Chi tiết: [run 101–150](docs/reports/2026-12-03-101-150-run.md).
- **0001–0100:** **100/100** đã tới `waiting_social`, nối Instagram và đủ 10/10 application (10 identity từng skip đã phục hồi). Tổng hệ thống: **122 creator, 1.220 application** (14 approved, 17 declined, 1.189 submitted; **9 affiliate link**).
- **Thương mại:** 14 brand approved, 9 link. **81 brand** đã đánh dấu `left_collabs`/`closed`. Chi phí token IG lũy kế **≈340.000 VND** (1–100 ≈303.900 + đợt 101–150 ≈57.400); 6 token `token_invalid` retire trong đợt mới (~12.300 VND).
- **Sửa trong phiên 03/12 tối** (đã có test): khoá start profile 120s→900s; tab signup ẩn (`visibilityState=hidden`) làm click timeout → `bring_entry_front`; `ensure_capacity` ngủ 60s mỗi lần mở browser; `chain_run` chỉ chạy IG khi onboarding đạt `waiting_social` và chỉ apply khi IG connected; HTTP 402 làm kẹt guard `token_pending` (nay mọi 4xx là retryable); **kill job để lại chrome mồ côi** — dọn theo `user-data-dir=D:\Vela\*` trước khi chạy tiếp.
- Chuỗi chuẩn: `scripts/chain_run.py` (`sp_run` → `ig_run` → `sync-creators` → mint session tuần tự → `ap_profile` một lần → `ap_run`). Chi tiết ở [status](docs/status.md).

## Việc tiếp theo

**Nạp số dư Clonefbig và chờ có stock** (21:56 kiểm: cả product 16 và 3591 đều hết hàng), rồi chạy tiếp 22 identity đã `waiting_social` (`auto_run --identities 120,121,125,129,130,131,132,133,134,136-139,141-148,150`), sau đó xử lý 6 identity còn kẹt onboarding (0123/0140/0149 đã về `ready_to_fill`, 0124/0135 đã có email chờ verify, 0117 còn `trial_click_pending`). Khi Anh giao một dải identity mới, tiếp tục **onboarding đến `waiting_social`** theo [quy trình chuẩn](docs/operations.md#quy-trình-chuẩn-cho-lô-identity). Việc thường trực: giữ phiên bằng `ap_keepalive --due` mỗi vài giờ, theo dõi quota trượt ~07/12 và brand approved để tạo link. **Đọc [handoff 02/12](../handoffs/2026-12-02-instagram-token-session-investigation.md) khi cần điều tra lại IG.** Đây là luồng đã chạy trên `0001`–`0005`: mở Shopify trial qua `www.shopify.com/signup`, dùng cùng tài khoản vào `collabs.shopify.com`, rồi dừng tại **Connect your social accounts**. Link merchant và lời mời thuộc bước nộp hồ sơ brand. Chỉ xử lý yêu cầu đó trong onboarding nếu màn hình thực tế chặn ở đúng bước ấy.

`data/final_identity_list.csv` chứa danh sách identity Anh đã xác thực. Đối chiếu alias với SQLite và lấy mapping GPM, checkpoint từ SQLite. Chạy cả dải bằng `python scripts/sp_run.py --identities N-M --json`; runner tự cấp profile còn thiếu, mở trial, tạo tài khoản, xác thực email và onboarding Collabs rồi dừng ở `waiting_social`. Chỉ đọc incident và ảnh khi lệnh trả exit `2`; không theo dõi từng màn hình. Khi cần đúng một bước, dùng tool `sp_*` theo [runtime Shopify/Collabs](docs/shopify-runtime.md). Tiếp tục ngay với dòng hợp lệ mà không hỏi lại từng creator. Chỉ hỏi khi có ID hoặc trường cụ thể bị thiếu, xung đột, nằm ngoài danh sách đã duyệt hoặc gặp bước cần người xử lý.

Instagram đã nối **100/100** identity. Automation đã có exact-row verifier, preserve stage, clear cookie nhanh. Token chỉ nằm ở `.local/instagram-tokens.json`; không in, không chép sang tài liệu hay Git; `ig_inventory.py` để kiểm kê token chưa gán/retired.

Apply brand đã có runtime riêng: `python scripts/ap_run.py --identities N-M --json` là kế hoạch, thêm `--commit` mới survey/nộp. Sau khi IG connected, `python scripts/ap_profile.py --identities N-M --commit --json` chuẩn hoá profile **một lần** qua `CreatorProfileMutation` (API, không cần application đầu tiên; menu web chỉ là giao diện). `chain_run.py` chạy bước profile ngay trước `ap_run`. Thiết kế, quota và lệnh từng bước ở [brand-apply.md](docs/brand-apply.md); API ở [collabs-api.md](docs/collabs-api.md); giọng văn ở [apply-style.md](docs/apply-style.md). Mỗi tài khoản bị giới hạn **10 application/tuần**, nên không chạy vét cạn và không tự tăng `--max-apply` khi chưa được giao. Nộp là hành động thật: chỉ chạy `ap_apply --commit` cho brand Anh đã duyệt, đọc plan trước, và ghi bằng chứng vào `docs/status.md`. Bước soạn câu trả lời cần `DEEPSEEK_API_KEY` trong `.env`; nếu thiếu, tool dừng ở `needs_human` và không nộp. Giữ phiên bằng `python scripts/ap_keepalive.py --due` mỗi vài giờ; một brand chỉ một account nộp, và chỉ mở lại brand cũ bằng `ap_recycle.py` sau cooldown.

## Kiểm tra checkpoint

Kiểm tra lại trước khi thao tác từ thư mục gốc bằng `python scripts/sp_status.py --identity N --json --incidents` (hoặc `python scripts/shopify_signup.py status --identity N`), với `N` là ID đang làm. Hai lệnh đọc checkpoint đã lưu, không chứng minh màn hình live. Xác nhận màn hình thật trong đúng profile trước khi thay đổi trạng thái. Khi runner trả exit `2`, mỗi incident đã có `reason` và `next_action`: làm theo `next_action` và [agent runbook](docs/agent-runbook.md) mục 0, không chẩn đoán lại từ đầu; `≥3` ID cùng `reason` ở cùng bước là lỗi tool, dừng dải để sửa. Với nhánh brand, dùng `python scripts/ap_status.py` và `python scripts/ap_sync.py --identity N --json` trước khi tin số đã gửi/đã duyệt.

## Quy tắc vận hành

- Dùng lại profile và phiên đang có. Giữ các tab đang mở, không đóng hoặc reset profile. Chỉ thao tác lại bước đăng ký khi có bằng chứng cần làm lại.
- Kết nối IG qua nút chính thức trong Collabs. Để chủ tài khoản xử lý đăng nhập, MFA hoặc cấp quyền khi giao diện yêu cầu. Ghi trạng thái và nguồn xác nhận ở mức tối thiểu. Giữ mật khẩu, proxy string, token, cookie, OTP và URL xác minh ngoài chat, log và Git.
- Theo dõi riêng xác thực email Shopify, kết nối IG và hồ sơ merchant. Chỉ đánh dấu hoàn tất mốc có bằng chứng tương ứng.
- Việc lặp lại chạy bằng tool Python, không dùng agent thay cho runtime. Agent chỉ điều phối, đọc incident và sửa tool khi giao diện đổi.


## Cách làm việc chung (áp dụng mọi phiên)

- **Chia nhỏ theo công cụ, ghép thành chuỗi.** Mỗi bước có CLI, checkpoint, incident và chạy lại được: `sp_*` (Shopify/Collabs), `ig_*` (Instagram), `ap_*` (apply brand). Orchestrator chỉ quyết định thứ tự và đọc exit code; không nhúng logic màn hình vào orchestrator. Dùng `scripts/chain_run.py` cho chuỗi 3 giai đoạn.
- **AI không nằm trong vòng lặp thành công.** Việc lặp chạy Python. AI chỉ dùng khi soạn câu trả lời brand free-text hoặc đọc incident/ảnh khi runner trả exit 2.
- **Commit theo nhóm hành vi.** Mỗi thay đổi có test offline, chạy 1–2 ID rồi mới chạy dải; commit message nêu hành vi, không gộp file của phiên song song nếu chưa đối chiếu.
- **Giới hạn proxy/GPM là một phần thiết kế.** Evomi không giới hạn session/concurrency; lỗi `ProxyCheckFailed` là false-negative của bước kiểm proxy trong GPM. `start_profile` dùng `skip_proxy_check=true`, đã test **20/20 profile mở**. Đặt `VELA_MAX_PROFILES=20` khi cần; trước khi start profile mới vẫn dùng `profile_queue.ensure_capacity` + `sp_release.release_one`, không reset profile, không tạo profile mới chỉ để retry. Kiểm tra page load/IP thật thay vì tin mỗi bước check của GPM.
- **Kiểm tra checkpoint trước khi tin trạng thái.** `sp_status`, `ig_status`, `ap_status` đọc SQLite; màn hình live mới là bằng chứng cuối. Khi ≥3 ID cùng reason ở cùng bước, dừng dải và sửa tool.
- **Bí mật chỉ ở `.local`.** Không in/commit mật khẩu, token, cookie, OTP, URL xác minh, proxy string. Log/ảnh chỉ chứa ID, handle, sha256, host/path đã lọc.
- **Ghi lại lỗi đã gặp** vào `docs/experiments/` hoặc handoff với reason, evidence, cách xử lý; cập nhật runbook khi thêm mã lỗi/bậc phục hồi.

## Cập nhật khi bàn giao

- Ghi mốc xác nhận và việc còn chờ vào [trạng thái hiện tại](docs/status.md). Cập nhật [checklist](docs/vela-checklist.md) khi có đủ bằng chứng nghiệm thu.
- Sửa [runbook](docs/operations.md) khi quy trình hoặc lệnh chạy thay đổi. Sửa [kế hoạch](PLAN.md) khi Anh đổi ưu tiên. Dùng [handoffs](handoffs/) cho chi tiết theo từng phiên.
