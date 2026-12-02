# Vela · Kế hoạch triển khai cuối cùng — Ads engine và các module còn thiếu (v2)

**01/12/2026 · bản 2, sau review của Ari** · thay thế bản 1 cùng tên

Nguồn: [nghiên cứu Ads](../handoffs/2026-12-01-google-ads-automation-engine-research.md) ·
[kế hoạch ban đầu](../handoffs/2026-12-01-vela-ads-implementation-plan.md) ·
[review của Ari](2026-12-01-vela-ads-implementation-plan-review.md) ·
[mentor system](mentor-system-overview.md) · code + SQLite đã kiểm 01/12/2026.

---

## 0. Thay đổi so với bản 1

| # | Bản 1 | Bản 2 | Nguồn |
|---|---|---|---|
| 1 | Bid cap 2.000 VND | **500 VND (sàn dải 500–800); trần cứng < 1.000 VND, chặn bằng code và test** | Anh chốt |
| 2 | Envelope tính bằng VND | Envelope theo **currency gốc của account** + FX + ngày hiệu lực + end date + tranche đầu | Ari §3 |
| 3 | Idempotency key ghi sau mutate | **Intent ghi trước mutate**, đối soát bằng marker khi restart | Ari §5 |
| 4 | Thiếu dòng = 0 | **Thiếu dòng = unknown**; cần một query hoàn tất để nói 0 | Ari §5 |
| 5 | Snapshot giảm ⇒ baseline mới | **Correction vs reset**; giữ correction có dấu và observation trùng | Ari §2 |
| 6 | Link đã lưu = link đang sống | 4 trạng thái: confirmed / retained / stale / failed-sync | Ari §2 |
| 7 | "Creator tổng hợp không có organic" | **Traffic-scope check**: clicks Ads vs link visits Collabs | Ari §4 + Vela |
| 8 | Alert ở P6 | Guard + heartbeat + thông báo + pause tay đã kiểm **trước P5 enable** | Ari §3 |
| 9 | Nghiệm thu "24h dưới 1tr" | Bộ drill: stale spend, account midnight, enable+pause đồng thời, kill sau restart, mất response | Ari §3 |
| 10 | `ap_run` trả 1 / `chain_run` thiếu cờ | **Sai**: `ap_run` trả 2 (line 308), `chain_run` có `--continue-on-error` (line 102) | Đã kiểm |
| 11 | `ap_keepalive --due` 2h | Không có cờ `--due`; mặc định due 6h; **JSON bị lẫn dòng progress** → phải chuẩn hoá | Đã kiểm |
| 12 | 10,5–11 ngày công | **13–14,5 ngày** | Delta của các mục trên |
| 13 | Không có approval record | `launch_approvals` (spend authority); terms chỉ là tham chiếu **không chặn** | Ari §1, sửa |

---

## 1. Tóm tắt

Vela xây **nhà máy offer**, không phải tool chạy Ads. Đơn vị vận hành là
**offer = một partnership có link**; mọi thứ tiền bạc quy về offer. Ads là kênh mua
traffic; commission là thước đo thật.

Ba câu hỏi của pilot, theo đúng thứ tự:

1. **Có mua được click liên quan ở mức giá đã duyệt không?** (bid < 1.000 VND)
2. **Commission ở mức offer có đủ bù chi phí khi dữ liệu đã chín không?**
3. **Tiền có về thật không?** (payout)

Mỗi câu có mốc riêng; không gộp thành "kết quả pilot".

**Trần bid là ràng buộc cứng.** Trong suốt pilot, max CPC < **1.000 VND**. Code từ chối
mọi blueprint/action vượt trần; không có đường tự nâng. Khi kết quả cho thấy cần nới,
Vela báo và dừng — Anh quyết.

---

## 2. Nguyên tắc thiết kế

Kế thừa 8 nguyên tắc của `sp_*`, `ig_*`, `ap_*`, thêm 2 nguyên tắc của bản 2:

1. **Mỗi bước một tool gọi riêng** — CLI, input, output, checkpoint, exit code riêng;
   chạy lại chỉ tiếp tục từ bước dở.
2. **Runner chỉ quyết định thứ tự** — không nhúng nghiệp vụ; chỉ đọc exit code.
3. **AI không nằm trong vòng lặp thành công** — chỉ `ads_creative draft` và đọc incident.
4. **Mặc định plan, ghi khi có `--commit`**; thao tác nguy hiểm cần thêm `--allow-live`.
5. **Exit 0 / 1 / 2** — 0 xong hoặc skip hợp lệ; 1 lỗi cấu hình/chương trình; 2 cần người.
6. **Incident một chỗ** — `.local/incidents/{ads,aff}/<scope>.json` với
   `step`, `reason`, `next_action`, `evidence_ref`, `at`, `attempts`.
