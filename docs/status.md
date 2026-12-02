# Vela · Trạng thái hiện tại

Cập nhật 01/12/2026 11:30. Đây là nơi bàn giao mốc hiện hành. Ghi bằng chứng và bước còn chờ vào file này sau mỗi phiên có thay đổi vận hành. Báo cáo đầy đủ: [2026-12-01-system-status](reports/2026-12-01-system-status.md).

## Runtime 50/ngày (01/12/2026)

| Hạng mục | Trạng thái |
|---|---|
| Onboarding + IG | **38/40** tới `waiting_social` (`0001`–`0033`, `0036`–`0040`); **29/40** tới IG `waitlist_ineligible` (`0001`–`0019`, `0021`–`0030`). `0020` đã restart, tới `waiting_social`, chờ IG. `0034`/`0035` còn 405 trial. |
| Code runtime | Watchdog 60s + 2 lần phục hồi, nhận diện màn theo cấu trúc, nhãn UI↔CSV, `--workers 1..3`, profile lease, focus mutex, health gate, tự mua lại token, `chain_run`, `profile_queue`, `sp_restart`. **151 test xanh**. |
| Đo N=1/N=2 | 10/10 ID `0021`–`0030` hoàn tất; N=2 chậm nhất **4,05 phút/ID**; 0 mua token trùng; 0 `purchase_ambiguous`. |
| Chặn hiện tại | **Clonefbig hết số dư** → không mua được token IG cho `0020`, `0031`–`0040` (HTTP 402). Proxy chỉ ~8–10 hard session đồng thời. `0034`/`0035` còn 405 trial. |
| Apply | **290 application**; **3 approved**, 286 submitted, 1 declined; **1 link**; 275 partnership. `0021`–`0030` đủ **10/10** mỗi account; `0001`–`0019` đủ 10/10. |

Chi tiết và bằng chứng: [báo cáo tối ưu](experiments/2026-11-30-optimization.md), [handoff runtime](../handoffs/2026-11-30-runtime-50day.md).

## Google Ads P0 (01/12/2026)

| Hạng mục | Trạng thái |
|---|---|
| Mã | `src/vela/ads/` (config, api, auth, store, report) · `scripts/ads_auth.py` · `scripts/ads_account.py` |
| DB Ads | `.local/vela-ads.sqlite3`, schema **4**, **22 bảng**; catalog vẫn read-only |
| Test | **229/229 xanh**; flake focus-mutex đã sửa bằng test tất định |
| OAuth | Refresh token thật; `ads_auth check` thấy 2 customer: MCC `2666152335` và client `6404777841` |
| Live | **Đã nối MCC 02/12:** `2600015713` (`VELA-US-CLOTHING-01`) là level 1 dưới `2666152335`, `ENABLED`, **VND / America/New_York**. `inspect` trả `production`, `production_access: proven`, exit 0 |
| Review P0 | 2 blocker đã sửa: v26 từ chối `pageSize` (`PAGE_SIZE_NOT_SUPPORTED`, tái hiện live) và lộ secret qua exception OAuth. 4 major đã sửa: đọc thiếu trang, transport/401, stdout khi login, ID/manager |
| Closing review 02/12 | `mutateOperationResponses` thay `results`; `nextPageToken` null bị từ chối; customer ID ASCII; schema **4** dùng `capture_id`; P1 nhận chuỗi 4 capture làm nghiệm thu |
| Follow-up 02/12 | Sửa 5 phát hiện: redaction mọi message + tắt DEBUG OAuth; mutation 5xx không retry (kể cả khi body có mã quota) và 200 hỏng là `unknown_outcome`; nâng schema **3** rebuild toàn bộ để bản nâng cấp giống bản mới; response sai kiểu là lỗi; ghi `.env` lỗi không để lại `.tmp`; snapshot dedupe theo `source_cutoff` |
| Chờ | Billing đã **APPROVED** (kiểm live 02/12); không còn chặn P5 |
| Tiếp | P1 hoàn tất. P2 hoàn tất (mục dưới). **P3** chờ quyết định test account. |

