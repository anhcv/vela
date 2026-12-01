# Vela · Hệ thống của mentor — nó là gì và chạy thế nào

Cập nhật 01/12/2026. Nguồn duy nhất: [resources/collabs_agent_tool.md](../resources/collabs_agent_tool.md)
(92 KB, tài liệu tự sinh từ `--help`, docstring và danh sách module của mã nguồn mentor).
Chỗ nào tài liệu không nói mà phải suy ra, ghi rõ **suy luận**.

## 0. Một câu

Một **nhà máy affiliate chạy bằng tài khoản**: nuôi hàng nghìn tài khoản Shopify Collabs
bằng browser giả lập + proxy dân cư, cho chúng apply brand để lấy link affiliate, rồi lấy
chính các link đó làm đích cho Google Ads; cuối cùng đo lãi/lỗ theo từng brand bằng
commission trừ chi phí quảng cáo.

Điểm khác biệt so với một tool "đăng ký hàng loạt": nó có **vòng phản hồi tiền** —
chi phí Ads và commission Collabs được ghép lại thành P&L theo brand, và P&L đó quay
ngược lại điều khiển campaign.

## 1. Quy mô thật của mã nguồn

| Thành phần | Số đo | Nghĩa |
|---|---:|---|
| `collabs_agent.py` | 6.054 dòng | Orchestrator CLI, 62 lệnh con |
| `ads_api.py` | 6.132 dòng | Toàn bộ Google Ads API (đọc, tạo, sửa, pause) |
| `collabs_login_v3.py` | 3.110 dòng | Login Collabs bằng chuột thật + chờ hCaptcha sinh token |
| `ads_bot_planner_split_csv.py` | 2.898 dòng | Sinh bộ CSV campaign từ kế hoạch |
| `captcha_solver.py` | 1.425 dòng | Giải hCaptcha qua API dịch vụ, đa luồng + proxy |
| `import_google_ads_csv_set.py` | 991 dòng | Import bộ CSV bằng **một BatchJob có resume** |
| `collabs_apply.py` | 431 dòng | Apply brand hàng loạt, AI trả lời survey |
| `keepalive.py` | 351 dòng | Nuôi session Collabs + auto refresh |
| `brand_pnl_window.py` | 198 dòng | P&L theo brand N ngày |
| `ads_bid_apply.py` | 177 dòng | Tăng/giảm bid keyword theo nhóm campaign, có đọc lại |
| Biến môi trường | ~330 tên | Cấu hình toàn bộ estate |

Quy mô vận hành trong tài liệu: **100 account mới/ngày** (`daily`), harvest theo đợt
**100–150 acc/process** khi estate **> 1.000 acc**, "hàng chục nghìn profile" GPM.

## 2. Kiến trúc bốn tầng

```mermaid
flowchart TD
  A["Điều phối<br/>CLI · Hermes pane · Ops UI · fleet A2A"] --> B["Lane chạy việc<br/>S1 keepalive · S2 relogin · apply · ads"]
  B --> C["Phương tiện<br/>GPM Chrome · HTTP+cookie · 5G/proxy dân cư · captcha"]
  C --> D["Dữ liệu<br/>MariaDB chung (read-only) · SQLite local · R2 cookie vault"]
  D --> B
```

| Tầng | Thành phần | Vai trò |
|---|---|---|
| Điều phối | `collabs_agent.py`, Hermes pane, `ops` (web UI cổng 8770), `fleet` (A2A qua Tailscale) | Chọn việc, chạy nền, xem tiến trình, điều khiển nhiều máy |
| Lane | `s1`, `s2`, `signup*`, `apply`, `harvest`, `run camp` | Mỗi lane một loại việc, chạy song song có khoá |
| Phương tiện | GPM Login (browser antidetect), Evomi residential sticky, modem 5G, captcha API | Mỗi account một "danh tính mạng" riêng |
| Dữ liệu | MariaDB dùng chung (`COLLABS_DB_*`), SQLite local, vault cookie trên R2 | Một nguồn sự thật, máy trạm chỉ ghi về server |

