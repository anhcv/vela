# Collabs Agent — Tài liệu công cụ

> Tài liệu sinh tự động từ chính mã nguồn CLI (`--help`, docstring, danh sách module).
> **Đã lược bỏ thông tin nhạy cảm**: email đăng nhập, API key, token/cookie, mật khẩu,
> UUID profile, IP proxy, ID tài khoản quảng cáo, user Windows, chuỗi kết nối DB.
> Mọi chỗ bị lược hiển thị dạng `user@example.com`, `***`, `IP:PORT`, `PROFILE_UUID`, `<CUSTOMER_ID>`.

## 1. Công cụ này là gì

Một CLI + thư viện Python điều phối toàn bộ vòng vận hành affiliate Shopify Collabs trên
nhiều tài khoản (hàng chục nghìn profile) thông qua anti-detect browser (GPM), proxy và
Google Ads:

* đăng nhập / giữ session / thu cookie Collabs,
* apply brand và lấy link affiliate,
* kéo – đối soát – gán payout,
* lập kế hoạch, import và tối ưu chiến dịch Google Ads,
* tính P&L (earned − cost) và báo cáo theo ngày,
* các tiện ích vận hành: mở profile cho người dùng thao tác, quản lý cửa sổ, fleet control.

Nguyên tắc thiết kế: **mọi thao tác ghi đều có cổng kiểm (gate) + dry-run**, thao tác đọc chạy
trực tiếp; job dài chạy nền, ghi log, có resume.

## 2. Yêu cầu môi trường

* Windows 10/11, Python 3.11+ (chạy trong `.venv` của repo).
* GPM Login đang chạy, API nội bộ ở cổng `9495`.
* Google Ads API đã cấp quyền (MCC + developer token) cho các lệnh nhóm `ads-*`.
* Kết nối DB thống kê dùng chung ở chế độ **chỉ đọc** cho hầu hết lệnh báo cáo.

## 3. Cách gọi

```bash
.venv/Scripts/python.exe collabs_agent.py --help
.venv/Scripts/python.exe collabs_agent.py <nhóm-lệnh> --help
```

Mọi lệnh đều có `--help`; các lệnh có thao tác ghi đều có `--dry-run` hoặc cổng xác nhận.

## 4. Kiến trúc mã nguồn

### Lõi / orchestration

| file | dòng | mô tả |
|---|---|---|
| `collabs_agent.py` | 6054 | Collabs Agent — manual/on-demand orchestrator. |
| `focus_guard.py` | 349 | FOCUS GUARD (bản trong TOOL — 30/09: wiring vào CLI, không còn là script rời). |
| `gpm_natural_window.py` | 297 | Mở cửa sổ GPM ở dạng "TỰ NHIÊN" để Boss thao tác bằng chuột/bàn phím. |

### Đăng nhập / session / cookie

| file | dòng | mô tả |
|---|---|---|
| `open_live_cookies.py` | 307 | MO NHIEU ACC COLLABS: import cookie live tu R2 -> GPM Global + Evomi proxy sticky. |
| `collabs_login_v3.py` | 3110 | Login Collabs v3 — bấm chuột thật + CHỜ h-captcha invisible sinh token trước |
| `keepalive.py` | 351 | Keepalive + Auto-Refresh cho Shopify Collabs sessions. |

### Apply / brand

| file | dòng | mô tả |
|---|---|---|
| `collabs_apply.py` | 431 | Apply hàng loạt vào brand trên Shopify Collabs — AI trả lời survey (deepseek-v4-flash). |

### Ads / P&L

| file | dòng | mô tả |
|---|---|---|
| `ads_api.py` | 6132 | Google Ads API — thay cho việc chạy script trong giao diện rồi tải Sheet về tay. |
| `ads_spend_today.py` | 186 | Chi phí ads HÔM NAY (múi giờ VN) theo từng account Collabs. |
| `ads_bot_planner_split_csv.py` | 2898 | — |
| `import_google_ads_csv_set.py` | 991 | Import a split Google Ads Editor CSV set with one resumable BatchJob. |
| `brand_pnl_window.py` | 198 | P&L theo BRAND cho N ngày — gộp dt_id -> brand, earned ĐẦY ĐỦ (tracked + untracked). |
| `ads_bid_apply.py` | 177 | Tang/ha bid keyword theo NHOM campaign (scope theo ten), co doc lai xac nhan. |

### Hạ tầng

| file | dòng | mô tả |
|---|---|---|
| `proxy_bridge.py` | 146 | Generic no-auth bridge -> upstream HTTP/HTTPS proxy with Basic auth (CONNECT relay). |
| `captcha_solver.py` | 1425 | Captcha Solver — giải hCaptcha qua API dịch vụ, cho automation đa luồng + proxy. |
| `sync_shared_db.py` | 182 | Dong bo SQLite (may chinh dang chay) -> MariaDB (DB dung chung). |

## 5. Tham chiếu lệnh (CLI reference)

### 5.0 Gốc