Chi tiết: [kế hoạch v2](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md) ·
[review P0](2026-12-01-vela-ads-p0-review.md) · [cấp quyền](ads-credentials-setup.md).

## Google Ads P1 (02/12/2026)

| Hạng mục | Trạng thái |
|---|---|
| Mã | `scripts/aff/` (offers, link, harvest, reconcile) · 4 CLI `scripts/aff_*.py`; Ads DB schema **4**, 22 bảng, không migration |
| Offers | **275** offer / **3** open · **1** link `retained` (`offer-10553191`, jeans4you) · **2** chờ link · **19** application thiếu partnership · **4** DRAFT (4 không application). Rerun: 0 created/updated, 275 unchanged |
| Link | `check`: DNS 1 địa chỉ, TLS hạn 27/02/2027, destination khớp, **0 request tracking**. `verify-destination` chưa chạy trên link thật để không tạo link visit; reservation trước GET và rate limit 24h đã có test |
| Capture | `capture_id` + `observed_at` + `collection_start/end`; paginator nghiêm; partial lưu nhưng **không tiến watermark**; replay capture 120 hai lần = **1 dòng** |
| Reconcile | Chuỗi complete **100 → 120 → 110**: **+20**, **−10** (correction, 1); partial 900 bị loại trước khi ghép cặp |
| Test | **266/266 xanh**, 5 lần liên tiếp; **37 test mới** (229 → 266) |
| Chờ | Collabs API live cho `0015` (session hết hạn ~3,9h; mở GPM profile), payout theo partnership (P4) |
| Tiếp | **P2** hoàn tất (mục dưới). |

Chi tiết: [handoff P1](../handoffs/2026-12-02-vela-aff-p1.md) ·
[design review](2026-12-02-vela-ads-p0-closing-p1-design-review.md).

## Google Ads P2 (02/12/2026)

| Hạng mục | Trạng thái |
|---|---|
| Mã | `src/vela/ads/` (offer, econ, keywords, creative, blueprint) · 4 CLI `scripts/ads_*.py`; Ads DB schema **4**, không migration |
| Econ | Commission/order **178.500 VND** (AOV 1.785.000 giả định); break-even CPC **357 / 500 / 714 / 1.071** ở CVR **0,20 / 0,28 / 0,40 / 0,60%**; break-even CVR tại 500 VND = **0,2801%** |
| Bid | **500 VND** hợp lệ; **501** bị từ chối `bid_above_pilot_max`; **1.000** bị từ chối `bid_at_or_above_hard_ceiling` — hai test riêng |
| Keywords | Set `ks-offer-10553191-eca80600f719`: **50** keyword (20 EXACT / 30 PHRASE; 20 product / 15 category / 15 long_tail), source `fixture:jeans-us-20261202`, metric `search_volume`, ngày `2026-12-02` |
| Blueprint | `bp-offer-10553191-v01` v1, checksum `3efa91a2…35e503`; `VL-J4Y-US-SRCH-PROD-V01` PAUSED, 450.000 VND/ngày, bid 500, 7 ngày, US/English/Search, 3 ad group, 6 RSA, 12 negative |
| Creative | 2 RSA offline, 8 headline + 3 description mỗi cái, tất cả ≤30/≤90 ký tự, valid |
| Test | **305/305 xanh**, 3 lần liên tiếp; **39 test mới** (266 → 305) |
| Chờ | **P3 test account**: kế hoạch yêu cầu test account trước, nhưng hard stop cấm client account thứ hai; cần owner chọn test account hoặc cho phép validate-only + PAUSED trên production |
| Tiếp | P3 đã chọn **production-only**; code xong, chờ live validate-only/stage (mục dưới) |

Chi tiết: [handoff P2](../handoffs/2026-12-02-vela-ads-p2.md).

## Google Ads P3 (xong 02/12/2026)