7. **Bí mật chỉ ở `.env`/`.local`** — log chỉ chứa ID, tổng, host/path đã lọc.
8. **Test offline trước, chạy 1–2 đơn vị, rồi mới chạy dải.**
9. **Bất biến về tiền được kiểm bằng code, không bằng lời dặn.** Trần bid, trần ngày,
   trần tổng, "một campaign một link" đều là assertion + test, không phải quy ước.
10. **Không suy diễn khi thiếu dữ liệu.** Thiếu dòng khác với bằng 0; sync lỗi khác với
    "không còn link"; snapshot giảm khác với reset.

Bài học mentor đưa thành luật: một proxy ↔ một account → **một campaign ↔ một link ↔ một
offer**; job dài có trần thời gian và kill được; Planner có quota riêng nên phải cache;
earned về chậm hơn cost nên mọi báo cáo phải nêu cửa sổ; đọc trước ghi sau.

---

## 3. Điểm xuất phát (kiểm 01/12/2026)

| Hạng mục | Số liệu thật | Hệ quả |
|---|---|---|
| Test suite | **152 bài**, nhưng **1/4 lần chạy fail** `test_focus_mutex_serializes_bring_to_front` | Phải sửa ở P0 trước khi dùng làm cổng |
| Nguyên nhân flake | `FileMutex.acquire` kiểm deadline 50 ms **trước** khi gọi `on_wait`, `poll=0,5 s` | Đảo thứ tự + test tất định |
| `vela.sqlite3` | schema 7; 18.992 brand; 29 creator; 290 application; **275 partnership** | Ads dùng DB riêng |
| Partnership | **267 PENDING, 4 DRAFT, 3 JOINED, 1 REJECTED** | 3 offer khả dụng |
| Liên kết dữ liệu | **19 application** trỏ partnership_id không có trong bảng; **4 DRAFT** không application nào trỏ tới | Ghi rõ 2 con số; không dùng chữ "unmapped" |
| Link | **1**: `jeans4you.shop/VATHUD6740` (creator 0015), USD, hold 30d, commission 10% | Offer duy nhất chạy được |
| Chờ link | Zero Waste MVMT (CAD 30d), Cross & Crown (USD 45d) — JOINED, chưa link | `ap_sync` định kỳ |
| Ledger | 0 dòng | Không dùng cho Ads |
| Credentials | Rỗng | P0 chặn |
| `.local` | 111 file | Dọn ở việc bảo trì, không trộn vào Ads |
| Blockers ngoài | Clonefbig hết dư; 11 ID thiếu IG; proxy 8–10 slot | Ads không mở browser → không tranh slot |
---

## 4. Phân rã module

### 4.1 Kiến trúc

```mermaid
flowchart LR
  C["Collabs API<br/>cookie từ ap_keepalive"] --> H["aff_harvest"]
  X["Report/CSV<br/>merchant cấp"] --> H
  O["aff_offers"] --> H --> R["aff_reconcile"]
  L["aff_link"] --> O
  A["ads_account"] --> E["ads_econ"] --> K["ads_keywords"] --> B["ads_blueprint"] --> D["ads_deploy"] --> U["ads_launch"]
  M["ads_metrics"] --> RC["ads_reconcile"] --> DC["ads_decide"] --> AC["ads_actions"]
  G["ads_guard"] --> U
  R --> RC
  AC --> U
  A --> M
```

Ba tầng như ba giai đoạn trước: **tool nhỏ → runner theo domain → scheduler gọi runner**.

### 4.2 Affiliate Input (`aff_*`)

| Tool | Lệnh | Input | Output | Ghi chú |
|---|---|---|---|---|
| `aff_offers.py` | `export`, `list`, `show` | `vela.sqlite3` read-only | `offers`, `offer_versions`, `link_state` | 4 trạng thái link; không suy diễn |
| `aff_link.py` | `check`, `verify-destination` | URL affiliate | `link_observations` | Mặc định **không GET** URL tracking |
| `aff_harvest.py` | `run --account`, `--all`, `import --file`, `status` | Cookie hoặc file báo cáo | `aff_snapshots` (`capture_id`, `observation_state`, cửa sổ thu thập) | Hai đường vào, một hợp đồng; **paginator riêng, không dùng `ap/api.partnerships`** |
| `aff_reconcile.py` | `run --window` | Snapshots | `offer_periods` | Correction ≠ reset; **cash chỉ ở mức account** |

**Link không bị làm bẩn.** Mỗi GET vào link affiliate tạo một "link visit" trong Collabs.
`aff_link check` mặc định chỉ kiểm cú pháp, DNS, TLS và đích khai báo. Một lần mở link
thật (`verify-destination`) phải được ghi vào `link_observations`, đánh dấu `deliberate`,
và bị loại khỏi baseline nếu nguồn cho phép.

**Một đường báo cáo phải được chứng minh trước khi quét 29 account.** P1 chỉ đạt khi
cùng một nguồn được ingest hai lần, giữ đúng một observation hoàn chỉnh, và tái tạo được
số nguồn hiển thị. Đường chính là API creator (đang chạy thật cho `ap_sync`); đường dự
phòng là file báo cáo merchant cấp (`import --file`).