```text
2026-11-28T12:54:49.236+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout] START; Hermes pane requires terminal(background=true); registry is metadata only
2026-11-28T12:54:49.266+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout] usage: collabs_agent.py [-h]
2026-11-28T12:54:49.266+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         {connect-ig-cookie-batch,ig-revive-resume,ig-revive,connect-ig-roundrobin,email-swap,init,seed,status,api-read,run,db,sync,window,fleet,ads-today,tick,tile,merch,resend-verify-mail,jev,captcha,remap,temp,survey-preview,payout-email-scan,resolve-myshopify,dt-stop-gate,mail-health,check-mail,ig-mail,ui,social,clonefbig,signup,signup-canary,signup-driver,s2-run-queue,exists-check,data-report,relogin-local,s2-history,relogin,s1,lock,s1-keepalive,s1-schedule,s2,s1-harvest,pane,s1-live,imap,2fa,s2-stop,watch,acc-status,apply-gap,resolve-dt,ping-vault,ops,daily,track,open-live}
2026-11-28T12:54:49.267+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         ...
2026-11-28T12:54:49.267+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout] 
2026-11-28T12:54:49.268+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout] Collabs Agent orchestrator
2026-11-28T12:54:49.268+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout] 
2026-11-28T12:54:49.268+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout] positional arguments:
2026-11-28T12:54:49.269+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]   {connect-ig-cookie-batch,ig-revive-resume,ig-revive,connect-ig-roundrobin,email-swap,init,seed,status,api-read,run,db,sync,window,fleet,ads-today,tick,tile,merch,resend-verify-mail,jev,captcha,remap,temp,survey-preview,payout-email-scan,resolve-myshopify,dt-stop-gate,mail-health,check-mail,ig-mail,ui,social,clonefbig,signup,signup-canary,signup-driver,s2-run-queue,exists-check,data-report,relogin-local,s2-history,relogin,s1,lock,s1-keepalive,s1-schedule,s2,s1-harvest,pane,s1-live,imap,2fa,s2-stop,watch,acc-status,apply-gap,resolve-dt,ping-vault,ops,daily,track,open-live}
2026-11-28T12:54:49.270+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     connect-ig-cookie-batch
2026-11-28T12:54:49.270+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         TRANTANHUY cookie-only bounded batch; eight isolated
2026-11-28T12:54:49.270+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         lanes, no S2
2026-11-28T12:54:49.270+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     ig-revive-resume    Supervise scoped IG revival and finish the existing
2026-11-28T12:54:49.271+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         TRANTANHUY connect ledger
2026-11-28T12:54:49.271+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     ig-revive           Recover IG GPM sessions for TRANTANHUY without
2026-11-28T12:54:49.271+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         resetting round-robin progress
2026-11-28T12:54:49.272+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     connect-ig-roundrobin
2026-11-28T12:54:49.272+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         TRANTANHUY durable 4-lane round robin; --help for
2026-11-28T12:54:49.272+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         options
2026-11-28T12:54:49.273+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     email-swap          Đổi domain email acc Shopify hàng loạt (giữ local-
2026-11-28T12:54:49.273+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         part) + rename GPM/DB
2026-11-28T12:54:49.273+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     api-read            read-only: doc 1 query cua 1 acc bang cookie da luu,
2026-11-28T12:54:49.274+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         KHONG ghi DB, KHONG relogin
2026-11-28T12:54:49.274+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     db                  trang thai/tich hop DB Collabs + mang overlay (pc4)
2026-11-28T12:54:49.274+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     sync                dong bo CODE estate giua may chu <-> may tram
2026-11-28T12:54:49.274+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         (pack/serve/pull/status)
2026-11-28T12:54:49.274+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     window              cua so Chrome cua GPM: hien/liet ke/an (Boss chot
2026-11-28T12:54:49.276+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         13/10)
2026-11-28T12:54:49.276+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     fleet               A2A fleet control: status/ask/read/alive/discover
2026-11-28T12:54:49.276+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     ads-today           chi phi ads HOM NAY theo account (LIVE Google Ads API)
2026-11-28T12:54:49.277+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     merch               Amazon Merch operations control plane
2026-11-28T12:54:49.277+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     resend-verify-mail  gửi lại mail verify payout (domain không đọc được hòm
2026-11-28T12:54:49.277+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         mail)
2026-11-28T12:54:49.278+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     jev                 TypeSafe Jev (System One) — email triage shadow
2026-11-28T12:54:49.278+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     captcha             hCaptcha solver (token API) — đa luồng + proxy
2026-11-28T12:54:49.278+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     remap               sửa dt_map: placeholder '(unmapped)' → acc thật theo
2026-11-28T12:54:49.279+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         domain (+ dt_exclusions)
2026-11-28T12:54:49.279+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     temp                don Temp/relogin_profiles (profile Chrome cua phien
2026-11-28T12:54:49.279+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         login cu)
2026-11-28T12:54:49.280+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     survey-preview      xem trước câu trả lời apply (câu hỏi THẬT từ API) cho
2026-11-28T12:54:49.280+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         brand — KHÔNG nộp
2026-11-28T12:54:49.280+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     payout-email-scan   đọc HỘP THƯ tìm mail payout Collabs (acc nào cần add
2026-11-28T12:54:49.281+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         bank / đã add)
2026-11-28T12:54:49.281+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     resolve-myshopify   phân giải *.myshopify.com về domain gốc của store
2026-11-28T12:54:49.281+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         (luật Boss 11/10/2026)
2026-11-28T12:54:49.281+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     dt-stop-gate        cổng dt_id DỪNG theo API (brand_meta.status/state) +
2026-11-28T12:54:49.281+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         registry — nguồn thay cho mail (Boss 19/10)
2026-11-28T12:54:49.282+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     mail-health         watchdog hộp thư: mail Shopify về inbox + token/quota
2026-11-28T12:54:49.282+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         đọc code
2026-11-28T12:54:49.282+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     check-mail          validate email qua check-mail.org v2
2026-11-28T12:54:49.283+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         (block/risk/disposable) — cache 1h, fail open
2026-11-28T12:54:49.284+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     ig-mail             đọc hộp thư temp mail của IG (tempmail.lol) theo token
2026-11-28T12:54:49.284+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     ui                  điều khiển UI desktop qua Orca (accessibility tree,
2026-11-28T12:54:49.285+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         không cần toạ độ)
2026-11-28T12:54:49.285+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     social              IG/FB affiliate content factory (ig_affiliate_bot)
2026-11-28T12:54:49.285+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     clonefbig           API clonefbig.com — mua IG tu dong
2026-11-28T12:54:49.285+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         (profile|products|product|order|buy)
2026-11-28T12:54:49.285+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     signup              Signup Collabs full pipeline: IG moi -> Professional
2026-11-28T12:54:49.286+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         -> signup -> connect IG -> cookie DB (1 IG = 1 acc;
2026-11-28T12:54:49.286+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         residential STICKY default)
2026-11-28T12:54:49.286+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     signup-canary       FINITE bounded canary: --count 8 --lanes 4 qua Evomi
2026-11-28T12:54:49.287+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         residential STICKY per-account (dung count slot, toi
2026-11-28T12:54:49.287+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         da lanes lane song song, roi DUNG)
2026-11-28T12:54:49.287+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     signup-driver       DRIVER signup LIÊN TỤC v3 (BOSS 07/11): 3 egress tách
2026-11-28T12:54:49.288+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         biệt 5G(1) | proxy xoay A(1) | B(1), reset IP chỉ khi
2026-11-28T12:54:49.288+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         dính 429
2026-11-28T12:54:49.288+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s2-run-queue        S2 queue isolated; success requires fresh DB cookie +
2026-11-28T12:54:49.289+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         Q_ME
2026-11-28T12:54:49.289+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     exists-check        Lọc acc TỒN TẠI trên Shopify trước khi S2 (HTTP-only,
2026-11-28T12:54:49.289+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         không Chrome)
2026-11-28T12:54:49.290+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     data-report         Data resi thuc do (MB/lượt, MB/acc) + chi phi VND tu
2026-11-28T12:54:49.290+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         data_usage.jsonl
2026-11-28T12:54:49.291+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     relogin-local       S2 CHÍNH: login cookie bằng Chrome thật + ẩn danh +
2026-11-28T12:54:49.291+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         Evomi sticky
2026-11-28T12:54:49.291+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s2-history          xem lịch sử các lượt S2 (bảng s2_runs) — không cần lục
2026-11-28T12:54:49.291+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         log
2026-11-28T12:54:49.292+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     relogin             login lấy cookie cho cohort (relogin + harvest) — 1
2026-11-28T12:54:49.292+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         cửa vào chuẩn
2026-11-28T12:54:49.293+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s1                  S1 PING-ONLY: nuôi cookie tập LIVE (1 acc = 1 request,
2026-11-28T12:54:49.293+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         KHÔNG harvest)
2026-11-28T12:54:49.293+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     lock                KHOÁ CHUNG 2 chiều (outputs/collabs_exec.lock):
2026-11-28T12:54:49.293+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         status/check/release — job Shopify nào cũng phải kiểm
2026-11-28T12:54:49.293+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         trước khi mở lane
2026-11-28T12:54:49.294+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s1-keepalive        S1 nuôi cookie THEO LỊCH: 1 lượt ping-only + khoá
2026-11-28T12:54:49.294+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         chống chồng lượt + ghi lịch sử
2026-11-28T12:54:49.294+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s1-schedule         Cài/gỡ/xem lịch S1 nuôi cookie (mặc định 2 giờ/lần)
2026-11-28T12:54:49.295+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s2                  S2 relogin acc DIE: vòng tự động (mặc định) hoặc 1
2026-11-28T12:54:49.295+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         lane cookie-only
2026-11-28T12:54:49.295+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s1-harvest          S1-HARVEST (lệnh Boss riêng): lấy brand/đơn/khoản của
2026-11-28T12:54:49.295+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         acc LIVE
2026-11-28T12:54:49.295+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     pane                PANE tiến trình cho MỌI job (Boss 15/10): bám log,
2026-11-28T12:54:49.297+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         nhịp 15s khi log im, tự thoát khi job xong
2026-11-28T12:54:49.297+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s1-live             pane log LIVE của S1: in từng acc + nhịp 15s (để Boss
2026-11-28T12:54:49.297+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         xem tiến trình)
2026-11-28T12:54:49.297+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     imap                xem/dọn slot kết nối IMAP dùng chung giữa các lane
2026-11-28T12:54:49.298+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     2fa                 2FA TOTP: xem/nhập/thử mã authenticator của acc (lấy
2026-11-28T12:54:49.298+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         secret trong DB)
2026-11-28T12:54:49.299+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     s2-stop             dừng S2 ĐÚNG CÁCH: kill cả tiến trình cha và worker
2026-11-28T12:54:49.299+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         con oneNN.py (để lại worker chạy code cũ là bẫy hay
2026-11-28T12:54:49.299+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         gặp)
2026-11-28T12:54:49.300+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     watch               giám sát liên tục tool (job
2026-11-28T12:54:49.300+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         S2/DB/acc_status/captcha/IMAP/tài nguyên)
2026-11-28T12:54:49.301+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     acc-status          đếm LIVE/DIE + xuất TỆP S1 (outputs/s1_targets.txt) —
2026-11-28T12:54:49.301+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         chỉ đọc, không ping
2026-11-28T12:54:49.301+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     apply-gap           đo lần cuối apply của từng acc + bao nhiêu ngày thì
2026-11-28T12:54:49.302+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         acc mở lại slot (đọc lịch sử DB + slot thật trong log
2026-11-28T12:54:49.303+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         lượt apply) -> CSV
2026-11-28T12:54:49.303+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     resolve-dt          giải dt_id cho các dòng dt_map còn thiếu — lượt RIÊNG,
2026-11-28T12:54:49.303+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         đa luồng, cache trong tiến trình (harvest 1 acc từ
2026-11-28T12:54:49.303+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         435s -> ~15s khi tách ra)
2026-11-28T12:54:49.303+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     ping-vault          ping THẲNG cookie từ file vault (1 request Q_ME/acc)
2026-11-28T12:54:49.304+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         -> LIVE ghi DB cho S1, DIE đẩy S2; max luồng = max
2026-11-28T12:54:49.304+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         proxy, FIFO proxy
2026-11-28T12:54:49.304+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     ops                 Collabs Ops UI: trạng thái / bật autostart / mở / tắt
2026-11-28T12:54:49.304+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         (dùng cho MÁY TRẠM pc3/pc4 — job chạy tại máy đó, chỉ
2026-11-28T12:54:49.304+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         ghi DB về máy chủ)
2026-11-28T12:54:49.306+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     daily               DAILY ONBOARD 100 acc/ngay (Boss 21/10):
2026-11-28T12:54:49.306+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         signup->verify->mua IG->connect->apply->Telegram. Chi
2026-11-28T12:54:49.306+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         chay khung 20:00-04:00 VN (= 9h-17h ET).
2026-11-28T12:54:49.307+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     track               Google Ads click tracking + offline sale upload +
2026-11-28T12:54:49.307+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         dashboard: clear/upload/dash/shot
2026-11-28T12:54:49.307+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]     open-live           mở hàng loạt acc Collabs: import cookie live R2 -> GPM
2026-11-28T12:54:49.308+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]                         Global + proxy Evomi sticky (1 acc = 1 proxy)
2026-11-28T12:54:49.308+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout] 
2026-11-28T12:54:49.308+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout] options:
2026-11-28T12:54:49.309+07:00 [job=20261128_125449_231243_4f6f6334c333] [lane=main] [stdout]   -h, --help            show this help message and exit```

### 5.1 Danh sách lệnh

`connect-ig-cookie-batch`, `ig-revive-resume`, `ig-revive`, `connect-ig-roundrobin`, `email-swap`, `init`, `seed`, `status`, `api-read`, `run`, `db`, `sync`, `window`, `fleet`, `ads-today`, `tick`, `tile`, `merch`, `resend-verify-mail`, `jev`, `captcha`, `remap`, `temp`, `survey-preview`, `payout-email-scan`, `resolve-myshopify`, `dt-stop-gate`, `mail-health`, `check-mail`, `ig-mail`, `ui`, `social`, `clonefbig`, `signup`, `signup-canary`, `signup-driver`, `s2-run-queue`, `exists-check`, `data-report`, `relogin-local`, `s2-history`, `relogin`, `s1`, `lock`, `s1-keepalive`, `s1-schedule`, `s2`, `s1-harvest`, `pane`, `s1-live`, `imap`, `2fa`, `s2-stop`, `watch`, `acc-status`, `apply-gap`, `resolve-dt`, `ping-vault`, `ops`, `daily`, `track`, `open-live`

### `connect-ig-cookie-batch`

```text
usage: collabs_agent.py [-h] [--ig-file IG_FILE] [--lane LANE]
                        [--attempt ATTEMPT] [--root ROOT]

Bounded TRANTANHUY cookie-only batch, using the proven connect recipe. No S2,
buying, password login or challenge solving. Credentials never enter evidence.

options:
  -h, --help         show this help message and exit
  --ig-file IG_FILE
  --lane LANE
  --attempt ATTEMPT
  --root ROOT
```

### `ig-revive-resume`

```text
2026-11-28 12:55:01 ROUNDROBIN REVIVE existing-snapshot gate done=0/0 rate=n/a ETA=n/a (Q_ME+INSTAGRAM, proxy-only)
2026-11-28 12:55:18 ROUNDROBIN REVIVE requeue done=0/15; lifetime attempt counts, associations and cursor retained
2026-11-28 12:55:18 ROUNDROBIN REVIVE RESUME cycle=1 run=rr-revive-20261128-125518 connect=10 S2=one-controller-x4; no progress reset

[!] AssertionError:
```

### `ig-revive`

```text
usage: collabs_agent.py [-h] [--group {TRANTANHUY}] [--worker WORKER]
                        [--limit LIMIT] [--lanes {1,2,3,4,5,6,7,8,9,10}]
                        [--all] [--handles HANDLES] [--include-missing-failed]

Scoped IG GPM session recovery; no purchases, APPLY, S1 or Ads. Use
collabs_agent.py ig-revive --group TRANTANHUY. Pool updates use the same
kernel mutex and atomic store as the round-robin controller, with compare-and-
swap.

options:
  -h, --help            show this help message and exit
  --group {TRANTANHUY}
  --worker WORKER
  --limit LIMIT
  --lanes {1,2,3,4,5,6,7,8,9,10}
  --all
  --handles HANDLES     Exact comma-separated IG handles to retry; other IGs
                        untouched
  --include-missing-failed
                        Reuse/create GPM IG profiles for handles that failed
                        in the stopped run
```

### `connect-ig-roundrobin`

```text
usage: collabs_agent.py [-h] [--prepare] [--attempt ATTEMPT] [--resume]
                        [--run-id RUN_ID]

options:
  -h, --help         show this help message and exit
  --prepare
  --attempt ATTEMPT
  --resume           explicitly reopen admission after reconciling prior owned
                     attempts
  --run-id RUN_ID
```

### `email-swap`

```text
usage: collabs_agent.py [-h] [--group {TRANTANHUY}]
                        [--from-domain {cafemailbox.com}]
                        [--to-domain {<mail-domain>}]
                        [--pairs-file PAIRS_FILE] [--lanes LANES]
                        [--limit LIMIT] [--apply | --dry-run] [--skip-ads]
                        [--boss-order BOSS_ORDER]
                        [--boss-order-at BOSS_ORDER_AT]

Scoped email swap; dry-run unless --apply

options:
  -h, --help            show this help message and exit
  --group {TRANTANHUY}
  --from-domain {cafemailbox.com}
  --to-domain {<mail-domain>}
  --pairs-file PAIRS_FILE, --pairs PAIRS_FILE
  --lanes LANES
  --limit LIMIT
  --apply
  --dry-run
  --skip-ads
  --boss-order BOSS_ORDER
  --boss-order-at BOSS_ORDER_AT
```

### `init`

```text
usage: collabs_agent.py init [-h]

options:
  -h, --help  show this help message and exit
```

