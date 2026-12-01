# Handoff 01/12/2026 · Trạng thái và kế hoạch đóng 0001–0040

## Trạng thái

| Hạng mục | Giá trị |
|---|---|
| Shopify/Collabs `waiting_social` | **38/40**: `0001`–`0033`, `0036`–`0040` |
| Instagram `waitlist_ineligible` | **29/40**: `0001`–`0019`, `0021`–`0030` |
| Creator / application | **29** creator; **290** application: 3 approved, 286 submitted, 1 declined; 1 link |
| Quota | 0 cho 29 account; trượt khoảng 07/12 |
| Test | 152 bài xanh |

## Chặn

1. **Clonefbig hết số dư** (HTTP 402): cần nạp để mua 11 token cho `0020`, `0031`–`0040`.
2. **Proxy/GPM ~8–10 hard session**: dùng `profile_queue.py` + `sp_release.py`, mint session tuần tự; không reset profile/tạo profile mới.
3. `0034`/`0035` còn 405 trial; `0031` đã qua sau cooldown. `0020` đã restart thành công, đang chờ token.

## Kế hoạch A/B/C

- **A1**: nạp Clonefbig; mua 11 token theo lô 3–5.
- **A2**: `chain_run.py --identities 20,31-40 --stages instagram,apply --commit --workers 2`; xử lý 34/35 trước nếu cần.
- **A3**: nghiệm thu 40/40 `waiting_social`, 40/40 IG, 400 application, 0 mua trùng.
- **B**: 07/12 quota trượt; `ap_keepalive --due`, `ap_recycle`, 400 app/tuần.
- **C**: chỉ mở 50/ngày khi có thêm hard session + số dư; giữ N=2 onboarding, AP 3 worker sau đo, đặt scheduler.

## Lệnh kiểm tra

```powershell
python scripts/sp_status.py --identities 1-40 --json
python scripts/ap_status.py --json
python scripts/check_connections.py gpm
```

Chi tiết: [status](../docs/status.md), [báo cáo 01/12](../docs/reports/2026-12-01-system-status.md), [PLAN](../PLAN.md).