### 4.3 Google Ads (`ads_*`)

| # | Tool | Lệnh | Input | Output | Ghi chú |
|---|---|---|---|---|---|
| 0 | `ads_auth.py` | `login`, `check` | OAuth client | Refresh token vào `.env`, `ads_account` verify | Loopback flow, không copy tay |
| 1 | `ads_account.py` | `list`, `inspect`, `capability` | `.env` | currency, timezone, status, level | Phải query đúng child customer qua MCC |
| 2 | `ads_econ.py` | `evaluate --offer` | Offer terms + AOV | break-even CPC/CVR, trần bid hiệu lực | Trần cứng 1.000 VND |
| 3 | `ads_keywords.py` | `plan`, `import --csv`, `score` | Offer + CSV/Planner | `keyword_sets` | Ghi rõ nguồn/ngày/loại metric |
| 4 | `ads_blueprint.py` | `build`, `show` | Keyword set + econ | JSON + checksum | Từ chối bid ≥ 1.000 VND |
| 5 | `ads_creative.py` | `draft`, `review` | Facts | RSA JSON | AI tuỳ chọn; template trước |
| 6 | `ads_deploy.py` | `validate`, `stage`, `readback` | Blueprint | PAUSED + `deployment_intents` | Intent ghi **trước** mutate |
| 7 | `ads_launch.py` | `enable`, `pause` | Approval + envelope | Trạng thái đọc lại | `--commit --allow-live` |
| 8 | `ads_metrics.py` | `collect`, `status` | Customer + kỳ | `ads_cost_daily`, `report_coverage` | Thiếu dòng = unknown |
| 9 | `ads_reconcile.py` | `run`, `report` | Cost + offer_periods | `offer_performance` | Kèm traffic-scope |
| 10 | `ads_decide.py` | `evaluate` | Performance | Đề xuất | Proposal-only suốt pilot |
| 11 | `ads_actions.py` | `apply`, `list` | Đề xuất đã duyệt | Thay đổi + read-back | Không vượt trần bid |
| 12 | `ads_guard.py` | `check`, `run`, `stop` | Envelope + spend | `guard_events` | Vòng 5 phút |
| — | `ads_status.py` | `status` | ads DB + API | JSON | Như `sp_status` |
| — | `ads_run.py` | `run --stage` | Scope | exit code | Như `chain_run` |

### 4.4 Vận hành (`vela_*`)

| Tool | Việc |
|---|---|
| `vela_status.py` | Gộp sp/ig/ap/aff/ads + blocker + việc đến hạn |
| `vela_pnl.py` | P&L theo offer; earned/pending/settled/cash tách cột |
| `vela_dashboard.py` | HTML/JSON, `--serve` |
| `vela_alert.py` | Incident + guard event → Telegram |
| `vela_scheduler.py` | 2 task: `VelaGuard` (5 phút), `VelaDaily` (30 phút) |
| `vela_backup.py` | `create/verify/prune` |
| `vela_daily.py` | Chạy việc đến hạn theo watermark |

### 4.5 Giao ước chung

```json
{
  "tool": "ads_metrics",
  "run_id": "ads_metrics-20261201T150000-7f3a",
  "ok": 1, "total": 1, "skipped": 0,
  "scope": {"customer": "1234567890", "from": "2026-11-24", "to": "2026-12-01"},
  "results": [{"campaign": "VL-J4Y-US-SRCH-PROD-V01", "days": 7, "coverage": "complete"}],
  "checkpoint": {"watermark": "2026-12-01"},
  "log": ".local/logs/ads/metrics-20261201T150000.jsonl",
  "incident": null
}
```

**`--json` phải in đúng một object.** Các tool cũ (`ap_keepalive`) in dòng progress trước
JSON; P0 chuẩn hoá để scheduler đọc được.

---

## 5. Hợp đồng dữ liệu

DB riêng `.local/vela-ads.sqlite3` (WAL, một writer, backup `VACUUM INTO`). Đọc
`vela.sqlite3` read-only qua connection riêng.