### `seed`

```text
usage: collabs_agent.py seed [-h] [--emails EMAILS]
                             [--cadence {daily,3d,5d,7d}]

options:
  -h, --help            show this help message and exit
  --emails EMAILS
  --cadence {daily,3d,5d,7d}
```

### `status`

```text
usage: collabs_agent.py status [-h]

options:
  -h, --help  show this help message and exit
```

### `api-read`

```text
usage: collabs_agent.py api-read [-h] --email EMAIL [--proxy PROXY]
                                 [--proxy-file PROXY_FILE]

options:
  -h, --help            show this help message and exit
  --email EMAIL         email acc (cookie da luu trong sessions)
  --proxy PROXY         proxy don: host:port:user:pass
  --proxy-file PROXY_FILE
                        file proxy list (lay dong dau tien khong comment)
```

### `run`

```text
usage: collabs_agent.py run [-h] [--emails EMAILS] [--file FILE] [--check]
                            [--email EMAIL] [--count COUNT]
                            [--threads THREADS] [--domain DOMAIN]
                            [--group GROUP] [--workers WORKERS]
                            [--accounts ACCOUNTS] [--all]
                            [--login-workers LOGIN_WORKERS] [--rounds ROUNDS]
                            [--no-phase2] [--no-getlink]
                            [--getlink-workers GETLINK_WORKERS]
                            [--getlink-all]
                            [--getlink-limit-per-acc GETLINK_LIMIT_PER_ACC]
                            [--no-login] [--no-tile] [--no-hold]
                            [--inject-cookies] [--inject-restart] [--no-loop]
                            [--due] [--interval-h INTERVAL_H] [--sleep SLEEP]
                            [--wifi] [--with-verify] [--connect-ig]
                            [--ig-ids ig-008,ig-009]
                            [--route {5g,wifi,auto,local}] [--reset-429]
                            [--profiles PROFILES] [--paste [PASTE ...]]
                            [--ping [PING ...]] [--with-apply]
                            [--max-scan MAX_SCAN] [--limit LIMIT]
                            [--brands-per-account BRANDS_PER_ACCOUNT]
                            [--assignment-file ASSIGNMENT_FILE]
                            [--brand-file BRAND_FILE]
                            [--rotation-state ROTATION_STATE] [--brand BRAND]
                            [--dt-id DT_ID] [--dt-ids DT_IDS]
                            [--max-cpc MAX_CPC]
                            [--legacy-scale-bid LEGACY_SCALE_BID]
                            [--budget BUDGET] [--min-volume MIN_VOLUME]
                            [--max-kw MAX_KW] [--prefix PREFIX] [--out OUT]
                            [--customer-id CUSTOMER_ID] [--apply]
                            [--enable-after-import] [--date DATE]
                            [--rate RATE] [--min-cost MIN_COST]
                            [--ads-action {report,plan,discovery,audit}]
                            [--days DAYS] [--shift SHIFT]
                            [--scale-roas SCALE_ROAS]
                            [--min-orders MIN_ORDERS] [--kill-roas KILL_ROAS]
                            [--top TOP] [--spend-only] [--csv-out CSV_OUT]
                            [--emails-file VCHECK_FILE] [--csv-in CSV_IN]
                            [--json-out JSON_OUT] [--domains DOMAINS]
                            [--with-cookie] [--hours HOURS] [--cookie-clean]
                            [--proxy-file PROXY_FILE] [--since SINCE]
                            [--sticky-session] [--gateway GATEWAY]
                            [--session-lifetime SESSION_LIFETIME]
                            {signup,onboard,verify-email,connect-ig,ig-ping,ig-pool-sync,ig-professional,apply,get-link,camp,harvest,open,revive,pnl,google-ads,payout,partner,keepalive,live-cookies,negkw,import-cookies,violation,violation-check,category-block}

positional arguments:
  {signup,onboard,verify-email,connect-ig,ig-ping,ig-pool-sync,ig-professional,apply,get-link,camp,harvest,open,revive,pnl,google-ads,payout,partner,keepalive,live-cookies,negkw,import-cookies,violation,violation-check,category-block}

options:
  -h, --help            show this help message and exit
  --emails EMAILS
  --file FILE           import-cookies: file export cookie (mỗi dòng
                        email|cookie_string)
  --check               import-cookies: chỉ kiểm tra format file, KHÔNG ghi DB
  --email EMAIL
  --count COUNT
  --threads THREADS
  --domain DOMAIN
  --group GROUP
  --workers WORKERS
  --accounts ACCOUNTS   negkw: customer_id ngăn bằng dấu phẩy, hoặc 'all'
  --all                 negkw: gắn cả campaign PAUSED (mặc định chỉ ENABLED)
  --login-workers LOGIN_WORKERS
  --rounds ROUNDS
  --no-phase2           harvest: chỉ chạy pha 1 (HTTP), không login lại acc
                        no-cookie
  --no-getlink          harvest: TẮT pha get-link 2 nhánh sau harvest (mặc
                        định BẬT)
  --getlink-workers GETLINK_WORKERS
                        harvest: số luồng cho pha get-link (0 = tự chọn, tối
                        đa 20)
  --getlink-all         harvest: get-link TOÀN BỘ file email, không lọc needs-
                        link/cap 300 acc
  --getlink-limit-per-acc GETLINK_LIMIT_PER_ACC
                        harvest: trần partnership xử lý mỗi acc ở pha get-link
                        (0 = hết)
  --no-login            open: chỉ mở cửa sổ (không chạy flow login)
  --no-tile             open: không tự xếp lưới cửa sổ sau khi mở
  --no-hold             open: mở xong là THOÁT (mặc định GIỮ tiến trình sống
                        để cửa sổ Chrome không bị đóng theo — hết tiến trình
                        là Chrome tắt)
  --inject-cookies      open: KHÔNG login mật khẩu — nạp cookie phiên từ DB
                        (sessions) vào profile đang mở rồi giữ cửa sổ (dùng
                        khi acc 2FA/captcha không qua được mà cookie còn sống)
  --inject-restart      open --inject-cookies: đóng context cũ (tab
                        chết/ContextLostError) rồi start lại sạch
  --no-loop             revive: chỉ chạy 1 vòng rồi dừng (mặc định chạy liên
                        tục)
  --due                 keepalive: chế độ KEEPER — chỉ ping acc ĐẾN HẠN (due-
                        scheduler)
  --interval-h INTERVAL_H
                        keepalive --due: chu kỳ ping mỗi acc tính bằng giờ
                        (mặc định 8)
  --sleep SLEEP         keepalive --due: nghỉ giữa các vòng (giây, mặc định
                        60)
  --wifi                harvest: dùng route WiFi/local, không yêu cầu 5G
  --with-verify         onboard: chạy LUÔN bước xác minh email sau khi tạo acc
                        (mặc định TẮT — verify-email chạy riêng cho nhanh)
  --connect-ig          onboard: nối Instagram NGAY trong phiên signup (1 acc
                        chỉ mở Chrome 1 lần). Mặc định TẮT — chỉ tạo acc
  --ig-ids ig-008,ig-009
                        connect-ig: CHỈ dùng đúng danh sách IG này (id trong
                        ig_cookies.json). Bỏ trống = mọi IG còn bật (entry
                        'enabled': false bị loại)
  --route {5g,wifi,auto,local}
                        connect-ig/ig-ping: ÉP route mạng (Boss 16/10: connect
                        IG phải dùng 5G = '5g' -> 5G cứng, 5G chết thì DỪNG,
                        không fallback Wi-Fi)
  --reset-429           connect-ig: gặp 429 thì RESET modem 5G NGAY (đổi IP) —
                        COLLABS_5G_IMMEDIATE_RECOVERY=1
  --profiles PROFILES   ig-ping: email profile GPM cho từng lane, ngăn bằng
                        dấu phẩy
  --paste [PASTE ...]   ig-ping: file paste IG của Boss
                        (handle|pass|2fa|cookie|email)
  --ping [PING ...]     ig-pool-sync: file kết quả ping (.json/.jsonl) để
                        bật/tắt pool IG
  --with-apply          onboard: chạy LUÔN bước apply sau khi tạo acc (mặc
                        định TẮT — apply chạy riêng)
  --max-scan MAX_SCAN
  --limit LIMIT
  --brands-per-account BRANDS_PER_ACCOUNT
                        apply: số brand giao mỗi acc để scan (mặc định 60;
                        submit vẫn cap theo slot trống)
  --assignment-file ASSIGNMENT_FILE
                        apply: dùng plan JSON có sẵn thay vì tự lập global
                        rotation
  --brand-file BRAND_FILE
                        apply: CSV (gid,name) — chỉ apply đúng danh sách brand
                        này, thay vì toàn catalog (vẫn qua gate
                        blacklist/skipped_brand)
  --rotation-state ROTATION_STATE
                        apply: file state global cursor (mặc định
                        agent_apply_rotation_state.json)
  --brand BRAND
  --dt-id DT_ID
  --dt-ids DT_IDS       nhiều dt_id ngăn bằng dấu phẩy (dựng 1 bundle nhiều
                        camp)
  --max-cpc MAX_CPC     optional lower CPC cap; 0 lets lifecycle policy decide
  --legacy-scale-bid LEGACY_SCALE_BID
                        authorized legacy Scale CPC override (VND)
  --budget BUDGET
  --min-volume MIN_VOLUME
  --max-kw MAX_KW
  --prefix PREFIX
  --out OUT
  --customer-id CUSTOMER_ID
  --apply
  --enable-after-import
                        camp: sau import bật đủ 4 lớp (campaign/ad
                        group/keyword/RSA) + set budget 10tr/ngày
  --date DATE
  --rate RATE
  --min-cost MIN_COST
  --ads-action {report,plan,discovery,audit}
                        google-ads: report/plan/discovery/audit (read-only)
  --days DAYS           google-ads: số ngày cost/earned
  --shift SHIFT         google-ads: earned dịch sau cost bao nhiêu ngày
  --scale-roas SCALE_ROAS
                        google-ads: chỉ scale khi ROAS lớn hơn ngưỡng này
  --min-orders MIN_ORDERS
                        google-ads: chỉ scale khi orders lớn hơn ngưỡng này
  --kill-roas KILL_ROAS
                        google-ads: bucket kill khi ROAS thấp hơn ngưỡng này
  --top TOP             google-ads: số dt tối đa mỗi bảng
  --spend-only
  --csv-out CSV_OUT
  --emails-file VCHECK_FILE
                        violation-check: file danh sach email can doi chieu
  --csv-in CSV_IN       violation: danh sÃ¡ch CSV quÃ©t mail (pháº©y), máº·c
                        Ä‘á»‹nh cÃ¡c file
                        outputs/accs_community_guidelines*.csv
  --json-out JSON_OUT
  --domains DOMAINS     live-cookies: danh sách domain ngăn bằng dấu
                        phẩy/space (vd a.com,b.com)
  --with-cookie         live-cookies: ghi `email|cookie_string` (đúng format
                        import-cookies đọc)
  --hours HOURS         live-cookies: chỉ acc có cookie touch trong N giờ gần
                        nhất (TTL phiên ~9h)
  --cookie-clean        live-cookies: định nghĩa live = acc CHƯA TỪNG lỗi
                        phiên (last_error rỗng), bỏ mốc thời gian
  --proxy-file PROXY_FILE
                        harvest/keepalive: file proxy host:port:user:pass
                        (sticky theo email)
  --since SINCE         keepalive: chỉ ping acc có last_ok/saved_at >= YYYY-
                        MM-DD (mặc định: hôm nay UTC)
  --sticky-session      apply/harvest: gateway sticky — mỗi acc 1 session = 1
                        IP (session md5(email))
  --gateway GATEWAY     file gateway host:port:user:pass (mặc định
                        outputs/proxies_evomi_gateway.txt)
  --session-lifetime SESSION_LIFETIME
                        phút sống của phiên sticky (Evomi tối đa 1440)
```

