# Review 50 profile · IG + application + chi phí + hệ thống

**Ngày:** 03/12/2026 · **Phạm vi:** identity `0001`–`0050`
**Trạng thái:** 50/50 Instagram connected · 50/50 creator đủ 10/10 application/tuần · 500 application

## 1. Ảnh chụp hiện tại

| Hạng mục | Kết quả |
|---|---|
| Instagram connected | **50/50** (`waitlist_ineligible` 40, `collabs_connected` 10) |
| Collabs `waiting_social` | **50/50** |
| Creator trong catalog | **50/50** |
| Application | **500**: 4 approved, 495 submitted, 1 declined |
| Creator đủ 10/10 | **50/50** — không còn ai thiếu quota |
| Brand approved | **4** — Zero Waste MVMT, Jeans4you.shop, Cross & Crown, arrlea |
| Brand có affiliate link | **1** — Jeans4you.shop (`creator 0015`) |
| Brand đã đánh dấu `left_collabs` | **81** unique brand (từ 82 partnership INACTIVE) |
| Profile optimization | **23/50** creator `ready`; 27 creator chưa chạy `ap_profile` |
| Token IG đã mua | **76** (49 account + 27 retired) |

## 2. “Inactive / Left Collabs” nghĩa là gì?

Đúng. Tab **Inactive** trong Collabs là các brand đã rời chương trình hoặc partnership đã đóng; dòng **“Left Collabs”** nghĩa là brand không còn hoạt động trong chương trình đó. Không nên dùng các brand này cho application mới.

Đã sửa hệ thống để tự động đánh dấu ngược lại:

- `src/vela/applystore.py`: thêm `mark_brand_closed(db, brand_id, reason)` → set `brands.survey_state='closed'`, `survey_reason='left_collabs'`.
- `scripts/ap/runner.py`: khi sync partnership thấy `partnershipState == 'INACTIVE'`, gọi `mark_brand_closed`.
- Đã backfill từ dữ liệu partnership hiện có: **81 brand** unique được đánh dấu `left_collabs`; `closed` tổng cộng **229 brand** (gồm cả brand đóng vì lý do khác).
- Từ nay `ap_run` sẽ bỏ qua các brand này vì `survey_state='closed'` nằm trong `TERMINAL_SURVEY_STATES`.

Kiểm tra:

```powershell
python scripts/ap_sync.py --all --json
python -m vela dashboard
# hoặc SQL đọc nhanh
python -c "import sqlite3; d=sqlite3.connect('.local/vela.sqlite3'); print(d.execute(\"select count(*) from brands where survey_reason='left_collabs'\").fetchone())"
```

## 3. Bao nhiêu brand approved và có link?

Hiện tại:

| Chỉ số | Số lượng | Lệnh |
|---|---:|---|
| Application approved | **4** | `python -m vela dashboard` |
| Partnership `JOINED`/`ACTIVE` | **4** | `python -m vela dashboard` |
| Có affiliate link | **1** | `python -m vela links` |
| Application đã nộp | **495** | `python -m vela dashboard` |
| Creator đủ 10/10 | **50** | `python -m vela creators` |

Chi tiết 4 approved:

| Creator | Brand | Link |
|---|---|---|
| `0001` | Zero Waste MVMT | chưa có |
| `0015` | Jeans4you.shop | `https://jeans4you.shop/VATHUD6740` |
| `0023` | Cross & Crown | chưa có |
| `0037` | arrlea | chưa có |

**Chỉ 1 brand đủ điều kiện bắt đầu quảng cáo ngay.** 3 brand còn lại đã approved nhưng chưa có affiliate link; cần chờ Collabs trả link hoặc kiểm tra lại offer.

Lệnh tổng hợp:

```powershell
python -m vela dashboard                 # JSON đầy đủ
python -m vela links                     # danh sách link sẵn cho Ads
python -m vela creators                  # sent/approved/link/quota từng creator
python -m vela partnerships creator-0015 --show-links
python scripts/ap_status.py              # trạng thái theo identity
```

## 4. Chi phí token IG

Đếm từ `.local/clonefbig/orders/*.json` và token store:

- **76 token** đã mua cho 50 profile.
- **18 token** sản phẩm `3591` (1.850 VND/token).
- **58 token** sản phẩm `16` (2.050 VND/token).
- Ước tính: `18 × 1.850 + 58 × 2.050 = **152.200 VND**` (khoảng **5,8 USD** theo tỷ giá ~26.000 VND/USD).

Đây là giá niêm yết trên Clonefbig tại thời điểm mua, chưa gồm phí chuyển đổi/khuyến mãi. Chi phí thực tế có thể thấp hơn nếu có coupon.

