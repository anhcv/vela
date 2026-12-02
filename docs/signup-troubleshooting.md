# Chẩn đoán đăng ký Shopify

**Cập nhật 02/12/2026:** runtime đã xử lý 405 trial, Cloudflare, Create account chưa bật, click trong tab nền và watchdog 60s (xem [agent runbook](agent-runbook.md)). Từ 02/12, luồng trial có thêm settle/network-idle, gõ email có delay và nghỉ trước retry để giảm 405; không dùng captcha solver. Các mục lô `0006`–`0010` bên dưới là lịch sử chẩn đoán, không phải trạng thái hiện tại.

Chạy `python scripts/troubleshoot_signup.py` từ thư mục dự án. Lệnh đọc cấu hình và gọi endpoint chỉ đọc của GPM Local API. Kết quả hiển thị host, cổng và loại lỗi.

- `10013` kèm thông báo Codex tắt mạng: cấp quyền TCP loopback trong hồ sơ thực thi đang dùng. Luồng đăng ký cần cổng GPM Local API (hiện tại `localhost:9495`) và cổng loopback động mà GPM cấp cho Playwright. Với phiên do quản trị viên quản lý, yêu cầu người quản lý cập nhật hồ sơ thực thi. Chạy lại lệnh kiểm tra trong chính phiên Codex sẽ thực thi đăng ký.
- `10013` ở môi trường khác: kiểm tra chính sách Windows và quyền mạng của tiến trình đang chạy lệnh.
- `10061`: Windows từ chối kết nối TCP. Kiểm tra GPM đang chạy, Local API đã bật và cổng cấu hình khớp cổng GPM đang lắng nghe.
- `HTTP 200`: GPM Local API đã phản hồi. Chạy `diagnose` cho profile đang xử lý để xác nhận Playwright gắn được vào trình duyệt.

Với identity đã có profile, chạy `python scripts/shopify_signup.py diagnose --identity 6` để xem checkpoint và phân loại màn hình trong profile. `status` chỉ đọc checkpoint, không chứng minh màn hình live. Kiểm tra profile và thư trước khi thử lại bất kỳ thao tác nào có kết quả chưa rõ.

Điểm vào là `https://www.shopify.com/signup`. Ngày 30/11/2026, phép kiểm tra chỉ tải trang xác nhận Shopify chuyển tới `https://www.shopify.com/free-trial`. Cả hai form email trên trang này khai báo `POST` tới `https://admin.shopify.com/signup`. Dùng nút **Start for free** trên trang công khai. Không mở trực tiếp endpoint nhận form hoặc tải lại tab đó khi lượt gửi chưa được đối soát.

- `shopify_method_not_allowed`: Shopify trả màn hình lỗi tại trang signup. Ảnh này không cho biết nguyên nhân gốc, cũng không chứng minh tài khoản đã hoặc chưa được tạo. Giữ phiên và đối chiếu trước khi gửi lại; không đánh dấu hoàn tất theo URL.
  - **Cập nhật 02/12:** trang lỗi chỉ có dòng "Method Not Allowed", không có CAPTCHA/Cloudflare challenge. `0041` qua được ở lần retry tự động thứ nhất (`trial_retries=1`), nên 405 là **gián đoạn tạm thời**, không phải chặn vĩnh viễn. Giả thuyết chính: form entry bị submit trước khi handler/network của trang sẵn sàng (click ngay sau `domcontentloaded`, email điền tức thì). Runtime nay đợi page settle + network idle có giới hạn, gõ email có delay, hover/pause trước khi bấm, mở lại entry page mới và nghỉ 25–40 giây trước retry. Không dùng captcha solver: 405 không phải captcha, và solver không giải quyết được method bị từ chối.
  - Nếu 2 lần tự động vẫn 405: `sp_restart.py --identities N --json` (chỉ khi không có bằng chứng tài khoản), nghỉ vài phút rồi chạy lại **một** ID. Không retry dồn dập; ≥2 ID cùng 405 sau khi đã sửa pacing là tín hiệu dừng dải để điều tra.
- **Your connection needs to be verified before you can proceed**: Shopify yêu cầu xác minh kết nối. Giữ tab và checkpoint. Nếu giao diện có bước xác minh, để chủ tài khoản xử lý trong đúng profile.
- `proxy_tunnel_failed`: kiểm tra tình trạng proxy trong đúng profile, giữ nguyên hard session và checkpoint; không tự đổi IP.
- `trial_click_pending` hoặc `account_click_pending`: nút đã được thử; cần xác nhận màn hình, email và tài khoản trước khi thử lại, tránh gửi trùng.
- **Create account bị xám dù form đúng:** kiểm tra `signup-button.captcha__submit` trong DOM. Nguyên nhân đã gặp 02/12: mật khẩu được đặt bằng `fill()` nên Shopify không nhận input event và giữ nút disabled; gõ mật khẩu bằng `type()` (delay 35–65ms) làm nút bật. hCaptcha v2 là invisible, tự qua sau khi form hợp lệ — không cần solver. Nếu tab đã ở `admin.shopify.com/signup/<uuid>/subscribe/checkout` thì tài khoản đã tạo: chạy `sp_account --identity N --reconcile` (nhận cả checkpoint `trial_opened`), không bấm lại Create account.
- `trial_opened` đã lưu bởi phiên bản cũ có thể chỉ phản ánh chuyển URL; dùng `diagnose` để xác nhận form và đúng email.

