# Trạng thái hệ thống Vela · 01/12/2026

Báo cáo này đối chiếu yêu cầu tối ưu runtime 50/ngày, kết quả phiên song song (190 application mốc 30/11, nay 290) và trạng thái ba giai đoạn: **tạo Shopify/Collabs account → kết nối Instagram → apply brand tự động**.

## 1. Kết luận nhanh

- **38/40 tài khoản** đã hoàn tất onboarding Collabs tới `waiting_social`: `0001`–`0033`, `0036`–`0040`; còn `0034`/`0035` kẹt 405 trial.
- **29 tài khoản** đã kết nối Instagram: `0001`–`0019`, `0021`–`0030`; `0020`, `0031`–`0040` chờ token.
- Toàn hệ thống có **290 application**: 3 approved, 286 submitted, 1 declined, 1 affiliate link; **29 creator đủ 10/10** (190 cũ + 100 mới cho `0021`–`0030`).
- **`0020` đã cứu được**: restart an toàn bằng `sp_restart.py`, tạo lại Shopify account đúng email, onboarding Collabs tới `waiting_social`; chỉ còn thiếu IG.
- **`0021`–`0030`** đã nộp đủ **10/10 application/account** (100 app mới).
- **Chưa hoàn chỉnh 0001–0040** vì hai chặn ngoài code:
  1. **Clonefbig hết số dư** (HTTP 402) → không mua được token IG cho `0020`, `0032`–`0040`.
  2. **Proxy/GPM chỉ ~8–10 hard session đồng thời** → phải chạy hàng đợi, release profile đã xong, start tuần tự; đôi lúc vẫn chờ quota.
- `0031` vẫn kẹt **405 Method Not Allowed** ở trial; `0033`/`0034` mới tới `email_found`/`trial_click_pending`; `0035`–`0040` chưa cấp profile.

## 2. Đối chiếu việc đã giao

| Việc ban đầu | Kết quả | Trạng thái |
|---|---|---|
| Watchdog theo màn + phục hồi 2 bậc | 60s/màn, tab trắng 20s, tối đa 2 lần rồi `needs_human`; unknown_screen có ảnh + body text lọc | **Xong** |
| Nhận diện màn theo cấu trúc + nhãn UI↔CSV | host/path/role/heading; biến thể wording; `labels.py`; ghi nhãn thật vào evidence | **Xong** |
| Worker pool + khoá profile + focus | `--workers 1..3`, DB WAL, lease, focus mutex, stagger/jitter, metrics | **Xong** |
| Health gate + mua lại + metrics | kiểm session trước connect; tự thay token; metrics n/median/p90/lỗi/recovery/token | **Xong** |
| Đo N=1/N=2 trên dải chưa làm | `0021`–`0030`: 10/10 hoàn tất; N=2 max 4,05 phút/ID; 0 mua trùng | **Xong** |
| ≥90% ID không cần AI can thiệp | Chưa chứng minh trên lô sạch; lô 0031–0034 dừng vì proxy/token | **Chưa đạt** |
| 3 giai đoạn thành chuỗi, ít AI | `chain_run.py` + `profile_queue.py` + `sp_restart.py`; AI chỉ draft/incident | **Xong phần khung** |

## 3. Trạng thái theo dải identity

| Dải | Shopify/Collabs | Instagram | Apply |
|---|---|---|---|
| `0001`–`0019` | `waiting_social` | `waitlist_ineligible` | 10/10, 190 app |
| `0020` | `waiting_social` (restart 01/12) | chưa có token | 0 |
| `0021`–`0030` | `waiting_social` | `waitlist_ineligible` | đang nộp 10/account |
| `0031` | `waiting_social` | chưa có token | 0 |
| `0032` | `waiting_social` | chưa có token | 0 |
| `0033` | `waiting_social` | chưa có token | 0 |
| `0034`/`0035` | `trial_click_pending` (405) | — | 0 |
| `0036`–`0040` | `waiting_social` | chưa có token | 0 |

Apply: 190 app cũ + 100 app mới cho `0021`–`0030` = **290**; 11 account chưa có IG chưa thể sync creator/apply.

## 4. Thiết kế theo hướng chấp nhận giới hạn proxy