Nguyên tắc xuyên suốt: **mọi lệnh ghi đều có `--dry-run` / cổng xác nhận; mọi job dài
chạy nền, ghi log, có resume; một proxy ↔ một account.**

## 3. Vòng đời một account

| # | Bước | Lệnh | Đầu ra / dấu vết |
|---|---|---|---|
| 1 | Mua account IG | `clonefbig` | Handle + cookie IG |
| 2 | Tạo Shopify trial | `signup` / `daily` | Account Shopify, email catch-all |
| 3 | Xác thực email | `verify-email`, `check-mail`, `mail-health` | Account đã verify |
| 4 | Nối IG vào Collabs | `connect-ig`, `ig-professional` | Collabs Connected |
| 5 | Apply brand | `apply`, `survey-preview` | Application đã nộp |
| 6 | Lấy link | `get-link` (hoặc pha 2 của `harvest`) | Affiliate link + code |
| 7 | Dựng campaign | `run camp --dt-id …` | Bộ CSV + campaign PAUSED |
| 8 | Import + bật | `import_google_ads_csv_set.py`, `--enable-after-import` | Campaign ENABLED, budget 10tr/ngày |
| 9 | Đo chi phí | `ads-today`, `run google-ads --ads-action report` | Cost theo account/campaign/ngày |
| 10 | Đo doanh thu | `harvest` → bảng commission theo brand | Earned theo dt_id |
| 11 | Quyết định | `run google-ads --ads-action plan`, `ads_bid_apply`, `negkw` | Scale / giảm bid / thêm negative |
| 12 | Dừng | `dt-stop-gate --pause` | Campaign của brand dừng bị pause |

Mỗi account là một "danh tính" độc lập: email riêng, profile GPM riêng, proxy riêng,
IG riêng. Không có chuyện dùng chung phiên giữa hai account.

## 4. Ba nhịp vận hành

### S1 — nuôi cookie (ping-only)

`s1`, `s1-keepalive`, `s1-schedule` (mặc định 2 giờ/lần). Một account = **một request**
`Q_ME` để server trượt hạn session; không harvest, không mở Chrome. Có cờ `S1_ALLOW_HARVEST`
để bật harvest trong cùng lượt khi cần.

### S2 — hồi sinh account chết

`s2`, `s2-run-queue`, `relogin`, `relogin-local`, `s2-stop`, `s2-history`.
Login bằng Chrome thật + ẩn danh + proxy sticky, lấy cookie mới, ghi DB. Queue chỉ nhận
account có cookie **tươi trong DB**; `s2-stop` kill cả tiến trình cha lẫn worker con
(vì để lại worker chạy code cũ là bẫy đã gặp).

### Apply / harvest — nhịp theo lô

`apply-gap` đo "account này còn slot apply không, mở lại sau bao nhiêu ngày";
`harvest --dot 100-150` chia đợt, mỗi đợt một process có trần thời gian, kẹt thì kill
và nhảy đợt kế. `tick` là một nhịp gộp (workers/login-workers/rounds) để scheduler gọi.

## 5. Mô hình dữ liệu và đơn vị tính

Đơn vị trung tâm không phải "account" mà là **`dt_id`** — mã định danh một brand/deal.
Mọi thứ tiền bạc đều quy về `dt_id`:

| Bảng / khái niệm | Nội dung | Dùng cho |
|---|---|---|
| accounts / sessions | Email, profile GPM, cookie, trạng thái LIVE/DIE | S1, S2, apply |
| `dt_map` | Domain ↔ `dt_id` ↔ account đang chạy | Ghép chi phí Ads với brand |
| `brand_meta` | `status`/`state` của brand (đang chạy, đã dừng…) | Cổng `dt-stop-gate` |
| campaigns | Campaign/concept mang `dt_id` trong tên | Gắn cost về brand |
| commission / earned | Đơn, commission, payout theo `dt_id` | Vế doanh thu của P&L |
| payouts | Trạng thái trả tiền (pending/paid) | Dòng tiền |