| Hạng mục | Trạng thái |
|---|---|
| Quyết định owner | **Production-only**: validate-only trên `2600015713`, rồi stage PAUSED; bước test account được owner miễn, không mở client account thứ hai |
| Validate | **75 operation accepted**, request id `vcCBLInvCZYJm9u4LZZ1lw`, exit 0 |
| Stage | Campaign **24579313626** `VL-J4Y-US-SRCH-PROD-V01` **PAUSED**, request id `c_YCSmWTmNKXl2XfILEO4w`, read-back **0 khác biệt**, binding **1**; rerun `already_bound`, không tạo bản sao |
| Read-back | PAUSED; budget **450.000.000.000 micros**; 2026-12-03 00:00:00 → 2026-12-09 23:59:59; US/English; 3 ad group; **50** keyword; **12** negative; **6** RSA; bid 500.000.000 micros |
| DB | `deployment_intents` committed · `deployments` staged · `campaign_bindings` 1 active · `campaign_state` PAUSED |
| Sửa live | v26 dùng `startDateTime`/`endDateTime` (`yyyy-MM-dd HH:mm:ss`), không phải `startDate`/`endDate`; builder, read-back và fixture đã sửa |
| Test | **319/319 xanh** (305 + 14 P3) |
| Gate | **Đạt**, trừ bước test account được owner miễn rõ ràng |
| Tiếp | **P4**: metrics, reconcile, P&L, dashboard; campaign vẫn PAUSED, cost = 0 đến P5 |

Chi tiết: [handoff P3](../handoffs/2026-12-02-vela-ads-p3-pipeline.md).

## Google Ads P4 (xong 02/12/2026)

| Hạng mục | Trạng thái |
|---|---|
| Mã | `src/vela/ads/metrics.py`, `reconcile.py`, `pnl.py` · 4 CLI `ads_metrics`, `ads_reconcile`, `vela_pnl`, `vela_dashboard`; 12 test mới |
| Cost 7 ngày | **7/7 ngày coverage complete**, currency **VND**, timezone `America/New_York`, **0 micros / 0 click**; request id `o6-fBcDH1ELfqGm4ZklnvQ` |
| Coverage | Thiếu dòng chỉ là **0** khi mọi ngày `complete`; partial/failed để `unknown`, spend/clicks NULL; có test cho complete/partial/auth/dry-run |
| Traffic scope | P&L live 2026-12-02: `ads_clicks=0; link_visits=20; ads_share=0.0` — 20 visit là organic, campaign PAUSED từ lúc tạo |
| P&L | `earned=2.550`, `pending=2.550`, `settled=0`, `cash=0`, `spend=0`, `net=2.550` VND; bốn cột tách riêng; FX 25.500 VND/USD ghi rõ |
| Dashboard | `reports/ads-dashboard.html` + `.json`, có cột Earned/Pending/Settled/Cash |
| Test | **331/331 xanh**, 3 lần liên tiếp (319 + 12) |
| Gate | **Đạt**, với ghi chú spend thật = 0 vì campaign chưa enable |
| Tiếp | **P5**: guard + launch + tranche 7 ngày; billing vẫn là phụ thuộc riêng |

Chi tiết: [handoff P4](../handoffs/2026-12-02-vela-ads-p4.md).

## Google Ads P5 (xong 02/12/2026)

| Hạng mục | Trạng thái |
|---|---|
| Drill | **14 test**: overspend 810k → pause verified; kill switch sống qua reload; lost pause → `pause_unverified` chặn enable; stale spend 750k + 10% → pause; account midnight reset; restore → disarmed; cap approval/envelope; stale approval |
| Approval | `appr-offer-10553191-…-2026-12-01` active · daily **1.000.000** · bid cap **500** · total **20.000.000** VND |
| Envelope | `env-2026-12-01-2026-12-07` active · daily **1.000.000** · total **20.000.000** VND |
| Live enable | Campaign **24579313626** **ENABLED**, **2026-12-01 00:00:00 → 2026-12-07 23:59:59** (America/New_York), budget **450.000 VND/ngày**, bid **500 VND** |
| Billing | Kiểm live: **APPROVED**, payments account có; ghi chú cũ "chờ billing" đã lỗi thời |
| Guard | Armed, spend **0 VND** lúc enable và sau enable; loop 5 phút đang chạy; P6 sẽ thay bằng Scheduled Task |
| Metrics | Coverage 2026-12-01 **complete**, 0 micros, VND |
| Gate | **Đạt** |
| Tiếp | **P6**: decide/actions/scheduler/alert/backup/status; guard phải thành task bền |

