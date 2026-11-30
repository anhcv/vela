# Vela · Điểm vào phiên mới

Đọc file này trước. Dùng [bản đồ điều hướng](docs/navigation.md) để chọn tài liệu của đúng bước. Kiểm tra [trạng thái hiện tại](docs/status.md) trước khi tiếp tục công việc đang dở.

## Việc tiếp theo

Khi Anh giao một dải identity như `0006`–`0010`, tiếp tục **onboarding đến `waiting_social`** theo [quy trình chuẩn](docs/operations.md#quy-trình-chuẩn-cho-lô-identity). Đây là luồng đã chạy trên `0001`–`0005`: mở Shopify trial qua `www.shopify.com/signup`, dùng cùng tài khoản vào `collabs.shopify.com`, rồi dừng tại **Connect your social accounts**. Link merchant và lời mời thuộc bước nộp hồ sơ brand. Chỉ xử lý yêu cầu đó trong onboarding nếu màn hình thực tế chặn ở đúng bước ấy.

`data/final_identity_list.csv` chứa danh sách identity Anh đã xác thực. Đối chiếu alias với SQLite và lấy mapping GPM, checkpoint từ SQLite. Chạy cả dải bằng `python scripts/sp_run.py --identities N-M --json`; runner tự cấp profile còn thiếu, mở trial, tạo tài khoản, xác thực email và onboarding Collabs rồi dừng ở `waiting_social`. Chỉ đọc incident và ảnh khi lệnh trả exit `2`; không theo dõi từng màn hình. Khi cần đúng một bước, dùng tool `sp_*` theo [runtime Shopify/Collabs](docs/shopify-runtime.md). Tiếp tục ngay với dòng hợp lệ mà không hỏi lại từng creator. Chỉ hỏi khi có ID hoặc trường cụ thể bị thiếu, xung đột, nằm ngoài danh sách đã duyệt hoặc gặp bước cần người xử lý.

Instagram giai đoạn 1 đã xong cho `0001`–`0005`: Collabs hiển thị **Connected** đúng handle và ở màn hình `waitlist_ineligible`. Khi Anh giao chạy thêm hoặc làm lại, chạy `python scripts/ig_run.py --identities N-M --json` theo [runtime](docs/automation-runtime.md). Chỉ mở incident khi lệnh trả exit `2`; không theo dõi từng màn hình. Token chỉ nằm ở `.local/instagram-tokens.json`; không in, không chép sang tài liệu hay Git.

Apply brand đã có runtime riêng: `python scripts/ap_run.py --identities N-M --json` là kế hoạch, thêm `--commit` mới survey/nộp. Thiết kế, quota và lệnh từng bước ở [brand-apply.md](docs/brand-apply.md); API ở [collabs-api.md](docs/collabs-api.md); giọng văn ở [apply-style.md](docs/apply-style.md). Mỗi tài khoản bị giới hạn **10 application/tuần**, nên không chạy vét cạn và không tự tăng `--max-apply` khi chưa được giao. Nộp là hành động thật: chỉ chạy `ap_apply --commit` cho brand Anh đã duyệt, đọc plan trước, và ghi bằng chứng vào `docs/status.md`. Bước soạn câu trả lời cần `DEEPSEEK_API_KEY` trong `.env`; nếu thiếu, tool dừng ở `needs_human` và không nộp. Giữ phiên bằng `python scripts/ap_keepalive.py --due` mỗi vài giờ; một brand chỉ một account nộp, và chỉ mở lại brand cũ bằng `ap_recycle.py` sau cooldown.

## Kiểm tra checkpoint

Kiểm tra lại trước khi thao tác từ thư mục gốc bằng `python scripts/sp_status.py --identity N --json --incidents` (hoặc `python scripts/shopify_signup.py status --identity N`), với `N` là ID đang làm. Hai lệnh đọc checkpoint đã lưu, không chứng minh màn hình live. Xác nhận màn hình thật trong đúng profile trước khi thay đổi trạng thái. Khi runner trả exit `2`, mỗi incident đã có `reason` và `next_action`: làm theo `next_action` và [agent runbook](docs/agent-runbook.md) mục 0, không chẩn đoán lại từ đầu; `≥3` ID cùng `reason` ở cùng bước là lỗi tool, dừng dải để sửa. Với nhánh brand, dùng `python scripts/ap_status.py` và `python scripts/ap_sync.py --identity N --json` trước khi tin số đã gửi/đã duyệt.

## Quy tắc vận hành

- Dùng lại profile và phiên đang có. Giữ các tab đang mở, không đóng hoặc reset profile. Chỉ thao tác lại bước đăng ký khi có bằng chứng cần làm lại.
- Kết nối IG qua nút chính thức trong Collabs. Để chủ tài khoản xử lý đăng nhập, MFA hoặc cấp quyền khi giao diện yêu cầu. Ghi trạng thái và nguồn xác nhận ở mức tối thiểu. Giữ mật khẩu, proxy string, token, cookie, OTP và URL xác minh ngoài chat, log và Git.
- Theo dõi riêng xác thực email Shopify, kết nối IG và hồ sơ merchant. Chỉ đánh dấu hoàn tất mốc có bằng chứng tương ứng.
- Việc lặp lại chạy bằng tool Python, không dùng agent thay cho runtime. Agent chỉ điều phối, đọc incident và sửa tool khi giao diện đổi.

## Cập nhật khi bàn giao

- Ghi mốc xác nhận và việc còn chờ vào [trạng thái hiện tại](docs/status.md). Cập nhật [checklist](docs/vela-checklist.md) khi có đủ bằng chứng nghiệm thu.
- Sửa [runbook](docs/operations.md) khi quy trình hoặc lệnh chạy thay đổi. Sửa [kế hoạch](PLAN.md) khi Anh đổi ưu tiên. Dùng [handoffs](handoffs/) cho chi tiết theo từng phiên.