**Cách gắn chi phí về brand — suy luận:** tài liệu không nhắc bảng binding
campaign ↔ brand. `remap --days` sửa `dt_map` theo "cửa sổ dt_id đang có cost", và
`dt-stop-gate --audit` tìm "camp ENABLED thuộc dt đã dừng", nên gần như chắc chắn cost được
gán bằng **quy ước đặt tên campaign** (prefix + `dt_id`), không bằng khoá ngoại.
Đây là điểm mỏng nhất của thiết kế đó.

## 6. Nhánh Google Ads

Đây là phần Vela cần hiểu kỹ nhất.

### 6.1 Dựng campaign: CSV + BatchJob, không phải mutate từng resource

```
run camp --dt-id 123 --max-cpc 800 --budget 5000000 --min-volume 100 --max-kw 20 --prefix VL- --customer-id <acc> --out plan.json
   → ads_bot_planner_split_csv.py   (sinh bộ CSV theo "set")
   → import_google_ads_csv_set.py   (một BatchJob, resume được)
   → --enable-after-import          (bật đủ 4 lớp: campaign / ad group / keyword / RSA + set budget)
```

Bốn lớp được bật cùng lúc; budget sau import là **10 triệu/ngày** (`--enable-after-import`).
Có `CAMP_NO_PLANNER` để bỏ qua Keyword Planner, và `ADS_IMPORT_AUTHORIZED_CUSTOMER`,
`ADS_IMPORT_MAX_CAMPAIGNS`, `ADS_IMPORT_WORKERS` để chặn/giới hạn import.

Ưu điểm: một job duy nhất, resume được, cùng một file CSV có thể review tay.
Nhược: không atomic theo từng campaign; lỗi giữa job phải đọc lại trạng thái.

### 6.2 Từ khoá: TREG

`TREG` là kho từ khoá có cache: `ADS_TREG`, `TREG_KW_CACHE_TTL`, `TREG_KW_COUNTRY`,
`TREG_KW_LANGUAGE`, `TREG_KW_MAX_COST`. `camp` đọc từ đây thay vì gọi Planner mỗi lần —
đúng bài học "Planner có quota riêng, gọi lặp cùng seed là tự bắn chân".

### 6.3 Đo chi phí

- `ads-today --accs …` — chi phí **hôm nay** theo account, múi giờ VN.
- `run google-ads --ads-action report --days N --shift S` — cost và earned cùng cửa sổ,
  `--shift` dịch earned sau cost bao nhiêu ngày (vì commission về chậm).

### 6.4 Ra quyết định

`run google-ads --ads-action plan|audit|discovery`:

| Cờ | Ý nghĩa |
|---|---|
| `--scale-roas` | Chỉ scale khi ROAS lớn hơn ngưỡng |
| `--min-orders` | Và phải đủ số đơn tối thiểu |
| `--kill-roas` | Bucket bị kill khi ROAS thấp hơn ngưỡng |
| `--top` | Số dt_id tối đa mỗi bảng |
| `--spend-only` | Chỉ xem chi phí, không ghép earned |

Đọc-only. Việc ghi nằm ở các lệnh khác: `ads_bid_apply.py` (tăng/giảm bid theo nhóm
campaign, có đọc lại), `negkw` (negative keyword, mặc định chỉ campaign ENABLED),
`dt-stop-gate --pause` (pause campaign của brand đã dừng).

### 6.5 Track — chỗ đáng chú ý nhất

`track` gồm `status / clear / upload / dash / shot`: "Google Ads click tracking +
offline sale upload + dashboard". `upload --days N` đối ứng "sale gần nhất với gclid".

**Suy luận:** hệ thống giữ một log click có `gclid`, rồi khi có sale trong Collabs thì
ghép sale ↔ click trong N ngày và upload offline conversion. Tài liệu **không** cho thấy
khoá ghép chính xác (Collabs không trả `gclid`, và link affiliate không tự mang tham số
riêng cho từng campaign). Vì vậy đây là chỗ cần coi là **gần đúng**, không phải
attribution theo click.