**Hiệu suất token:** 76 token cho 50 profile = **1,52 token/profile**; 27 token đã retire. Phần lớn lãng phí đến từ token chết/ngay sau import hoặc account bị suspended/email risk. Đây là chi phí lớn nhất cần tối ưu.

## 5. Sơ đồ hệ thống hiện tại

```mermaid
flowchart LR
    A[Identity CSV + SQLite] --> B[sp_run]
    B --> B1[Shopify trial]
    B1 --> B2[Create account]
    B2 --> B3[Verify email]
    B3 --> B4[Collabs onboarding]
    B4 --> C[sync-creators]
    C --> D[ig_run]
    D --> D1[Buy token 3591/16]
    D1 --> D2[Clear IG cookies + import]
    D2 --> D3[Collabs Connect / OAuth]
    D3 --> D4[Professional + category + consent]
    D4 --> E[ap_profile]
    E --> F[ap_run: survey → draft → submit 10]
    F --> G[ap_sync: partnership + link]
    G --> H[links → Ads]
    F --> I[(vela.sqlite3 catalog/apply)]
    D --> J[(vela-identities.sqlite3 IG/SP)]
    G --> K[brands closed left_collabs]
```

### Các lớp

| Lớp | Thành phần | Vai trò |
|---|---|---|
| Điều phối | `scripts/chain_run.py`, `sp_run.py`, `ig_run.py`, `ap_run.py` | Chạy dải, checkpoint, retry, incident |
| Nghiệp vụ Shopify/Collabs | `scripts/sp/`, `shopify_signup.py`, `collabs_onboarding.py` | Trial, account, email, onboarding |
| Nghiệp vụ Instagram | `scripts/ig/`, `ig_*.py` | Mua/import token, connect, reset |
| Nghiệp vụ apply | `scripts/ap/`, `applystore.py` | Survey, draft, submit, quota, sync |
| Runtime browser | GPM Login + Playwright + Evomi | Mỗi identity một profile/proxy |
| API | Collabs GraphQL/CSRF, Clonefbig, DeepSeek | Apply, token, soạn free text |
| State | 2 SQLite + `.local/instagram-tokens.json` | Checkpoint, catalog, token |
| Bằng chứng | `.local/incidents`, `.local/evidence`, `.local/logs` | Điều tra, không chứa secret |

## 6. Lệnh thực thi chính

| Việc | Lệnh |
|---|---|
| Chạy cả chuỗi | `python scripts/chain_run.py --identities N-M --json` |
| Onboarding Shopify/Collabs | `python scripts/sp_run.py --identities N-M --json` |
| Kiểm tra onboarding | `python scripts/sp_status.py --identities N-M` |
| Chẩn đoán tab/profile | `python scripts/sp_doctor.py --identity N --json` |
| Reconcile account | `python scripts/sp_account.py --identity N --reconcile --json` |
| Mở Collabs onboarding | `python scripts/sp_collabs.py --identity N --json` |
| Mua token | `python scripts/ig_buy.py --identity N` |
| Connect IG một ID | `python scripts/ig_connect.py --identity N --inspect` |
| Connect IG cả dải | `python scripts/ig_run.py --identities N-M --workers 2 --json` |
| Reset profile IG | `python scripts/ig_reset_profile.py --identities N --json` |
| Kiểm kê token | `python scripts/ig_inventory.py` |
| Chuẩn hoá profile | `python scripts/ap_profile.py --identities N-M --commit --json` |
| Nộp application | `python scripts/ap_run.py --identities N-M --workers 2 --commit --json` |
| Đồng bộ duyệt/link | `python scripts/ap_sync.py --all --json` |
| Xem link | `python -m vela links` |
| Dashboard | `python -m vela dashboard` |
| Giữ phiên | `python scripts/ap_keepalive.py --due` |
| Trạng thái apply | `python scripts/ap_status.py` |

## 7. Hệ thống đã sửa gì trong đợt 50 profile?

