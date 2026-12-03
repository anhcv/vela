# Vela · Agent runbook (đọc khi runner dừng)

File này viết cho **agent đang chạy**, không phải để đọc tuần tự. Mục tiêu: từ lúc runner trả exit 2 đến lúc chạy lại đúng ID, không phải suy luận lại từ đầu.

## 0. Quy trình 5 bước (luôn làm đúng thứ tự này)

1. **Đọc checkpoint, không đọc log dài**
   ```powershell
   python scripts/sp_status.py --identities N-M --json --incidents
   python scripts/ig_status.py --identity N --json --incidents
   ```
2. **Mỗi incident đã có sẵn `reason`, `next_action`, `evidence`, `stage`. Làm đúng `next_action`.** Tra bảng ở mục 2/3 nếu cần lệnh chính xác.
3. **Chỉ mở 1 ảnh** trong `evidence` khi `next_action` không đủ để quyết định. Ảnh phải là ảnh chụp tại thời điểm lỗi; nếu ảnh cũ hơn incident thì chụp lại bằng tool chẩn đoán.
4. **Nếu ≥3 ID cùng `reason` ở cùng một bước → dừng cả dải.** Đó gần như chắc chắn là lỗi tool, không phải lỗi tài khoản. Sửa code, chạy test, chạy lại **1 ID**, rồi mới chạy cả dải.
5. **Sau mỗi lần sửa tool**: `python -m unittest discover -s tests` phải xanh trước khi chạy lại. Ghi vào log: file/hàm đã sửa.

Không làm: theo dõi từng màn hình, đọc toàn bộ tài liệu lại, chạy lại cả dải để "xem có hết lỗi không".

## 1. Bảng mã lý do · Shopify/Collabs (`.local/incidents/sp/<id>.json`)

| reason | Nghĩa | Lệnh xử lý | Cấm |
|---|---|---|---|
| `gpm_unavailable` | GPM/proxy từ chối mở profile (10013, tunnel) | Runner đã tự retry 1 lần. Vẫn lỗi: `python scripts/sp_ipcheck.py --identities N` rồi chạy lại sau vài phút | Đổi proxy, tạo profile mới |
| `trial_unconfirmed` | Bấm **Start for free** xong không xác nhận được (405/Cloudflare) | Runner tự settle + retry 1 lần với entry page mới và nghỉ 25–40s. Vẫn lỗi: `sp_restart --identities N` (chỉ khi không có bằng chứng account), nghỉ vài phút, chạy lại **một** ID | Bấm lại dồn dập; thêm captcha solver khi trang chỉ là 405 |
| `bot_check` | Trang "Your connection needs to be verified" | Giữ tab foreground, chờ 60s, chạy lại đúng ID | Bấm lại nhiều lần, đổi IP |
| `account_form_missing` | Không còn form Accounts đúng alias | `python scripts/sp_doctor.py --identity N`, đọc 1 ảnh; form đã đi thì `reconcile-account` | Mở lại signup khi chưa đối soát |
| `account_pending` | **Create account** chưa mở Admin/thư (nút xám hoặc form chưa submit) | `sp_status --identity N --incidents`; nếu tab đã ở `.../subscribe/checkout` thì `sp_account --identity N --reconcile`; nếu form đúng alias còn mở thì `sp_account --identity N --retry` đúng một lần (tool đã gõ mật khẩu có delay để bật nút) | Bấm lại quá 1 lần khi chưa có bằng chứng mới |
| `email_state` | Thư/link xác minh không khớp | `python scripts/sp_email.py --identity N --wait 180`; có `email_found` thì `--verify` | Mở lại link cũ khi không có `--reopen` |
| `collabs_state` | Collabs không ở bước social | `python scripts/sp_doctor.py --identity N`; nếu tab `/not-found` thì mở lại `https://collabs.shopify.com/` rồi `python scripts/sp_collabs.py --identity N` | Đóng tab, tạo tài khoản mới |
| `tabs_ambiguous` | Nhiều tab cùng loại | `sp_doctor`, ghi danh sách tab; không xác định được thì dừng ID | Đóng tab của người dùng |
| `unexpected` | Lỗi chưa phân loại | Đọc incident + 1 ảnh, đối chiếu mục 5; nếu là lỗi tool thì sửa code + test | Brute force |
| `needs_human` | Đã dùng 2 lần phục hồi mà màn hình không tiến | Mở profile, đọc 1 ảnh, xử lý tay rồi chạy lại đúng ID | Đoán tiếp, tăng timeout |
| `profile_locked` | Worker khác đang giữ lease profile | Chờ worker kia xong; kiểm tra `.local/locks/<profile>.lock` | Xoá lock khi worker còn chạy |
| `unknown_screen` | Màn hình không nhận diện được | Đọc `.local/evidence/sp/<id>/*unknown-screen.txt` + ảnh, đối chiếu giao diện | Chờ hết giờ, reload mù |