| Bảng | Khoá / trường chính | Quy tắc |
|---|---|---|
| `offers` | `offer_id`, `partnership_id`, `creator_id`, `brand_id`, `status` | Một dòng một partnership |
| `offer_versions` | `offer_version_id`, `offer_id`, `link`, `link_state`, `link_observed_at`, `currency`, `holding_days`, `commission_json`, `checksum`, `effective_from` | Bất biến; link đổi ⇒ version mới |
| `link_observations` | `offer_id`, `observed_at`, `state` (confirmed/retained/stale/failed-sync), `deliberate`, `http_status`, `final_host` | GET thật phải `deliberate=1` |
| `launch_approvals` | `offer_version_id`, `customer_id`, `environment`, `market`, `language`, `destination_url`, `daily_cap_native`, `bid_cap_native`, `total_cap_vnd`, `start_date`, `end_date`, `approved_by`, `approved_at`, `expires_at`, `terms_ref` | `terms_ref` **không chặn**; đổi destination/market/version/cap ⇒ approval mới |
| `campaign_bindings` | `customer_id`, `campaign_id`, `offer_version_id`, `experiment`, `effective_from/to` | Unique: một campaign active ↔ một offer_version; đổi binding vào mốc ngày account |
| `deployment_intents` | `intent_key` = sha256(customer+env+experiment+checksum), `request_id`, `state`, `created_at`, `resolved_at` | Ghi **trước** mutate; state: pending/committed/unknown/abandoned |
| `ads_cost_daily` | `customer_id`, `campaign_id`, `date`, `currency`, `impressions`, `clicks`, `cost_micros` | PK 3 cột; upsert |
| `report_coverage` | `customer_id`, `campaign_id`, `date`, `state` (complete/partial/missing/failed), `query_id` | **Thiếu dòng + coverage complete = 0**; còn lại là unknown |
| `aff_snapshots` | `account_id`, `partnership_id`, **`capture_id`**, `observed_at` (giờ client), `source_cutoff` (nguồn cấp, có thể rỗng), `collection_start/end`, `orders`, `link_visits`, `commission_amount`, `currency`, `observation_state`, `raw_json`, `checksum` | Khoá duy nhất theo `capture_id`; replay dùng lại id+timestamp gốc; **cửa sổ ngày không phải khoá** |
| `offer_periods` | `offer_id`, `start`, `end`, `orders_delta`, `commission_delta`, `corrections`, `resets`, `coverage`, `method` | Delta hai snapshot cùng định nghĩa; **không có cột cash** — payout ở mức account |
| `payouts` | `payout_id`, `amount`, `currency`, `status`, `paid_at` | Dòng tiền tách khỏi commission |
| `offer_performance` | `offer_id`, `period`, `spend_vnd`, `clicks`, `orders`, `earned`, `pending`, `settled`, `cash`, `coverage`, `maturity`, `traffic_scope` | Đơn vị báo cáo duy nhất |
| `keyword_sets` | `offer_id`, `market`, `source`, `metric_type`, `payload_json`, `checksum`, `fetched_at` | Cache theo fingerprint |
| `blueprints` | `blueprint_id`, `offer_id`, `version`, `payload_json`, `checksum` | Bất biến sau stage |
| `deployments` | `intent_key`, `customer_id`, `campaign_id`, `resource_names_json`, `state` | staged → enabled → paused → archived |
| `campaign_state` | `campaign_id`, `status`, `budget_micros`, `bid_micros`, `start_date`, `end_date`, `checked_at` | Ảnh chụp từ API |
| `actions` | `idempotency_key`, `kind`, `target`, `input_ref`, `before_json`, `after_json`, `status`, `expires_at`, `verified_at` | Key gồm **thứ tự** (A→B sau B→A không bị chặn) |
| `envelopes` | `daily_cap_native`, `currency`, `fx_rate`, `fx_as_of`, `total_cap_vnd`, `tolerated_loss_vnd`, `effective_from/to` | Guard đọc bản còn hiệu lực |
| `guard_events` | `at`, `kind`, `spend_native`, `spend_vnd`, `cap`, `action`, `verified`, `reason` | Pause không verify được ⇒ `verified=0`, chặn enable |
| `fx_rates` | `base`, `quote`, `rate`, `source`, `as_of` | Thủ công, có ngày |
| `runs` | `tool`, `scope`, `exit`, `summary_json`, `started_at`, `finished_at` | Một dòng mỗi lần chạy; `exit` NULL khi chưa xong |
| `report_watermarks` | `tool`, `scope`, `report_type`, `last_complete_date`, `last_attempt_at`, `state` | Mốc đọc thành công gần nhất; state bị CHECK |

**Quy tắc tiền.** Giữ micros và minor units gốc; quy VND ở tầng báo cáo bằng `fx_rates`.
Envelope khai bằng currency account; VND chỉ là giá trị dẫn xuất kèm ngày và nguồn FX.

**Quy tắc zero.** Google bỏ các dòng toàn 0 khỏi báo cáo theo ngày. Vì vậy "0" chỉ được
kết luận khi có một query **hoàn tất** phủ đúng campaign và ngày đó.
---

## 6. Vòng đời campaign và nhịp chạy

### 6.1 Trạng thái

```
draft → blueprint → validated → staged(PAUSED) → approved → enabled
                                                   ↘ paused ↙
enabled → killed → archived
```

- `staged` chỉ đạt được qua `ads_deploy` (luôn PAUSED, luôn `validate_only` trước).
- `approved` cần một dòng `launch_approvals` còn hiệu lực và một envelope còn hiệu lực.
- `paused` do guard đặt phải có `guard_events.reason`; muốn `enabled` lại cần approval mới.
- Sau restore backup, guard ở trạng thái **disarmed** cho tới khi đối soát xong trạng thái live.

### 6.2 Pilot trả lời hai câu, theo thứ tự