### `db`

```text
usage: collabs_agent.py db [-h] [--set SET] [--server-ip SERVER_IP]
                           [--out OUT]
                           [{status,vpn,class,kit,audit}]

positional arguments:
  {status,vpn,class,kit,audit}

options:
  -h, --help            show this help message and exit
  --set SET             class: ssot | local | client:<ten>
  --server-ip SERVER_IP
                        kit: IP tailnet cua may chinh
  --out OUT             kit: duong dan file zip
```

### `sync`

```text
usage: collabs_agent.py sync [-h] [--source SOURCE] [--port PORT] [--pack]
                             [--prune] [--restart-ops]
                             [{pack,serve,pull,status,restart-ops}]

positional arguments:
  {pack,serve,pull,status,restart-ops}

options:
  -h, --help            show this help message and exit
  --source SOURCE       URL may chu (vd http://desktop-
                        <tailnet-host>:8898/)
  --port PORT           serve: cong (mac dinh 8898)
  --pack                serve: dong goi lai truoc khi phuc vu
  --prune               pull: xoa file code khong con tren server (co backup)
  --restart-ops         pull: tu khoi dong lai Collabs Ops neu server.py doi
```

### `window`

```text
usage: collabs_agent.py window [-h] [--ports PORTS] [{show,list,hide,natural}]

positional arguments:
  {show,list,hide,natural}

options:
  -h, --help            show this help message and exit
  --ports PORTS         chi ap dung cho cac cong debug nay (vd 50658,63066) +
                        go focus-guard
```

### `fleet`

```text
usage: collabs_agent.py fleet [-h]
                              [{status,ask,read,alive,discover}] [target] ...

positional arguments:
  {status,ask,read,alive,discover}
  target                ask/read/alive: tên peer, 'all', hoặc capability
  text                  ask/read: câu hỏi / yêu cầu đọc (gộp bằng dấu cách)

options:
  -h, --help            show this help message and exit
```

### `ads-today`

```text
usage: collabs_agent.py ads-today [-h] --accs ACCS [--date DATE] [--verbose]

options:
  -h, --help   show this help message and exit
  --accs ACCS  email cach nhau dau phay
  --date DATE  TODAY | YESTERDAY | YYYY-MM-DD
  --verbose
```

### `tick`

```text
usage: collabs_agent.py tick [-h] [--workers WORKERS]
                             [--login-workers LOGIN_WORKERS] [--rounds ROUNDS]

options:
  -h, --help            show this help message and exit
  --workers WORKERS
  --login-workers LOGIN_WORKERS
  --rounds ROUNDS
```

### `tile`

```text
usage: collabs_agent.py tile [-h] [--watch WATCH] [--gap GAP] [--all-screens]
                             [--include-minimized]

options:
  -h, --help           show this help message and exit
  --watch WATCH        tile: giây giữa 2 lần xếp lại (0 = xếp 1 lần)
  --gap GAP            tile: khoảng cách px giữa các ô
  --all-screens        tile: trải lưới toàn bộ virtual desktop (nhiều màn
                       hình)
  --include-minimized  tile: gồm cả cửa sổ đang minimize
```

### `merch`

```text
usage: collabs_agent.py merch [-h] ...

positional arguments:
  merch_args  tham số chuyển tiếp tới merch_agent.py

options:
  -h, --help  show this help message and exit
```

### `resend-verify-mail`

```text
usage: collabs_agent.py resend-verify-mail [-h] [--email EMAIL]
                                           [--json-out JSON_OUT]

options:
  -h, --help           show this help message and exit
  --email EMAIL        email acc (lặp lại được, hoặc ngăn cách bằng dấu phẩy)
  --json-out JSON_OUT
```

### `jev`

```text
usage: collabs_agent.py jev [-h] ...

positional arguments:
  jev_args    tham số chuyển tiếp tới jev_api.py (selftest / triage ...)

options:
  -h, --help  show this help message and exit
```

### `captcha`

```text
usage: collabs_agent.py captcha [-h] ...

positional arguments:
  captcha_args  tham số chuyển tiếp tới captcha_solver.py (keys / balance /
                solve / selftest / report / wave)

options:
  -h, --help    show this help message and exit
```

### `remap`

```text
usage: collabs_agent.py remap [-h] [--days DAYS] [--all] [--apply]
                              [--json-out JSON_OUT]

options:
  -h, --help           show this help message and exit
  --days DAYS          cửa sổ dt_id cần soi (mặc định 7 ngày gần nhất có cost)
  --all                làm cho MỌI dt_id có cost (không chỉ cửa sổ)
  --apply              ghi thật (mặc định dry-run). Rollback:
                       outputs/dtmap_repair_rollback_*.csv
  --json-out JSON_OUT  ghi plan/kết quả ra JSON
```

### `temp`

```text
usage: collabs_agent.py temp [-h] ...

positional arguments:
  temp_args   prune [--apply] [--keep-hours N] [--min-mb N] [--force] (mặc
              định dry-run)

options:
  -h, --help  show this help message and exit
```

### `survey-preview`

```text
usage: collabs_agent.py survey-preview [-h] [--brand BRAND]
                                       [--account ACCOUNT] [--limit LIMIT]

options:
  -h, --help         show this help message and exit
  --brand BRAND      tên brand hoặc GID (mặc định: Valorosa + Dimple & Divot)
  --account ACCOUNT  email acc lấy persona (mặc định: acc live đầu tiên)
  --limit LIMIT
```

### `payout-email-scan`

```text
usage: collabs_agent.py payout-email-scan [-h] [--days DAYS] [--limit LIMIT]

options:
  -h, --help     show this help message and exit
  --days DAYS    cửa sổ ngày (mặc định 21)
  --limit LIMIT  số mail tối đa mỗi từ khoá
```

### `resolve-myshopify`

```text
usage: collabs_agent.py resolve-myshopify [-h] [--limit LIMIT]
                                          [--workers WORKERS] [--refresh]
                                          [--quiet] [--write-back] [--apply]

options:
  -h, --help         show this help message and exit
  --limit LIMIT      giới hạn số store (test nhanh)
  --workers WORKERS  số luồng curl song song
  --refresh          phân giải lại từ đầu (bỏ map cũ)
  --quiet            chỉ in tổng kết
  --write-back       quét dt_map: ghi domain gốc vào dt_map + BL store không
                     phân giải được (cần --apply để ghi)
  --apply            ghi thật (mặc định dry-run) khi dùng --write-back
```

### `dt-stop-gate`

```text
usage: collabs_agent.py dt-stop-gate [-h] [--days DAYS] [--out OUT]
                                     [--dry-run] [--pause] [--audit]
                                     [--candidates]
                                     [--standing-order STANDING_ORDER]

options:
  -h, --help            show this help message and exit
  --days DAYS           cửa sổ xét dt đang tiêu tiền
  --out OUT             file danh sách dt_id (mặc định
                        outputs/dt_stop_gate.txt)
  --dry-run             chỉ in, không ghi registry/file
  --pause               gọi ads_api.py pause-dt --apply (theo lệnh thường trực
                        của Boss)
  --audit               đo lại LIVE xem còn camp ENABLED thuộc dt đã dừng
                        (rc=1 nếu sót trên acc sống)
  --candidates          liệt kê dt tiêu tiền mà 0 đồng hoa hồng (trình Boss,
                        không tự tắt)
  --standing-order STANDING_ORDER
                        key lệnh thường trực trong
                        outputs/boss_standing_orders.json
```

### `mail-health`

```text
usage: collabs_agent.py mail-health [-h] [--days DAYS] [--always] [--deep]
                                    [--json] [--domains]
                                    [--probe-domain DOMAIN]
                                    [--unblock-domain DOMAIN]

options:
  -h, --help            show this help message and exit
  --days DAYS           cửa sổ chính (ngày)
  --always              in cả khi mọi thứ OK
  --deep                kiểm từng domain (chậm hơn)
  --json                xuất JSON
  --domains             xem danh sách domain chặn OTP
                        (otp_blocked_domains.json + bằng chứng đo)
  --probe-domain DOMAIN
                        đếm thư THẬT của domain trong hộp mail cấu hình (Step
                        0 trước khi mở chặn)
  --unblock-domain DOMAIN
                        mở chặn domain — CHỈ chạy được khi --probe-domain đã
                        thấy mail
```

### `check-mail`

```text
usage: collabs_agent.py check-mail [-h] [--file FILE] [--workers WORKERS]
                                   [--ttl TTL] [--no-cache] [--json]
                                   [--json-out JSON_OUT]
                                   [emails ...]

positional arguments:
  emails               email cần kiểm

options:
  -h, --help           show this help message and exit
  --file FILE          file danh sách email (1 dòng 1 email)
  --workers WORKERS
  --ttl TTL            TTL cache (giây)
  --no-cache
  --json               in JSON
  --json-out JSON_OUT
```

### `ig-mail`

```text
usage: collabs_agent.py ig-mail [-h] [--token TOKEN] [--address ADDRESS]
                                [--api-key API_KEY] [--limit LIMIT]

options:
  -h, --help         show this help message and exit
  --token TOKEN      inbox token (bắt buộc)
  --address ADDRESS  địa chỉ email (chỉ để hiển thị)
  --api-key API_KEY  API key tempmail.lol v3 (đọc KHÔNG xoá hộp thư)
  --limit LIMIT
```

### `ui`

```text
usage: collabs_agent.py ui [-h] ...

positional arguments:
  ui_args     status | apps | windows --app <pid:N|name> | state --app <app>
              [--query txt] | find --app <app> --pattern txt | click --app
              <app> --index N | set --app <app> --index N --value txt | type
              --app <app> --text txt | key --app <app> --key Return

options:
  -h, --help  show this help message and exit
```

### `social`

```text
usage: collabs_agent.py social [-h] ...

positional arguments:
  social_args  doctor | status | inventory list|import [--apply] (xem `social
               --help`)

options:
  -h, --help   show this help message and exit
```

### `clonefbig`

```text
usage: collabs_agent.py clonefbig [-h] ...

positional arguments:
  clonefbig_args  xem `clonefbig --help`

options:
  -h, --help      show this help message and exit
```

### `signup`

```text
usage: collabs_agent.py signup [-h] [--ig IG] [--rot] [--dc] [--5g] [--resi]
                               [--resi-file RESI_FILE] [--session SESSION]
                               [--session-lifetime-min SESSION_LIFETIME_MIN]
                               [--reserve-token RESERVE_TOKEN] [--group GROUP]
                               [--domain DOMAIN] [--proxy PROXY]
                               [--proxy-file PROXY_FILE]

options:
  -h, --help            show this help message and exit
  --ig IG               chi dinh username IG (1 lane 1 acc)
  --rot                 proxy xoay <proxy-vendor> (BOSS 23:10)
  --dc                  Evomi DC thay vi residential
  --5g                  5G modem
  --resi                residential STICKY per-account (route MAC DINH)
  --resi-file RESI_FILE
                        file residential base scheme://host:port:user:password
                        (mac dinh outputs/proxies_evomi_resi_signup.txt)
  --session SESSION     session id tuong minh [A-Za-z0-9]+ cho residential
                        sticky
  --session-lifetime-min SESSION_LIFETIME_MIN
                        TTL session residential (phut)
  --reserve-token RESERVE_TOKEN
                        token claim reservation IG da reserve san (controller)
  --group GROUP         folder GPM
  --domain DOMAIN       domain mail signup
  --proxy PROXY         proxy rieng host:port:user:pass (u tien cao nhat)
  --proxy-file PROXY_FILE
                        file chua dong proxy host:port:user:pass (an toan,
                        khong lo mat khau argv)
```