Chi tiết: [handoff P5](../handoffs/2026-12-02-vela-ads-p5.md).

## Google Ads P6 (02/12/2026)

| Hạng mục | Trạng thái |
|---|---|
| Mã | `src/vela/ads/actions.py`, `decide.py` · 7 CLI `ads_decide`, `ads_actions`, `vela_scheduler`, `vela_alert`, `vela_backup`, `vela_status`, `vela_daily`; 21 test mới |
| Idempotency | A→B sau B→A có **3 key khác nhau**; key tường minh thì idempotent; mỗi apply re-check expiry, envelope, approval, guard, live state; **pause/bid/negative đều verify bằng read-back** |
| Scheduler | `VelaGuard` mỗi 5' — auto 8:52 → 9:17, tất cả result 0, runs 82, next 9:22 · `VelaDaily` mỗi 30' — **auto 9:17:01 result 0**, runs 83, next 9:47; dashboard được dựng trong lượt daily |
| Backup | `vela-ads-20261202T014937Z.sqlite3` 372.736 B, schema 4, integrity **ok**; restore `.local/restore-test.sqlite3` **live=false**, verify ok |
| Alert | **Telegram live:** test gửi thật `message_id=3`; flush gửi **3** incident tồn, **0 remaining**; outbox chỉ còn là fallback khi lỗi |
| Decide | `hold / no_spend` live 2026-12-02; proposal-only, không mutate Ads |
| Status | Campaign **ENABLED**, `servingStatus=SERVING`; 6 ad **REVIEWED / APPROVED** lúc 9:17; spend **0 VND**, 9 coverage complete, guard armed |
| Test | **366/366 xanh**, 3 lần liên tiếp |
| Gate | **Đạt toàn bộ P2–P6** |
| Tiếp | **P7 ngoài scope**; điều kiện entry ghi ở handoff P6 |

Chi tiết: [handoff P6](../handoffs/2026-12-02-vela-ads-p6.md) ·
[báo cáo hoàn tất P2–P6](reports/2026-12-02-vela-ads-implementation-completion.md).


## Kế hoạch triển khai (01/12/2026)

### A. Đóng 0001–0040 — cần nạp Clonefbig

| Bước | Việc | Lệnh / điều kiện |
|---|---|---|
| A1 | Nạp số dư, mua **11 token** cho 0020, 0031–0040 | mua theo lô 3–5; chạy IG cho 20,31-33,36-40 trước, 34/35 sau khi SP xong |
| A2 | Chạy IG cho 11 ID, sync creator | chain_run.py --identities 20,31-40 --stages instagram,apply --commit --workers 2 |
| A3 | Nộp 10 app/account cho 11 ID mới (110 app) | ap_run --identities 20,31-40 --commit --workers 2 --max-apply 10 |
| A4 | Xử lý 0034/0035 (405 trial) | sp_restart.py --identities 34,35 + sp_run; nếu vẫn 405 thì người kiểm tra |
| A5 | Nghiệm thu | 40/40 waiting_social, 40/40 IG, **400 application**, 0 mua trùng |

### B. Vòng quota tuần (07/12)

1. ap_keepalive.py --due mỗi vài giờ để giữ 40 phiên.
2. Khi quota trượt: ap_recycle declined 7 ngày / pending 14 ngày.
3. Mục tiêu 40 × 10 = **400 application/tuần**; đo approve/link, thời gian/ID.

### C. Mở 50 account/ngày

1. Chỉ mở khi Clonefbig đủ số dư và proxy có thêm hard session (hiện ~8–10).
2. Giữ N=2 onboarding; AP có thể 3 worker HTTP sau khi đo.
3. Đặt Task Scheduler cho chain_run + keepalive; theo dõi RAM (~19,8 GB khi 20+ browser) và token chết.
4. Không tăng N=3 onboarding trước khi có bằng chứng ổn định.

