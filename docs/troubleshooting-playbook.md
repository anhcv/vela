# Vela · Playbook xử lý sự cố (từ lô 0011–0020)

Cập nhật 30/11/2026. Đây là bản rút kinh nghiệm từ hai phiên chạy thật trên dải `0011`–`0020`: 10 ID Shopify/Collabs rồi nối Instagram cho `0006`–`0019`. Mỗi mục ghi **triệu chứng → nguyên nhân → xử lý → phòng ngừa**.

Đọc kèm: [shopify-runtime](shopify-runtime.md) · [Instagram automation](instagram-automation.md) · [trạng thái](status.md) · [log lô 0011–0020](experiments/2026-11-30-0011-0020.md).

## 0. Quy tắc chung rút ra

1. **Một chuỗi lỗi lặp lại ở nhiều ID cùng lúc gần như luôn là lỗi tool, không phải lỗi identity.** Lượt 1 của lô 0011–0020 hỏng 10/10 ở cùng bước trial: nguyên nhân là runtime thiếu nhánh thử lại, không phải 10 tài khoản hỏng.
2. **Chỉ đọc incident + đúng một ảnh khi runner trả exit 2.** 10 incident đầu tiên được đọc trong một lần gọi; không theo dõi từng màn hình.
3. **Ảnh phải chụp tại thời điểm lỗi, không phải mốc gần nhất.** Nhiều incident cũ trỏ vào ảnh `ig-logged-in` từ 5 phút trước, không dùng được.
4. **Chờ lâu không làm lỗi rõ hơn.** 300s/màn chỉ làm chậm chẩn đoán; màn không tiến triển quá 60s thì phục hồi hoặc bỏ.
5. **Không reload giữa luồng OAuth.** Đã chứng minh: reload tab chuyển đổi Instagram làm mất ngữ cảnh, đưa về profile và mất lượt connect.
6. **Mỗi lần sửa tool đều phải chạy lại đúng 1–2 ID trước khi chạy cả dải.** Sửa mà chạy 14 ID ngay là cách tốn 30 phút.
7. **Giữ nguồn sự thật ở checkpoint, nhưng đối chiếu URL thật.** `advance-signup ok` từng đúng trong khi tab đang ở trang lỗi.

## 1. Shopify: trial click

| Triệu chứng | Nguyên nhân | Xử lý | Phòng ngừa |
|---|---|---|---|
| Tab dừng ở `admin.shopify.com/signup`, body chỉ có "Method Not Allowed" | Shopify trả 405 tạm thời cho POST trial (không phải selector hỏng) | `retry-trial`: mở lại entry trong tab cũ và bấm lại một lần | Chạy cả dải vào lúc khác nếu 405 xuất hiện ở >3 ID liên tiếp; đừng bấm lại nhiều lần trong 1 phút |
| Body "Your connection needs to be verified before you can proceed" | Trang bot-check của Shopify edge | `settle_bot_check`: đưa tab lên trước **một lần**, chờ tối đa 60s | Không gọi `bring_to_front` trong vòng lặp (giành focus giữa các profile) |
| `resources 403` khi POST | Cùng bản chất bot-check, khác cách thể hiện | Coi là `connection_check`, chờ rồi chạy lại | Đừng đổi proxy/ngay lập tức; chờ vài phút thường tự hết |

**Bài học**: 405/403 xuất hiện theo cụm thời gian (10 ID trong 3,5 phút) rồi tự hết. Đây là chặn mềm theo *nhịp độ*, không phải theo IP — mỗi profile đã có IP riêng (xem mục 9). Cách xử lý: giãn cách giữa các ID, không bấm lại dồn dập, và chạy lại sau vài phút.

## 2. Shopify: tạo tài khoản

| Triệu chứng | Nguyên nhân | Xử lý | Phòng ngừa |
|---|---|---|---|
| `TimeoutError` khi bấm **Create account** nhưng trang đã điều hướng | Click thành công thì Playwright vẫn báo timeout | Đọc URL sau đó; `shopify_account_created` nhận cả `/signup/<uuid>/subscribe/checkout` | Đừng coi TimeoutError của click là "chưa bấm" |
| Nút **Create account** `disabled` | Shopify chưa validate ô mật khẩu (thiếu blur/input thật) | `account_form_ready`: blur + Tab, gõ lại mật khẩu, chờ, reload một lần | Nếu sau 2 vòng vẫn disabled → `needs_human`, đừng đoán tiếp |
| Tab `accounts.shopify.com/signup` ô email trống | Đây là trang entry chưa dùng, không phải tài khoản | `unused_accounts_entry` → mở lại entry trong chính tab đó | Đừng chặn ID chỉ vì có tab Accounts |
| Checkpoint `account_click_pending` mà không có Admin/thư | Lần bấm trước chưa tạo gì | `reconcile-account` → `retry-account` một lần | Chỉ retry khi form đúng alias còn mở |