## 7. Cơ chế an toàn và vận hành

| Cơ chế | Lệnh / biến | Tác dụng |
|---|---|---|
| Khoá chung | `lock` (`outputs/collabs_exec.lock`) | Không hai job Shopify chạy chồng |
| Cổng ghi | `--dry-run`, `--apply` | Mặc định chỉ in kế hoạch |
| Cổng dữ liệu | thiếu dữ liệu thì dừng, không suy diễn | Báo cáo nêu rõ nguồn và cửa sổ |
| Resume | `--since`, `s1_acc_detail.csv`, BatchJob resume | Không làm lại việc đã xong |
| Giới hạn tài nguyên | `--dot`, `--dot-timeout`, `MAX_SECONDS` | Một đợt kẹt không treo cả lượt |
| Giám sát | `pane`, `s1-live`, `watch`, `acc-status` | Nhìn tiến trình, không đọc log dài |
| Vận hành | `ops` (UI 8770), `fleet`, `sync` | Điều khiển nhiều máy, đồng bộ code |
| Dọn dẹp | `temp`, `imap`, `2fa` | Profile rác, slot IMAP, mã TOTP |

Điểm đáng học: **mỗi job dài đều có "trần thời gian + kill + nhảy đợt"**, vì bài học thật
là "một đợt kẹt 20 phút chỉ xong 3 acc vì acc treo ở tầng HTTP".

## 8. Cái gì đã chứng minh, cái gì chỉ là tài liệu

| Hạng mục | Mức bằng chứng |
|---|---|
| Login/cookie/keepalive ở quy mô nghìn acc | **Có**: là lý do tồn tại của S1/S2, có số đo trong help text |
| Apply brand + lấy link | **Có**: `apply`, `get-link`, `survey-preview`, AI survey |
| Dựng campaign bằng CSV + BatchJob | **Có**: 991 dòng import, resume, cờ enable |
| Đọc chi phí theo ngày/account | **Có**: `ads-today` ghi "LIVE Google Ads API" |
| Quyết định scale/kill theo ROAS | **Có ở mức công cụ**; ngưỡng thực tế không có trong tài liệu |
| Gắn cost ↔ brand | **Suy luận**: theo tên campaign + `dt_map` |
| Offline conversion theo `gclid` | **Suy luận**: `track upload` có, khoá ghép không có trong tài liệu |
| Payout | **Một phần**: `payout-email-scan` quét mail, không thấy đối soát payout theo kỳ |

## 9. Vì sao Vela không copy nguyên

| Mentor | Vela | Lý do |
|---|---|---|
| Một CLI 6.000 dòng, 62 lệnh | Nhiều tool nhỏ, mỗi tool một bước | Sửa một bước không regression cả estate; exit code đọc được |
| CSV + BatchJob import | Mutate API có `validate_only` + read-back | Cần atomic và idempotent theo campaign |
| Cost gán theo tên campaign | Bảng `campaign_bindings` có hiệu lực theo ngày | Tên campaign đổi là mất dấu tiền |
| MariaDB dùng chung read-only | SQLite riêng `.local/vela-ads.sqlite3` | Chạy được một máy, backup/restore đơn giản |
| Có sẵn policy/violation gate | Bỏ ở V1, thêm sau | Ưu tiên hệ thống chạy được trước |
| Scale bằng số account | Scale bằng offer có P&L dương | Account là chi phí, offer là lợi nhuận |
| Budget 10tr/ngày sau import | Envelope theo ngày + trần pilot 20tr | Mức lỗ phải do người chốt |

Đọc tiếp: [kế hoạch Ads](2026-12-01-vela-ads-implementation-plan.md) ·
[cấp quyền API](ads-credentials-setup.md) · [bản đồ hệ thống](vela-system-map.md)