### `signup-canary`

```text
usage: collabs_agent.py signup-canary [-h] [--count COUNT] [--lanes LANES]
                                      [--prefix PREFIX]
                                      [--base-file BASE_FILE]
                                      [--domain DOMAIN] [--domains DOMAINS]
                                      [--group GROUP]
                                      [--session-lifetime-min SESSION_LIFETIME_MIN]

options:
  -h, --help            show this help message and exit
  --count COUNT         so slot tao acc (mac dinh 8)
  --lanes LANES         so lane song song toi da (mac dinh 4)
  --prefix PREFIX       prefix file artifact
  --base-file BASE_FILE
                        file base residential scheme://host:port:user:password
                        (mac dinh outputs/proxies_evomi_resi_signup.txt)
  --domain DOMAIN       domain mail signup
  --domains DOMAINS     nhiều domain, phân tách dấu phẩy -> xoay trải đều theo
                        slot (vd gobox.email,mailio.co.uk,<mail-domain>)
  --group GROUP         folder GPM
  --session-lifetime-min SESSION_LIFETIME_MIN
                        TTL session residential (phut)
```

### `signup-driver`

```text
usage: collabs_agent.py signup-driver [-h] [--once]

options:
  -h, --help  show this help message and exit
  --once      chạy 1 vòng rồi dừng (test), mặc định chạy vô hạn
```

### `s2-run-queue`

```text
usage: collabs_agent.py s2-run-queue [-h] --queue QUEUE [--lanes LANES]
                                     [--max-seconds MAX_SECONDS]
                                     [--stagger STAGGER]
                                     [--batch-per-proc BATCH_PER_PROC]
                                     [--fresh] [--work-dir WORK_DIR]
                                     [--next-queue NEXT_QUEUE]
                                     [--refill-below REFILL_BELOW]
                                     [--failure-window FAILURE_WINDOW]

options:
  -h, --help            show this help message and exit
  --queue QUEUE
  --lanes LANES
  --max-seconds MAX_SECONDS
  --stagger STAGGER
  --batch-per-proc BATCH_PER_PROC
  --fresh
  --work-dir WORK_DIR
  --next-queue NEXT_QUEUE
  --refill-below REFILL_BELOW
  --failure-window FAILURE_WINDOW
```

### `exists-check`

```text
usage: collabs_agent.py exists-check [-h] [--cohort-file COHORT_FILE]
                                     [--emails EMAILS] [--lanes LANES]
                                     [--gateway GATEWAY]
                                     [--sticky-lifetime STICKY_LIFETIME]
                                     [--retries RETRIES] [--timeout TIMEOUT]
                                     [--out-dir OUT_DIR]

options:
  -h, --help            show this help message and exit
  --cohort-file COHORT_FILE
                        file email cần kiểm
  --emails EMAILS       alias của --cohort-file
  --lanes LANES         số luồng song song
  --gateway GATEWAY     file gateway Evomi (mỗi acc 1 phiên sticky)
  --sticky-lifetime STICKY_LIFETIME
                        phút giữ phiên sticky
  --retries RETRIES     số lần thử khi bị chặn
  --timeout TIMEOUT     timeout mỗi request (giây)
  --out-dir OUT_DIR     thư mục ghi danh sách kết quả
```

### `data-report`

```text
usage: collabs_agent.py data-report [-h] [--file FILE] [--day DAY]
                                    [--usd-per-gb USD_PER_GB]

options:
  -h, --help            show this help message and exit
  --file FILE           file jsonl (default outputs/data_usage.jsonl)
  --day DAY             loc theo ngay, vd 2026-11-28
  --usd-per-gb USD_PER_GB
                        gia resi USD/GB
```

### `relogin-local`

```text
usage: collabs_agent.py relogin-local [-h] [--all-db] [--invalid-cookie]
                                      [--cohort-file COHORT_FILE]
                                      [--lanes LANES] [--batch BATCH]
                                      [--max-hours MAX_HOURS]
                                      [--ram-floor RAM_FLOOR] [--proxy PROXY]
                                      [--gateway GATEWAY]
                                      [--max-seconds MAX_SECONDS]
                                      [--lane-stagger LANE_STAGGER]
                                      [--imap-total IMAP_TOTAL]
                                      [--imap-concurrency IMAP_CONCURRENCY]
                                      [--no-db] [--reset-failed]
                                      [--no-save-data] [--no-block-cdn]
                                      [--no-images] [--try-all-pass]
                                      [--no-try-all-pass]

options:
  -h, --help            show this help message and exit
  --all-db              hàng chờ = acc chưa có cookie 24h
  --invalid-cookie      hàng chờ = acc có cookie nhưng thiếu signed_user_id
                        (API 401)
  --cohort-file COHORT_FILE
                        hoặc chỉ định file email
  --lanes LANES         số cửa sổ Chrome song song
  --batch BATCH         số acc mỗi đợt
  --max-hours MAX_HOURS
                        0 = không giới hạn
  --ram-floor RAM_FLOOR
                        RAM trống tối thiểu (GB) mới mở thêm lane
  --proxy PROXY         host:port:user:pass (bỏ trống = Evomi sticky)
  --gateway GATEWAY     file gateway Evomi DATACENTER (mỗi acc 1 phiên sticky)
  --max-seconds MAX_SECONDS
                        trần thời gian 1 acc (giây); mặc định 660 — 480 làm
                        acc chết oan khi OTP phải xếp hàng (Boss 27/10)
  --lane-stagger LANE_STAGGER
                        giãn cách mở mỗi lane (giây); mở 60 Chrome cùng lúc
                        thì hCaptcha không tải kịp (banner "Captcha couldn't
                        load")
  --imap-total IMAP_TOTAL
                        trần kết nối IMAP DÙNG CHUNG cho mỗi hòm thư (mọi lane
                        cộng lại)
  --imap-concurrency IMAP_CONCURRENCY
                        số kết nối IMAP song song CHO MỖI HÒM (Gmail ~15; khoá
                        theo hòm)
  --no-db               không ghi cookie vào DB (chỉ thử)
  --reset-failed        xoá danh sách fail cũ trước khi chạy
  --no-save-data        tắt chặn host rác + tắt font remote (mặc định BẬT để
                        tiết kiệm data)
  --no-block-cdn        không chặn cdn.shopify.com / *.shopifycdn.com (canary
                        30/10: 3/4 OK)
  --no-images           tắt toàn bộ ảnh trong Chrome (CHƯA chứng minh an toàn
                        — chỉ dùng khi test)
  --try-all-pass        thử LẦN LƯỢT mọi pass (per-acc -> domain -> chung ->
                        domain khác) rồi mới reset về pass mặc định (mặc định
                        BẬT)
  --no-try-all-pass     tắt thử mọi pass: giữ hành vi 1 pass cũ (reset ngay
                        nếu có --reset-pass)
```

### `s2-history`

```text
usage: collabs_agent.py s2-history [-h] [-n N]

options:
  -h, --help  show this help message and exit
  -n N        số lượt gần nhất (mặc định 10)
```

### `relogin`

```text
usage: collabs_agent.py relogin [-h] [--cohort-file COHORT_FILE]
                                [--lanes LANES]
                                [--harvest-workers HARVEST_WORKERS]
                                [--limit LIMIT] [--age-min AGE_MIN]
                                [--browser {gpm-app,gpm-free}]
                                [--max-seconds MAX_SECONDS] [--tag TAG]
                                [--log-path LOG_PATH]
                                [--login-proxy LOGIN_PROXY]
                                [--gateway GATEWAY]
                                [--session-lifetime SESSION_LIFETIME]
                                [--bound-proxy] [--wifi] [--cookie-only]
                                [--reset-pass] [--try-all-pass]
                                [--no-try-all-pass] [--no-focus]
                                [--exclude-violators] [--dry-run]

options:
  -h, --help            show this help message and exit
  --cohort-file COHORT_FILE
                        file email 1 dòng (mặc định: tự chọn acc last_ok CŨ
                        NHẤT từ DB)
  --lanes LANES         số luồng login (8 = mức đo tốt nhất cho GPM app: 0,65
                        acc/phút/luồng)
  --harvest-workers HARVEST_WORKERS
  --limit LIMIT         số acc tối đa mỗi lượt khi không có --cohort-file
  --age-min AGE_MIN     bỏ acc vừa login trong N phút
  --browser {gpm-app,gpm-free}
  --max-seconds MAX_SECONDS
  --tag TAG
  --log-path LOG_PATH
  --login-proxy LOGIN_PROXY
                        file pool proxy bound (legacy) — đường chuẩn nay là
                        --gateway
  --gateway GATEWAY     Boss 09/10: gateway residential Evomi
                        (host:port:user:pass) — mặc định
                        outputs/proxies_evomi_gateway.txt; mỗi acc 1 sticky
                        session = 1 IP cố định
  --session-lifetime SESSION_LIFETIME
                        phút sống của mỗi phiên sticky (<=1440)
  --bound-proxy         tắt gateway, quay lại bể proxy bound cũ (dùng kèm
                        --login-proxy)
  --wifi                đi IP MÁY (WiFi) — bỏ gateway sticky, gỡ proxy của
                        profile bằng gpm_set_local_ip trước khi login (dùng
                        khi IP residential bị flag)
  --cookie-only         chỉ login lấy cookie live + lưu DB, KHÔNG harvest pha
                        1 (ép harvest_workers=0)
  --reset-pass          Boss 15/10: acc báo 'Incorrect password' -> RESET mật
                        khẩu (flow quên mật khẩu + link trong hộp mail của
                        acc) về pass chuẩn lấy từ env COLLABS_RESET_NEW_PASS
                        (KHÔNG in giá trị), rồi login lại bằng pass mới
  --try-all-pass        thử LẦN LƯỢT mọi pass (per-acc -> domain -> chung ->
                        domain khác) rồi mới reset về pass mặc định (mặc định
                        BẬT)
  --no-try-all-pass     tắt thử mọi pass: giữ hành vi 1 pass cũ (reset ngay
                        nếu có --reset-pass)
  --no-focus            background-first: spawn focus_guard để KHÔNG cướp
                        chuột/phím của Boss
  --exclude-violators   Boss 19/10: mặc định S2 login TẤT CẢ acc; bật cờ này
                        để lọc acc vi phạm (outputs/acc_exclude_apply.txt +
                        acc_exclude.txt) như luật 18/10
  --dry-run             chỉ in danh sách acc rồi thoát
```

### `s1`