| Mốc | Câu hỏi | Dữ liệu | Quyết định |
|---|---|---|---|
| G1 — 5–7 ngày | Có mua được click liên quan ở bid đã duyệt? | Impressions, clicks, CPC thực, search terms, first-page bid share | Nếu gần 0 ⇒ **dừng, báo Anh**, không tự nâng bid |
| G2 — 14 ngày | Traffic có đúng intent không? | Search terms, negatives, CTR, CPC | Chỉnh keyword/negative trong trần bid |
| G3 — ngày 30+ | Commission có chín và đủ bù chi phí? | `offer_periods`: pending → settled | Giữ / giảm / dừng |
| G4 — payout đầu | Tiền có về? | `payouts` | Xác nhận dòng tiền |

Không có mốc nào được gộp. "Pilot có lãi" không phải một mốc.

### 6.3 Nhịp chạy

```powershell
python scripts/vela_daily.py --due --json
```

| Nhịp | Việc | Tool | Ghi chú |
|---|---|---|---|
| 5 phút | Guard: spend, kill switch, link/offer, API health | `ads_guard run` | Task riêng, chạy trước mọi enable |
| 30 phút | Metrics (batch theo customer) | `ads_metrics collect --due` | Ghi `report_coverage` |
| 2 giờ | Giữ phiên Collabs | `ap_keepalive` (due mặc định 6h) | Không có cờ `--due` |
| 6 giờ | Harvest analytics + payout | `aff_harvest run --due` | 401 ⇒ incident, không retry mù |
| 1 ngày | Đối soát + P&L | `aff_reconcile`, `ads_reconcile` | |
| 1 ngày | Đề xuất tối ưu (không ghi) | `ads_decide evaluate` | Proposal-only |
| 1 tuần | Backup + restore drill | `vela_backup` | Guard disarmed sau restore |

**`ap_run --commit` không nằm trong lịch tự động.** Theo `AGENTS.md`, nộp hồ sơ là hành động
thật và phải đọc plan trước. Scheduler chỉ báo việc đến hạn; nộp vẫn do người chạy.

Hai task Scheduler: `VelaGuard` (5 phút) và `VelaDaily` (30 phút).

---

## 7. Đối chiếu mentor

| # | Mentor | Đánh giá | Vela v2 |
|---|---|---|---|
| 1 | `dt_id` là đơn vị P&L | Hay | `offer_version_id` là đơn vị P&L |
| 2 | Keepalive 1 request/acc | Hay | Giữ; Ads không cần browser |
| 3 | Chunk + trần thời gian + kill | Hay | `--max-seconds` cho harvest/metrics |
| 4 | Dry-run toàn bộ | Hay | `--commit` + `--allow-live` |
| 5 | Resume theo watermark | Hay | `report_watermarks` + `runs` |
| 6 | Cost/earned cùng cửa sổ, `--shift` | Hay | Giữ, nhưng nhãn rõ là so sánh hai cửa sổ |
| 7 | ROAS + min orders trước scale | Hay | `ads_decide` có ngưỡng + cooldown |
| 8 | Cache keyword (TREG) | Hay | `keyword_sets` theo fingerprint |
| 9 | Stop-gate brand chết | Hay | Link `stale` hoặc offer inactive ⇒ guard pause |
| 10 | Khoá chống chạy chồng | Hay | Lease theo campaign + `runs` |
| 11 | CLI 6.000 dòng | Dở | 13 tool nhỏ |
| 12 | CSV + BatchJob import | Dở cho Vela | Mutate atomic + `validate_only` + read-back |
| 13 | Cost theo tên campaign | Dở | `campaign_bindings` theo ngày |
| 14 | Budget 10tr/ngày khi enable | Dở | Envelope + trần 1tr/ngày + tranche |
| 15 | MariaDB dùng chung | Không hợp | SQLite riêng + restore drill |
| 16 | Policy/violation gate | Bỏ ở V1 | Chỉ chặn lỗi kỹ thuật |
| 17 | Offline conversion `gclid` | Chưa đủ bằng chứng | Không làm V1; đo ở affiliate |
| 18 | Scale bằng số account | Không tối ưu | Scale bằng offer có P&L dương |

**Bản 2 học thêm từ mentor:** tách "campaign có tiêu tiền" khỏi "offer còn sống" — mentor
làm bằng `dt-stop-gate` + `--audit` đọc lại campaign ENABLED. Vela làm bằng guard đọc
`link_state` và `campaign_state` mỗi 5 phút, có `--audit` tương đương.

---

## 8. Tối ưu toàn hệ thống

### 8.1 Sửa lỗi (đã kiểm, khác bản 1)

