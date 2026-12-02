# Vela · Kế hoạch khắc phục Ads P2–P6 + Iris ops

**02/12/2026 · bản nháp để Anh review · W0.2 + W1 đã thực thi, W2–W6 chờ**

Tiến độ thực thi: [W0.2 + W1](2026-12-02-vela-ads-w0-w1.md).

Nguồn: [review của Ari](2026-12-02-vela-ads-implementation-final-review.md) ·
[báo cáo hoàn tất P2–P6](reports/2026-12-02-vela-ads-implementation-completion.md) ·
[kế hoạch v2](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md).

## 0. Kết luận ngắn

- Ari **accept P2 và P3**, nhưng **P4 live affiliate P&L phải rút lại**: 2 orders,
  20 visits, 2.550 VND earned/pending là **fixture** (`four_captures.json`), không
  phải dữ liệu Collabs thật. Báo cáo hoàn tất của tôi đã ghi sai điểm này.
- P5–P6 còn lỗ hổng về **spend control, pause recovery và unattended operation**.
- Campaign đang **ENABLED/SERVING**, ads đã **APPROVED**, nhưng **chưa có
  impression/click/spend**. Cấu hình live khớp blueprint, trừ **start time thực tế
  2026-12-01 20:43:41** (không phải 00:00:00), end **2026-12-07 23:59:59**.
- Cửa sổ PowerShell chớp mỗi 5 phút là **VelaGuard** (và mỗi 30 phút là
  VelaDaily): task đang chạy file `.cmd`, nên Windows mở `conhost` một nhịp.
  Sửa bằng `pythonw.exe` + entry point `.pyw`; không cần tắt guard.
- Thứ tự làm đề xuất: **an toàn + silent task trước**, rồi **data integrity**,
  rồi **guard/spend**, rồi **P&L/dashboard**, rồi **Iris deterministic**, cuối
  cùng mới **Iris + DeepSeek**.

## 1. Phạm vi và nguyên tắc

**Làm:**

1. Làm scheduler chạy lặng, không cửa sổ.
2. Sửa tính đúng của dữ liệu: tách fixture khỏi live, P&L unknown đúng.
3. Siết enable/guard/spend theo review.
4. Sửa dashboard/P&L/daily job.
5. Dựng Iris ops bằng tool deterministic trước; DeepSeek là lớp ngôn ngữ sau.
6. Test, bằng chứng, rollback, cập nhật docs.

**Không làm trong đợt này:**

- Không P7, không mở rộng offer/account, không tăng bid, không đổi end date.
- Không tự pause campaign nếu Anh chưa chốt; audit chỉ đọc.
- Không để LLM tự chạy shell hoặc tự mutate Ads.

## 2. Trạng thái live tại thời điểm audit (read-only)

| Hạng mục | Giá trị đọc live |
|---|---|
| Customer / campaign | `2600015713` / `24579313626` `VL-J4Y-US-SRCH-PROD-V01` |
| Status | **ENABLED**, `servingStatus=SERVING` |
| Start / end (live) | **2026-12-01 20:43:41** → **2026-12-07 23:59:59** America/New_York |
| Budget | **450.000.000.000 micros** = 450.000 VND/ngày, `STANDARD` |
| Bidding | **MANUAL_CPC**, `enhancedCpcEnabled=false` |
| Bid | 3 ad group và keyword mẫu đều **500.000.000 micros** = 500 VND |
| Destination | `https://jeans4you.shop/VATHUD6740` |
| Geo / language | `geoTargetConstants/2840` / `languageConstants/1000` |
| Ads | 6 RSA **REVIEWED/APPROVED** |
| Metrics today/7d | **0 rows** — chưa có impression/click/cost |
| DB | binding 1 active, approval + envelope active, `campaign_state` ENABLED, intent committed |
| Drift đã thấy | `campaign_state.start_date` ghi `2026-12-01 00:00:00`, live là `20:43:41` |

**Kết luận an toàn:** cấu hình hiện khớp approval; chưa có spend. Tuy nhiên
start live chỉ còn **6,14 ngày** đến end, không phải 7 ngày trọn; review đề nghị
**giữ nguyên end date**, không kéo dài. Nếu Anh không thể quan sát campaign trong
vài giờ tới, nên **pause trong Google Ads UI**; local kill switch không phải bằng
chứng campaign đã pause.

## 3. Thứ tự công việc