| Vấn đề | Sửa | Kết quả |
|---|---|---|
| Shopify 405 ở `/signup` | settle page, gõ email, hover/pause, entry mới, cooldown 25–40s | 41–50 vượt trial |
| Nút Create account disabled | `type()` thay `fill()` cho password | 42–43, 46, 48–50 tạo account |
| `account_pending` / kẹt checkpoint | `reconcile-account` nhận `trial_opened` + checkout | 47 xong |
| GPM `ProxyCheckFailed` | `skip_proxy_check=true`, `VELA_MAX_PROFILES=20` | 20/20 profile mở |
| IG session mất sau import | exact-row verifier, preserve stage, bỏ reload/about:blank, clear cookie nhanh | 48/50 rồi 32/33/38/39/40/42/45/47 tự động |
| Cookie cũ làm nhiễu | `clear_instagram_cookies` bằng `context.clear_cookies(domain=...)` | reset/import sạch, không treo CDP |
| Profile kẹt token chết | `ig_reset_profile.py` đóng tab, xoá cookie, retire token | 36/43/47 reset |
| Collabs onboarding lệch | `ensure_social` + `sp_collabs` + reconcile | 34/47 hoàn tất |
| Mua token ngoài ý muốn | `VELA_IG_PURCHASE_HOLD=1` | batch test không mua |
| Brand rời Collabs | `mark_brand_closed` + backfill | 81 brand `left_collabs` |
| Verifier false positive | `read_instagram_row` đọc đúng row, exact handle | 44 Settings live = `connected_match` |

## 8. Vấn đề thường gặp nhất

| Vấn đề | Tần suất | Trạng thái |
|---|---:|---|
| `token_invalid` / token chết sau import | 12 lần trong log IG | Đã có reset/mua thay; vẫn là chi phí chính |
| `collabs_onboarding_required` | 7 | Đã thêm `ensure_social`; vẫn cần khi tab mới |
| `unknown_screen` / UI Instagram đổi | 6 | Có evidence; cần cập nhật detection |
| `Error`/tunnel/proxy tạm thời | 6 | Retry; GPM skip check |
| `gpm_unavailable` | 18 (log SP cũ) | Đã xử lý bằng skip proxy check |
| `trial_unconfirmed` | 8 | Pacing/cooldown; còn chậm |
| `account_form_missing` | 6 | Reconcile hoặc restart |
| `collabs_state` | 4 | Mở lại tab/onboarding |
| `network` khi apply | 2 | Retry, session keepalive |
| 3 approved chưa có link | 3 | Chờ Collabs/offer |

## 9. Việc còn cần tối ưu

### P0 — chi phí token
- Ưu tiên product **3591** khi có stock; chỉ dùng product 16 khi 3591 hết.
- Validate token ngay sau mua (import thử) và retire sớm nếu `token_invalid`/`account_suspended`.
- Ghi `product_id` + `price` vào order metadata để tính chi phí chính xác, không phải suy từ số file.
- Dừng mua khi tỷ lệ sống <50% trong một lô; chuyển nguồn.

### P0 — chất lượng account IG
- 27 token retired; nhiều account bị email risk/phone/suspended. Cần lọc trước khi gán vào profile.
- Giữ quy tắc tối đa 3 lần/profile; không dùng lại token đã retire.

### P1 — onboarding Collabs
- Tự động reconcile `trial_opened`/`account_pending` trước khi chạy lại.
- `ensure_social` nên mở Collabs và advance onboarding trong cùng worker, tránh 6 lần `collabs_onboarding_required`.
- Thêm retry cho `collabs_state` khi tab trắng.

### P1 — profile optimization
- 27/50 creator chưa `ap_profile`; chạy một lần cho `0001`–`0050` (trừ 23 ready) để chuẩn hoá displayName/about/gender.
- Không chặn application, nhưng ảnh hưởng chất lượng hồ sơ brand.

### P1 — link/duyệt
- 3 approved chưa có link: kiểm tra offer/partnership, chạy `ap_sync` lại; nếu Collabs không trả link, đánh dấu chờ.
- 495 submitted cần theo dõi cohort; chạy `ap_sync` định kỳ và `ap_keepalive`.

### P2 — vận hành
- Lên lịch `ap_keepalive --due` mỗi 4–6h; quota trượt ~07/12.
- `chain_run` chưa có queue xuyên Ads/payout; hiện dừng ở apply.
- Dashboard/Telegram cảnh báo incident chưa tự động.
- GPM tunnel lỗi tạm thời: thêm retry 1 lần trước khi đánh dấu.
- Clonefbig 429: pace 25–60s; đã gặp, cần backoff.

## 10. Kết luận

- Mục tiêu 50 profile đã đạt: **50/50 IG**, **500 application**, **50/50 đủ 10/10**.
- Hệ thống đã từ 29 IG/290 application lên 50/500, với các fix quan trọng ở verifier, checkpoint, cookie clear, onboarding và brand sync.
- Nút thắt còn lại không phải số lượng mà là **chất lượng token** (76 token/50 profile), **profile optimization 27/50**, và **3 brand approved chưa có link**.
- Việc tiếp theo rẻ và hiệu quả nhất: chạy `ap_profile` cho 27 creator, `ap_sync --all` định kỳ, và theo dõi 495 submitted để chuyển thành approved/link.
