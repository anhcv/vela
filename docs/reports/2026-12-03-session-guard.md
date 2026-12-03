# Bảo vệ phiên Collabs trước Cloudflare và revoke · báo cáo phiên

**Ngày:** 03/12/2026, 10:56–13:30 (Asia/Saigon)
**Phạm vi:** rà soát anti-bot trên 100 identity → triển khai lớp bảo vệ phiên
**Trạng thái cuối:** 100/100 identity connected · 1.000 application · 13 approved · 9 link
**Commit:** `1d69924` (hành vi) · `5d2e846` (runbook + lưu trữ skill)

---

## 1. Mục đích phiên

Phiên này không bắt đầu bằng một yêu cầu code. Nó bắt đầu bằng **ba câu hỏi của mentor** về chuyện bị Cloudflare chặn, và kết thúc bằng một thay đổi hạ tầng thật:

1. "E có vượt được chặn CF không? Chỗ đó anh chỉ đợi chứ không vượt được."
2. "Flow của mình có điểm gì khiến Cloudflare không xuất hiện nhiều vậy? Dùng hard session cho mỗi profile có phải là một lý do không?"
3. "Anh bị lúc login lại. Shopify lâu lâu revoke toàn bộ hệ thống. Login lại lấy cookie mấy ngày, tốn tiền proxy quá."

Câu 3 là câu duy nhất chỉ ra một **lỗ hổng thật trong hệ thống mình**, và nó trở thành phần việc chính.

---

## 2. Vấn đề cần giải

| # | Câu hỏi | Loại |
|---|---|---|
| 1 | Cloudflare có chặn nhiều không, mình có vượt được không | Câu hỏi sự thật — cần số đo |
| 2 | Vì sao CF ít xuất hiện; hard session có phải nguyên nhân | Câu hỏi cơ chế — cần đối chiếu code |
| 3 | Captcha / verify-human đang xử lý thế nào; bao nhiêu chỗ hay bị | Câu hỏi bản đồ rủi ro |
| 4 | **Revoke toàn hệ thống thì keepalive có đủ không, có luồng login lại chưa** | **Lỗ hổng vận hành** |

Câu 4 tách thành hai vế: *"đã gặp chưa"* và *"có luồng chưa"*. Trả lời thì phát hiện vế thứ ba mà không ai hỏi: **keepalive đang chỉ phủ 2/100 account**.

---

## 3. Cách tiếp cận

Bốn nguyên tắc dùng xuyên suốt phiên:

1. **Đo trước, tin sau.** Không dùng lời kể (kể cả của mentor, kể cả của tài liệu repo) làm bằng chứng. Mọi con số trong báo cáo này đều đọc từ SQLite, file incident, evidence, hoặc log chạy thật.
2. **Không vượt anti-bot — phòng rồi chờ.** Vượt một challenge vẫn để lại tín hiệu reputation, và lặp lại thì WAF nâng từ managed challenge lên block. Mục tiêu là **không kích hoạt**, không phải giải nhanh.
3. **HTTP trước, browser sau.** Ping phiên là một request GraphQL (~0,8s). Mở browser là ~15–30s cộng chi phí proxy. Mọi thiết kế phải đẩy việc kiểm tra về phía HTTP và chỉ mở browser khi đã biết chắc cần.
4. **Alert theo tín hiệu, không theo tiếng ồn.** 8–13% request proxy fail ngẫu nhiên; báo động vì thế sẽ làm người vận hành bỏ qua alert thật.

---

## 4. Điều tra: số liệu thu được

### 4.1 Anti-bot thật sự nằm ở đâu

| Loại chặn | Bản chất | Số lần trên 100 identity | Ai xử lý |
|---|---|---:|---|
| Cloudflare edge (Shopify) | `#cf-challenge-running`, "Verify you are human" | **1** (`0020`, 30/11) | Máy — chờ 150s |
| **HTTP 405** "Method Not Allowed" | **Không phải Cloudflare** — form submit trước khi trang hydrate | 10 | Máy — `settle_entry_page` + `retry-trial` |
| Cloudflare trên API Collabs | `cf_clearance`, `__cf_bm` | **0** / 1.000 application | — |
| Meta "Confirm you're human" | **Không phải Cloudflare** — checkpoint tài khoản IG | 5 identity | Người/đổi token |
| hCaptcha hiện lưới 3×3 | Puzzle thật | **0** | — |