| # | Workstream | Vì sao trước | Effort |
|---|---|---|---:|
| W0 | Silent scheduler + alert hygiene + an toàn live | Anh đang dùng máy; campaign có thể spend | 0,5–1 ngày |
| W1 | Tách fixture, rút lại P&L giả, rebuild bằng dữ liệu thật | Sai số tiền là ưu tiên 1 của review | 1 ngày |
| W2 | Enable binding + guard recovery + total spend | Chặn spend sai / pause thất bại | 2 ngày |
| W3 | Daily metrics + P&L/dashboard đúng unknown | Không để unknown thành profit | 1,5 ngày |
| W4 | Destination, concurrency, restore | Rủi ro outbound/ghi đè | 1 ngày |
| W5 | Iris deterministic (không LLM) | Ops an toàn, rẻ, làm trước | 2 ngày |
| W6 | Iris + DeepSeek conversational | Chỉ sau khi tool layer ổn định | 2–3 ngày |

Tổng **9–10 ngày làm việc**; W0.2 (silent task) có thể ship trong **1–2 giờ** sau
khi Anh duyệt, độc lập với phần còn lại.

---

## 4. W0 — An toàn live, silent scheduler, alert hygiene

### W0.1 Audit live (đã làm, read-only)

Đã đọc campaign, budget, bidding, ad group, keyword, ad, geo, language, metrics,
binding/approval/envelope. Không mutate. Kết quả ở §2. Không cần chạy lại trước
khi bắt đầu W0.2, trừ khi Anh muốn audit mới sau khi có spend.

### W0.2 Làm scheduler chạy lặng (ưu tiên cho Anh)

**Nguyên nhân:** `VelaGuard` và `VelaDaily` đang trỏ tới
`.local/tasks/vela_guard.cmd` / `vela_daily.cmd`. Task Scheduler chạy `cmd.exe`,
Windows cấp một console window cho mỗi lần chạy → chớp mỗi 5/30 phút.

**Cách sửa:**

- Thêm 2 entry point không console:
  - `scripts/vela_guard_task.pyw`
  - `scripts/vela_daily_task.pyw`
- Mỗi `.pyw`:
  - `chdir` về repo root; thêm `src`/`scripts` vào `sys.path`;
  - mở `.local/logs/guard-task.log` / `daily-task.log` append UTF-8 và gán
    `sys.stdout = sys.stderr = log`;
  - set `sys.argv` tương ứng (`check --campaign 24579313626 --commit --json` /
    `--due --json`);
  - gọi `main()` của tool; bắt exception, ghi incident/alert, exit khác 0.
- Sửa `scripts/vela_scheduler.py`:
  - lấy `pythonw.exe` cạnh `sys.executable` (fallback `shutil.which`);
  - `schtasks /Create ... /TR "\"<pythonw>\" \"<pyw>\""` thay cho `.cmd`;
  - giữ `/SC MINUTE /MO 5|30 /IT /F`;
  - `status`/`run` giữ nguyên; thêm `--verify-silent` (hoặc kiểm tra `Task To Run`
    có `pythonw.exe`).
- Giữ `.cmd` cũ **chỉ để chạy tay**; task action mới không dùng `.cmd`.
- Nếu `pythonw` vẫn bị Windows tạo console (hiếm), fallback `wscript.exe` +
  VBS `WScript.Shell.Run ..., 0, False`.

**Files:** `scripts/vela_scheduler.py`, 2 file `.pyw`, test
`tests/test_ads_scheduler.py` (mock `subprocess`, assert action chứa `pythonw`,
không chứa `cmd.exe`).

**Acceptance:**

- `schtasks /Query /TN VelaGuard /V /FO LIST` → `Task To Run` là
  `pythonw.exe ...vela_guard_task.pyw`; tương tự VelaDaily.
- `schtasks /Run` cả hai → không thấy cửa sổ; log tăng; `Last Result=0`;
  `runs` row mới; guard state cập nhật.
- Quan sát 15 phút (3 nhịp guard) không còn chớp.
- `python -m unittest` xanh.

**Rollback:** tạo lại task trỏ `.cmd` cũ; giữ file `.cmd` đến khi Anh xác nhận.

### W0.3 Alert hygiene (dọn chat nhiễu)

Các message hiện tại:

- 2 `Vela alert test ...` → test;
- 1 `Vela incident ... ads_deploy / invalid_request` → incident **lịch sử** của P3
  (v26 `startDate/endDate`), đã sửa; nằm trong outbox và được flush;
- 2 `simulated incident body` → payload test, không phải incident thật.

**Sửa:**

- `scripts/vela_alert.py`:
  - test luôn prefix `[TEST]`;
  - incident thêm `incident_id`, `at`, `status` (`open`/`resolved`/`historical`);
  - `flush` thêm `[QUEUED <age>]` và không gửi item cũ hơn 24h nếu không có
    `--include-historical`;
  - `--dry-run`/`--outbox` cho test; test không bao giờ ghi outbox thật/chat thật.
- Xóa/đánh dấu 2 message test trong chat nếu có `message_id`; dọn
  `.local/alerts/outbox.jsonl`.
- Task runner gửi alert khi guard `pause_unverified`/`blocked`/failed hoặc daily
  fail (hiện scheduler không gửi alert).

**Files:** `scripts/vela_alert.py`, `.pyw` task runners, tests.
**Acceptance:** test message có `[TEST]`; incident có status; flush không gửi
historical mặc định; outbox test tách biệt; live test gửi 1 message đúng.

### W0.4 An toàn live trong lúc chờ

- Giữ **manual supervision**; nếu rời máy > vài giờ, pause campaign trong Google
  Ads UI (không dựa vào kill switch local).
- Không tăng bid, không đổi end date, không tạo campaign mới.
- Nếu thấy spend/click bất thường: pause UI trước, rồi điều tra.

---

## 5. W1 — Tách fixture, rút lại P&L giả, rebuild bằng dữ liệu thật

### W1.1 Xác nhận và cô lập fixture

- Backup `.local/vela-ads.sqlite3` (đã có bản 09:49; tạo bản mới trước khi sửa).
- Bốn capture có `capture_id` khớp `tests/fixtures/aff/four_captures.json`;
  source đang là `collabs_api` nên trông như live.
- Cách ly:
  - đổi `source` của 4 capture thành `fixture:four_captures` (giữ rows làm bằng
    chứng), hoặc export ra `.local/archive/aff-fixture-*.json` rồi xóa khỏi live;
  - thêm filter `source='collabs_api'` vào `_snapshots()` của
    `src/vela/ads/reconcile.py` (hiện không filter source);
  - xóa/đánh dấu `offer_periods` và `offer_performance` derive từ fixture;
  - reset watermark `aff_harvest`/`vela_daily` liên quan.
- Ghi audit note: capture IDs, trước/sau, backup path.

### W1.2 Sửa contract import

- `aff_harvest import --file`:
  - source phải bắt đầu `fixture:` hoặc phải có `--allow-collabs-source`;
  - từ chối `source=collabs_api` từ file nếu không có cờ rõ ràng;
  - acceptance replay dùng **scratch DB**, không dùng `.local/vela-ads.sqlite3`.
- Test: file fixture không thể ghi source `collabs_api`; source fixture không vào
  P&L live; replay vào scratch.

### W1.3 Dữ liệu thật

- Chọn một nguồn:
  - **merchant report** thật (file) cho `jeans4you` → import đúng contract; hoặc
  - **Collabs API live** cho `0015` (session đã hết hạn; cần mở GPM profile để
    refresh, hoặc Anh chạy `ap_keepalive`/login tay).
- Nếu chưa có nguồn thật: P&L để `unknown`; không dùng 2.550 VND.
- Rebuild `offer_performance` một lần; ghi rõ source, capture, coverage.

### W1.4 Sửa docs

- `docs/reports/2026-12-02-vela-ads-implementation-completion.md`: rút lại claim
  "live P&L", ghi rõ fixture.
- `docs/status.md`, `docs/vela-checklist.md`, P4/P6 handoff: đánh dấu
  **fixture-derived, chưa phải live affiliate**.
- Không xóa lịch sử; thêm correction section.

**Acceptance:** không còn fixture row nào trong P&L live; P&L chỉ có genuine
source hoặc `unknown`; docs nói đúng; test contract xanh.

---

## 6. W2 — Enable binding và guard/spend hardening

### W2.1 Enable phải bind đúng campaign/approval/envelope

`src/vela/ads/launch.py::enable` hiện chỉ check status + approval active + envelope
tồn tại. Sửa:

- Bắt buộc có `campaign_bindings` active khớp **customer + campaign +
  offer_version**;