```text
usage: collabs_agent.py s1 [-h] [--workers WORKERS] [--gateway GATEWAY]
                           [--session-lifetime SESSION_LIFETIME]
                           [--limit LIMIT] [--attempts ATTEMPTS]
                           [--request-timeout REQUEST_TIMEOUT]
                           [--worker-timeout WORKER_TIMEOUT]
                           [--wait-min WAIT_MIN] [--emails-file EMAILS_FILE]

options:
  -h, --help            show this help message and exit
  --workers WORKERS     số luồng (mặc định 200 theo lệnh Boss 09/10; mỗi acc 1
                        IP qua sticky session)
  --gateway GATEWAY     file gateway residential host:port:user:pass (mặc định
                        outputs/proxies_evomi_gateway.txt)
  --session-lifetime SESSION_LIFETIME
                        thời gian sống sticky session mỗi acc (phút)
  --limit LIMIT         chỉ ping N acc đầu (0 = tất cả)
  --attempts ATTEMPTS   số lần thử mỗi acc (mặc định 2)
  --request-timeout REQUEST_TIMEOUT
                        HTTP timeout per request, seconds
  --worker-timeout WORKER_TIMEOUT
                        hard deadline per S1 account, seconds
  --wait-min WAIT_MIN   cho lan ranh toi da N phut roi moi ping (0 = bo qua
                        neu dang ban; dung cho luot VET sau su co)
  --emails-file EMAILS_FILE
                        chi ping DUNG danh sach email trong file (dung cho
                        luot VET sau su co)
```

### `lock`

```text
usage: collabs_agent.py lock [-h] [--job JOB] {status,check,release}

positional arguments:
  {status,check,release}

options:
  -h, --help            show this help message and exit
  --job JOB             tên job của bạn (để check/release khoá của chính mình)
```

### `s1-keepalive`

```text
usage: collabs_agent.py s1-keepalive [-h] [--workers WORKERS]
                                     [--gateway GATEWAY]
                                     [--session-lifetime SESSION_LIFETIME]
                                     [--limit LIMIT] [--attempts ATTEMPTS]
                                     [--stamp STAMP] [--ignore-busy]
                                     [--no-sweep]

options:
  -h, --help            show this help message and exit
  --workers WORKERS     số luồng (mặc định 200)
  --gateway GATEWAY     file gateway (mặc định
                        outputs/proxies_evomi_gateway.txt)
  --session-lifetime SESSION_LIFETIME
  --limit LIMIT         chỉ ping N acc (để test)
  --attempts ATTEMPTS
  --stamp STAMP         tên log chi tiết (outputs/s1_round_ping_<stamp>.log)
  --ignore-busy         BỎ QUA khoá chống chồng lượt (chỉ dùng để TEST/khẩn
                        cấp)
  --no-sweep            KHÔNG chạy vòng VÉT LẠI ngay sau lượt (mặc định: có,
                        khi DIE + CHẶN TẠM >= S1_SWEEP_MIN=300)
```

### `s1-schedule`

```text
usage: collabs_agent.py s1-schedule [-h] [--name NAME]
                                    [--every-hours EVERY_HOURS] [--at AT]
                                    {install,remove,status}

positional arguments:
  {install,remove,status}

options:
  -h, --help            show this help message and exit
  --name NAME
  --every-hours EVERY_HOURS
  --at AT               mốc bắt đầu HH:MM
```

### `s2`

```text
usage: collabs_agent.py s2 [-h] [--lanes LANES] [--batch BATCH]
                           [--cookie-only] [--sticky-session]
                           [--gateway GATEWAY]
                           [--session-lifetime SESSION_LIFETIME]
                           [--emails-file EMAILS_FILE]
                           [--order-file ORDER_FILE] [--limit LIMIT]
                           [--max-seconds MAX_SECONDS]
                           [--exclude-domain EXCLUDE_DOMAIN]
                           [--log-path LOG_PATH] [--tag TAG] [--no-focus]

options:
  -h, --help            show this help message and exit
  --lanes LANES
  --batch BATCH         số acc mỗi vòng (chế độ vòng tự động)
  --cookie-only         chỉ login lấy cookie, KHÔNG harvest (1 lane)
  --sticky-session      gateway sticky: 1 acc = 1 IP
  --gateway GATEWAY
  --session-lifetime SESSION_LIFETIME
  --emails-file EMAILS_FILE
  --order-file ORDER_FILE
  --limit LIMIT
  --max-seconds MAX_SECONDS
  --exclude-domain EXCLUDE_DOMAIN
  --log-path LOG_PATH
  --tag TAG
  --no-focus
```

### `s1-harvest`

```text
usage: collabs_agent.py s1-harvest [-h] [--workers WORKERS] [--dot DOT]
                                   [--dot-timeout PHUT] [--limit LIMIT]
                                   [--max-age-h MAX_AGE_H]
                                   [--since 'YYYY-MM-DD HH:MM:SS']
                                   [--resolve-dt]
                                   [--http-timeout HTTP_TIMEOUT]
                                   [--http-attempts HTTP_ATTEMPTS]
                                   [--skip-prune] [--quiet] [--sticky-session]
                                   [--session-lifetime SESSION_LIFETIME]
                                   [--proxy-file PROXY_FILE]
                                   [--emails-file FILE] [--force]

options:
  -h, --help            show this help message and exit
  --workers WORKERS     số luồng (0 = bằng số proxy sống; luật 1 proxy ↔ 1
                        acc)
  --dot DOT             chia đợt N acc/đợt, mỗi đợt 1 process riêng (khuyến
                        nghị 100-150 khi >1000 acc)
  --dot-timeout PHUT    trần thời gian mỗi đợt (phút): quá hạn thì kill đợt,
                        nhảy sang đợt kế (đo thật: một đợt kẹt 20 phút chỉ
                        xong 3 acc vì acc treo ở tầng HTTP)
  --limit LIMIT         chỉ chạy N acc đầu (0 = tất cả)
  --max-age-h MAX_AGE_H
                        chỉ dùng khi seed danh sách
  --since 'YYYY-MM-DD HH:MM:SS'
                        bỏ qua acc đã chạy từ mốc này (đọc
                        outputs/s1_acc_detail.csv)
  --resolve-dt          giải dt_id ngay trong lượt (chậm gấp đôi: 8 luồng nội
                        bộ/acc x nhiều acc)
  --http-timeout HTTP_TIMEOUT
                        timeout mỗi request (mặc định 12s; cũ là 30s làm acc
                        chậm ôm luồng 450s)
  --http-attempts HTTP_ATTEMPTS
                        số lần thử lại mỗi request (cũ 3)
  --skip-prune
  --quiet               không tee log ra terminal (chỉ ghi file) — dùng khi
                        chạy nền
  --sticky-session      harvest qua gateway residential: N luồng / 1 gateway,
                        mỗi acc 1 IP sticky
  --session-lifetime SESSION_LIFETIME
                        thời gian sống sticky session (phút), mặc định 240
  --proxy-file PROXY_FILE
                        file gateway khi --sticky-session (mặc định:
                        proxies.txt = dòng gateway)
  --emails-file FILE    chi harvest DUNG danh sach email trong file (cohort
                        rieng, vd folder GPM TEST collab)
  --force               bỏ qua sổ cái 'acc đã harvest OK hôm nay' (harvest lại
                        cả acc đã OK)
```

### `pane`

```text
usage: collabs_agent.py pane [-h] [--heartbeat HEARTBEAT] [--tail TAIL]
                             [--grace GRACE]
                             [target]

positional arguments:
  target                file log HOẶC tên job (registry
                        outputs/jobs_live/<job>.json)

options:
  -h, --help            show this help message and exit
  --heartbeat HEARTBEAT
                        giây giữa 2 nhịp khi log im
  --tail TAIL           số dòng cuối in khi mở pane
  --grace GRACE         giây log im + job chết thì thoát
```

### `s1-live`

```text
usage: collabs_agent.py s1-live [-h] [log_file]

positional arguments:
  log_file    file log cần theo dõi (mặc định: tự tìm file s1_* mới nhất trong
              outputs/)

options:
  -h, --help  show this help message and exit
```

### `imap`

```text
usage: collabs_agent.py imap [-h] [--clear]

options:
  -h, --help  show this help message and exit
  --clear     giải phóng toàn bộ slot đang treo
```

### `2fa`

```text
usage: collabs_agent.py 2fa [-h] [--list] [--code EMAIL] [--add EMAIL SECRET]
                            [--recovery RECOVERY] [--del-email EMAIL]

options:
  -h, --help           show this help message and exit
  --list               liệt kê acc có secret
  --code EMAIL         in mã TOTP hiện tại của acc
  --add EMAIL SECRET   lưu secret base32 cho acc
  --recovery RECOVERY  mã khôi phục (cách nhau dấu phẩy) khi thêm
  --del-email EMAIL    xoá secret của acc
```

### `s2-stop`

```text
usage: collabs_agent.py s2-stop [-h] [--keep-task]

options:
  -h, --help   show this help message and exit
  --keep-task  không tắt task CollabsS2RoundLoop (mặc định tắt để không tự
               chạy lại)
```

### `watch`

```text
usage: collabs_agent.py watch [-h] [--lanes LANES] [--queue QUEUE] [--log LOG]
                              [--every EVERY]

options:
  -h, --help     show this help message and exit
  --lanes LANES
  --queue QUEUE  file cohort để tự dựng lại job nếu chết
  --log LOG      log job S2 cần theo dõi
  --every EVERY  giây mỗi vòng (mặc định 60)
```

### `acc-status`

```text
usage: collabs_agent.py acc-status [-h] [--targets TARGETS] [--json]

options:
  -h, --help         show this help message and exit
  --targets TARGETS  đường dẫn tệp danh sách S1 (mặc định
                     outputs/s1_targets.txt)
  --json             in JSON thay vì log thường
```

### `apply-gap`

```text
usage: collabs_agent.py apply-gap [-h] [--file FILE] [--log LOG]
                                  [--gap-json GAP_JSON] [--today TODAY]
                                  [--csv-out CSV_OUT] [--top TOP]

options:
  -h, --help           show this help message and exit
  --file FILE          danh sách acc (mặc định: lấy từ log)
  --log LOG            log lượt apply (đọc `slots X/Y (còn Z)`)
  --gap-json GAP_JSON  cache JSON ngày apply gần nhất (tuỳ chọn)
  --today TODAY        mốc hôm nay YYYY-MM-DD (mặc định hệ thống)
  --csv-out CSV_OUT
  --top TOP
```

### `resolve-dt`

```text
usage: collabs_agent.py resolve-dt [-h] [--workers WORKERS]
                                   [--timeout TIMEOUT] [--limit LIMIT]
                                   [--batch BATCH]

options:
  -h, --help         show this help message and exit
  --workers WORKERS
  --timeout TIMEOUT
  --limit LIMIT      chỉ giải N dòng đầu (0 = hết)
  --batch BATCH
```

### `ping-vault`

```text
usage: collabs_agent.py ping-vault [-h] --file FILE [--attempts ATTEMPTS]
                                   [--rounds ROUNDS] [--pause-min PAUSE_MIN]
                                   [--probe-proxies] [--sync-db]

options:
  -h, --help            show this help message and exit
  --file FILE           file vault: mỗi dòng `email<TAB>name=value; ...`
  --attempts ATTEMPTS   số lần thử mỗi acc (mặc định 2 — lần 401 đầu là bình
                        thường, gọi lại là qua)
  --rounds ROUNDS
  --pause-min PAUSE_MIN
  --probe-proxies       test sống/chết proxy trước khi chạy
  --sync-db             chỉ chốt kết quả đã ping vào DB (không gọi mạng) —
                        dùng cho file kết quả cũ
```

### `ops`

```text
usage: collabs_agent.py ops [-h] [--port PORT] [--uninstall]
                            [{status,setup,start,stop,restart,url}]

positional arguments:
  {status,setup,start,stop,restart,url}
                        status=xem (mặc định) | setup=cài autostart (1 lần) |
                        start/stop/restart UI | url=in link

options:
  -h, --help            show this help message and exit
  --port PORT           cổng UI (mặc định lấy từ config.json, thường 8770)
  --uninstall           setup: gỡ autostart thay vì cài
```