Các công cụ này không tự bỏ qua CAPTCHA, thay đổi quyền hệ thống hoặc tự gửi lại yêu cầu khi chưa xác nhận kết quả trước đó.

## Đối chiếu điều hướng ngày 30/11/2026

- Ở `0002` đến `0005`, phiên Chromium đã lưu ghi nhận trang Shopify Accounts trả HTTP 200 với URL yêu cầu ban đầu thuộc Shopify Admin signup. Lịch sử của `0001` cũng ghi nhận trang Shopify Admin signup sau trang Free Trial, rồi tới Shopify Accounts.
- Ở `0006`, phiên đã lưu ghi nhận điều hướng có dữ liệu POST từ trang công khai tới Shopify Admin signup và nhận HTTP 405. Điều này cho thấy một lần gửi qua form chính thức cũng có thể nhận 405. Checkpoint `trial_opened` cũ cần đối soát với màn hình live.
- Ở `0007` đến `0009`, màn hình hiện **Method Not Allowed** sau khi bấm nút. Ở `0010`, màn hình ban đầu yêu cầu xác minh kết nối, còn lần đọc lại tab qua Navigation Timing ghi nhận HTTP 405. Các quan sát này chưa xác định điều gì kích hoạt yêu cầu xác minh hoặc thành phần nào trả 405. Shopify mô tả thông báo tương tự trong tài liệu về xác minh Cloudflare trên cửa hàng. [Tài liệu Shopify](https://help.shopify.com/en/manual/intro-to-shopify/bots/dealing-with-bots)

Để phân biệt các trường hợp trong một lượt đăng ký mới đã được phép, cần ghi phương thức, mã HTTP và miền/đường dẫn của từng chặng điều hướng ngay khi người dùng gửi form. Nếu có, ghi thêm `Allow` và dấu hiệu `cf-mitigated: challenge`. Chỉ giữ metadata này, bỏ query string, body, cookie và dữ liệu tài khoản. [HTTP 405](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.6) · [Dấu hiệu trang xác minh Cloudflare](https://developers.cloudflare.com/cloudflare-challenges/challenge-types/challenge-pages/detect-response/)

## Ghi log lúc chủ tài khoản thao tác

```powershell
New-Item -ItemType Directory -Path .local/evidence/signup -Force | Out-Null
$velaSignupLog = ".local/evidence/signup/0006-$([guid]::NewGuid().ToString('N')).jsonl"
python -u scripts/observe_shopify_signup.py --identity 6 --seconds 120 | Tee-Object -FilePath $velaSignupLog
```

Chạy trước khi chủ tài khoản bấm nút trên Free Trial. Tool đọc checkpoint và màn hình hiện tại, rồi ghi các điều hướng mới trong profile. Trường `screen` mô tả trang đã mở từ trước. Trường `navigation_response` ghi phản hồi nhận được trong thời gian quan sát, gồm HTTP method, status, đích chuyển hướng đã lọc, `Allow`, dấu hiệu xác minh Cloudflare và mã tham chiếu `cf-ray` nếu có. `--open-entry` mở thêm tab chính thức khi cần. Các lượt còn chờ giữ nguyên checkpoint và tab cũ.

### Thử phím Enter ngày 30/11/2026

Chủ tài khoản xác nhận nhập email rồi bấm Enter trên tab Free Trial của `0006`. Màn hình live sau đó có form tạo tài khoản đúng email. Trong lượt thử tiếp theo, `0007` đến `0010` đều ghi nhận ô email đang focus trước khi bấm Enter một lần. Cả bốn profile tới form đúng email sau khi đối soát lại. Shopify trả HTTP 403 với `cf-mitigated: challenge` ở `0008` và `0009` trên đường đi. Dữ liệu này chưa xác định focus là nguyên nhân thành công hoặc cho biết thử thách được xử lý như thế nào.

Nếu form Accounts đang mở là duy nhất và khớp email đã gán, tiếp tục ngay từ form đó. Tab Admin signup báo lỗi từ lượt trước có thể được giữ để đối soát. Ghi log metadata tại `.local/evidence/signup/2026-11-30-0007-0010-enter-92554ff5.jsonl`.

### Lô 0006–0010 ngày 30/11/2026

- Sau khi bấm **Create account**, Shopify có thể trả thử thách Cloudflare tại `admin.shopify.com/signup/<uuid>`. Trang giữ "Just a moment..." khoảng 90 giây rồi tự đi tiếp tới trial checkout. Không bấm lại nút trong thời gian chờ.
- Sau khi tạo tài khoản và sau khi chọn tài khoản Collabs, Shopify có thể mở **Create a passkey**. Bấm **Not now** để đi tiếp; tab passkey còn mở không phải là phiên đăng nhập.
- Link xác minh email hợp lệ chuyển tới `accounts.shopify.com/accounts/<id>/personal` và hiện badge **Verified** cạnh địa chỉ. Link chỉ dùng một lần; mở lại báo invalid.
- Collabs có thể trả shell trắng chỉ có dòng "Skip to content". Tải lại đúng tab một lần là đủ; không mở tab mới thay thế.
- `account_click_pending` mà form vẫn mở và chưa có thư là trạng thái chưa gửi được, không phải đã tạo. Đối soát rồi mới dùng `retry-account`.