## 2. Bảng mã lý do · Instagram (`.local/incidents/ig/<id>.json`)

| reason | Nghĩa | Lệnh xử lý | Cấm |
|---|---|---|---|
| `token_invalid` | Session bị đẩy về `/accounts/login` | Runner tự thử cùng token 1 lần rồi mua thay (tối đa 3). Thủ công: `python scripts/ig_recover.py --identity N --reason token_invalid` | Dùng lại token đã bị từ chối cho ID khác |
| `account_suspended` | `/accounts/suspended`, "Confirm you're human" | `python scripts/ig_recover.py --identity N --reason account_suspended` rồi chạy lại | Tự vượt challenge, dùng lại token treo |
| `login_challenge` | IG đòi xác minh người | Dừng ID, ghi `needs_human` | Tự vượt OTP/captcha |
| `ui_changed` | Không nhận diện/không tiến triển màn hình | `python scripts/ig_connect.py --identity N --inspect` để xem tab + màn; đọc 1 ảnh; so với mục 6 rồi sửa `scripts/ig/connect.py` | Reload giữa luồng OAuth; tăng timeout |
| `collabs_state` | Tab Collabs không ở bước social | Mở lại `https://collabs.shopify.com/`, `ensure_social` tự chạy; lặp lại thì `sp_doctor` | Xoá tab |
| `not_connected` | Collabs chưa hiện handle | Chờ 30s, chạy lại; vẫn lỗi thì `ig_connect --inspect` xem tab IG | Bấm Allow lần hai khi chưa rõ trạng thái |
| `network_timeout` | Mạng/proxy chậm | Runner tự retry 1 lần | Mua token mới vì lỗi mạng |
| `purchase_ambiguous` | Không rõ đã tạo đơn chưa | Đối soát `.local/clonefbig/orders/` trước mọi thứ khác | Mua tiếp |
| `handle_mismatch` / `account_missing` / `token_format` | Token không khớp tài khoản | Runner tự retire + mua lại (trừ `token_format`); thủ công dùng `ig_recover.py` | Sửa DB tay |
| `unknown_screen` | Màn hình IG lạ | Đọc `.local/evidence/ig/<id>/unknown-screen-*.txt` + ảnh; sửa detection rồi chạy lại đúng ID | Chờ hết giờ |
| `needs_human` | 2 lần phục hồi mà màn hình không tiến | Mở profile, đọc 1 ảnh, xử lý tay | Reload tab OAuth |
| `connect_not_opened` | Bấm Connect không rời màn social | `ig_connect --inspect`, kiểm tra tab IG, chạy lại | Bấm Connect liên tục |
| `purchase_failed` | Mua token lỗi đã phân loại (HTTP 402 = hết số dư Clonefbig) | Nạp số dư Clonefbig rồi chạy lại đúng ID; không mua lặp | Mua tiếp khi chưa rõ |
| `session_mint_failed` | Không mint được session Collabs trước khi apply | Chạy `ap_session --identity N`, kiểm tra GPM/proxy; mint tuần tự, không song song | Apply khi chưa có session |
| `profile_locked` | Worker khác giữ profile | Chờ lease nhả | Xoá lock thủ công |

## 2b. Bảng mã lý do · Apply/profile (`.local/incidents/ap/<id>.json`)

| reason | Nghĩa | Lệnh xử lý | Cấm |
|---|---|---|---|
| `profile_failed` | `CreatorProfileMutation` trả `userErrors` | Đọc `.local/evidence/ap/<id>/*-profile.json`, sửa field trong `scripts/ap/profile.py`, chạy test, `ap_profile --identity N --force` | Gửi lại nguyên payload khi chưa đọc lỗi |
| `profile_unverified` | API nhận update nhưng đọc lại thiếu field | Chạy lại một lần; vẫn lỗi thì so `CreatorProfileQuery` với payload và sửa mapper | Đánh dấu ready khi chưa xác nhận |
| `auth_expired` | Cookie Collabs chết, profile không tự chọn được account | `ap_session --identity N` (tool tự bấm account + bỏ passkey); nếu hiện form password, kiểm tra `SHOPIFY_SHOP_PW` | Đóng tab, tạo account mới |
| `gpm_unavailable` | GPM từ chối start profile (proxy tạm thời) | Chờ 20–30s rồi chạy lại đúng ID; nếu lặp, `sp_release.py --all` rồi `sp_ipcheck` | Tạo profile mới |
| `quota` | Hết 10 application/tuần | Chờ cửa sổ 7 ngày trượt; không tăng `--max-apply` | Nộp thêm bằng account khác cho cùng brand |