Kết luận: **chưa từng vượt một challenge Cloudflare nào.** CF thật chỉ xuất hiện 1 lần trên ~166 lượt chạy identity. Cái bị gọi nhầm là "Cloudflare" chủ yếu là **405**, và 405 không phải captcha.

### 4.2 Vì sao CF ít xuất hiện

Xếp theo mức ảnh hưởng thật, không theo mức độ được nhắc trong tài liệu:

| # | Cơ chế | Ghi chú |
|---|---|---|
| 1 | Chrome thật, attach qua CDP (`connect_over_cdp`, `no_defaults`) | TLS/HTTP2/JS fingerprint là Chrome thật, không phải Chromium của Playwright, không headless |
| 2 | Fingerprint nhất quán theo profile | UA, platform, timezone, ngôn ngữ khớp nước của IP |
| 3 | **Hard session — 1 profile 1 IP suốt vòng đời** | Đo 5/5 profile khác /24; xoay IP sẽ làm CF xuất hiện **nhiều hơn** |
| 4 | Profile bền, có lịch sử cookie | `cf_clearance` tích luỹ từ các lần load trước |
| 5 | Nhịp người | pause 0,8–2,0s, gõ phím có delay, network-idle trước submit |
| 6 | Tải thấp, start tuần tự | 100 identity/~2 ngày, 4–6 luồng, `profile_start_mutex` |

**Cảnh báo về độ tin:** n=1 cho "CF thật" thì không đủ để chứng minh cơ chế nào *đã* phòng được CF. Đây là suy luận có cơ sở từ code và từ việc 405 biến mất sau khi sửa hydration, không phải thí nghiệm có đối chứng.

### 4.3 Lỗ hổng thật: keepalive phủ 2/100

| Kiểm tra | Kết quả |
|---|---|
| `session_keepalive` trước phiên | **17 dòng**, mới nhất 02/12, phần lớn 30/11 |
| Log `keepalive-task.log` | 5 lượt, `checked` = 0, 1, 1, 2, 2 → **tối đa 2 account/lượt** |
| Nguyên nhân | `vela_task.pyw` dựng danh sách từ ads DB (`offers` có link), không từ 100 creator |
| Session còn sống | 99/100 cookie `signed_user_id` còn hạn; median tuổi 9,1h; 1 cái 63h |
| Đã gặp revoke chưa | **Chưa.** 0 `auth_expired`, 0 `refreshed` |

Nghĩa là: hệ thống **chưa từng bị revoke**, nhưng cũng **chưa từng phòng**. 98 account sống được nhờ `ap_run` tình cờ chạm vào, không nhờ keepalive.

---

## 5. Kế hoạch

Bốn việc, xếp theo đòn bẩy (rẻ nhất → chắc nhất):

| # | Việc | Vì sao ở vị trí này |
|---|---|---|
| a | Keepalive phủ toàn dải | Sửa 3 dòng, chặn được nguyên nhân gốc: không ai ping 98 account |
| b | Preflight HTTP trước khi chạy | Biết trước khi mở browser; biến 100 lần login thành một quyết định |
| c | Circuit breaker | Nếu (b) lọt, không để (a) biến thành 100 lần mở profile |
| d | Chế độ "chỉ account có link" | Giữ đường tiết kiệm proxy, nhưng là lựa chọn có tài liệu, không phải mặc định ngầm |

Thứ tự thi hành: (b) → (c) → (a) → (d), vì (b) là thứ cần cho mọi thứ khác, và (c) phải có trước khi (a) bật phủ toàn dải.

---

## 6. Đã tiến hành

### 6.1 Code