**Không làm:** thay identity, tạo GPM profile mới để retry, reset profile, mua token khi chưa rõ số dư/đơn cũ.

## Đã chạy hết quota (30/11/2026)

| Hạng mục | Trạng thái |
|---|---|
| Catalog | Schema 7, **18.992 brand**; 16.272 allowed, 2.539 restricted, 179 prohibited, 2 unknown |
| Tài khoản | **29 creator** (19 cũ + 10 mới); **29 account đã đủ 10/10 application** |
| Application | **290 đã nộp**: **3 approved**, 286 submitted, 1 declined; **275 partnership record**; **1 affiliate link** |
| Quota | 0 còn lại; quota trượt sau 7 ngày (khoảng 07/12) |
| Survey | 812 brand đã survey; **24 closed** (21 disabled + 3 unauthorized), **10 mismatch**, 6 `needs_human` |
| Sự cố | Carabux (adult) đã nộp trước khi có policy description; đã prohibited, không nộp lại |
| Link | `https://jeans4you.shop/VATHUD6740` (identity `0015`); Zero Waste MVMT approved nhưng brand chưa cấp link |
| Backup | `.local/archive/vela.sqlite3.paused-20261130T200800.bak` và bản identity cùng tên (trước khi chạy tiếp) |

**Bước tiếp theo:** chờ 7 ngày để quota trượt, rồi recycle 7/14 và chạy vòng mới. Chưa đặt Task Scheduler; Anh muốn chạy tay vài lượt trước.

```powershell
$env:PYTHONPATH='src'; $env:PYTHONUTF8='1'
python scripts/ap_status.py
python scripts/ap_sync.py --all --json
python scripts/ap_recycle.py --declined-after-days 7 --pending-after-days 14 --dry-run --json
python scripts/ap_run.py --all --commit --workers 2 --recycle --json
python scripts/ap_dashboard.py
```

### Quyết định đã chốt (giữ khi làm tiếp)

1. **Một brand một account**: brand đã có application thì account khác bỏ qua; brand đã duyệt bỏ qua vĩnh viễn.
2. **Recycle 7/14 ngày**, cho phép cả brand `pending`; mỗi lần recycle xóa cache đáp án để application mới có bộ trả lời mới.
3. **Restricted bị loại khỏi pool apply**; chỉ allowed được chọn tự động.
4. **Câu hỏi cá nhân được populate** bằng facts mặc định (height, size, comfort, parent, follower range, engagement ratio, country) thay vì chặn; override trong `creators.facts_json`.
5. **Brand lỗi form/link chết** bị đánh dấu terminal `closed`/`invalid`/`mismatch`/`dead`; reset bằng `ap_survey --brand "..." --reset`.
6. **Mục tiêu mở rộng**: 50 account mới/ngày → tuần 1 500 app/ngày, tuần 2 1.000/ngày, tuần 3 1.500/ngày; 16.272 brand còn lại phủ hết khoảng **18 ngày** lý thuyết.
7. **Parallel**: `ap_run --workers 2–3` chạy song song theo account; mỗi account tuần tự, gap 10–20 giây.

### Vấn đề còn mở sau lượt chạy

- **Carabux**: application đã gửi trước khi bị chặn; brand đã prohibited. Không có API rút application; theo dõi phản hồi.
- **3 approved / 1 link**: Jeans4you.shop (`0015`) có link; Zero Waste MVMT (`0001`) và Cross & Crown (`0023`) approved nhưng chưa có affiliate link. `ap_sync` đã map `JOINED` là approved; chạy lại sync định kỳ để lấy link còn thiếu. Con số 2 approved là mốc 30/11; Cross & Crown được duyệt sau khi nộp lô `0021`–`0030`.
- **Liên kết partnership (kiểm lại 01/12):** cả **275** dòng partnership đều map được brand (0 unmapped — số "15" ở mốc 30/11 đã lỗi thời). Hai lỗi riêng cần theo dõi: **19 application** trỏ `partnership_id` không có trong bảng `partnerships`; **4 partnership DRAFT** không application nào trỏ tới. Trạng thái: 267 PENDING, 4 DRAFT, **3 JOINED** (1 có link, 2 chờ link), 1 REJECTED. Chạy lại `ap_sync` để lấp 19 dòng trước khi dùng cho Ads.
- **6 `needs_human`**: 5 option select còn lệch, 1 câu AI chứa “curate”; sẽ xử lý ở lượt sau.
- **10 mismatch**: link trỏ nhầm brand (BFM/INSTINCTS/Celestial Gem…) — đã loại, không nộp.
- **24 closed**: 21 brand `COMMUNITY_SIGN_UP_DISABLED` + 3 `UNAUTHORIZED`; không thử lại.
- **Mã thoát `ap_run`:** trả `2` khi có account bị chặn (`scripts/ap_run.py:308`), `0` khi xong, `1` khi lỗi cấu hình/chương trình. Ghi nhận "exit 1" trước đây là lỗi cấu hình, không phải account bị chặn.

