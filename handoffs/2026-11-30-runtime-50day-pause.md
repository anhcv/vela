# Tạm dừng 30/11/2026 21:40 · Runtime 50 account/ngày

Trạng thái: **đã dừng an toàn**. Không còn runner Python nào của phiên này; RAM sampler đã kill. GPM profile `0023` vẫn mở (đã start tay, chưa chạy signup). Không đụng `0020`.

## 1. Đã hoàn tất trong phiên

Bốn nhóm việc theo yêu cầu, code + test:

| Nhóm | Nội dung | Commit |
|---|---|---|
| 1 | Watchdog 60s/màn, tab trắng 20s, thang phục hồi 2 lần (dismiss → reclick → restart), `needs_human`, `unknown_screen` + evidence, bỏ reload tab OAuth, bỏ timeout 300s | `283b47e`, `48e4022` |
| 2 | Nhận diện màn theo host/path/role/heading; biến thể "professional profile/account", "creator profile/account is ready"; bảng nhãn UI↔CSV (`labels.py`); ghi nhãn thật đã chọn vào evidence; Shopify 405 theo cấu trúc | `283b47e`, `48e4022` |
| 3 | `--workers 1..3` cho `sp_run`/`ig_run`; DB riêng/WAL/busy_timeout/retry; lease profile; focus mutex chỉ khi challenge; stagger 15–30s, jitter 3–10s; mua token tuần tự; metrics n/median/p90/lỗi/recovery/token/focus | `f8c6f1d` |
| 4 | Health gate trước connect; tự retire + mua lại `token_invalid`, `account_suspended`, `handle_mismatch`, `account_missing`, `login_challenge` (tối đa 3); `purchase_ambiguous` giữ `token_pending`; metric token/ID | `f8c6f1d` |
| Phụ | `sp_release.py` trả browser ID đã xong để mở proxy session; runbook/operations cập nhật | `ad8d23d`, `d9607dd` |

Test: **143 bài xanh** (`python -m unittest discover -s tests`), gồm 35 bài mới ở `tests/test_runtime_optimization.py`.

## 2. Trạng thái live `0021`–`0030`

| ID | Shopify | Collabs | IG | Ghi chú |
|---|---|---|---|---|
| 0021 | `email_verify_pending` | `waiting_social` | `waitlist_ineligible` @karan0blevhny | Xong; 1 token; profile đã stop |
| 0022 | `email_verify_pending` | `waiting_social` | chưa chạy | SP xong 21:37; profile đang mở |
| 0023 | `ready_to_fill` | `not_started` | chưa | Profile đã start tay 21:38, **chưa chạy signup** |
| 0024 | `ready_to_fill` | `not_started` | chưa | Profile đã tạo; start lỗi `ProxyCheckFailed` |
| 0025 | `ready_to_fill` | `not_started` | chưa | Profile đã tạo; start lỗi `ProxyCheckFailed` |
| 0026–0030 | `ready_to_fill` | `not_started` | chưa | Chưa cấp profile |

Sự cố đã đóng trong phiên (0021): 405 trial → retry trong cùng lượt; Connect click không rời Collabs → JS click + chờ tab rời; tab background không nhận pointer click → dùng `el.click()`; consent switch "required" tắt → bật + chờ Allow enabled; "Connected" hiện trước nút Next → chờ Next 30s. Không mua token trùng; 0 `purchase_ambiguous`.

## 3. Chặn hiện tại: proxy hard session

- GPM trả `ProxyCheckFailed` khi start profile mới. Đã xác nhận **không phải lỗi code**: stop profile 0021 → start 0022 OK; stop 0001–0010 → start 0023 OK; start 0024/0025 ngay sau đó vẫn fail.
- Giả thuyết: nhà cung cấp proxy giới hạn **số hard session đồng thời và/hoặc tốc độ tạo session mới**; session cũ có TTL sau khi GPM stop. Cần đo thêm, không kết luận vội.
- Hệ quả cho 50/ngày: phải có nhịp tạo profile (throttle) + `sp_release` định kỳ, hoặc nâng hạn mức proxy. `sp_release` chỉ stop browser của ID đã xong cả Collabs `waiting_social` và IG `waitlist_ineligible`, không reset profile.

