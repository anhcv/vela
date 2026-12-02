# Vela · Tự động kết nối Instagram cho Collabs

Bản nháp thiết kế 30/11/2026. Đây là kế hoạch thực thi cho giai đoạn 1 của luồng Instagram: mua token, đăng nhập Instagram trong profile GPM của identity, chuyển tài khoản sang professional, cấp quyền cho Shopify Collabs và đi hết onboarding đến màn hình chờ duyệt. Mốc dừng là màn hình **You don't meet the requirements, yet** của Collabs.

Đọc kèm: [trạng thái](status.md), [runbook](operations.md), [handoff Instagram](../handoffs/2026-11-29-instagram.md), [checklist](vela-checklist.md).

## 0. Cập nhật 01/12/2026

- **29/40** identity đã nối IG `waitlist_ineligible`: `0001`–`0019`, `0021`–`0030`.
- 11 ID còn lại (`0020`, `0031`–`0040`) chưa có token vì **Clonefbig hết số dư** (HTTP 402). Mua theo lô 3–5, không mua trùng.
- Mỗi profile một hard session; proxy chỉ cho ~8–10 profile đồng thời. Dùng `profile_queue.py` + `sp_release.py`, mint session tuần tự, không reset profile.
- Watchdog 60s/màn, tối đa 2 lần phục hồi rồi `needs_human`; không reload tab OAuth. Health gate kiểm session trước Collabs.
- Chi tiết đo N=1/N=2: [optimization](experiments/2026-11-30-optimization.md); báo cáo tổng: [2026-12-01-system-status](reports/2026-12-01-system-status.md).

## 1. Phạm vi

| Hạng mục | Giá trị |
|---|---|
| Identity chạy | **Mốc đầu 30/11:** `0002`–`0005`; `0001` làm tay. **Hiện 01/12:** 29/40 ID (`0001`–`0019`, `0021`–`0030`); 11 ID chờ token. |
| Profile | `VELA-SHOPIFY-000N`, mapping lấy từ `.local/vela-identities.sqlite3`. |
| Tài khoản IG | Mua qua clonefbig, sản phẩm `id=16`, mỗi identity một tài khoản. |
| Mốc hoàn tất | Collabs hiển thị Instagram **Connected** đúng `@handle` **và** màn hình cuối `You don't meet the requirements, yet`. |
| Ngoài phạm vi | Nộp hồ sơ brand, lấy link affiliate, Ads, xác thực email Shopify. |

Mỗi identity đi tuần tự, không chạy song song nhiều browser. Lỗi một identity không chặn các identity còn lại.

## 2. Kiến trúc

| Thành phần | Vai trò |
|---|---|
| `scripts/clonefbig_client.py` | Gọi `POST https://clonefbig.com/api/buy_product` (multipart/form-data: `action=buyProduct`, `id=16`, `amount=1`, `coupon=`, `api_key`). Kiểm tra phản hồi, lưu nguyên JSON vào `.local/clonefbig/orders/`, không in token. |
| `scripts/ig/` | Thư viện tách bước: checkpoint/token store (`state`), parser token (`token`), GPM/CDP (`browser`), ba bước `buy`, `import_cookies`, `connect`, cùng `pipeline` và `report`. |
| `scripts/ig_*.py` | Tool gọi riêng `ig_buy`, `ig_import`, `ig_connect`, `ig_status` và runner `ig_run`. `scripts/instagram_connect.py` cũ là shim tương thích. |
| `tests/test_instagram_connect.py` | Kiểm thử offline: parser token, chọn cookie, mapping category, chuyển stage, chống mua lặp. Không gọi mạng. |
| SQLite `instagram_run` | Checkpoint theo identity, không chứa cookie/token. |
| `.local/instagram-tokens.json` | Kho token thật (đã git-ignore). Quyền hạn chế, không log. |
| `.local/evidence/ig/<id>/` | Ảnh chụp từng mốc làm bằng chứng, không chứa cookie. |

### Bảng `instagram_run`

```sql
CREATE TABLE instagram_run (
    identity_id INTEGER PRIMARY KEY REFERENCES identity(id),
    alias TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    handle TEXT,
    token_sha256 TEXT,           -- vân tay để đối soát, không phải token
    purchase_trans_id TEXT,
    stage TEXT NOT NULL,
    reason TEXT,                 -- lý do blocked, không chứa bí mật
    evidence_dir TEXT,
    updated_at INTEGER NOT NULL
);
```

### Trạng thái