## 3. Bậc thang phục hồi (khi `next_action` chưa đủ)

**Instagram, một màn không tiến triển (watchdog 60s, tab trắng 20s):**
1. Esc/đóng overlay.
2. Bấm lại nút chính **một lần**.
3. Đưa tab IG về `about:blank` rồi bấm **Connect** lại từ Collabs (không reload tab đang OAuth).
4. Bỏ ID, ghi incident `needs_human`.

Chọn bậc theo triệu chứng, không chạy tuần tự máy móc: tab trắng/chết → (3) trước; có overlay → (1); còn lại → (2). **Tối đa 2 lần phục hồi/ID**; hết lượt là `needs_human`. Không có timeout 300s cho vòng màn hình; chỉ bước chờ email mới giữ timeout dài.

**Shopify, kẹt ở trial/account:**
1. `reconcile` trước, chỉ `retry` khi form đúng alias còn mở.
2. Chờ 2–5 phút nếu là 405/403 (chặn mềm theo nhịp độ, tự hết).
3. Bỏ ID nếu sau 2 vòng vẫn vậy.

## 4. Phải dừng và báo người ngay

- `purchase_ambiguous` hoặc nghi mua trùng.
- `login_challenge`, OTP, MFA, quyền merchant.
- Nút **Create account** vẫn `disabled` sau blur + gõ lại mật khẩu + reload (2 vòng).
- ≥3 ID lỗi cùng bước, và đã sửa tool 2 lần mà vẫn lỗi cùng màn.
- GPM lỗi liên tiếp >3 lần.

## 5. Bằng chứng

- Chụp **tại thời điểm lỗi**, vào `.local/evidence/{sp|ig}/<id>/`, tên có timestamp + nhãn (`ui_changed`, `consent`, `trial-checkout`).
- Không chụp/không ghi: mật khẩu, token, cookie, OTP, URL xác minh, proxy string. Chỉ host + path đã lọc.
- Incident phải có `reason`, `stage`, `evidence`, `next_action` — thiếu `next_action` là lỗi tool, bổ sung map tương ứng.

## 6. Những gì code đã tự làm — đừng làm lại bằng tay

| Tự động | Ở đâu |
|---|---|
| Retry trial click khi 405/bot-check (tối đa 2) | `shopify_signup.retry_trial`, `sp_run` |
| Blur/gõ lại mật khẩu/reload khi Create account chưa bật | `account_form_ready` |
| Nhận trial checkout `/signup/<uuid>/subscribe/checkout` là đã tạo tài khoản | `shopify_account_created` |
| Nhận tab Accounts trống email là entry chưa dùng | `unused_accounts_entry` |
| Chờ bot-check 60s, đưa tab lên trước đúng một lần | `settle_bot_check` |
| Cookie consent của Instagram, parking tab `/accounts/suspended` cũ | `ig/connect.py` |
| Mua lại token khi `token_invalid`/`account_suspended`/`handle_mismatch`/`account_missing`/`login_challenge` (tối đa 3) | `ig/pipeline.py` + `ig_recover.py` |
| Kiểm tra session IG còn sống trước khi vào Collabs | `ig/import_cookies.check_session_health` |
| Watchdog 60s/màn + 2 lần phục hồi + `needs_human` | `runtime_guard.py`, `ig/connect.py`, `shopify_signup.collabs_login` |
| Nhận diện màn theo host/path/role/heading, không chỉ chuỗi | `ig/connect.classify_instagram_screen`, `shopify_signup.signup_page_issue` |
| Chụp ảnh + body text đã lọc khi gặp màn lạ | `runtime_guard.capture_unknown` |
| Ánh xạ nhãn UI ↔ CSV + ghi nhãn thật đã chọn vào evidence | `labels.py`, `collabs_onboarding.select_choices` |
| Khoá profile, focus mutex, DB WAL, stagger/jitter, metrics | `runtime_pool.py`, `runtime_metrics.py`, `sp_run/ig_run --workers` |
| Mua token tuần tự toàn cục, giữ `token_pending` khi mua mơ hồ | `ig/buy.py`, `ig/pipeline.py` |
| Trả browser của ID đã xong để mở khoá proxy session | `sp_release.py` |
| Chọn account Shopify đã nhớ + bỏ passkey khi mint session Collabs | `ap/session.py` (`_establish_session`) |
| Điền profile một lần qua API, đọc lại xác nhận, ghi `creator_profiles` | `ap_profile.py`, `ap/profile.py` |