## Apply brand (mốc hiện tại)

| Hạng mục | Bằng chứng |
|---|---|
| Catalog | Schema 7, **18.992 brand**; 16.272 allowed, 2.539 restricted, 179 prohibited, 2 unknown |
| Tài khoản | **29 creator**, tất cả 10/10 |
| Application | **290 đã nộp**, **3 duyệt**, 286 submitted, 1 declined, 275 partnership record, **1 link** |
| Survey | 812 brand; 24 closed, 10 mismatch; 6 needs_human |
| Dashboard | `reports/dashboard.html` + `reports/dashboard.json`; live `ap_dashboard.py --serve --port 8788` |
| AI key | `DEEPSEEK_API_KEY` đã có; draft dùng `deepseek-chat`, thinking tắt |

Tool: `scripts/ap_session.py`, `ap_api.py`, `ap_keepalive.py`, `ap_survey.py`, `ap_draft.py`, `ap_apply.py`, `ap_sync.py`, `ap_recycle.py`, `ap_run.py`, `ap_status.py`, `ap_dashboard.py`; CLI `vela links` xuất affiliate link cho Ads. Thiết kế ở [brand-apply.md](brand-apply.md), API ở [collabs-api.md](collabs-api.md), giọng văn ở [apply-style.md](apply-style.md). Báo cáo tổng hợp: [reports/2026-11-30-system-report.md](reports/2026-11-30-system-report.md).

## Onboarding

> Bảng dưới giữ **mốc 30/11** để tra lịch sử. Trạng thái hiện tại 01/12 ở mục đầu và [báo cáo 01/12](reports/2026-12-01-system-status.md); `0021`–`0030` đã xong, `0034`/`0035` còn 405.

| Identity | Shopify | Collabs | Bằng chứng và bước còn chờ |
| --- | --- | --- | --- |
| `0001` | `email_verify_pending` | `waiting_social` | Đã thấy màn hình social trên live theo handoff. Chờ xác nhận email Shopify. Instagram đã nối tay trước phiên này — xem mục Instagram bên dưới. |
| `0002`–`0005` | `email_verify_pending` | `waiting_social` | Đã xác nhận 5 categories và 5 product types mỗi profile trên live theo bàn giao. Chờ xác nhận email Shopify. |
| `0006`–`0010` | `verified` | `waiting_social` | Cả 5 ID đã tạo Shopify account, xác thực email và dừng tại **Connect your social accounts** ngày 30/11. Bằng chứng ở mục lô bên dưới. |
| `0011`–`0020` | 9 ID `email_verify_pending`, `0012` `verified` | 9 ID `waiting_social`; `0020` `waiting_social` | `0020` được restart an toàn ngày 01/12 (`sp_restart.py`): tạo được Shopify account, onboarding Collabs xong. `0012` đã có IG. |
| `0021`–`0030` | `email_verify_pending` | `waiting_social` | IG `waitlist_ineligible` cả 10; N=1/N=2 đo ngày 30/11–01/12. |
| `0031`–`0040` | `0031`, `0032`, `0033`, `0036`, `0037`, `0038`, `0039`, `0040` `email_verify_pending`; `0034`/`0035` `trial_click_pending` | 8 ID `waiting_social`; `0034`/`0035` `not_started` | IG bị chặn bởi số dư Clonefbig; `0034`/`0035` cần người/cooldown vì 405. |