### `daily`

```text
usage: collabs_agent.py daily [-h] [--count COUNT] [--threads THREADS]
                              [--verify-lanes VERIFY_LANES]
                              [--connect-lanes CONNECT_LANES]
                              [--domain DOMAIN] [--group GROUP]
                              [--gateway GATEWAY] [--brand-file BRAND_FILE]

options:
  -h, --help            show this help message and exit
  --count COUNT         so acc moi/ngay
  --threads THREADS     luong signup
  --verify-lanes VERIFY_LANES
  --connect-lanes CONNECT_LANES
                        connect IG = 4 luong 5G (Boss 16/10)
  --domain DOMAIN       domain email signup (phay)
  --group GROUP         folder GPM
  --gateway GATEWAY     file gateway Evomi sticky cho signup (1 acc = 1 IP);
                        trong = WiFi local
  --brand-file BRAND_FILE
                        catalog brand moi->cu (csv cot gid,name); trong = mac
                        dinh
```

### `track`

```text
usage: collabs_agent.py track [-h] [--apply] [--limit LIMIT] [--days DAYS]
                              [--port PORT]
                              [{status,clear,upload,dash,shot}]

positional arguments:
  {status,clear,upload,dash,shot}

options:
  -h, --help            show this help message and exit
  --apply               clear/upload: sửa thật (mặc định dry-run)
  --limit LIMIT         clear: số campaign tối đa mỗi lần
  --days DAYS           upload: số ngày sale gần nhất đối ứng gclid
  --port PORT           dash: cổng dashboard
```

### `open-live`

```text
usage: collabs_agent.py open-live [-h] [--emails EMAILS] [--limit LIMIT]
                                  [--lanes LANES] [--keep-open] [--check]
                                  [--acc ACC]

options:
  -h, --help       show this help message and exit
  --emails EMAILS  file txt 1 email/dòng (trống = lấy N mới nhất từ R2)
  --limit LIMIT    số acc lấy từ R2 index khi không có --emails
  --lanes LANES    số luồng song song
  --keep-open      giữ browser mở sau khi set cookie
  --check          verify session sống (mở /home kiểm tra redirect login)
  --acc ACC        chỉ làm 1 email (test)
```

## 6. Biến môi trường (chỉ tên, không giá trị)

Cấu hình đọc từ `.env` cạnh repo hoặc biến môi trường tiến trình. **Không commit giá trị thật.**

* `ACC_N`
* `ADIGI_NO_DOMAIN_RESOLVE`
* `ADS_CONFIG_FILE`
* `ADS_DOMAIN_WORKERS`
* `ADS_GATE_POLICY_ONLY`
* `ADS_IGNORE_STORE_CLOSED`
* `ADS_IMPORT_AUTHORIZED_CUSTOMER`
* `ADS_IMPORT_MAX_CAMPAIGNS`
* `ADS_IMPORT_WORKERS`
* `ADS_NO_ACC_GUARD`
* `ADS_TREG`
* `AI_NHA`
* `ANTHROPIC_API_KEY`
* `APPDATA`
* `APPLY_MAX_ROUNDS`
* `AUTOCOMPACT_MIN_MB`
* `AUTOCOMPACT_MIN_MSGS`
* `AUTO_BUY_CHASE`
* `AUTO_BUY_INTERVAL`
* `BANK_DUMP_FORM`
* `BANK_FORCE_ORG`
* `BANK_STRICT_IDENTITY`
* `BANK_USE_DB_COOKIE`
* `BOSS_IG_ID`
* `BOSS_IG_IDS`
* `CAMP_NO_PLANNER`
* `CAPTCHA_ENTERPRISE`
* `CAPTCHA_MAX_SOLVES`
* `CAPTCHA_ORDER`
* `CAPTCHA_SOLVER`
* `CAPTCHA_SOLVER_FORCE`
* `CAPTCHA_SOLVE_TIMEOUT`
* `CF_ANTICLOUDFLARE`
* `CF_MAX_TRIES`
* `CF_SELF_POLL_S`
* `CF_SELF_WAIT_S`
* `CF_TURNSTILE_SOLVE`
* `CHECK_MAIL_API_URL`
* `COLLABS_5G_IMMEDIATE_RECOVERY`
* `COLLABS_5G_PROXY`
* `COLLABS_5G_RECOVERY`
* `COLLABS_5G_RESET`
* `COLLABS_5G_RESET_EVERY`
* `COLLABS_ACC_MAX_SECONDS`
* `COLLABS_ACC_NO_CAMP_FILE`
* `COLLABS_ACC_PROXY`
* `COLLABS_ADD_BANK_ALLOW_LOGIN`
* `COLLABS_ALLOW_ALREADY_VERIFIED`
* `COLLABS_ALLOW_BRING_FRONT`
* `COLLABS_ALLOW_CONCURRENT_HTTP`
* `COLLABS_ALLOW_CONSOLE`
* `COLLABS_ALLOW_GPM_CHROME`
* `COLLABS_ALLOW_GPM_FREE`
* `COLLABS_ALLOW_POLICY_BRAND`
* `COLLABS_AUTOPORT_CLEAN_MAX`
* `COLLABS_BACKOFF_BASE`
* `COLLABS_BACKOFF_MAX`
* `COLLABS_BACKOFF_STEP`
* `COLLABS_BASE`
* `COLLABS_BLOCK_CDN`
* `COLLABS_BLOCK_DEFAULT_HOSTS`
* `COLLABS_BLOCK_MEDIA`
* `COLLABS_BLOCK_TELEMETRY`
* `COLLABS_BLOCK_URLS`
* `COLLABS_CAPTURE_JOB_ID`
* `COLLABS_CAPTURE_LOG`
* `COLLABS_CDP_TRIES`
* `COLLABS_CDP_WAIT`
* `COLLABS_CF_NO_SOLVER`
* `COLLABS_CK_DEBUG`
* `COLLABS_CODE_DIR`
* `COLLABS_COHORT_GROUPS`
* `COLLABS_COHORT_INPUT`
* `COLLABS_COHORT_OUTPUT`
* `COLLABS_COHORT_SCOPE`
* `COLLABS_COMM_FULL_SYNC_DAYS`
* `COLLABS_CONDUCTOR_NO_DEGRADE`
* `COLLABS_CONDUCTOR_OFF`
* `COLLABS_DB`
* `COLLABS_DB_BACKEND`
* `COLLABS_DB_CODE_DIR`
* `COLLABS_DB_FORCE`
* `COLLABS_DB_HOST`
* `COLLABS_DB_LOG_ERR`
* `COLLABS_DB_NAME`
* `COLLABS_DB_PASS`
* `COLLABS_DB_POOL`
* `COLLABS_DB_POOL_IDLE`
* `COLLABS_DB_PORT`
* `COLLABS_DB_PW_FILE`
* `COLLABS_DB_USER`
* `COLLABS_DB_VERBOSE`
* `COLLABS_DEBUG_CONSOLE`
* `COLLABS_DEEP_PREFLIGHT`
* `COLLABS_DISABLE_HTTP_CACHE`
* `COLLABS_DT_NO_CAMP_FILE`
* `COLLABS_EGRESS_NOTE`
* `COLLABS_ENABLE_CHROME_KILLER`
* `COLLABS_ENABLE_CONSOLE`
* `COLLABS_EVOMI_PROXY`
* `COLLABS_FP_ROTATIONS`
* `COLLABS_GATEWAY_FILE`
* `COLLABS_GATEWAY_LIFETIME`
* `COLLABS_GATEWAY_STICKY`
* `COLLABS_GETLINK_5G`
* `COLLABS_GETLINK_FULL_LIST`
* `COLLABS_GETLINK_GATEWAY`
* `COLLABS_GETLINK_LIFETIME`
* `COLLABS_GETLINK_MAX_ACCS`
* `COLLABS_GETLINK_PROXY`
* `COLLABS_GETLINK_PROXY_MAP`
* `COLLABS_GETLINK_USE_GATEWAY`
* `COLLABS_GETLINK_WORKERS`
* `COLLABS_GPM_ALLOW_COMPONENT_UPDATE`
* `COLLABS_GPM_API`
* `COLLABS_GPM_FREE`
* `COLLABS_GPM_LANG`
* `COLLABS_GPM_MCP`
* `COLLABS_GPM_NO_LOCALE_ARGS`
* `COLLABS_GPM_PROFILE_ID`
* `COLLABS_GPM_SKIP_PROXY_CHECK`
* `COLLABS_GPM_TRANSPORT`
* `COLLABS_GPM_TZ`
* `COLLABS_HARVEST_REQUIRE_PROXY`
* `COLLABS_HARVEST_STALL_TIMEOUT`
* `COLLABS_HARVEST_STRICT`
* `COLLABS_HTTP_ATTEMPTS`
* `COLLABS_HTTP_TIMEOUT`
* `COLLABS_HYBRID_CLEAR_STORAGE`
* `COLLABS_HYBRID_STRIP_MODE`
* `COLLABS_IGNORE_COOKIE_EXPIRY`
* `COLLABS_IGNORE_STORE_UNAVAILABLE`
* `COLLABS_IG_AUTO_PRO`
* `COLLABS_IG_FORCE_5G`
* `COLLABS_IG_MAX_SLOTS`
* `COLLABS_IG_MAX_WORKERS`
* `COLLABS_IG_PICK`
* `COLLABS_IG_PREFER_SOURCE`
* `COLLABS_IG_PROXY`
* `COLLABS_IG_PW_LOGIN`
* `COLLABS_IG_RESET5G`
* `COLLABS_IG_ROUNDROBIN`
* `COLLABS_IG_WARMUP`
* `COLLABS_IMAP_CONCURRENCY`
* `COLLABS_IMAP_TOTAL`
* `COLLABS_JOB_LOG`
* `COLLABS_KEEPALIVE_INTERVAL_H`
* `COLLABS_KEEPALIVE_MIN_LIVE_RATIO`
* `COLLABS_KEEP_IG_TAB`
* `COLLABS_KEEP_OPEN`
* `COLLABS_LANES`
* `COLLABS_LANE_OFFSET`
* `COLLABS_LANE_STAGGER`
* `COLLABS_LANNY_LANES`
* `COLLABS_LIVE_PANE`
* `COLLABS_LOCAL_EVOMI_STICKY`
* `COLLABS_LOCAL_PROXY_FILE`
* `COLLABS_LOCK_RECLAIM_MIN`
* `COLLABS_LOGIN_ENTRY`
* `COLLABS_LOGIN_HYBRID`
* `COLLABS_LOGIN_INCOGNITO`
* `COLLABS_LOGIN_INPUT`
* `COLLABS_LOGIN_OUTPUT`
* `COLLABS_LOGIN_ROTATE_FP`
* `COLLABS_LOGIN_START_URL`
* `COLLABS_LOGIN_WIPE_COOKIES`
* `COLLABS_LOGIN_WORKERS`
* `COLLABS_LOW_BANDWIDTH`
* `COLLABS_MAX_ATTEMPTS`
* `COLLABS_MAX_PAGES`
* `COLLABS_MAX_PARTS`
* `COLLABS_MEDIA_BLOCK`
* `COLLABS_MENTOR_BOT_TOKEN`
* `COLLABS_MITM_CACHE`
* `COLLABS_NO_CHROME_LOCK`
* `COLLABS_NO_CONSOLE`
* `COLLABS_NO_COOKIE`
* `COLLABS_NO_HOOK`
* `COLLABS_NO_IMAGES`
* `COLLABS_NO_VET`
* `COLLABS_OTP_FIND_TIMEOUT`
* `COLLABS_OTP_HTTP`
* `COLLABS_OTP_HTTP_TIMEOUT`
* `COLLABS_PART_WORKERS`
* `COLLABS_PAYOUT_IDENTITY_FILE`
* `COLLABS_PING_ATTEMPTS`
* `COLLABS_POOL_CONN`
* `COLLABS_POOL_MAX`
* `COLLABS_PREFLIGHT_INPUT`
* `COLLABS_PREFLIGHT_OUTPUT`
* `COLLABS_PROFILE_ID`
* `COLLABS_PROXY_CHECK_ACCOUNTS`
* `COLLABS_PROXY_FIFO`
* `COLLABS_PROXY_FILE`
* `COLLABS_PROXY_MAP`
* `COLLABS_RESET_5G`
* `COLLABS_RESET_NEW_PASS`
* `COLLABS_RESET_PASS`
* `COLLABS_REUSE_INJECT`
* `COLLABS_REUSE_ONLY`
* `COLLABS_ROUTE`
* `COLLABS_S2_INVOCATION`
* `COLLABS_S2_LOCK_NAME`
* `COLLABS_S2_RECEIPTS`
* `COLLABS_S2_SCOPED_WORKER`
* `COLLABS_S2_WORK_DIR`
* `COLLABS_SAVE_DATA`
* `COLLABS_SIGNUP_PROXY`
* `COLLABS_SKIP_ACC_NO_CAMP`
* `COLLABS_SKIP_LOCK`
* `COLLABS_START_LOG`
* `COLLABS_START_PARALLEL`
* `COLLABS_STICKY_ROTATE_HOURS`
* `COLLABS_STICKY_SALT`
* `COLLABS_THROTTLE_FAST`
* `COLLABS_TLS_IMPERSONATE`
* `COLLABS_TLS_IMPERSONATE_BROWSER`
* `COLLABS_TRY_ALL_PASS`
* `COLLABS_VIOLATION_ALLOW_FRESH`
* `COLLABS_WIFI_ONLY`
* `COLLABS_WIFI_PROXY`
* `COMPUTERNAME`
* `CONNECT_IG_IDS`
* `COOKIE_PROBE_N`
* `EMAIL`
* `EMAIL_SWAP_PROGRESS`
* `ESTATE_DB_CLASS`
* `ESTATE_DB_PORT`
* `ESTATE_MYSQL_PORT`
* `EXP_DUR_MIN`
* `EXP_PERIOD_S`
* `GOOGLE_SAFE_BROWSING_API_KEY`
* `GPM_FREE_CHROME`
* `GPM_FREE_DESKTOP`
* `GPM_FREE_DESKTOP_NAME`
* `GPM_FREE_HEADLESS`
* `GPM_FREE_LIMIT_MEDIA`
* `GPM_FREE_OFFSCREEN`
* `GPM_FREE_PORT_BASE`
* `GPM_FREE_PORT_TOP`
* `GPM_FREE_SHOW`
* `GPM_MCP_TOKEN`
* `GPM_START_ATTEMPTS`
* `GPM_START_BACKOFF`
* `GPM_START_TIMEOUT`
* `GPM_STRICT_PROFILE`
* `GPM_TIMEOUT`
* `HARVEST_COHORT`
* `HARVEST_ROUNDS`
* `HARVEST_WORKERS`
* `HERMES_PROFILE`
* `IG_CLAIM_TTL_S`
* `IG_LOGIN_GATEWAY`
* `IG_LOGIN_STICKY`
* `IG_POPUP_SIGNIN`
* `IG_STICKY_NONCE`
* `KEEPER_INTERVAL_H`
* `KEEPER_LIMIT`
* `KEEPER_SLEEP`
* `KEEPER_STOP`
* `KEEPER_WORKERS`
* `LANES`
* `LOCALAPPDATA`
* `LOGGING_TEST_ART`
* `LOGIN_MAX_NEWTAB`
* `LOGIN_NEWTAB_AFTER`
* `LOGIN_STAGE_STALL_SECS`
* `MAX_SECONDS`
* `MEASURE_COOLDOWN`
* `MITM_BASE_PORT`
* `MITM_CACHE_DIR`
* `NONECAP_KEY`
* `NOPECHA_MAX_CONCURRENT`
* `NOPECHA_MIN_GAP`
* `NOPECHA_PROXIES`
* `NO_CREDIT_COOLDOWN_S`
* `ONCE`
* `OPENAI_API_KEY`
* `OPENROUTER_API_KEY`
* `ORCA_BIN`
* `PASS_START`
* `PB_KEEP_HOURS`
* `PB_PRUNE_MIN_MB`
* `PC4_A2A_URL`
* `PING_FAKE_ABORT_AFTER`
* `PING_STAMP`
* `PROGRAMFILES`
* `PROXY_OFF`
* `PT_HARVEST_N`
* `PT_LOGIN`
* `PT_N`
* `PULL_END`
* `PULL_START`
* `PYTHONIOENCODING`
* `PYTHONUTF8`
* `RELOGIN_KEEP_ORDER`
* `RESET_NEW_PASS`
* `RESOLVE_DT_TIMEOUT`
* `RESOLVE_DT_WORKERS`
* `REVIVE_STOP`
* `S1_ALLOW_HARVEST`
* `S1_ALL_DB`
* `S1_API_GATEWAY`
* `S1_CHUNK`
* `S1_FORCE`
* `S1_FRESH_CAP`
* `S1_FRESH_HOURS`
* `S1_GATEWAY`
* `S1_KEEPALIVE_SWEEP`
* `S1_KEEPALIVE_WAIT_MIN`
* `S1_LIVE`
* `S1_MIN_FREE_GB`
* `S1_RESOLVE_DT`
* `S1_RESOLVE_WORKERS`
* `S1_SINCE`
* `S1_SKIP_GATEWAY_PREFLIGHT`
* `S1_SWEEP_MIN`
* `S1_SWEEP_STORM_RATIO`
* `S2_GATEWAY`
* `S2_SESSION_LIFETIME`
* `S2_STATUS_STALE_MIN`
* `S2_STICKY_SALT`
* `S2_TRANSPORT`
* `S2_WIFI_ONLY`
* `SCALE_MIN_COST_VND`
* `SKIP_GPM`
* `SUP_CHUNK`
* `SUP_LANES`
* `SUP_ROUND_MAX`
* `SUP_STALL_SEC`
* `SURVEY_MODEL`
* `TABAPI_API_KEY`
* `TAILSCALE_SOCKET`
* `TEMP`
* `TICK_LANES`
* `TICK_MAX_MIN`
* `TICK_N`
* `TMPDIR`
* `TREG_KW_CACHE_TTL`
* `TREG_KW_COUNTRY`
* `TREG_KW_LANGUAGE`
* `TREG_KW_MAX_COST`
* `TYPESAFE_API_KEY`
* `USERNAME`
* `VERIFY_LIMIT`
* `WAVE_GATEWAY`
* `WAVE_MAX_SECONDS`
* `WAVE_START_GAP`