- approval phải active, chưa hết `expires_at`, đúng offer/customer/environment;
- envelope phải active và `effective_from <= today <= effective_to`;
- đọc live trước khi enable: budget, bidding (`MANUAL_CPC`), bid ad group/keyword,
  destination/final URL, geo, language, campaign status;
- so với approval/blueprint; nếu lệch → `needs_human`, không enable;
- sau enable, ghi `campaign_state` từ **live read-back**, không từ payload gửi đi
  (fix drift start 20:43 vs 00:00);
- test fake: enable không binding phải fail; budget/bid/destination drift phải fail.

### W2.2 Guard phải tự phục hồi pause và cảnh báo

`src/vela/ads/guard.py` hiện:

- pause fail → `pause_unverified`; tick sau trả `blocked`, **không thử lại**;
- cache spend cũ >15 phút vẫn có thể trả `ok` nếu số thấp;
- state file thiếu/hỏng default **armed**;
- `stop` chỉ set cờ, không pause campaign.

Sửa:

- Tick sau `pause_unverified`:
  - đọc live status; nếu còn `ENABLED`, **retry pause** có backoff/giới hạn;
  - nếu pause thành công → clear cờ, ghi event verified;
  - nếu vẫn fail → alert Telegram, giữ block;
- cache spend: quá `STALE_SECONDS` → coi là **unknown**, pause + alert, không `ok`;
- state thiếu/hỏng → **disarmed** + alert; chỉ `arm` tay mới bật;
- `ads_guard stop`: pause campaign ngay (validate-only + commit + read-back),
  rồi set kill; nếu pause fail → alert;
- lock quanh read-modify-write state (Windows `msvcrt.locking` hoặc một bảng
  SQLite `BEGIN IMMEDIATE`), và fresh kill check ngay trước enable;
- scheduler/`.pyw` gửi alert khi `pause_unverified`/`blocked`/failed;
- test: pause fail trước khi Google apply → tick sau retry; concurrent stop+enable;
  stale low cache → pause; missing state → disarmed.

### W2.3 Tổng spend

`guard._stored_total` + `max(total, spend)` đang undercount. Sửa:

- tổng = Σ cost của các ngày **covered** trước hôm nay + cost hôm nay **một lần**;
- nếu một ngày thiếu coverage → `unknown`, pause + alert;
- hiển thị riêng `total_known`/`unknown_days`;
- test case 19,5m cũ + 600k hôm nay = 20,1m phải vượt cap.

### W2.4 Optimizer actions

- Trong pilot: `actions.apply` từ chối `bid`/`negative` (proposal-only), chỉ cho
  `pause` qua guard/manual.
- Approval phải scope theo target campaign/offer, không lấy “latest active” toàn cục.
- Nếu sau này cho bid: criterion phải thuộc campaign đã bind; test.

### W2.5 Restore/concurrency

- `vela_backup restore --allow-live` hiện overwrite trực tiếp. Trong pilot:
  - bỏ/khóa `--allow-live`; chỉ restore ra file mới;
  - nếu cần restore live: pause campaign + xác nhận UI, stop 2 task, verify copy,
    reconcile approval/guard, rồi mới resume.
- Lock quanh `stage` và `apply`; một operator; ghi retry path.

**Acceptance W2:** 2 drill mới (enable+stop đồng thời; pause fail trước khi apply)
pass; stale/unknown/total tests pass; live audit trước/sau khớp; không có campaign
thứ hai.

---

## 7. W3 — Daily metrics, P&L, dashboard đúng

### W3.1 VelaDaily

`scripts/vela_daily.py` hiện chỉ collect hôm nay, reconcile một lần, có thể set
watermark complete dù collect partial/fail. Sửa:

- collect **hôm qua + hôm nay** mỗi nhịp (hoặc 30 phút) để bắt late spend;
- reconcile **sau mỗi lần collect thành công**;
- nếu collect partial/failed: không set watermark complete, exit khác 0, alert;
- dashboard ghi `last_successful_refresh`, `unknown_days`;
- test: partial không complete; late yesterday được cập nhật.

### W3.2 P&L không biến unknown thành profit

`src/vela/ads/pnl.py` đang `int(row.get(...) or 0)` → NULL thành 0. Sửa:

- nếu `spend_vnd is NULL` → `net_vnd` NULL/unknown, totals tách
  `known/unknown`, không cộng 0;