| # | Vấn đề thật | Sửa | Ghi chú |
|---|---|---|---|
| 1 | `test_focus_mutex_serializes_bring_to_front` fail 1/4 lần | Gọi `on_wait` **trước** khi kiểm deadline trong `FileMutex.acquire`; thêm test tất định | P0, chặn mọi cổng test |
| 2 | `ap_keepalive --json` in dòng progress trước JSON | Gom progress vào `stderr` hoặc chỉ in khi không `--json` | P0 |
| 3 | 19 application trỏ partnership không tồn tại | Chạy lại `ap_sync`; nếu vẫn thiếu, liệt kê là dữ liệu lịch sử | P1 |
| 4 | 4 partnership DRAFT không application nào trỏ | Ghi rõ trong status; không tính vào offer | P1 |
| 5 | `ap_run` bị cho là trả 1 | **Không sửa**: đã trả 2 khi blocked (line 308) | Sửa tài liệu, không sửa code |
| 6 | `chain_run` bị cho là thiếu cờ | **Không sửa**: `--continue-on-error` đã có | Sửa tài liệu |
| 7 | Ledger 0 dòng không dùng | Không đưa vào đường Ads | Tránh đếm trùng |
| 8 | 111 file rác `.local` | Việc bảo trì riêng, có inventory caller | Không trộn vào Ads |
| 9 | `draft_application.py` được tài liệu tham chiếu | Giữ; chỉ xoá sau khi rà `operations.md` | Sửa lại so với bản 1 |
| 10 | Trần bid dễ bị vượt do cấu hình | Assertion + test ở `ads_blueprint` và `ads_actions` | Bất biến cứng |

### 8.2 Tối ưu vận hành

| # | Việc | Lợi |
|---|---|---|
| 1 | Ads không mở browser | Không tranh 8–10 slot proxy |
| 2 | Harvest dùng lại cookie keepalive | 29 account ≈ 29 request/6h |
| 3 | GAQL batch theo customer | ~40 op/ngày thay vì ~300 |
| 4 | Cache keyword/blueprint theo checksum | Không gọi lại API |
| 5 | Guard cache spend 60 giây | Giữ dưới 2.880 op/ngày của Explorer |
| 6 | Watermark + coverage | Retry không nhân đôi, không đoán 0 |
| 7 | Envelope là dữ liệu, không phải hằng số | Đổi trần không sửa code |
| 8 | `--json` đúng một object | Scheduler đọc được mọi tool |

### 8.3 Không xây (giữ nguyên phạm vi)

Không conversion upload, Data Manager, PMax, Shopping, đa thị trường, PostgreSQL/queue,
`offer_permissions`, terms evidence, brand-bidding gate, destination policy gate.
---

## 9. Pilot: cấu hình

### 9.1 Offer

| Trường | Giá trị |
|---|---|
| Offer | `jeans4you.shop` · partnership `10553191` · creator `0015` |
| Link | `https://jeans4you.shop/VATHUD6740` |
| Currency / hold | USD / 30 ngày |
| Commission | 10% (một rule PERCENTAGE) |
| AOV | **chưa có số thật** — ghi `estimated`, cập nhật sau đơn đầu |
| Link state | `confirmed` tại thời điểm export; guard đòi xác nhận mới mỗi 24h |

### 9.2 Trần bid — ràng buộc cứng

**Max CPC = 500 VND — sàn của dải đã duyệt (500–800).** Không blueprint, không action nào
được vượt **1.000 VND** trong pilot. `ads_blueprint` và `ads_actions` từ chối bằng exception
+ test; không có cờ override. Quy tắc chọn bid: **luôn lấy biên dưới** của dải hợp lệ,
không dùng suggested bid ở giữa dải.

Hệ quả kinh tế ở bid này (commission/đơn 178.500 VND):

| CVR | Commission/click | ROAS ở CPC 500 | Đọc |
|---:|---:|---:|---|
| 0,20% | 357 VND | 0,71× | Lỗ |
| **0,28%** | **500 VND** | **1,00×** | **Hoà vốn** |
| 0,40% | 714 VND | 1,43× | Lãi |
| 0,60% | 1.071 VND | 2,14× | Lãi mạnh |

Nghĩa là: **ở 500 VND, rủi ro không nằm ở biên lợi nhuận mà ở chỗ có mua được hiển thị
hay không.** Với CPC thị trường Mỹ (0,3–1,5 USD), 500 VND (~0,02 USD) gần như chắc chắn
không thắng auction phổ thông. Đó là câu trả lời hợp lệ của G1, không phải lý do nâng bid.

### 9.3 Envelope và tranche

| Hạng mục | Giá trị | Ghi chú |
|---|---|---|
| Customer | **2600015713** · `VELA-US-CLOTHING-01` | Dưới MCC `2666152335`; currency **VND**, timezone **America/New_York** |
| Currency account | **VND** | Envelope khai trực tiếp bằng VND; không còn FX ở phía chi phí |
| Daily cap | **1.000.000 VND** | Trần ngày |
| Campaign budget | **450.000 VND/ngày** | 2× = 900.000 < trần ngày, chừa 100k đệm |
| Guard pause | spend ngày ≥ **800.000 VND** (~80% trần) | Sớm hơn ngưỡng nguy hiểm |
| Total cap | **20.000.000 VND** | Trần pilot |
| Tolerated loss | 20.000.000 VND | Tách khỏi total |
| Tranche 1 | **7 ngày**: `end_date = enable + 6` (end inclusive) | `+7` là 8 ngày tính tiền; trần tranche 7×900k = **6.300.000 VND** |
| Campaign end date | bắt buộc, không để rỗng | Google tính cả ngày đầu/cuối |
| Cảnh báo | budget giảm trong ngày **không** phải phanh | Google dùng budget cao nhất trong ngày |