## 7. Quy trình chuẩn

### 7.1 Mở tài khoản cho người dùng thao tác ("cửa sổ tự nhiên")

```bash
# các cửa sổ đang mở
.venv/Scripts/python.exe collabs_agent.py window natural --ports <port1>,<port2>

# mở acc mới rồi giữ lại cho người dùng
.venv/Scripts/python.exe collabs_agent.py open-live --acc user@example.com --keep-open
```

`window natural` gỡ focus-guard của đúng profile, bỏ cờ `WS_EX_NOACTIVATE/TOOLWINDOW`, thêm nút
taskbar, xếp vị trí trong màn hình, đưa lên trước và **kiểm bằng click thật**. Các job nhiều
luồng thì giữ focus-guard để Chrome không cướp focus.

### 7.2 Đăng nhập / giữ session hàng loạt

```bash
collabs_agent.py s2 --limit <N> --lanes <L>        # pipeline đăng nhập
collabs_agent.py s1-keepalive                       # keep-alive session
collabs_agent.py check-mail                          # kiểm tra hộp thư lấy mã
```

Quy tắc: 1 proxy ↔ 1 profile; lỗi thì resume theo `last_ok`; không chạy lại acc đã ok.

### 7.3 Apply brand và lấy link

```bash
collabs_agent.py apply-gap --dry-run      # xem thiếu gì
collabs_agent.py apply-gap                # chạy thật
```

URL apply dựng từ GID của brand trong API Collabs (Base64 của `BrandInterface GID`) — không
dùng link web dựng tay.

### 7.4 Payout

```bash
collabs_agent.py payout-email-scan        # quét mail thông báo payout
collabs_agent.py resolve-dt               # map domain/kênh
```

### 7.5 Ads & P&L

```bash
# chi phí ads hôm nay theo từng acc (LIVE Google Ads API)
collabs_agent.py ads-today --accs "user@example.com,user@example.com"

# chi phí theo ngày khác
collabs_agent.py ads-today --accs "user@example.com" --date YESTERDAY
```

Số liệu P&L: `earned` (Collabs) và `cost` (Google Ads) phải **cùng một cửa sổ thời gian**;
chỉ dịch cửa sổ khi nêu rõ (cost D0‑7..D0‑1 ↔ earned D0‑6..D0, cùng tập tài khoản).

### 7.6 Kiểm tra trạng thái hệ thống

```bash
collabs_agent.py status      # tổng quan
collabs_agent.py acc-status  # trạng thái tài khoản
collabs_agent.py fleet status
```

## 8. Cổng an toàn & nguyên tắc vận hành

* **Đọc trước, ghi sau**: mọi job ghi (apply, payout, import ads) có `--dry-run` và in kế hoạch.
* **Gate dữ liệu**: thiếu dữ liệu thì dừng, không suy diễn; báo cáo nêu rõ nguồn và cửa sổ thời gian.
* **Không ghi DB dùng chung** từ workstation; DB thống kê mở read-only (`immutable=1`).
* **Job nền**: chạy `python -u`, log ra file, có resume; dừng job thì kill cả watchdog/cron đi kèm.
* **Không tự xoá tài nguyên test** (profile/acc) khi chưa hỏi.

## 9. Lỗi thường gặp

| hiện tượng | nguyên nhân | xử lý |
|---|---|---|
| Cửa sổ Chrome không click/gõ được | focus-guard (`WS_EX_NOACTIVATE`) còn bật | `window natural --ports ...` |
| Cửa sổ nằm ngoài màn hình | toạ độ tuyệt đối, máy có màn hình phụ | dùng `window natural` (tự tính theo `GetSystemMetrics`) |
| Đăng nhập sai mật khẩu | mật khẩu đã đổi / cookie cũ | chạy lại luồng đăng nhập, kiểm hộp thư |
| 429 khi apply | nhiều acc dùng chung 1 proxy | 1 proxy ↔ 1 acc |
| Ads API lỗi xác thực | thiếu developer token / refresh token | kiểm lại cấu hình Ads, không in token ra log |
| Số liệu P&L lệch | cost và earned khác cửa sổ ngày | đọc lại mục 7.5 |

## 10. Ghi chú

* Tài liệu sinh tự động; chi tiết tham số xem trực tiếp `--help` của từng lệnh.
* Không đưa email/khóa/IP thật vào tài liệu, log, hay ảnh chụp khi chia sẻ ra ngoài.