## 6b. Captcha và verify-human — chỗ nào, xử lý gì

Nguyên tắc: **không có solver trên đường tự động.** Không inject token, không gọi dịch vụ giải, không đổi IP để "thoát" challenge. Máy chỉ *phòng* và *chờ*; chỗ nào cần giải bằng mắt thì dừng và giao người.

| Bề mặt | Hiện ra gì | Máy làm gì | Số lần / 100 identity |
|---|---|---|---|
| `www.shopify.com/signup` (Start for free) | hCaptcha **invisible** — không hiện lưới 3×3; lỗi hay gặp là **405**, không phải captcha | `settle_entry_page` + gõ mật khẩu có delay để phát input event; click chưa xác nhận → `retry-trial` tối đa 2 | 19/100 cần retry; **0 mất** |
| `admin.shopify.com/signup` sau **Create account** | Cloudflare ("Just a moment" / "Verify you are human") | Chờ tới **150s**, poll 2s, **không bấm lại**, không ghi `submitted` | 1 lần (`0020`) |
| Shopify Accounts (link xác minh email) | Cloudflare | `settle_bot_check` 60s, focus tab đúng một lần | 0 |
| `collabs.shopify.com` + `api.collabs.shopify.com` | Cloudflare (`cf_clearance`, `__cf_bm`) | Cookie lấy từ Chrome thật của profile, dùng lại resident proxy; `ap_keepalive --due` ~6h | **0** / 1.000 application |
| Instagram (import và connect) | Meta "Confirm you're human" — **không phải Cloudflare** | Dừng, `needs_human`; retire token + mua token mới | 5/100 (`0064`,`0065`,`0067`,`0072`,`0094`); cứu **10/10** sau khi đổi token |

- **Thấy hCaptcha hiện lưới là dấu hiệu profile bị gắn cờ**, không phải việc để giải: đổi token/profile, đừng giải. Trong 100 identity chưa lần nào hCaptcha hiện lưới.
- **File `resources/hcapcha SKILL.md`** (mentor gửi 03/12): skill giải hCaptcha *bằng mắt* cho agent có vision. Đã lưu trữ, **không nối vào `shopify_signup.py`**, vì (1) runner không có vision, (2) giải tự động ở quy mô 100 account là đúng thứ khiến tài khoản bị khoá, (3) thực tế không cần. Chỉ dùng khi Anh cho phép rõ ràng cho một task cụ thể, để gỡ tay **một** profile kẹt.
- File đó tham chiếu `references/challenge-types.md` nhưng file này **không có** trong `resources/` — nếu cần dùng thật thì hỏi mentor bổ sung.

## 6c. Phiên Collabs bị revoke (Shopify huỷ đăng nhập)

Shopify có thể huỷ phiên của cả hệ thống trong một lúc. Triệu chứng: nhiều account cùng trả `auth_expired` trong `ap_run`/`ap_sync`, hoặc `keepalive` alert.

**Thứ tự xử lý — không nhảy bước:**

1. **Đo trước, đừng mở browser.** `python scripts/ap_keepalive.py --audit --workers 4 --json` (~80s cho 100 account, chỉ HTTP).
2. Đọc kết quả: `dead` = chắc chắn mất phiên; `unknown` = **lỗi proxy transient, không phải phiên chết** — audit đã retry 3 lần, nếu vẫn unknown thì chạy lại lượt nữa trước khi kết luận.
3. `dead` ít (≤5): để `ap_run` tự refresh trong lúc chạy, hoặc `ap_keepalive --identities <ids> --refresh --max-refresh 5 --json`.
4. `dead` nhiều: **không** chạy `ap_run --all`. Refresh theo lô nhỏ (`--max-refresh 5`), chờ giữa các lô, rồi audit lại.
5. `no_session`: cache quá cũ (`CACHE_MAX_AGE` 12h) hoặc thiếu cookie → cần `ap_session.py --identity N` để mint lại bằng browser.

**Cấm:** reset profile, tạo GPM profile mới, xoá cookie của account khác, hoặc chạy `ap_run --all --commit` khi chưa audit. `ap_run` đã có preflight tự chặn việc đó (quá `--preflight-max-dead` thì dừng, exit 2, không mở browser nào) và cầu dao `--max-auth-failures`.

## 7. Trước khi chạy một dải mới (chạy đúng 4 lệnh này)

```powershell
python scripts/check_connections.py gpm                 # phải HTTP 200
python scripts/sp_status.py --identities N-M            # biết stage đầu vào
python scripts/ig_status.py --identity N                # token/stage
python scripts/sp_ipcheck.py --identities N-M           # IP phải khác nhau theo profile
python scripts/sp_release.py --all --dry-run            # ID đã xong có thể trả session
```