| Stage | Nghĩa |
|---|---|
| `token_pending` | Đã gửi lệnh mua, chưa có phản hồi rõ ràng. Cấm mua lại cho tới khi đối soát. |
| `token_purchased` | Có token, đã lưu kho local, đã tách `@handle` từ trường đầu. |
| `cookie_imported` | Cookie đã ghi vào profile, chưa xác nhận đăng nhập. |
| `ig_logged_in` | instagram.com không còn màn đăng nhập, handle khớp token. |
| `connect_opened` | Tab OAuth Instagram mở từ nút Connect trong Collabs. |
| `ig_professional` | Đã qua bước chuyển professional và chọn category. |
| `oauth_allowed` | Đã bấm **Allow** ở màn hình cấp quyền. |
| `collabs_connected` | Collabs hiển thị **Connected** kèm đúng `@handle`. |
| `guidelines_done` | Đã bấm **Sounds good**. |
| `waitlist_ineligible` | Đã thấy màn hình `You don't meet the requirements, yet`. **Mốc hoàn tất giai đoạn 1.** |
| `blocked` | Dừng identity, `reason` ghi mã lỗi (`login_challenge`, `otp_required`, `category_missing`, `ui_changed`, `token_invalid`, `purchase_ambiguous`…). |

## 3. Luồng thực thi

### Bước A · Mua token

1. Kiểm tra `instagram_run`: đã có `token_purchased` trở lên thì bỏ qua, không mua lần hai.
2. Ghi `token_pending` trước khi gọi mạng (chống mua lặp khi tiến trình chết giữa chừng).
3. Gọi API, timeout 60 giây, không theo redirect. Phân loại phản hồi:
   - `status=success` và `data` có đúng số chuỗi: lưu ngay nguyên JSON + token vào kho local, tách handle, ghi `token_purchased`.
   - Lỗi mạng trước khi có phản hồi: giữ `token_pending`, dừng identity, đối soát thủ công. Không tự mua lại — tránh trả tiền hai lần.
   - `status=error`: ghi lý do đã lọc, giữ nguyên số dư, dừng identity.
4. Token không bao giờ vào chat, log, ảnh chụp hay tài liệu. Chỉ `sha256` và handle vào DB.

### Bước A2 · Kho token, token chưa gán và tái sử dụng

- Kho `.local/instagram-tokens.json` có `accounts` (token đang gán cho identity) và `retired` (token bị thay/thu hồi). `scripts/ig_inventory.py [--json]` in **không có giá trị token**: identity, handle, ngày mua, stage IG, stage Collabs, connected.
- **Token chưa gán** = identity có token trong `accounts` nhưng `instagram_run.stage` chưa tới `ig_logged_in`/`waitlist_ineligible`. Token này vẫn thuộc identity đó; có thể chạy lại `ig_run --max-repurchase 0` để dùng, hoặc chuyển sang identity khác nếu chắc token còn sống.
- **Chỉ chuyển token khi**: token chưa từng connected, handle chưa xuất hiện ở identity khác, target chưa có token, và đã kiểm tra token bằng một lần import thử. Chuyển bằng tay có kiểm soát: sửa `accounts` trong kho (đổi key), reset `instagram_run` của nguồn (`not_started`, xoá handle/token_ref/sha), đặt target `token_purchased` + handle + token_ref + sha, cập nhật CSV hai dòng. Không chuyển token đã `retired` vì lý do `token_invalid`/`account_suspended`.
- **Kết quả kiểm 02/12:** 31/33/32 giữ 8 token mua mới nhưng cả 8 đều không dùng được — token có `sessionid`/`ds_user_id` nhưng sau khi import, Instagram xoá `sessionid` và trả về login/“Continue as”. Đây là **nguồn token hỏng**, không phải lỗi profile. Không mua thêm từ cùng nguồn cho tới khi có lô token test sống.
- Không bao giờ tái dùng token của identity đã `waitlist_ineligible` cho account khác: Instagram handle đã gắn với Collab account và có thể bị coi là chiếm tài khoản.

### Bước B · Đăng nhập Instagram bằng cookie

1. Mở profile qua GPM (`/profiles/start/<id>`), gắn CDP. Giữ nguyên các tab đang có.
2. Tìm tab `instagram.com` sẵn có, nếu không thì mở tab mới `https://www.instagram.com/`.
3. Xoá cookie `instagram.com` cũ (chỉ domain này) để tránh trộn phiên.
4. Tách chuỗi token: các trường phân cách bằng `|`; trường cuối chứa cặp `name=value;` là cookie. Ghi từng cặp vào `https://www.instagram.com/` với hạn 1 năm, đúng hành vi extension **Get Cookie For FPlus** (bản chất là `chrome.cookies.set`).
5. Tải lại trang, xác nhận đã đăng nhập: không còn form login, có `ds_user_id`, vào được `/<handle>/`. Đối chiếu handle hiển thị với trường đầu của token.
6. Ghi `ig_logged_in` + ảnh bằng chứng.