## 4. Việc tiếp theo khi resume (đúng thứ tự)

```powershell
Set-Location D:\Mara\projects\vela
$env:PYTHONPATH='src'; $env:PYTHONUTF8='1'

python scripts/check_connections.py gpm
python scripts/sp_status.py --identities 21-30 --json
python scripts/ig_status.py --identity 21 --json

# 1) Chạy 23 một mình (profile đã start). Nếu GPM lại ProxyCheckFailed: chờ 5 phút rồi thử lại.
python scripts/sp_run.py --identities 23 --json --seconds 90

# 2) Nếu 24/25 chưa start được: trả thêm browser ID đã xong (11–15), chờ vài phút, chạy từng ID.
python scripts/sp_release.py --identities 11-15 --json
python scripts/sp_run.py --identities 24 --json --seconds 90
python scripts/sp_run.py --identities 25 --json --seconds 90
python scripts/sp_run.py --identities 26 --json --seconds 90

# 3) IG cho 22–26 khi SP xong (22 trước, rồi 23–26)
python scripts/ig_run.py --identities 22-26 --workers 1 --json

# 4) N=2: trả thêm 16–19, rồi chạy 27–30
python scripts/sp_release.py --identities 16-19 --json
python scripts/sp_run.py --identities 27-30 --workers 2 --json --seconds 90
python scripts/ig_run.py --identities 27-30 --workers 2 --json
```

Sau đó ghi `docs/experiments/2026-11-30-optimization.md` (bảng N=1 vs N=2: thời gian/lô, thời gian/ID, lỗi theo reason, AI can thiệp, RAM đỉnh, focus waits) và cập nhật `docs/status.md`, `docs/vela-checklist.md`, handoff ngắn.

## 5. Số đo tạm thời

| Chỉ số | Giá trị |
|---|---|
| 0021 SP | 88,9s (lượt 2; lượt 1 dừng 405 sau 52,9s) |
| 0021 IG | 46,0s (import 11,9s; connect 34,1s); 1 token |
| 0022 SP | 20,7s (resume từ Collabs date step) |
| Token mua phiên này | **1** (0021); 0 mua trùng |
| RAM đỉnh sampler (python+chrome) | **3.898 MB** lúc ~20 browser mở |
| Batch N=1 22–26 | **chưa hoàn tất**: 22 xong; 23–25 chặn proxy; 26 chưa cấp profile |
| N=2 | **chưa chạy** |

Chưa đủ dữ liệu để tuyên bố nghiệm thu (≥90%, ≤5 phút/ID, 0 trùng). Không được coi bảng trên là kết quả cuối.

## 6. Cảnh báo khi resume

- **Có phiên khác đang sửa repo** (AP brand, `docs/status.md`, `docs/shopify-runtime.md`, `docs/vela-checklist.md`, handoff AP, `scripts/ap/*`, `src/vela/*`). Không dùng `git add -A`; chỉ add đúng file của runtime identity.
- `data/final_identity_list.csv` đang bị runtime ghi `instagram_handle/token_ref` cho 0021–0022 — thay đổi dữ liệu hợp lệ, chưa commit.
- Không chạy lại 0020; không đốt thời gian xác thực email Shopify.
- Tab của các profile đã `sp_release` sẽ mất khi mở lại; dữ liệu profile/cookie còn nguyên, không reset.
- Log/metrics: `.local/logs/sp/run-20261130T2137*.jsonl`, `.local/logs/ig/run-20261130T213057.jsonl`, `.local/logs/ram-20261130T213247.csv`; incident: `.local/incidents/sp/0022.json`, `0023.json`…; ảnh IG 0021: `.local/evidence/ig/0021/`.
