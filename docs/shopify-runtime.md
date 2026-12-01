# Vela · Runtime Shopify/Collabs (không gọi AI)

Cập nhật 30/11/2026. Tài liệu này chốt cách chạy lặp lại luồng **identity → Shopify trial → xác thực email → Collabs onboarding** mà không gọi model. Nguyên tắc và cách phân công AI giống luồng Instagram ở [automation-runtime.md](automation-runtime.md); bản đồ tổng thể ở [vela-system-map.md](vela-system-map.md).

Mục tiêu của một dải identity là **`waiting_social`** (màn hình **Connect your social accounts**) và **`verified`** cho email Shopify. Chạy một lệnh:

```powershell
python scripts/sp_run.py --identities 6-10 --json
```

Cập nhật 01/12/2026. Trạng thái hiện tại: **38/40** identity tới `waiting_social` (`0001`–`0033`, `0036`–`0040`). `0034`/`0035` còn 405 trial; `0031` đã qua 405 sau cooldown. 11 ID còn lại chờ token IG, không liên quan Shopify.

- Hàng đợi profile: `profile_queue.py` giữ tối đa ~8 active, `sp_release.py` trả browser ID đã xong; mọi lần start đi qua `profile-start.lock`.
- Restart an toàn: `sp_restart.py` chỉ reset khi không có thư/Admin/trial checkout; đã dùng cho `0020` (thành công) và `0034`/`0035`.
- Chuỗi 3 giai đoạn: `chain_run.py`; test hiện **152 bài**. Báo cáo: [2026-12-01-system-status](reports/2026-12-01-system-status.md).
## 1. Nguyên tắc

- **Việc lặp lại chạy bằng Python, không gọi model.** Mở profile, điền form, bấm nút, chờ thư, chọn onboarding đều tất định.
- **Mỗi bước là một file tool gọi riêng**, có CLI, exit code và có thể chạy lại từ checkpoint.
- **Checkpoint là nguồn sự thật.** Chạy lại không làm lại bước đã xong; trạng thái `*_pending` chặn gửi trùng.
- **Lỗi gói vào một incident + ảnh**, không đọc log dài. Agent chỉ đọc incident khi runner trả exit 2.
- **Không in bí mật.** Mật khẩu, proxy, token, cookie, OTP và URL xác minh không vào chat, log, ảnh hay Git. Đường dẫn có token được thay bằng `<token>`.

## 2. Bảng bước

| # | Bước | Tool gọi riêng | Việc làm | Checkpoint / đầu ra | AI cần? |
|---|---|---|---|---|---|
| 0 | Đọc trạng thái | `sp_status.py` | Đọc SQLite, không mở browser | `shopify`, `collabs`, incident | Không |
| 1 | Cấp profile | `sp_prepare.py` | GPM profile + hard session + tab signup | `profile_ready` | Không |
| 2 | Điền form công khai | `sp_trial.py --prefill` | Chọn đúng ô email chính, giữ tab | `prefilled` | Không |
| 3 | Mở trial | `sp_trial.py --start` | Bấm **Start for free**, nhận form tài khoản | `trial_click_pending` → `trial_opened` | Không |
| 4 | Tạo tài khoản | `sp_account.py --create/--retry/--reconcile` | Kiểm tra form, bấm **Create account**, chờ Cloudflare | `account_click_pending` → `submitted` | Không. Chỉ người khi form lệch |
| 5 | Xác thực email | `sp_email.py --wait/--verify` | Lọc Gmail, mở link, đọc badge **Verified** | `email_found` → `verified` | Không |
| 6 | Collabs onboarding | `sp_collabs.py` | OAuth, chọn tài khoản, passkey **Not now**, điền hồ sơ | `waiting_social` | Không |
| 7 | Chạy cả dải | `sp_run.py` | Gọi các bước trên tuần tự, ghi incident/log | JSON + exit code | Không |
| 8 | Chẩn đoán | `sp_doctor.py` | Liệt kê tab, phân loại màn hình, chụp ảnh | `.local/evidence/sp/<id>/` | **Có** khi đọc ảnh |

Trạng thái chi tiết của signup: `ready_to_fill → prefilled → trial_click_pending → trial_opened → account_click_pending → submitted → email_found → email_verify_pending → verified`. Collabs: `not_started → onboarding_<step> → waiting_social`.