- earned/pending/settled/cash giữ riêng; `settled`/`cash` unverified đến khi có
  payout thật;
- FX rate/date lưu trong row; chỉ convert currency đúng;
- hiển thị `estimated_commission` vs `actual`.

### W3.3 Time, attribution, decision

- Ads date là ngày New York; affiliate capture là UTC. Align window theo account
  time; show source coverage; không gán gap cumulative cho một ngày.
- `traffic_scope`: clicks và link visits **cạnh nhau**; bỏ `ads_share` kiểu
  clicks/(clicks+visits) vì có thể double-count; thêm `verdict` chỉ khi cả hai
  nguồn complete.
- `ads_decide`: chỉ proposal khi coverage complete + maturity/G1; không pause/scale
  từ fixture/immature window.

**Acceptance W3:** P&L với spend NULL không ra net dương; dashboard hiện unknown;
daily partial không complete; test 3x xanh.

---

## 8. W4 — Destination, concurrency, restore

### W4.1 Deliberate destination check

- Link đang `retained`, chưa có deliberate confirmation.
- Nếu campaign tiếp tục mua click: chạy **một** `aff_link verify-destination` có
  đánh dấu (1 visit), lưu observation.
- `scripts/aff/link.py` hiện follow redirect trước khi check final destination.
  Sửa: chỉ cho redirect tới public HTTPS; chặn loopback/private/link-local/
  metadata IP; giới hạn số hop; dừng trước khi request lại tracking URL; test SSRF.
- Không schedule verifier tự động cho imported offer.

### W4.2 Concurrency/restore

- Lock stage/apply; test hai stage đồng thời.
- Restore ra file mới; live restore cần pause + stop tasks + confirm; test.

---

## 9. W5 — Iris deterministic (không LLM)

Mục tiêu: Iris trả lời và operate bằng tool thật, **không cần DeepSeek**; đây là
nền an toàn trước khi thêm chat tự nhiên.

### W5.1 Bot runtime

- Tách `scripts/iris_bot.py` (hoặc mở rộng `telegram_console.py`) với:
  - load `.env` (hiện console dùng `os.getenv`, không tự load);
  - owner-only private chat;
  - long-poll có cursor/offset (đã có), rate limit, timeout;
  - chạy nền không console (`pythonw` + `.pyw`) nếu là service.
- Không thay đổi `telegram_console` cũ nếu Anh còn dùng; đặt tên command rõ.

### W5.2 Tool allowlist

| Lệnh | Tool | Quyền |
|---|---|---|
| `/ads` | `vela_status --json` | read |
| `/guard` | `ads_guard status` | read |
| `/pnl` | `vela_pnl` (compact) | read |
| `/tasks` | `vela_scheduler status` | read |
| `/backup` | `vela_backup verify` | read |
| `/decide` | `ads_decide evaluate` | read/proposal |
| `/stop` | `ads_guard stop` | write, immediate + alert |
| `/arm` | `ads_guard arm` | write, cần `/confirm` |
| `/pause_ads` | pause campaign qua guard/launch | write, cần `/confirm` |

- Không expose `/bid`, `/budget`, `.env`, `ads_auth login`, shell.
- `/pause` cũ là **local write pause**, không phải campaign; đổi tên/help để tránh
  nhầm.
- Confirmation: lưu pending action TTL 60s, `/confirm <id>`; audit
  `.local/logs/iris.jsonl`.

### W5.3 Tests

- owner filter; command routing; confirmation; tool timeout; no secret in reply;
  read-only auto; write requires confirm; rate limit.

---

## 10. W6 — Iris + DeepSeek conversational

Chỉ sau W5. Kiến trúc:

```text
Telegram owner
  -> poller (dedupe, rate limit)
  -> rule router (slash commands)  [0 token]
  -> LLM chỉ cho free text
  -> JSON tool call trong allowlist
  -> confirm nếu write
  -> audit + trả lời
```

### W6.1 Model/effort

- Mặc định **`deepseek-v4-flash`** (hoặc `deepseek-chat` nếu alias còn) —
  non-thinking, effort low/off, temperature 0.1–0.3, max_tokens 600–900.
- Escalate **`deepseek-v4-pro`/thinking**, effort medium, chỉ 2–5% lượt (chẩn đoán
  incident, nhiều bước), max_tokens 1.500–2.500.