Đã đọc lại cả 5 checkpoint bằng `python scripts/shopify_signup.py status --identity N`. Khi thao tác tiếp, đối chiếu thêm màn hình hiện tại trong đúng profile. Nguồn ghi nhận live ở [handoff onboarding](../handoffs/2026-11-29-api-setup-and-five-profiles.md) và [handoff Instagram](../handoffs/2026-11-29-instagram.md).

## Instagram (giai đoạn 1)

> Bảng dưới là **mốc 30/11**. Hiện 01/12 đã có **29/40** ID `waitlist_ineligible` (`0001`–`0019`, `0021`–`0030`); 11 ID chờ token Clonefbig.

| Identity | Handle Instagram | Collabs IG | Mốc và bằng chứng |
|---|---|---|---|
| `0001` | `amitali53076` | Connected | `waitlist_ineligible`. Làm tay trước phiên này; backfill từ ảnh chụp, **chưa đối chiếu live lại**. Không có token trong kho local. |
| `0002` | `zoey.wojciechowski` | Connected | `waitlist_ineligible` lúc 14:34 30/11. Ảnh `.local/evidence/ig/0002/*collabs-waitlist.png`. Mua 1 token. |
| `0003` | `rajib29105` | Connected | `waitlist_ineligible`. Mua 2 token (token đầu bị Instagram từ chối). |
| `0004` | `mirniapatidar72691` | Connected | `waitlist_ineligible`. Category `Science & Tech`. Mua 1 token. |
| `0005` | `sarayxpatidarpebx` | Connected | `waitlist_ineligible`. Mua 2 token (token đầu bị Instagram từ chối). |

Cả 5 identity đã ở `waitlist_ineligible`: Collabs hiển thị Instagram **Connected** đúng handle và màn hình **You don't meet the requirements, yet**. Đây là hoàn tất giai đoạn tạo tài khoản Collab, không phải được duyệt chương trình.

### Lô `0011`–`0020` (30/11/2026)

| Identity | Handle Instagram | Collabs IG | Mốc |
|---|---|---|---|
| `0011` | `rajazevedo28832` | Connected | `waitlist_ineligible` |
| `0013` | `rabbit.2221464` | Connected | `waitlist_ineligible` (19:20) — token cũ bị đăng xuất, đã thay token mới |
| `0014` | `sadiakhan33769` | Connected | `waitlist_ineligible` |
| `0015` | `vathud6740` | Connected | `waitlist_ineligible` |
| `0016` | `pooafuwv615` | Connected | `waitlist_ineligible` |
| `0017` | `yasinlbwz424` | Connected | `waitlist_ineligible` |
| `0018` | `zrexjk3114` | Connected | `waitlist_ineligible` |
| `0019` | `goose_3963446` | Connected | `waitlist_ineligible` (18:51) |

**Tổng: 19/20 tài khoản đã nối Instagram** (`0001`–`0019`). Chỉ còn `0020`: trial đã mở nhưng nút **Create account** không bật sau 3 lượt (đã blur + gõ lại mật khẩu + reload) — cần người. Chi phí phiên này: **17 token Instagram mua mới**, trong đó 4–6 token là thay thế cho tài khoản bị treo/đăng xuất.

Tính tới 30/11 19:20: **cả 8 ID của lô này đã đạt `waitlist_ineligible`**. Trong `0006`–`0010`: `0006`, `0007`, `0008`, `0009`, `0010` đều đã nối IG (hai ID `0006`, `0010` phải thay token vì Instagram treo tài khoản). `0012` và `0020` chưa tới Phase B. Token vẫn nằm trong `.local/instagram-tokens.json`; `0013` và `0019` dùng lại được, không cần mua mới.