## 3. Lệnh chuẩn và exit code

```powershell
python scripts/sp_run.py --identities 6-10 --json
python scripts/sp_status.py --identities 6-10 --json --incidents
python scripts/sp_status.py --identity 6
```

- Exit **0**: mọi identity đạt `waiting_social`. Email còn `email_verify_pending` được ghi ở `email_pending`, không làm hỏng exit code.
- Exit **2**: có identity không đạt `waiting_social`; mỗi identity có một file incident.
- Exit **1**: lỗi cấu hình/chương trình (DB thiếu, GPM không gọi được toàn cục).

Lần chạy cả dải nên thêm `--stop-on-error` khi cần xem ngay identity đầu lỗi; mặc định runner đi tiếp identity khác. `--dry-run` chỉ đọc DB và in kế hoạch, không mở browser.

## 4. Hợp đồng JSON, incident và log

`sp_run --json` trả một object:

```json
{
  "ok": 5,
  "total": 5,
  "results": {"6": "done", "10": "waiting_social:email_pending"},
  "email_pending": ["10"],
  "log": ".local/logs/sp/run-20261130T152721.jsonl"
}
```

Mỗi lỗi tạo `.local/incidents/sp/<id>.json`:

```json
{
  "identity_id": 10,
  "step": "retry-account",
  "reason": "account_pending",
  "message": "Create account is still pending after a verified retry.",
  "shopify": "account_click_pending",
  "collabs": "not_started",
  "evidence": ".local/evidence/sp/0010/20261130T152721-tab1.png",
  "next_action": "Doi soat form, Admin va thu; ...",
  "at": "2026-11-30T15:27:21+0700"
}
```

Mã lý do: `gpm_unavailable`, `tabs_ambiguous`, `account_form_missing`, `account_pending`, `email_state`, `collabs_state`, `unexpected`. Log JSONL ghi từng bước bắt đầu/kết thúc và số giây; không chứa alias, mật khẩu hay URL xác minh.

## 5. Debug từng bước

| Việc | Lệnh | Ghi chú |
|---|---|---|
| Xem checkpoint | `python scripts/sp_status.py --identity 7` | Không mở browser |
| Xem JSON + incident | `python scripts/sp_status.py --identity 7 --json --incidents` | Máy đọc |
| Diễn tập | `python scripts/sp_run.py --identities 7 --dry-run` | Chỉ đọc DB |
| Cấp profile + tab | `python scripts/sp_prepare.py --identity 7` | GPM phải trả HTTP 200 |
| Điền form | `python scripts/sp_trial.py --identity 7 --prefill` | Không bấm trial |
| Mở trial | `python scripts/sp_trial.py --identity 7 --start` | Chỉ từ `prefilled` |
| Tạo/retry tài khoản | `python scripts/sp_account.py --identity 7 --retry` | Chỉ khi form đúng alias còn mở |
| Chờ thư | `python scripts/sp_email.py --identity 7 --wait 120` | Không mở link |
| Mở link xác minh | `python scripts/sp_email.py --identity 7 --verify` | Chỉ khi có `email_found` |
| Mở lại link đã dùng | `python scripts/sp_email.py --identity 7 --verify --reopen` | Có chủ đích, tránh lặp |
| Chạy Collabs | `python scripts/sp_collabs.py --identity 7` | Dừng ở social |
| Xem tab/màn hình | `python scripts/sp_doctor.py --identity 7` | Ảnh vào `.local/evidence/sp/` |
| Xem log | `.local/logs/sp/run-*.jsonl` | Mỗi dòng một sự kiện |

## 6. Các khối sự cố cần xử lý riêng

Đây là danh sách rút ra từ lô `0006`–`0010` và các lượt trước. Cột **Trạng thái** cho biết runtime đã gói hay còn phải xây.

### 6.1 Đã có trong runtime