## 3. Shopify: email xác minh

- Link xác minh **bị tiêu thụ ngay lần mở đầu**; mở lại chỉ nhận "The email verification link is invalid". Trang trung gian "Verifying your connection..." chỉ là bước xử lý của Shopify, không phải challenge cần focus.
- Badge **Verified** nằm ở `accounts.shopify.com/accounts/<id>/personal`; nếu lượt mở link không kịp đọc badge thì stage thành `email_verify_pending` và **runner bỏ qua việc chờ thư** vì stage này nằm ngoài `MAIL_STAGES`.
- Quyết định 30/11: **email không chặn Collabs**. 8/10 ID tạo được tài khoản Collabs và nối IG dù email còn `email_verify_pending`. Chỉ quay lại email khi cần cho merchant/brand.
- Nếu phải làm lại: đưa `email_verify_pending` vào luồng chờ thư và đọc badge bằng cấu trúc (không so chuỗi), hoặc xin link mới từ Shopify thay vì mở lại link cũ.

## 4. Collabs onboarding

| Triệu chứng | Nguyên nhân | Xử lý | Phòng ngừa |
|---|---|---|---|
| Tab Collabs `/not-found` hoặc mất tab | Tab bị điều hướng đi nơi khác trong lúc chạy | Mở lại `https://collabs.shopify.com/`; onboarding tự phát lại từ `date_of_birth` | Giữ tab Collabs, không dùng nó để mở link khác |
| "Collabs did not retain the selected checkbox option" | Card styled nuốt cú click vào label | Fallback `el.click()` trên input | Đừng tăng timeout; lỗi này không phải do chậm |
| In "0 matched CSV preferences" | Nhãn UI lệch CSV (đã biết từ lô 0006–0010) | Chấp nhận nhãn fallback, ghi lại nhãn đã chọn | Cần bảng ánh xạ UI ↔ CSV trước khi nộp hồ sơ brand |

## 5. Instagram: nhận diện màn hình

Đây là nguồn lỗi tốn thời gian nhất. **Chỉ trong một ngày, Instagram đổi chữ 2 lần** và mỗi lần làm chết cả dải:

| Chuỗi cũ (code đang so) | Chuỗi thực tế gặp | Hậu quả |
|---|---|---|
| `change to professional profile` | `change to professional account` | `detect` trả `None` → kẹt 300s |
| `switch to a professional profile` | `switch to a professional account` | Nhánh `switch` không chạy |
| `creator profile is ready` | `creator account is ready` | Kẹt ở màn `ready`, không tới consent |

**Bài học**: so khớp chuỗi là nợ kỹ thuật. Ưu tiên host + path + role/aria; nếu buộc dùng text thì luôn nhận **cả hai** biến thể và có nhánh `unknown_screen` chụp ảnh ngay.

Màn khác đã gặp:
- **Cookie consent** (`Allow the use of cookies by Instagram?`) — bấm *Decline optional cookies* rồi đi tiếp.
- **Consent cấp quyền** — công tắc "required" mặc định tắt nên nút **Allow** bấm không ăn; phải bật công tắc rồi bấm lại một lần.
- **/accounts/suspended** ("Confirm you're human") — tài khoản bị treo, không tự vượt.
- **/accounts/login** — phiên của token đã chết, import lại không cứu được.

## 6. Instagram: vòng đời token

| Triệu chứng | Xử lý | Ghi chú chi phí |
|---|---|---|
| `token_invalid` (bị đẩy về login) | Thử lại cùng token 1 lần, rồi mua mới | Mỗi ID tối đa 3 lần mua thay (`--max-repurchase 3`) |
| `account_suspended` | `python scripts/ig_recover.py --identity N --reason account_suspended` rồi chạy lại | Token bị treo **không dùng lại được** — đừng gán cho ID khác |
| `handle_mismatch`, `account_missing` | Cùng đường retire | |
| Nhiều tab `/accounts/suspended` cũ còn mở | `pending_instagram_tab` đưa các tab này về `about:blank` | Tab cũ làm runner chọn sai luồng |

