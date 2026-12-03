# Lỗi · trang tự đóng khi đo AOV (TargetClosedError)

**03/12/2026 · đã sửa, có test**

## Triệu chứng

`python scripts/ads_aov.py measure --offer offer-10582843 --identity 1` trả:

```
playwright._impl._errors.TargetClosedError: Page.evaluate: Target page, context or
browser has been closed
```

Thử identity 2: `Page.goto: Target page, context or browser has been closed`.

## Nguyên nhân: tranh profile, không phải trang web chặn

Không phải GPM đóng, không phải Shopify chặn. **Runtime đã dừng profile đó** trong
lúc trang đang đọc.

Cơ chế có sẵn trong repo:

- `sp_release.release_one` (sp_release.py:58) dừng profile khi cần chỗ:
  ```
  lease = ProfileLease(row["profile_id"]).acquire(timeout=0)   # bỏ qua nếu busy
  stop_profile(base, row["profile_id"])                        # /profiles/stop/{id}
  ```
- `profile_queue.ensure_capacity` gọi `release_one` mỗi lần mở browser mới — và
  **VelaSweep chạy mỗi 30 phút**, mỗi lượt mở 10 profile.
- Mọi worker khác đều giữ lease trước khi dùng browser: `session.py:370`,
  `pipeline.py:108`. Riêng `ads_aov.measure_through_browser` **không giữ lease**,
  nên nó dùng nhờ browser của identity 1, và lượt sweep kế tiếp thấy profile "đã
  xong" → dừng → trang chết.

Nói ngắn: đây là **xung đột với phiên khác đang hoạt động**, đúng như nghi ngờ —
nhưng nguyên nhân gốc là thiếu lease, không phải GPM trục trặc.

## Cách sửa

1. `ProfileLease(profile_id).acquire(timeout=60)` bao trọn thời gian đọc, release
   trong `finally` — release_one thấy lease busy thì bỏ qua profile đó.
2. `LockBusy` → ném `RuntimeError("profile_busy…")` để vòng retry chuyển sang
   identity kế tiếp thay vì chết.
3. `measure_with_retry` thử tối đa 3 identity, ghi lý do lần cuối vào `detail`.

## Xác minh

Đo lại **trong lúc sweep toàn bộ 100 identity đang chạy**:

| Lần | Identity | Kết quả |
|---|---|---|
| 1 | 4 | Ymipainting $1.145,6 (21.437 giá) |
| 2 | 5 | Ymipainting $1.145,6 — lặp lại đúng |

Trước khi sửa, cùng thao tác đó chết 2/2 lần.

## Bài học

**Bất kỳ code nào mở browser GPM đều phải giữ `ProfileLease`.** Không có ngoại lệ:
measurement, export, dashboard, tool một lần. Đã thêm test khoá hành vi này
(`test_ads_aov.LeaseTest`).