### 9.4 Campaign

| Hạng mục | Giá trị |
|---|---|
| Customer | `2600015713` · `VELA-US-CLOTHING-01` (VND, America/New_York) |
| Market / ngôn ngữ | **Mỹ / English** (đã chốt: ads, offer, audience đều US) |
| Cấu trúc | 1 Search, 3 ad group (product / category / long-tail) |
| Keyword | 40–60 exact + phrase, 0 broad |
| Network | Search only; Partners off; Display off |
| Bidding | Manual CPC, cap 500 VND |
| RSA | 2/ad group, 8 headline + 3 description |
| Khởi tạo | PAUSED → enable sau khi đọc lại |

### 9.5 Nhánh không có hiển thị

Nếu sau 5 ngày: impressions < 200/ngày **hoặc** clicks < 10/ngày:

1. Guard giữ nguyên; không tăng bid.
2. `ads_status` ghi `no_delivery`; `vela_alert` báo.
3. Đề xuất (không tự làm): đổi market nếu brand ship được, hoặc thu hẹp keyword.
4. Chờ Anh quyết. Không có đường tự động nâng trần.

---

## 10. Lộ trình và nghiệm thu

| Phase | Nội dung | Ngày | Nghiệm thu |
|---|---|---:|---|
| **P0** | `ads_auth`, `ads_account`, REST client, schema ads DB, fixture, sửa flaky test, chuẩn hoá `--json` keepalive | 1 | Refresh token tự động dưới đúng user Windows của Task Scheduler; query **đúng child customer** qua MCC trả currency/timezone/level; pin `v26` + ngày review; **152 test xanh 5/5 lần chạy** |
| **P1** | `aff_offers`, `aff_link`, `aff_harvest` (API + `import --file`), `aff_reconcile` | 3 | **Một** nguồn báo cáo có scope/ngày/currency được chứng minh và replay được. Chuỗi nghiệm thu bắt buộc (một account, một partnership, bốn capture trong ngày): 09:00 complete = 100; 12:00 trang 1 = 900, còn trang nhưng **mất cursor** (partial); retry complete = 120; 17:00 complete = 110; replay đúng capture 120 hai lần. Kỳ vọng: partial **không** đẩy watermark; chuỗi complete 100 → 120 → 110; đúng một bản copy của capture replay; delta +20 và −10. Kèm: 4 trạng thái link; 275 partnership / 3 JOINED / 1 link / 2 chờ link / 19 app thiếu partnership / 4 DRAFT |
| **P2** | `ads_econ`, `ads_keywords`, `ads_blueprint`, `ads_creative` — **xong 02/12/2026** | 2 | Từ chối **bid > 500** và **bid ≥ 1.000** bằng hai test riêng; validator bắt headline > 30 ký tự, trùng, URL thiếu; keyword set ghi nguồn + ngày + metric_type |
| **P3** | `ads_deploy` trên **test account**, rồi production PAUSED — **xong 02/12/2026, production-only theo quyết định owner** | 2 | Test timeout-sau-commit và crash-trước-khi-lưu; nhiều match ⇒ `unresolved`; PAUSED read-back khớp 100%; một campaign active/link |
| **P4** | `ads_metrics`, `ads_reconcile`, `vela_pnl`, dashboard — **xong 02/12/2026** | 2 | Thiếu dòng ≠ 0; báo cáo partial có trạng thái riêng; traffic-scope (clicks vs link visits); P&L tách earned/pending/settled/cash |
| **P5** | `ads_guard`, `ads_launch`, controls, drills, tranche 1 live — **xong 02/12/2026** | 2 | Drill: stale spend, account midnight, enable+pause đồng thời, kill sau restart, pause mất response, restore → guard disarmed. Guard pause verify được. Live 7 ngày ≤ trần ngày |
| **P6** | `ads_decide`, `ads_actions`, scheduler, alert, backup, `vela_status` — **code + ops xong 02/12/2026; Telegram live chờ credential** | 1,5 | A→B sau B→A không bị chặn; action từ chối bid > 500 và ≥ 1.000; 2 task Scheduler; alert tới Telegram; restore thử trên bản copy |
| **P7** | Mở rộng: offer 2–3, Basic + Planner API | sau pilot | Định nghĩa "hai kỳ đủ" trước khi dùng để mở rộng |

**Tổng: 13,5 ngày công (13,5–15 có đệm).** Thời gian chờ bên ngoài (access, review ad,
30 ngày holding, payout) tính riêng, không cộng vào ngày công:

| Phụ thuộc | Thời gian | Chặn gì |
|---|---|---|
| Explorer access được duyệt | vài phút – 1 ngày | P3 production |
| Google review ad lần đầu | vài giờ – 3 ngày | P5 enable |
| Holding 30 ngày | 30 ngày | G3 settled |
| Payout đầu | +30 ngày sau holding | G4 cash |
---

## 11. Kiểm thử — rủi ro là tiêu chí nghiệm thu

| Ca | Kỳ vọng | Phase |
|---|---|---|
| Refresh token chết giữa phiên | 401 → refresh một lần → retry; lần hai → incident `auth_expired` | P0 |
| Project còn Test access gọi account thật | Bắt `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION`, incident rõ | P0 |
| Report partial | `observation_state=partial`; không dùng để tính delta | P1 |
| Commission reversal có dấu | Ghi `corrections`, không reset baseline | P1 |
| Cùng một report ingest 2 lần | Một observation; không nhân đôi | P1 |
| Link bị thu hồi nhưng sync rỗng | `retained`, không phải `confirmed`; guard không enable | P1/P5 |
| Bid 1.000 VND | Bị từ chối ở blueprint và action | P2/P6 |
| Timeout sau khi Google đã commit | Intent còn `pending`; read-back theo marker; không tạo bản sao | P3 |
| Crash trước khi lưu response | Lần chạy sau đối soát được; nhiều match ⇒ `unresolved` | P3 |
| Hai mutation cùng campaign đồng thời | Lease chặn; một cái thắng, cái kia trả `busy` | P3/P6 |
| Ngày không có dòng | `unknown` trừ khi coverage `complete` | P4 |
| Account midnight | Cửa sổ ngày theo timezone account, không theo giờ máy | P5 |
| Stale spend (dữ liệu trễ) | Guard dùng số cũ + buffer, pause sớm hơn | P5 |
| Pause mất response | `verified=0`; chặn enable; báo | P5 |
| Kill sau restart | Vẫn còn hiệu lực | P5 |
| Restore backup | Guard disarmed tới khi đối soát | P6 |
| A→B sau B→A | Action mới không bị hash cũ chặn | P6 |

Hồi quy: **152 test cũ phải xanh 5/5 lần** trước khi merge P0, sau đó mỗi phase
không được làm đỏ. Mục tiêu ≥ 185 test trước P5.

---

## 12. Rủi ro

| Rủi ro | Mức | Chặn |
|---|---|---|
| Bid 500 VND không thắng auction ⇒ gần như không có dữ liệu | **Cao (chấp nhận)** | G1 sau 5 ngày; báo Anh; không tự nâng |
| Chỉ 1 offer | Cao | Quota trượt 07/12 sinh thêm link |
| Commission 10% biên mỏng | Trung bình | Hoà vốn ở CVR **0,28%** tại CPC 500 — thấp, nhưng phụ thuộc AOV thật |
| Holding 30 ngày | Cao | Tách G3/G4; dùng pending làm tín hiệu sớm |
| Không conversion tracking | Trung bình | Manual CPC; đo ở affiliate |
| Explorer 2.880 op/ngày | Thấp | Batch + cache |
| Google review ad | Trung bình | Stage PAUSED; theo dõi policy status riêng |
| Cookie Collabs chết | Thấp | Keepalive; 401 ⇒ incident |
| Máy Windows sleep/reboot | Trung bình | Drill restart; guard chạy lại và đọc trạng thái thật |

---

## 13. Cần Anh chốt

| # | Quyết định | Mặc định đề xuất |
|---|---|---|
| 1 | Market + ngôn ngữ cho jeans4you | Mỹ / English |
| 2 | Client account dưới MCC | **Đã chốt:** `2600015713` · `VELA-US-CLOTHING-01`, **VND**, America/New_York |
| 3 | Xác nhận trần tổng 20.000.000 VND | Giữ như PLAN.md |
| 4 | Tạo test account riêng cho P3 | Có (miễn phí, không billing) |

Đã chốt, không hỏi lại: **max CPC 500 VND (luôn lấy sàn), trần cứng < 1.000 VND**, proposal-only suốt
pilot, alert bật ở P5.

---

## 14. Điều bản 2 cố ý không làm

- Không thêm cổng quyền nào (`offer_permissions`, terms evidence, brand bidding,
  destination policy). `launch_approvals` chỉ giữ quyền chi tiêu và destination;
  `terms_ref` là chuỗi tham chiếu **không chặn**.
- Không conversion upload/Data Manager/PMax/Shopping/đa thị trường.
- Không PostgreSQL, không queue, không service 24/7 ngoài 2 task Scheduler.
- Không tự nộp application trong lịch chạy.

---

Đọc tiếp: [cấp quyền Google Ads](../docs/ads-credentials-setup.md) ·
[review của Ari](../docs/2026-12-01-vela-ads-implementation-plan-review.md) ·
[mentor system](../docs/mentor-system-overview.md) ·
[trạng thái](../docs/status.md) · [checklist](../docs/vela-checklist.md)