Chạy **1–2 ID trước**; chỉ chạy cả dải khi 2 ID đó qua sạch. Đặt ngưỡng dừng: 3 lỗi liên tiếp cùng bước → dừng. Trước dải mới, nếu GPM trả `ProxyCheckFailed`, chạy `sp_release.py --identities <dải đã xong>` để trả browser của ID hoàn tất (không reset profile, không đụng ID đang chạy).

## 8. Sự thật đã kiểm chứng (đừng suy diễn lại)

- Mỗi profile có hard session riêng → **IP riêng**; đo 5/5 profile khác /24. Chạy song song không tạo "nhiều signup từ một IP". Rủi ro thật là nhịp độ, domain email dùng chung và fingerprint.
- Một ID thành công ~3 phút: Phase A 2–4 phút; `buy` 0,3s; `import` 13s; `connect` 59s (median).
- Email Shopify **không chặn** Collabs. `email_verify_pending` là ngõ cụt của runner; đừng đốt thời gian vào đó khi mục tiêu là `waiting_social` + IG.
- Link xác minh email dùng một lần; mở lại chỉ nhận "link is invalid".
- Instagram đổi chữ liên tục ("professional profile"→"account", "creator profile is ready"→"account is ready"). So khớp chuỗi là nợ; ưu tiên host+path+role.
- Tab cũ `/accounts/suspended` làm runner chọn sai luồng → phải parking trước.
- **GPM pre-start proxy check là false-negative**: mở thêm profile có thể trả `ProxyCheckFailed` dù proxy sống (Evomi không giới hạn session). Runner dùng `skip_proxy_check`; mở tay dùng `gpm_open.py` — đừng kết luận proxy chết từ log này. Nút chặn thật là RAM (~19,8 GB khi 20+ browser) và race start/stop, không phải số hard session.
- Tab Collabs/IG thường ở **background**; Playwright pointer click chờ animation frame nên timeout. Dùng `el.click()` trong trang (đã áp cho Connect, onboarding, consent).
- Màn IG profile thường có chữ "Complete your profile"; chỉ coi là `profile_prompt` khi path đang onboarding, nếu không sẽ phục hồi sai.

## 9. Nhật ký lỗi đã gặp (tra nhanh)

| Ngày | Triệu chứng | Fix |
|---|---|---|
| 30/11 | 10/10 ID dừng ở trial, "Method Not Allowed" | `retry-trial` + cột `trial_retries` |
| 30/11 | `account_form_missing` dù đang ở trial checkout | nhận `/signup/<uuid>/subscribe/checkout`; bắt `TimeoutError` khi click điều hướng |
| 30/11 | Create account không bật (0014, 0020) | `account_form_ready` (blur, gõ lại, reload) |
| 30/11 | 0020 dừng ở "connection needs to be verified" | `bot_check_page` + `settle_bot_check` |
| 30/11 | 0012 bị 403 khi tạo account | không sửa code: chạy lại sau vài phút là qua |
| 30/11 | IG kẹt ở "change"/"ready"/"switch" | nhận diện thêm "account" |
| 30/11 | IG màn cookie consent | thêm screen + decline |
| 30/11 | Tab IG chết/Collabs `/not-found` | parking tab, mở lại Collabs |
| 30/11 | Checkbox Collabs không giữ | fallback `el.click()` |
| 30/11 | 6/10 bị IG treo tài khoản | `ig_recover` + mua lại (tối đa 3) |
| 30/11 | Profile thứ 22 trả `ProxyCheckFailed` | trả browser ID đã xong bằng `sp_release.py`; không đổi proxy |
| 30/11 | Connect click xong tab vẫn ở Collabs | chờ tab rời Collabs; dùng `el.click()` vì tab background |
| 30/11 | Consent có switch "required" tắt, Allow disabled | bật switch bằng click/force, chờ Allow enabled tối đa 20s |
| 30/11 | "Connected" hiện nhưng chưa có nút Next | chờ Next tối đa 30s thay vì báo `ui_changed` ngay |
| 01/12 | 0020/0031 kẹt Create account; restart từ đầu | `sp_restart.py` chỉ reset khi không có thư/Admin/trial checkout; 0020 qua, 0031 còn 405 |
| 01/12 | Clonefbig HTTP 402 | hết số dư; dừng IG cho ID mới, không mua lặp |
| 01/12 | GPM `ProxyCheckFailed` khi mint session | `profile_queue` + `sp_release`; mint tuần tự, chờ cooldown |