- Không dùng high effort cho chat thường.
- Nếu gọi qua DSH/OpenAI-compatible có `reasoning_effort`: low cho router, medium
  cho diagnosis; nếu gọi API trực tiếp DeepSeek thì “effort” = chọn SKU +
  max_tokens (không phải tham số chuẩn).

### W6.2 Cost control

- System prompt + tool schema cố định để cache; history 6–10 lượt; tool output
  tóm tắt 10–20 dòng; không gửi full JSON/log.
- Ngân sách token/ngày (ví dụ 200k); cảnh báo 80%; vượt → fallback slash-only.
- Log `prompt_tokens`/`completion_tokens`/cache hit; báo cáo ngày.
- Chi phí tham khảo (5k in + 500 out/lượt): Flash ~$0.001/lượt; 50 lượt/ngày
  ~$1,5–3/tháng; Pro ~$0,004/lượt, ~$6–10/tháng. Tool-heavy 15k/1k: Flash
  ~$8–12/tháng, Pro ~$30–45/tháng. Giá thay đổi; đối chiếu
  [official pricing](https://api-docs.deepseek.com/quick_start/pricing).

### W6.3 An toàn

- LLM không được là executor; chỉ chọn tool allowlist.
- Write luôn confirm; kill switch/pause có thể immediate nhưng phải alert.
- Không đọc `.env`/token; sanitize tool output; timeout 30s; rate limit.
- Eval 20–30 câu ops trước khi mở chat tự do; đo tool accuracy, token, latency.

---

## 11. Test và bằng chứng

- Mỗi workstream có test offline; full suite chạy **3 lần** trước khi chốt.
- Test hiện có 366; dự kiến +40–60 test cho W0–W6.
- Sửa test env của review: `test_cli_output_and_refuse_overwrite` lỗi `os.link`
  trên Windows sandbox và SQLite `file:` URI chứa `#`; dùng temp path đơn giản,
  encode URI hoặc mở bằng path thường. Đây là test hygiene, không phải Ads logic.
- Live acceptance:
  - W0: không chớp; task result 0; log tăng.
  - W1: không fixture trong P&L; genuine/unknown.
  - W2: drill pass; live audit không drift.
  - W3: P&L unknown đúng; daily refresh.
  - W5: bot trả lời read-only; write confirm; audit.
  - W6: 20–30 eval; cost trong budget.

## 12. Timeline đề xuất

| Ngày | Việc |
|---|---|
| 0 | Duyệt plan; W0.2 silent task (1–2h); W0.3 alert hygiene |
| 1 | W1 fixture isolation + genuine report |
| 2–3 | W2 enable/guard/spend + drills |
| 4 | W3 P&L/daily/dashboard |
| 5 | W4 destination/concurrency/restore |
| 6–7 | W5 Iris deterministic |
| 8–10 | W6 DeepSeek layer + eval + docs |

Có thể ship W0.2 ngay, không chờ các phần sau.

## 13. Quyết định cần Anh chốt

1. **Pilot:** tiếp tục supervised đến 2026-12-07, hay pause trong Google Ads UI
   ngay? Audit thấy cấu hình khớp, chưa spend, ads approved; nhưng start live
   20:43 ngày 12-01 nên chỉ còn ~6,14 ngày. Nếu Anh không quan sát được, nên pause.
2. **Fixture cleanup:** cho phép backup + tách 4 capture fixture khỏi P&L live?
3. **Nguồn dữ liệu thật:** merchant report file hay cho phép mở GPM/Collabs session
   để đọc API `0015`?
4. **Silent task:** duyệt W0.2 (pythonw) để làm ngay?
5. **Iris:** ngân sách/tháng (ví dụ $5/$15/$30), model mặc định Flash hay Pro,
   chỉ lệnh hay chat tự do, có tách chat/topic alert vs command không?
6. **Giữ nguyên:** bid 500 VND, end date 12-07, không P7, không campaign mới.

## 14. Rollback

- Silent task: tạo lại task `.cmd` cũ; giữ file.
- DB cleanup: restore backup đã tạo trước W1.
- Code: revert theo commit từng workstream.
- Iris: tắt bot/feature flag; giữ tool CLI chạy tay.
- Campaign: pause trong Google Ads UI; không dựa vào local state.

---

*Plan này chưa thực thi. Sau khi Anh review/chốt §13, tôi bắt đầu W0.2 (silent
task) trước, rồi W1 theo thứ tự.*