- `profile_queue.py`: ledger `.local/profile-slots.json`, tối đa **8 profile active**; trước khi start profile mới, `ensure_capacity` gọi `sp_release.release_one` để trả browser của ID đã xong.
- Mọi lần start đi qua `.local/locks/profile-start.lock`; không start song song nhiều profile mới. `ProxyCheckFailed` được xử lý bằng release + chờ 25–40s + thử lại (tối đa 3).
- `chain_run.py`: `sp_run` → `ig_run` → `vela sync-creators` → mint session Collabs **tuần tự** → `ap_run` (HTTP, 2 worker). Không gọi AI trong vòng lặp; AI chỉ draft free-text.
- `sp_restart.py`: chỉ reset checkpoint khi **không** có thư xác minh, tab Admin/trial checkout; giữ nguyên profile và email identity. Không thay identity, không tạo GPM profile mới.

## 5. Vì sao 0001–0040 chưa xong

1. **Token IG**: Clonefbig trả `HTTP 402 Insufficient balance` cho `0020`, `0032`. Cần nạp số dư trước khi mua 10 token cho `0020`, `0032`–`0040`.
2. **Proxy**: mở thêm profile trả `ProxyCheckFailed`; hàng đợi giúp nhưng không tạo thêm được hard session khi nhà cung cấp từ chối. RAM ~19,8 GB khi 20+ browser mở.
3. **`0034`/`0035`**: trial entry trả 405 lặp kể cả sau restart/cooldown; cần người kiểm tra hoặc chờ chính sách rate-limit của Shopify.
4. **Apply mới**: 10 creator mới đã đủ 10/10; thời gian chậm hơn 19 account cũ vì cache answer chưa ấm (khoảng 45 phút cho 100 app với 2 worker, gồm survey + draft).

## 6. Việc tiếp theo (theo thứ tự)

1. **Nạp Clonefbig** rồi mua 11 token IG cho `0020`, `0031`–`0040`.
2. Hoàn tất SP cho `0034`/`0035` (405 trial); 37/40 còn lại đã `waiting_social`.
3. Apply 10/account cho 11 account còn lại sau khi có IG (110 app) để đạt 40 account × 10 = 400.
4. Sau 07/12 quota trượt: recycle 7/14 và chạy vòng mới cho 40 account.
5. Giữ N=2; không tăng N=3 trước khi có thêm session và đo RAM.

Lệnh chuỗi:

```powershell
python scripts/chain_run.py --identities 21-30 --stages apply --commit --workers 2 --json
python scripts/chain_run.py --identities 20,32-40 --stages onboard,instagram --workers 1 --json
python scripts/chain_run.py --identities 20,32-40 --stages apply --commit --workers 2 --json
```

## 7. Rủi ro và khuyến nghị

- **Không nên mua token hàng loạt khi số dư chưa rõ**; mỗi token là tiền thật và token chết ~10–15%. Mua theo lô 3–5, chạy hết rồi mua tiếp.
- **`0031`** nên để người mở profile kiểm tra 405/CAPTCHA; tự động thêm chỉ lặp lại lỗi.
- **AP speed**: nếu cần 10 app/account nhanh, tăng số worker AP lên 3 (HTTP only) sau khi đo RAM/proxy; không tăng worker onboarding.
- **AI cost**: draft free-text mới cho 10 persona; theo dõi số lần gọi và cache trước khi mở 50 account/ngày.
- **Chưa có scheduler**: nên đặt `ap_keepalive --due` và `chain_run` theo lịch sau khi 40 account ổn định.


## 8. Kế hoạch triển khai A/B/C

| Giai đoạn | Việc | Điều kiện hoàn tất |
|---|---|---|
| A. Đóng 0001–0040 | Nạp Clonefbig, mua 11 token, IG cho 20/31–40, 34/35 405, apply 110 app | 40/40 `waiting_social`, 40/40 IG, 400 application |
| B. Vòng quota tuần | Keepalive 40 phiên, recycle 7/14, 400 app/tuần | 07/12 quota trượt; đo approve/link |
| C. Mở 50/ngày | Thêm hard session + số dư, N=2 onboarding, AP 3 worker, scheduler | RAM/proxy ổn định, không incident hệ thống |

Chi tiết và lệnh: [PLAN.md](../../PLAN.md). Nguyên tắc: không thay identity, không tạo profile mới, không reset profile; AI chỉ draft/incident.

## 9. Bằng chứng

- Identity/IG: `.local/vela-identities.sqlite3`; incident `.local/incidents/{sp,ig}/<id>.json`.
- Apply: `.local/vela.sqlite3`; log `.local/logs/ap/`; dashboard `reports/dashboard.html`.
- Runtime: `.local/logs/{sp,ig}/run-*.jsonl`, `metrics-*.json`; báo cáo [2026-11-30-optimization](../experiments/2026-11-30-optimization.md).
- Handoff: [runtime 50/ngày](../../handoffs/2026-11-30-runtime-50day.md).
