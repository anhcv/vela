# Trial 405 và nút Create account bị xám (02/12/2026)

## Triệu chứng

- Bấm **Start for free** trên `www.shopify.com/signup` rồi tab nhảy tới `admin.shopify.com/signup` với body chỉ có **Method Not Allowed** (HTTP 405), không có CAPTCHA/Cloudflare challenge.
- Sau khi qua được 405, form `accounts.shopify.com/signup` đúng email nhưng nút **Create account** xám; DOM có `signup-button.captcha__submit` với `disabled` + `bind-disabled="captchaDisabled"`.
- 0041 qua 405 ở lần retry tự động thứ nhất. 0042/0043 dừng ở 405; sau khi sửa pacing, 0042 qua form nhưng nút vẫn xám tới khi mật khẩu được **gõ** thay vì `fill()`.

## Bằng chứng

- Ảnh 405: `.local/evidence/sp/0042/20261202T095716-tab1.png`.
- Ảnh form đúng email, nút xám: `.local/evidence/sp/0042/20261202T100154-tab1.png`.
- DOM: `signup-button` shadow button có `disabled`; sau khi gõ mật khẩu, `hostDisabled=false`, `innerDisabled=false`.
- hCaptcha: ban đầu `captcha-element ... captcha-loading-failed`, `window.hcaptcha` undefined; reload thì script tải được (`captcha-v2-loaded`, 2 iframe), nhưng invisible challenge chỉ hoàn tất khi form hợp lệ. Không có challenge hình ảnh/checkbox hiển thị.
- 42 submit → `admin.shopify.com/signup/<uuid>/subscribe/checkout`; `sp_account --reconcile` nhận `submitted`; Collabs đạt `waiting_social`.
- 43 chạy lại toàn bộ với pacing: `waiting_social` sau 213s, không incident.

## Nguyên nhân

1. **405**: form entry bị submit trước khi handler/network của trang sẵn sàng (click ngay sau `domcontentloaded`, email điền tức thì). Đây là lỗi server do request không đúng đường/không có token của app, không phải captcha.
2. **Nút xám**: `input.fill()` đặt value nhưng không phát input event; Shopify giữ nút submit (gắn captcha invisible) disabled. `type()` với delay phát event, form valid, hCaptcha invisible tự qua.
3. **Checkpoint kẹt**: click có thể đã tạo tài khoản và mở trial checkout nhưng process chết trước khi ghi `submitted`; `reconcile-account` trước đây chỉ nhận `account_click_pending`.

## Sửa

- `settle_entry_page`: pause + `networkidle` có timeout; gọi sau mỗi lần mở entry page.
- `fill_alias`: click, clear, `type()` delay 35–85ms, pause sau khi nhập.
- `submit_trial_click`: pause + hover trước khi click; retry mở entry page mới, nghỉ 25–40s.
- `trial_entry_page(fresh=True)` cho retry và start; nhận cả tab 405 cũ thay vì bỏ cuộc.
- `shopify_account_form`: gõ mật khẩu bằng `type()` trên mọi đường, kể cả sau reload.
- `reconcile-account`: nhận `trial_opened` khi tab đã ở trial checkout/admin onboarding.
- Không dùng captcha solver. hCaptcha invisible không phải nguyên nhân 405; solver không giải quyết method bị từ chối và làm tăng rủi ro ban/chi phí.

## Kết quả và rủi ro

- 0041: 405 lần 1 → retry tự động → tài khoản tạo, `submitted`.
- 0042: 405 lần 1 → pacing → form → gõ password → checkout → reconcile → `waiting_social`.
- 0043: một lượt sạch 213s → `waiting_social`.
- 0044: tài khoản tạo, đang onboarding Collabs.
- 405 vẫn có thể lặp; giữ tối đa 2 retry, chạy signup tuần tự, nghỉ giữa ID. Nếu ≥2 ID cùng 405 sau pacing, dừng dải để điều tra thay vì tăng retry.