**Bài học chi phí**: hôm 30/11 mua 17 token cho 15 ID; 4 ID phải mua 2 lần (6, 7, 10, 13). Trước khi mở rộng, cần gate sức khoẻ tài khoản ngay sau khi import để không đi hết flow rồi mới vỡ.

## 7. Đo đạc để lần sau nhanh hơn

- Thời gian thật khi mọi thứ chạy được: `buy` 0,3s · `import` 13s (median) · `connect` 59s (median) · Phase A 2–4 phút/ID → **~3 phút/ID**.
- Thời gian mất khi lỗi: mỗi màn kẹt 300s + 10–20 phút chẩn đoán/sửa. Vì vậy **watchdog 60s** là cải tiến có giá trị nhất.
- Để chạy 50 ID/ngày: 50 × 3 phút ≈ 2,5 giờ ở N=2, cộng 15% token chết → cần mua ~58 token và có hàng đợi `needs_human`.

## 8. Checklist trước khi chạy một dải mới

1. `python scripts/check_connections.py gpm` → HTTP 200.
2. `python scripts/sp_status.py --identities N-M` và `python scripts/ig_status.py` cho vài ID đầu → biết đang ở stage nào.
3. Không có tab `/accounts/suspended`, `/accounts/login` cũ trong profile sắp chạy.
4. `Kho token` không có ID nào ở trạng thái `token_pending` chưa đối soát.
5. Chạy 1–2 ID trước; chỉ chạy cả dải khi 2 ID đó qua sạch.
6. Ghi giờ bắt đầu, số token dự kiến mua, và ngưỡng dừng (3 lỗi liên tiếp cùng bước → dừng cả dải).
## 9. Proxy và hard session: cái gì thật sự tách biệt

Thiết kế hiện tại: `VELA_PROXY_URL` là **base proxy không có tham số session**; mỗi identity có `session_id` riêng (`secrets.token_hex(5)`), và GPM lưu proxy dạng `..._hardsession-<session_id>`. Nghĩa là **mỗi profile đi ra một IP dính riêng**, không dùng chung IP.

Đo ngày 30/11 bằng `python scripts/sp_ipcheck.py --identities 6-10`:

| ID | IP (masked) | /24 | session |
|---|---|---|---|
| 0006 | 174.168.x.x | 174.168.102.0/24 | 0f306fb8 |
| 0007 | 68.34.x.x | 68.34.63.0/24 | bfc9d2ef |
| 0008 | 72.223.x.x | 72.223.21.0/24 | a63cf2ec |
| 0009 | 76.145.x.x | 76.145.126.0/24 | 8a81467a |
| 0010 | 172.59.x.x | 172.59.51.0/24 | f8ff2fae |

5/5 profile → 5 IP, 5 subnet khác nhau. **Kết luận: chạy song song nhiều profile không tạo ra "nhiều signup từ một IP".**

Vậy rủi ro còn lại là gì:

| Rủi ro | Vì sao vẫn còn | Cách xử lý |
|---|---|---|
| Trùng IP/subnet do pool tái sử dụng | Session id khác nhau vẫn có thể được cấp cùng IP nếu pool cạn | Chạy `sp_ipcheck` trước lô lớn; exit code 2 khi có subnet trùng |
| Cùng nhà mạng / cùng vùng | Pool US residential thường lấy từ vài ISP lớn | Chấp nhận; theo dõi nếu tỷ lệ 403 tăng |
| Cùng domain email cho mọi alias | Không liên quan proxy | Cân nhắc nhiều domain catch-all khi lên 50+/ngày |
| Fingerprint trình duyệt giống nhau | Phụ thuộc cấu hình GPM, không phụ thuộc proxy | Kiểm tra mẫu 3 profile: UA, platform, timezone, screen phải khác nhau |
| Nhịp độ giống nhau khi chạy song song | 3 worker bấm cùng lúc tạo pattern | Stagger 15–30s + jitter 3–10s mỗi ID |
| IP "bẩn" do người khác trong pool dùng trước | Bản chất residential proxy | Nếu một profile bị 405/403 lặp 2 lần: chờ, chỉ đổi session id khi vẫn lỗi |

Nguyên tắc: **giữ nguyên session trong suốt một luồng**. Đổi IP giữa lúc đăng ký rủi ro hơn nhiều so với một IP hơi xấu. Chỉ đổi session id khi profile đó đã lỗi lặp lại và đã chờ.