Nếu Instagram chặn bằng captcha, mã email/SMS hoặc màn hình xác minh: ghi `blocked`, không thử mò.

### Bước C · Nối trong Collabs

Tab Collabs phải đang ở **Connect your social accounts** (checkpoint `waiting_social`). Không chạy lại onboarding.

1. Bấm **Connect** ở dòng Instagram. Tab Instagram mở ra.
2. Đi qua các màn hình theo thứ tự, nhận diện bằng tiêu đề/nút thay vì toạ độ:
   - `Change to professional profile?` → **Change**
   - `Which best describes you?` → chọn **Creator** → **Next**
   - Màn giới thiệu Creator → **Next**
   - `Select a category` → gõ từ khoá theo bảng dưới, chọn kết quả khớp → **Done**
   - `Switch to a professional profile?` → **Continue**
   - `Connect to Facebook` → **Not now**
   - `Your Instagram creator profile is ready` → **Done**
   - Màn cấp quyền `Shopify Collabs-IG is requesting access to` → bật quyền bắt buộc → **Allow**
3. Quay lại Collabs: chờ dòng Instagram hiện **Connected** và đúng `@handle`. Ghi `collabs_connected`.
4. Bấm **Next** → `Community guidelines` → **Sounds good**.
5. Chờ màn hình cuối. Nếu đúng `You don't meet the requirements, yet` → `waitlist_ineligible` (hoàn tất). Nếu là màn hình khác → `blocked` với lý do `unexpected_final_screen`.

### Bảng chọn category Instagram

Ưu tiên theo nhóm nội dung chính của identity trong `final_identity_list.csv`:

| Nhóm CSV | Category Instagram |
|---|---|
| Beauty | Health/beauty |
| Fashion | Shopping & retail |
| Food & Drink | Food & beverage → dự phòng Grocery Store |
| Technology | Computers & Internet → dự phòng Science/tech |
| Home & Living | Home & garden |

Cơ chế: gõ từ khoá vào ô Search, chọn đúng nhãn nếu xuất hiện; nếu không, thử nhãn dự phòng; nếu vẫn không, dừng với `category_missing` thay vì chọn bừa.

## 4. Lỗi và khôi phục

| Tình huống | Xử lý |
|---|---|
| Mua xong nhưng chưa lưu kịp | Token nằm trong JSON phản hồi đã ghi trước khi trả về; `token_pending` chặn mua lại. |
| Cookie import nhưng IG vẫn ở màn login | Chạy lại `import` một lần; nếu vẫn lỗi → `blocked:token_invalid`. |
| IG đổi UI / thiếu nút | Chụp ảnh, `blocked:ui_changed`, giữ tab cho người vận hành đối soát. |
| Collabs đã Connected nhưng chưa hết onboarding | Chạy lại `connect`, bỏ qua bước đã xong. |
| Profile bị đóng giữa chừng | Mở lại bằng GPM, chạy lại từ stage đã lưu. |
| Một identity lỗi trong `batch` | Ghi lỗi, sang identity kế; tổng kết cuối in bảng trạng thái. |

Nguyên tắc: không bấm lại thao tác đã gửi khi kết quả chưa rõ; không mua lại khi chưa đối soát; không nâng trạng thái khi chưa thấy bằng chứng trên UI.

## 5. Bảo mật

- Token là bí mật tương đương mật khẩu. Chỉ tồn tại trong `.local` (đã git-ignore) và bộ nhớ tiến trình.
- Log, ảnh chụp và tài liệu chỉ dùng handle, `sha256`, `trans_id`.
- Không mở rộng quyền GPM, không đưa Local API ra ngoài loopback.

## 6. Rủi ro đã biết

- Tài khoản mua sẵn có thể bị Instagram chặn đăng nhập lạ (challenge/OTP) — đây là điểm dừng hợp lệ, không tự vượt.
- Đổi category/professional có thể lệch thứ tự giữa các tài khoản; script nhận diện theo màn hình nên chịu được khác biệt thứ tự.
- Chi phí: 6 token cho `0002`–`0005` (mốc đầu); **11 token cho `0021`–`0030`** (0022 mua 2 vì token đầu `token_invalid`); 0 token cho 20/31–40 vì Clonefbig HTTP 402. Giá mỗi token chưa ghi trong order record.
- Việc dùng tài khoản mua sẵn phải tuân điều khoản Instagram/Shopify; rủi ro khoá tài khoản thuộc về vận hành.

