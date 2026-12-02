# GPM profile tự đóng khi mở tay (03/12/2026)

## Triệu chứng

- Mở profile **50** rồi **49** trong GPM: cửa sổ hiện vài giây rồi tự tắt; có lần không hiện cửa sổ.
- GPM log ghi `Start profile error: ProxyCheckFailed`, sau đó là
  `Delete failed: D:\Vela\<profile>\Default\Cache | IO_SharingViolation_File, journal.baj`.
- Có lần cửa sổ mở được bằng API rồi tự tắt sau ~10 giây dù không thao tác.

## Bằng chứng

1. **Proxy sống.** Gọi thẳng HTTP proxy Evomi của hardsession 49 và 50 (không qua GPM):
   TCP OK; `api.ipify.org` trả `HTTP 200` (49 có một lần 403, 50 có một lần 301).
   Vậy `ProxyCheckFailed` không phải proxy chết.
2. **API start không skip:** `success=false, message=ProxyCheckFailed`, không có process
   chrome mới. **API start với `skip_proxy_check=true`:** cửa sổ hiện sau 641 ms,
   `remote_debugging_port=61064`.
3. **Cửa sổ mở bằng skip bị đóng sau 10,6 giây.** Đúng giây đó
   `.local/profile-slots.json` được ghi bởi `note_start` cho profile 47.
   `release_one` (gọi từ `ensure_capacity` của lần start 47) đã chọn identity 50:
   shopify `email_verify_pending`, collabs `waiting_social`, instagram
   `waitlist_ineligible` → đủ `release_ready`; profile mở tay không có lease nên bị stop.
4. **Sau khi sửa:** mở 49 bằng helper, chạy một lượt `release_one` đầy đủ → trả `[]`,
   cửa sổ 49 vẫn còn sau nhiều phút và qua thêm một lần start 47; GPM log không có
   `ProxyCheckFailed` mới.

## Nguyên nhân

1. **Proxy check trước start của GPM là false-negative** với Evomi hardsession.
   Nút "Mở" trong UI luôn chạy check này; API không có `skip_proxy_check` cũng vậy.
   Check fail thì GPM huỷ start; tuỳ đường đi, cửa sổ có thể đã kịp hiện rồi bị đóng,
   hoặc không hiện.
2. **Auto-release đóng browser mở tay.** `release_one` chỉ dựa vào stage và lease;
   profile mở tay không có lease/ledger nên bị coi là "đã xong" và bị stop khi slot đầy (8).
   Đây là lý do cửa sổ tự tắt sau vài giây khi batch đang chạy.
3. **Watchdog `Stuck at: Starting`** (handoff 28/11) là trường hợp không hiện cửa sổ:
   GPM không nhận được trạng thái browser trong hạn và tự kill. Cache delete lỗi
   `journal.baj` cho thấy Chrome cũ chưa nhả file; start/stop dồn dập làm tăng race này.

## Đã sửa

- `scripts/sp_release.py`: `release_one` chỉ stop profile có trong ledger
  `.local/profile-slots.json` (do runtime tự start). Profile GPM báo đã stop thì bỏ khỏi
  ledger để không chờ slot ảo. Có test offline.
- `scripts/gpm_open.py`: mở profile qua API với `skip_proxy_check=true`, bỏ profile khỏi
  ledger, không stop/reset. Dùng: `python scripts/gpm_open.py --identity 49`.
- Docs: operations, agent-runbook, status.

## Còn lại

- UI GPM vẫn chạy proxy check; muốn mở tay ổn định dùng helper. Nếu vẫn không hiện,
  chờ 15–30 giây cho Chrome cũ thoát hẳn rồi thử lại; không reset profile.
- Helper bỏ profile khỏi ledger, nên không dùng cho profile worker đang chạy (ví dụ 47).