Chạy lại/kiểm tra bằng `python scripts/ig_status.py --identity N`; chạy cả lô bằng `python scripts/ig_run.py --identities 2-5 --json` (exit 2 kèm incident nếu có identity dừng). Checkpoint nằm ở bảng `instagram_run` trong `.local/vela-identities.sqlite3`, token ở `.local/instagram-tokens.json` (git-ignore). Chi tiết và bài học live ở [handoff tự động Instagram](../handoffs/2026-11-30-instagram-automation.md), thiết kế ở [instagram-automation.md](instagram-automation.md).

## Tra cứu khi gặp lỗi

Mọi lỗi đã gặp khi chạy thật (Shopify trial 405, bot-check, Create account không bật, link xác minh đã dùng, Collabs quay lại bước đầu, Instagram đổi chữ, cookie consent, tài khoản bị treo, token chết) đã được gom thành bảng triệu chứng → xử lý ở [agent-runbook.md](agent-runbook.md). Đọc mục 0 trước: cùng một lỗi lặp ở nhiều ID gần như luôn là lỗi tool.

## Nhận việc tiếp theo

### Lô `0006`–`0010` ngày 30/11/2026

Cả 5 ID đã hoàn tất **Shopify trial → xác thực email → onboarding Collabs** và dừng tại **Connect your social accounts**. Mỗi profile còn tab social mở; ảnh bằng chứng ở `.local/evidence/collabs/<id>-social.png`.

| Identity | Shopify | Collabs | Ghi chú |
| --- | --- | --- | --- |
| `0006`–`0009` | `verified` | `waiting_social` | Link xác minh đã mở ở lượt trước; lần mở lại báo link đã dùng, Admin không còn nhắc xác minh. Collabs đi qua **Create a passkey** bằng **Not now** rồi vào onboarding. |
| `0010` | `verified` | `waiting_social` | Lần bấm **Create account** đầu không mở Admin; form vẫn mở và chưa có thư nên đã bấm lại một lần bằng `retry-account`. Lượt sau qua thử thách Cloudflare rồi tới trial checkout; thư xác minh đến và account profile hiện **Verified**. |

Lượt này sửa script để tự bấm **Not now** ở màn hình passkey, nhận diện trang account profile là xác minh thành công, tải lại một lần khi Collabs trả shell trắng và thêm `retry-account` cho trường hợp Create account chưa mở Admin. Luồng cũng được gói thành runtime không gọi AI: `python scripts/sp_run.py --identities 6-10 --json`; chi tiết ở [shopify-runtime.md](shopify-runtime.md) và [handoff lô 0006–0010](../handoffs/2026-11-30-shopify-collabs-0006-0010.md).

Việc còn chờ: kết nối Instagram cho từng ID khi Anh giao, rồi nộp hồ sơ brand. Không đóng tab social, không reset profile.

### Điểm vào theo yêu cầu

| Khi Anh giao | Đi tới | Mốc dừng |
| --- | --- | --- |
| Một dải identity | [Runtime Shopify/Collabs](shopify-runtime.md) và [quy trình chuẩn](operations.md#quy-trình-chuẩn-cho-lô-identity) | Ghi riêng checkpoint Shopify và Collabs của từng ID. Mục tiêu của dải là `waiting_social`; chạy `python scripts/sp_run.py --identities N-M --json`. |
| Kết nối Instagram | [Thiết kế Instagram](instagram-automation.md) và [handoff tự động](../handoffs/2026-11-30-instagram-automation.md) | Collabs hiển thị **Connected** đúng handle và màn hình `waitlist_ineligible` |
| Nộp hồ sơ brand hoặc làm Ads | [Runtime apply brand](brand-apply.md) và [API Collabs](collabs-api.md) | `ap_survey` → `ap_draft` → `ap_apply --commit` → `ap_sync`; ghi bằng chứng theo từng brand |

Catalog, ghi hồ sơ, sổ cái và đối soát CSV đã có đường chạy local. Mốc nghiệm thu của merchant, Ads và vận hành thường trú nằm trong [checklist](vela-checklist.md). Xem [bản đồ điều hướng](navigation.md) để tìm file cần cập nhật. Báo cáo tổng hợp ba luồng ở [reports/2026-11-30-system-report.md](reports/2026-11-30-system-report.md).