## 7. Thứ tự thực thi (kế hoạch ban đầu 30/11 — đã chạy xong)

1. Chốt các quyết định còn mở (mục 8).
2. Viết `clonefbig_client.py` + parser + kiểm thử offline.
3. Mua thật 1 tài khoản cho `0002`, lưu ngay, xác nhận định dạng token.
4. `import` + xác nhận đăng nhập `0002`.
5. Chạy `connect` cho `0002` trên live, chụp bằng chứng từng màn hình.
6. Batch `0003`–`0005`.
7. Backfill `0001` từ `.local/instagram-observation-0001-2026-11-30.json`.
8. Cập nhật `status.md`, `operations.md`, `vela-checklist.md`, handoff.

## 8. Quyết định đã chốt (30/11/2026)

1. **Token**: lưu ở `.local/instagram-tokens.json` (đã git-ignore, quyền 600). `data/final_identity_list.csv` chỉ nhận thêm `instagram_handle` và `instagram_token_ref`; không chứa chuỗi bí mật.
2. **Nhập cookie**: ghi trực tiếp qua Playwright/CDP, tương đương từng lệnh `chrome.cookies.set` của extension; xoá cookie `instagram.com` cũ trước khi ghi.
3. **Category**: dùng bảng ánh xạ ở mục 3; không khớp thì dừng với `category_missing`.
4. **Lỗi/chi phí**: mỗi identity mua một lần; **từ 30/11 đổi thành mua lại tối đa 3 lần** (tổng 4 token/ID, `--max-repurchase 3`) khi token bị từ chối rõ ràng (`token_invalid`, `account_suspended`, `handle_mismatch`, `account_missing`, `login_challenge`). Lý do: tỷ lệ token chết ~15% và health gate cần tự thay trước Collabs. Quyết định gốc 30/11 là tối đa 2; challenge/OTP vẫn không tự vượt.

### Định dạng token thực tế

`<handle>|<password>|<2FA>|<cặp cookie>|<trống>|<chuỗi phụ>`. Parser lấy đoạn cuối có dấu `=` làm cookie, bỏ `useragent`/`_uafec`, giữ nguyên value chứa `=` (khác extension gốc vốn cắt tại dấu `=` đầu tiên).

### Ghi chú từ lần chạy live

- Collabs giữ tiến độ onboarding trong tab. Đóng tab là quay lại bước ngày sinh; script tự chạy lại onboarding từ CSV trước khi bấm Connect.
- Nút Connect điều hướng **cùng tab** sang Instagram, không mở popup. Sau Allow, Instagram quay lại chính tab đó.
- Instagram phủ một lớp SVG trong suốt lên trang nên click chuột thật bị timeout; script dùng `el.click()` ngay trong trang.
- Màn category hiện danh sách gợi ý trước; ô Search lọc rất chặt. Script thử danh sách chưa lọc trước, rồi mới gõ từ khoá đầu.
- Màn consent có hai biến thể: switch có nhãn "required" hoặc checkbox thường. Script xử lý cả hai rồi bấm Allow.
- Sau khi chọn category, Instagram mở hộp thoại "Switch to a professional profile?" đè lên màn category; script ưu tiên nhận diện hộp thoại này.

## 9. Kết quả chạy 30/11/2026

| Identity | Handle | Kết quả | Token đã mua |
|---|---|---|---|
| `0001` | `amitali53076` | `waitlist_ineligible` (làm tay trước đó, backfill) | không có trong kho local |
| `0002` | `zoey.wojciechowski` | `waitlist_ineligible` | 1 |
| `0003` | `rajib29105` | `waitlist_ineligible` | 2 |
| `0004` | `mirniapatidar72691` | `waitlist_ineligible` (Science & Tech) | 1 |
| `0005` | `sarayxpatidarpebx` | `waitlist_ineligible` (Home & Garden Store) | 2 |

Tổng 6 token cho 4 identity; hai token đầu của `0003` và `0005` bị Instagram từ chối và đã được thay trong giới hạn 2 lần mua lại. Bằng chứng từng mốc ở `.local/evidence/ig/<id>/`; checkpoint đọc bằng `python scripts/ig_status.py --identity N`.

Kết quả này chỉ xác nhận **đã tạo tài khoản Collab và nối Instagram**; chưa phải được duyệt chương trình. Bước tiếp theo là hồ sơ brand/merchant.