| # | Sự cố | Cách xử lý hiện tại |
|---|---|---|
| 1 | GPM từ chối start, proxy chập chờn, lỗi 10013 | Runner phân loại `gpm_unavailable`, tự thử lại một lần; vẫn lỗi thì incident |
| 2 | Nhiều tab Shopify/Collabs, tab passkey cũ | Collabs bỏ qua tab passkey; `sp_doctor` phân loại từng tab; lỗi mơ hồ → `tabs_ambiguous` |
| 3 | Form công khai có hai ô email, ô phụ `ctaemail_btf` | `prefill` chỉ dùng ô chính, dừng nếu không duy nhất |
| 4 | Trial trả **Method Not Allowed** hoặc Cloudflare | Ghi checkpoint pending, không tự gửi lại; incident nếu không rõ |
| 5 | Create account bị Cloudflare giữ khoảng 90 giây | Chờ tối đa 150 giây, nhận trial checkout thay vì chỉ `/store/` |
| 6 | Passkey **Create a passkey** sau tạo tài khoản hoặc sau chọn tài khoản Collabs | Tự bấm **Not now** |
| 7 | Link xác minh chuyển tới account profile thay vì thông báo | Đọc badge **Verified** cạnh đúng alias |
| 8 | Link xác minh chỉ dùng một lần | Chặn mở lại mặc định; chỉ mở lại khi có `--reopen` |
| 9 | OAuth chọn tài khoản có nhiều tài khoản | Chỉ bấm đúng alias đã giao |
| 10 | Collabs trả shell trắng | Tải lại tab một lần rồi chờ OAuth |
| 11 | Ghi trùng khi bấm Create account | Checkpoint `account_click_pending` + đối soát form/Admin/thư trước khi retry |

### 6.2 Cần xây tiếp

**Cập nhật 01/12/2026 — giữ bảng gốc làm mốc 30/11.** Các mục **1** (`account_form_ready`), **2** (`labels.py` + evidence nhãn) và **3** (profile lease + `profile_queue`) **đã xong**. Mục **6** mới có reason `needs_human` trong map; trường `disposition` máy đọc vẫn mở. Mục 4 (email pending), 5 (scheduler/Telegram), 7–9 (mật khẩu/PII/.env) vẫn mở. Lý do thay đổi: watchdog 60s + 2 lần phục hồi thay cho chờ 300s; lease/queue vì proxy chỉ cho ~8–10 profile đồng thời; nhãn UI↔CSV vì Collabs in “0 matched CSV preferences”.

| # | Vấn đề | Vì sao cần block riêng | Đề xuất |
|---|---|---|---|
| 1 | **Nút Create account chưa bật** dù form hợp lệ | `0008` phải tải lại form, điền mật khẩu, rời ô bằng Tab và chờ ~1,5 giây; hiện runtime chỉ chờ 15 giây rồi báo lỗi | Tool/block `account_form_ready`: reload một lần, blur ô mật khẩu, chờ nút bật, kiểm tra lại email trước khi bấm |
| 2 | **Nhãn category/product types lệch CSV** | Lô này chỉ khớp 0–1 trong 2 nhãn ưu tiên; script chọn 5 mục bất kỳ theo thứ tự hiển thị | Bảng ánh xạ nhãn UI ↔ CSV + test trên giao diện thật; ghi nhãn đã chọn vào evidence |
| 3 | **Khóa profile giữa nhiều tiến trình** | Chạy hai lệnh cùng lúc có thể mở cùng profile, tranh tab | File lease `.local/locks/sp-<profile>.lock` hoặc hàng đợi tuần tự |
| 4 | **Email còn pending nhưng exit 0** | Người đọc JSON phải tự để ý `email_pending` | Thêm cờ `--require-email` để exit 2; hoặc incident mềm `email_pending` |
| 5 | **Chạy theo lịch / cảnh báo** | Chưa có Task Scheduler, Telegram khi incident | Scheduler gọi `sp_run` + đẩy incident qua Telegram console |
| 6 | **Phân loại `needs_human` vs retryable** | Incident có `next_action` nhưng chưa có trường máy đọc | Thêm `disposition`: `retry`, `human`, `tool_fix` |
| 7 | **Một mật khẩu dùng chung** | `SHOPIFY_SHOP_PW` áp cho mọi tài khoản; rủi ro và dễ lộ | Kho mật khẩu theo identity hoặc sinh mật khẩu riêng, lưu ngoài Git |
| 8 | **Đọc `.env` theo thư mục hiện tại** | `load_config` đọc `.env` tương đối; chạy sai thư mục sẽ thiếu bí mật | Neo đường dẫn theo gốc repo hoặc kiểm tra sớm |
| 9 | **Chứng cứ chứa PII** | Ảnh chụp có email, tên; lưu local là đúng nhưng cần chính sách xóa | Xoay vòng/xóa ảnh cũ, chỉ giữ ảnh mốc |
| 10 | **Nghiệm thu live của runner** | Đã chạy lô mới `0011`–`0020` từ đầu; xem mục 9 để biết chỗ còn hỏng | Chạy lại sau khi sửa `email_pending` và nhãn category |