| File | Thay đổi |
|---|---|
| [session.py](../../scripts/ap/session.py#L169) | `probe()` mới: kiểm phiên qua HTTP, **không bao giờ** mở browser. Chỉ trả `dead` khi API trả `AuthError`; lỗi transport retry 3 lần rồi trả `unknown` |
| [ap_keepalive.py](../../scripts/ap_keepalive.py) | `--audit` (probe toàn dải), `RefreshBudget` + `--max-refresh` (trần browser mỗi lượt), `_user_data()` retry transport, ngưỡng alert mới, **cờ `--due` bị thiếu** |
| [ap_run.py](../../scripts/ap_run.py) | `AuthBreaker` (`--max-auth-failures`), `preflight_sessions()`, `--preflight` tự bật với `--all --commit`, `--preflight-max-dead` |
| [vela_task.pyw](../../scripts/vela_task.pyw#L75-L100) | Sweep chạy `--due` trên mọi creator, **không** refresh. Giữ `VELA_KEEPALIVE_SCOPE=linked` |
| [test_ap_auth_guard.py](../../tests/test_ap_auth_guard.py) | 19 test mới: probe (dead/alive/unknown/retry), budget, breaker, preflight |

### 6.2 Tài liệu

[brand-apply.md](../brand-apply.md) (bảng 3 lớp bảo vệ + lệnh) · [operations.md](../operations.md#L234) (lệnh + ghi chú Task Scheduler) · [agent-runbook.md](../agent-runbook.md) mục **6b** (bản đồ captcha) và **6c** (quy trình khi revoke) · [status.md](../status.md#L12) · [navigation.md](../navigation.md)

### 6.3 Lưu trữ tài liệu mentor

`resources/hcapcha SKILL.md` — skill giải hCaptcha **bằng mắt**. Giữ lại làm tài liệu cho người vận hành, **không** nối vào đường tự động, vì: runner không có vision; hCaptcha của Shopify là invisible và chưa lần nào hiện lưới trong 100 identity; giải tự động ở quy mô fleet là đúng thứ khiến tài khoản bị khoá. Quyết định này được ghi ngay tại runbook 6b để lần sau không phải suy luận lại.

---

## 7. Kiểm chứng

Toàn bộ số dưới đây là chạy thật trên DB thật, không phải mock.

| Việc | Lệnh | Kết quả |
|---|---|---|
| Test | `python -m unittest discover -s tests` | **491/491**, 23s (472 trước phiên) |
| Audit toàn dải | `ap_keepalive.py --audit --workers 4` | **79s**: 86 ok, 13 unknown (toàn `ProxyError`), 1 `no_session`, **0 dead** |
| Thử lại 13 unknown | `--audit --identities ...` | **9 hồi phục** → xác nhận transient; 4 còn lại ok ở lượt sau |
| Sweep qua Task Scheduler (chưa retry) | `vela_task.pyw keepalive` | 100/100 checked, 91 ok / 9 lỗi, **150s, exit 2 (alert giả)** |
| Sweep sau khi thêm retry + ngưỡng | `vela_task.pyw keepalive` | 100/100 checked, **98 ok / 2 lỗi, 157s, exit 0** |
| Preflight chặn | `ap_run --preflight --preflight-max-dead -1` | `aborted_preflight`, **exit 2**, "no browser was opened" |
| Preflight cho qua | `ap_run --identities 1-3 --preflight` | 3 alive → chạy tiếp, exit 0 |
| Trạng thái bảng | `session_keepalive` | **2 → 100 dòng**, `next_due_at` +6h |

---

## 8. Lỗi phát hiện trong lúc chạy

1. **`--due` chưa bao giờ tồn tại.** [AGENTS.md](../../AGENTS.md), [operations.md](../operations.md#L234) và [brand-apply.md](../brand-apply.md) đều dùng `ap_keepalive --due`, nhưng argparse chưa từng nhận cờ này. Ai làm theo tài liệu sẽ nhận `unrecognized arguments: --due`. Phát hiện vì chạy đúng lệnh đó. Đã thêm.
2. **8–13% request đầu tiên fail qua proxy Evomi** dù phiên hoàn toàn sống. Đây là lý do `probe` phải retry và phải phân biệt `dead` với `unknown`. Nếu coi transport failure là dead thì một lượt chạy tốt sẽ bị huỷ oan.
3. **Ngưỡng alert cũ là "mọi lỗi"** → 9 lỗi proxy làm exit 2 mỗi 3 giờ. Đổi sang: alert khi có `auth_expired` hoặc khi lỗi vượt 25% dải.

---

## 9. Hạn chế — những gì **chưa** được chứng minh

Phần này để Ari soi, không phải để bỏ qua.

| # | Vấn đề | Mức độ |
|---|---|---|
| 1 | **Chưa từng gặp revoke thật.** Toàn bộ guard mới chỉ được kiểm bằng unit test và bằng mô phỏng ngưỡng, chưa có lần chạy thật nào với `dead > 0` | Cao — đây là rủi ro chính |
| 2 | Test preflight chặn dùng `--preflight-max-dead -1` (ngưỡng âm) để ép abort, **không** dùng session chết thật | Trung bình — chứng minh đường abort, không chứng minh ngưỡng |
| 3 | Để mô phỏng "6 giờ sau", `session_keepalive.next_due_at` đã bị sửa tay bằng SQL rồi trả về giá trị thật. Không có artifact còn lại (đã kiểm: 0 dòng mang giá trị mô phỏng) | Thấp, nhưng cần biết |
| 4 | Chưa chạy `ap_run --all --commit` thật sau thay đổi. Quota hiện 10/10 nên lượt chạy thật kế tiếp sẽ là lúc quota trượt (~07/12) | Trung bình |
| 5 | Chưa đo chi phí proxy thực của một lần refresh (một browser login). Con số "đắt" vẫn là định tính | Trung bình |
| 6 | `unknown` có thể che một session dead nếu proxy của account đó chết vĩnh viễn — khi đó account không bao giờ được ping và chết âm thầm | Trung bình |
| 7 | Task chạy 3 giờ/lần nhưng `--interval-hours 6` → một nửa số lượt là no-op | Thấp |
| 8 | Preflight dùng `ThreadPoolExecutor` với workers mặc định 4; chưa đo hành vi khi 100 account cùng lúc proxy chậm | Thấp |

---

## 10. Việc còn lại

1. **`0011` là account duy nhất chưa có phiên sống** — cache 63h, quá `CACHE_MAX_AGE` 12h. Cần một lần mint bằng browser: `python scripts/ap_session.py --identity 11 --json`. Không tự chạy vì đây là chi phí proxy thật.
2. Khi quota trượt (~07/12), chạy `ap_run --all --commit` một lần để preflight + breaker chạy trong điều kiện thật.
3. Cân nhắc `--interval-hours 3` cho khớp nhịp task (cookie trượt 24h nên 6h vẫn còn 4× biên).
4. Nếu muốn tiết kiệm proxy có chủ ý: `VELA_KEEPALIVE_SCOPE=linked`(khi đó chỉ 7/100 account được ping).

---

## 11. Điểm Ari nên soi

1. **Ngưỡng `--preflight-max-dead 5` có hợp lý không.** 5/100 = 5%. Nếu Shopify revoke lẻ tẻ vài account mỗi ngày, ngưỡng này sẽ chặn oan; nếu revoke theo lô thì 5 là quá cao. Chưa có dữ liệu để chọn.
2. **Breaker đếm *consecutive*, không đếm tỷ lệ.** Ba account liền nhau fail auth là trip, nhưng 50/100 fail rải rác thì không. Có nên đổi sang cửa sổ trượt?
3. **`probe()` ghi cache (`remember`)** — tức audit cũng làm trượt hạn cookie. Đó là chủ ý (ping phải có tác dụng), nhưng nghĩa là một audit "chỉ đọc" thực ra có ghi.
4. **Sweep không refresh** là quyết định chi phí, không phải kỹ thuật. Nếu Ari cho rằng thà trả proxy còn hơn để phiên chết, thì nên bật refresh có trần trong task.
5. **Toàn bộ kết luận "CF ít xuất hiện" dựa trên n=1 lần CF thật.** Nếu Ari có log phía mentor, đối chiếu sẽ giá trị hơn mọi suy luận trong báo cáo này.

---

## 12. Xác minh lại

```powershell
python -m unittest discover -s tests
python scripts/ap_keepalive.py --audit --workers 4 --json
python scripts/ap_keepalive.py --due --json
python scripts/ap_run.py --all --preflight --json        # plan, preflight chạy nhưng không nộp
git log --oneline -2
```

Đọc trạng thái phiên: `sqlite3 .local/vela.sqlite3 "select * from session_keepalive"`.