## 7. So với luồng Instagram

| Hạng mục | Instagram | Shopify/Collabs |
|---|---|---|
| Thư viện | `scripts/ig/` | `scripts/sp/` |
| Tool gọi riêng | `ig_buy`, `ig_import`, `ig_connect`, `ig_status`, `ig_run` | `sp_prepare`, `sp_trial`, `sp_account`, `sp_email`, `sp_collabs`, `sp_status`, `sp_doctor`, `sp_run` |
| Runner | `ig_run.py --identities` | `sp_run.py --identities` |
| Checkpoint | bảng `instagram_run` | bảng `signup_run` + `collabs_run` (giữ nguyên) |
| Incident | `.local/incidents/ig/` | `.local/incidents/sp/` |
| Log | `.local/logs/ig/run-*.jsonl` | `.local/logs/sp/run-*.jsonl` |
| AI | Chỉ đọc incident/ảnh khi exit 2 | Như trên |

## 8. Giới hạn và nghiệm thu

- **01/12/2026:** **38/40** ID tới `waiting_social` (`0001`–`0033`, `0036`–`0040`); `0021`–`0030` đạt 10/10 application; `0020` restart thành công. Còn `0034`/`0035` 405 trial.
- **Đã có** khóa profile/lease + `profile_queue`, watchdog 60s + 2 lần phục hồi, `needs_human`/reason map (01/12). **Còn mở:** scheduler/Task Scheduler, cảnh báo Telegram, policy cho `email_verify_pending`.
- Lô `0011`–`0020` ngày 30/11 vẫn là mốc lịch sử: 8/10 tới `waiting_social`, 0/10 `verified` email (xem mục 9). Lý do thay đổi: runtime mới đã đo trên `0021`–`0030` và chạy live 38 ID.
- Bộ kiểm thử hiện **152 bài**; test mới ở [tests/test_runtime_optimization.py](../tests/test_runtime_optimization.py) và [tests/test_sp_runtime.py](../tests/test_sp_runtime.py).
- Khi gặp lỗi mới, tra [agent runbook](agent-runbook.md) trước khi chẩn đoán lại từ đầu.
- Lô `0006`–`0010` là bằng chứng cho các nhánh passkey, Cloudflare, retry account và badge email; xem [handoff](../handoffs/2026-11-30-shopify-collabs-0006-0010.md).
## 9. Kết quả lô `0011`–`0020` (30/11/2026)

Lần đầu `sp_run` chạy trọn một lô chưa hoàn tất, từ `ready_to_fill`:

| Kết quả | Số ID | Ghi chú |
|---|---|---|
| `waiting_social` | 8 | `0011`, `0013`–`0019`; email còn `email_verify_pending` |
| `account_click_pending` | 1 | `0012` — Shopify trả 403 khi bấm **Create account**; dừng, cần người |
| `trial_click_pending` | 1 | `0020` — chưa qua trial click |

Các lỗ hổng đã vá trong phiên:

- `retry-trial` + cột `signup_run.trial_retries` (tối đa 2): trial click bị "Method Not Allowed" không còn làm chết identity; runner mở lại entry trong tab cũ và bấm lại một lần.
- `account_form_ready`: nút **Create account** chưa bật thì blur ô mật khẩu, chờ, rồi reload một lần.
- Nhận `/signup/<uuid>/subscribe/checkout` (trial checkout) là `submitted`, và bắt `TimeoutError` khi click đã điều hướng thay vì coi là thất bại.
- `unused_accounts_entry`: tab `accounts.shopify.com/signup` còn trống email là entry chưa dùng, mở lại được.

Còn mở: **email**. Stage `email_verify_pending` không nằm trong `MAIL_STAGES` nên lượt sau bỏ qua việc chờ thư; 8 ID đã mở link nhưng không đọc được badge **Verified**. Cần đưa stage vào luồng chờ thư và thêm cách đọc badge chịu được giao diện mới trước khi coi `waiting_social` là hoàn tất.
