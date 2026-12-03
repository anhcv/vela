# Vela · Runtime tự động và phân công AI

Cập nhật 30/11/2026. Tài liệu này chốt cách biến các lượt chạy thủ công thành công thành runtime lặp lại được, và chỗ nào thực sự cần AI. Thiết kế luồng Instagram nằm ở [instagram-automation.md](instagram-automation.md); bản đồ tác vụ tổng thể ở [vela-system-map.md](vela-system-map.md).

## 0. Cập nhật 01/12/2026

- Chuỗi chuẩn: `sp_run` → `ig_run` → `vela sync-creators` → mint session Collabs tuần tự → `ap_profile` (một lần) → `ap_run`; gói trong `scripts/chain_run.py`.
- Mỗi worker có DB riêng (WAL, busy_timeout 5s), lease profile, focus mutex chỉ khi challenge; `--workers 1..3`, mặc định 1.
- Metrics mỗi batch: n/median/p90 từng bước, lỗi theo reason, recovery, token/ID, focus waits trong `.local/logs/{sp,ig}/metrics-*.json`.
- Không AI trong vòng lặp; AI chỉ draft free-text và đọc incident. Test: **152 bài**.

## 1. Nguyên tắc

- **Việc lặp lại chạy bằng Python, không gọi model.** Mua token, nhập cookie, bấm các màn hình, ghi checkpoint đều là mã tất định. Agent không nằm trong vòng lặp thành công.
- **Mỗi bước là một file tool gọi riêng**, có CLI riêng, exit code riêng và có thể chạy lại mà không làm lại bước trước.
- **AI chỉ xử lý sự cố**: đọc một file incident, xem một ảnh, quyết định sửa selector, đổi token hay dừng. Không đọc log dài, không theo dõi từng màn hình.
- **Chi phí đắt nhất là tiền mua token**, không phải token LLM. Guard: chỉ mua khi identity chưa có token; **thay tối đa 3 lần** (đổi từ 2 từ 30/11 vì token chết ~15%) và chỉ khi session bị từ chối rõ ràng. Health gate kiểm tra trước Collabs.

## 2. Bảng bước

| # | Bước | Tool gọi riêng | Đầu vào | Đầu ra / checkpoint | AI cần? |
|---|---|---|---|---|---|
| 0 | Chọn identity | `ig_status.py` | DB + CSV | Danh sách identity, stage, handle | Không |
| 1 | Mua token | `ig_buy.py` | `CLONEFBIG_API_KEY`, identity | `token_purchased`; token ở `.local/instagram-tokens.json`; handle vào CSV | Không. Chỉ cần người khi `purchase_ambiguous` |
| 2 | Nhập cookie + xác nhận login | `ig_import.py` | Token đã lưu, profile GPM | `cookie_imported` → `ig_logged_in` | Không. `token_invalid` tự thử lại và mua thay; `login_challenge` mới cần người |
| 3 | Chuyển professional + cấp quyền Collabs | `ig_connect.py` | Profile đã login, tab Collabs | `connect_opened` → `ig_professional` → `oauth_allowed` → `collabs_connected` → `guidelines_done` → `waitlist_ineligible` | Không. `ui_changed`/selector lệch mới cần AI sửa tool |
| 4 | Điều phối cả lô | `ig_run.py` | Dải identity | Chạy tuần tự các bước trên, tự thử lại network timeout, dừng identity lỗi và đi tiếp | Không |
| 5 | Đọc kết quả | `ig_status.py --json` | DB | Một object JSON; kèm incident nếu có | Không |
| 6 | Xử lý sự cố | Agent + ảnh evidence | File `.local/incidents/ig/<id>.json` | Quyết định: sửa tool, thử lại, hay bỏ identity | **Có** |

Luồng chuẩn:

```powershell
python scripts/ig_run.py --identities 6-10 --json
```

- Exit `0`: cả dải ở `waitlist_ineligible`.
- Exit `2`: có identity dừng; đọc incident của đúng ID đó.
- Exit `1`: lỗi cấu hình/chương trình, không phải lỗi một identity.

## 3. Vì sao chạy lặp lại không tốn token LLM

| Trước | Sau |
|---|---|
| Agent theo dõi từng màn hình, đọc log dài, tự quyết định bấm gì | Một lệnh `ig_run.py`, một dòng summary, exit code |
| Mỗi lượt phải suy luận lại luồng Instagram | Luồng nằm trong code; agent không tham gia khi thành công |
| Lỗi nằm rải trong log | Mỗi lỗi gói vào một file incident có `step`, `reason`, `stage`, `handle`, đường dẫn ảnh |
| Token mua rồi mới phát hiện mất | Token lưu trước khi dùng; checkpoint chặn mua lặp |

Portable contract để tích hợp hoặc chạy tự động:

```json
{
  "ok": 2,
  "total": 3,
  "results": {"6": "waitlist_ineligible", "7": "blocked:ui_changed", "8": "waitlist_ineligible"},
  "log": ".local/logs/ig/run-20261130T151142.jsonl"
}
```

## 4. Debug từng bước

| Việc | Lệnh | Ghi chú |
|---|---|---|
| Xem trạng thái | `python scripts/ig_status.py --identity 7` | Một dòng; không mở browser |
| Xem JSON + incident | `python scripts/ig_status.py --identity 7 --json --incidents` | Dùng khi cần máy đọc |
| Diễn tập không tác dụng phụ | `python scripts/ig_run.py --identities 7 --dry-run` | Chỉ đọc DB/kho token |
| Mua token | `python scripts/ig_buy.py --identity 7` | Từ chối mua nếu đã có token |
| Nhập cookie | `python scripts/ig_import.py --identity 7` | Cần profile GPM mở được |
| Chạy phần Collabs/IG | `python scripts/ig_connect.py --identity 7` | Cần tab Collabs hoặc tab conversion đang mở |
| Xem tab và màn hình, không click | `python scripts/ig_connect.py --identity 7 --inspect` | In host, path và tên màn hình từng tab |
| Xem log lần chạy | `.local/logs/ig/run-*.jsonl` | Mỗi dòng một sự kiện JSON |
| Xem bằng chứng | `.local/evidence/ig/<id>/*.png` | Ảnh từng mốc, không chứa cookie |

Mỗi tool dừng ở stage của riêng nó; chạy lại chỉ tiếp tục từ checkpoint. Không có bước nào phụ thuộc vào việc agent còn nhớ ngữ cảnh.

## 5. Khi nào thực sự cần AI

| Tình huống | Vì sao cần AI | Hành động gợi ý |
|---|---|---|
| `ui_changed` | Instagram đổi giao diện, selector không còn khớp | Xem ảnh incident, sửa `scripts/ig/connect.py`, thêm test |
| `login_challenge` | IG đòi xác minh người dùng | Dừng, xử lý thủ công; không tự vượt |
| `purchase_ambiguous` | Có thể đã tạo đơn | Đối soát clonefbig trước khi chạy lại |
| `collabs_state` / nhiều tab | Trạng thái Collabs không khớp giả định | Mở profile, đối chiếu tab, sửa tool nếu lặp lại |
| `category_missing` | Không còn xảy ra: đã có fallback | Chỉ kiểm tra nếu fallback cũng không chọn được |

Không cần AI: `network_timeout` (chạy lại), tab trắng (tool tự reload/mở tab mới), `token_invalid` (tool tự thử và mua thay trong giới hạn), hết identity (tool bỏ qua).

## 6. Vận hành định kỳ

Chạy tay hoặc đặt Windows Task Scheduler cho một lệnh duy nhất:

```powershell
python D:\Mara\projects\vela\scripts\ig_run.py --identities 2-5 --json
```

Khuyến nghị:

- Lần đầu của một dải: chạy tay để duyệt chi phí mua token.
- Các lần sau (retry, chạy tiếp): thêm `--max-repurchase 0` để không phát sinh mua mới.
- Đặt `--stop-on-error` khi cần dừng cả lô để người xem ngay; mặc định là đi tiếp identity khác.
- `--retry-transient 1` (mặc định) tự thử lại một lần khi gặp `network_timeout`; các lý do khác không tự thử để tránh che lỗi.
- Đọc `.local/logs/ig/run-*.jsonl` khi cần điều tra; không đưa log vào chat.

## 6b. Theo dõi collab mới bằng hộp thư (03/12/2026)

Collabs báo trước khi API kịp: mỗi lần duyệt là một mail "New collab" gửi về
catch-all. Poll 90 identity qua API thì chậm và dễ chết giữa đường (một phiên cần
login là cả lượt dừng). Vì vậy hộp thư là **chỉ mục**, nền tảng vẫn là **bằng chứng**.

```powershell
python scripts/collab_mail.py list                  # mail mới → identity nào
python scripts/collab_mail.py run                   # chỉ đọc, không ghi
python scripts/collab_mail.py run --commit          # sync đúng identity + export catalog
python scripts/collab_mail.py run --commit --ads    # + research/import/build cho mọi offer mới
```

- Địa chỉ nhận mail → alias → `identity_id` (map từ bảng `identity`), nên chỉ sync
  đúng tài khoản liên quan thay vì cả 90.
- **Link trong mail KHÔNG được ghi vào catalog**: mail hạ chữ thường mã affiliate
  (`NEHAALI62717`), còn link thật lấy từ API của chính identity đó.
- Trạng thái xử lý lưu ở `.local/state/collab-mail.json` theo `message_id`; chạy lại
  không xử lý trùng.
- Chạy định kỳ 10–15 phút bằng Task Scheduler là đủ; Gmail push cần endpoint công
  khai nên không dùng.

## 7. So với bản đồ cũ

| Hạng mục | Trước 30/11 | Sau khi tách tool |
|---|---|---|
| Điểm vào | `instagram_connect.py` một file ~1.000 dòng | `scripts/ig/` (thư viện) + 5 CLI nhỏ; file cũ thành shim tương thích |
| Chạy cả lô | `batch` trong file lớn, không có log/incident | `ig_run.py` có JSON, log JSONL, incident, exit code |
| Debug | Sửa file lớn, chạy lại cả pipeline | Chạy đúng một bước bằng CLI riêng |
| AI | Có mặt trong lúc chạy để xử lý màn hình | Chỉ đọc incident khi exit 2 |
| Checkpoint | Bảng `instagram_run` | Giữ nguyên, không đổi schema |

**Cập nhật 01/12:** đã có `chain_run.py` (chuỗi 3 giai đoạn), `profile_queue.py` (tối đa ~8 profile active) và `sp_release.py`. Phần chưa làm: scheduler/Task Scheduler thường trú và cảnh báo Telegram khi incident. Khi cần, thêm scheduler gọi `chain_run.py`; không cần sửa các bước.

## 8. Áp dụng cho Shopify/Collabs (30/11/2026)

Luồng identity → Shopify trial → xác thực email → Collabs onboarding dùng cùng nguyên tắc và đã được gói thành runtime riêng:

```powershell
python scripts/sp_run.py --identities 6-10 --json
```

- Tool gọi riêng: `sp_prepare`, `sp_trial`, `sp_account`, `sp_email`, `sp_collabs`, `sp_status`, `sp_doctor`.
- Runner `sp_run.py` trả exit 0/2/1, ghi incident ở `.local/incidents/sp/` và log ở `.local/logs/sp/`.
- AI chỉ đọc incident + ảnh khi exit 2; không theo dõi từng màn hình.
- Bảng bước, mã lý do và danh sách khối sự cố cần xây ở [shopify-runtime.md](shopify-runtime.md).

So sánh nhanh hai runtime:

| Hạng mục | Instagram | Shopify/Collabs |
|---|---|---|
| Thư viện | `scripts/ig/` | `scripts/sp/` |
| Runner | `ig_run.py` | `sp_run.py` |
| Checkpoint | `instagram_run` | `signup_run` + `collabs_run` |
| Incident | `.local/incidents/ig/` | `.local/incidents/sp/` |
| Bí mật | token ở `.local/instagram-tokens.json` | mật khẩu Shopify trong `.env` |

## 9. Runtime apply brand (30/11/2026)

Nhánh brand dùng cùng nguyên tắc nhưng giao tiếp với Collabs qua **API creator** thay vì mở browser cho từng brand. Toàn bộ thiết kế, số đo catalog, policy và API ở [brand-apply.md](brand-apply.md) và [collabs-api.md](collabs-api.md).

```powershell
python scripts/ap_run.py --identities 2-5 --commit --max-apply 3 --json
```

| Bước | Tool gọi riêng | AI cần? |
|---|---|---|
| Giữ phiên 24h | `ap_keepalive.py --due` | Không |
| Kiểm phiên + quota | `ap_session.py` | Không |
| Chẩn đoán API/form | `ap_api.py` | Không |
| Chuẩn hoá profile một lần | `ap_profile.py --commit` | Không |
| Khảo sát form | `ap_survey.py` | Không |
| Soạn đáp án | `ap_draft.py` | **Có**, chỉ free text |
| Nộp | `ap_apply.py --commit` | Không |
| Đồng bộ duyệt/link | `ap_sync.py` | Không |
| Chạy cả dải | `ap_run.py --commit` | Không (draft nằm trong pipeline) |
| Đọc trạng thái | `ap_status.py` | Không |
| Báo cáo | `ap_dashboard.py` (`--serve` cho live) | Không |
| Xử lý sự cố | Agent đọc `.local/incidents/ap/<id>.json` | **Có** |

Thứ tự trong `chain_run.py`: `sync-creators` → mint session → `ap_profile` (một lần/identity) → `ap_run` (10 application). Profile chạy trước application đầu tiên vì API không phụ thuộc menu; xem [collabs-api.md §3.1](collabs-api.md#31-profile-update-01122026).

Khác biệt so với hai runtime trước:

| Hạng mục | Instagram | Shopify/Collabs | Apply brand |
|---|---|---|---|
| Thư viện | `scripts/ig/` | `scripts/sp/` | `scripts/ap/` |
| Runner | `ig_run.py` | `sp_run.py` | `ap_run.py` |
| Cách giao tiếp | Playwright + CDP | Playwright + CDP | Cookie + HTTP GraphQL |
| Checkpoint | `instagram_run` | `signup_run` + `collabs_run` | `applications` + `brands.applied_creator` + `partnerships` + `apply_attempts` |
| Cache | token file | checkpoint DB | survey/answers theo `(brand, persona)` |
| Giới hạn ngoài | token/proxy | email/GPM | **10 application/tuần/tài khoản**; một brand một account |
| Song song | `--workers 1..3` (mặc định 1), mỗi worker một profile/DB | như trên | nhiều account song song, mỗi account tuần tự + gap ngẫu nhiên |
| Phiên | cookie IG | profile GPM | ping 6h giữ cookie 24h; browser khi cookie chết |
| AI | chỉ incident | chỉ incident | **soạn free text**, có rule layer |

Bài học áp dụng: cùng một lỗi chỉ ghi một incident có `step`/`reason`/`next_action`; tool đọc lại trạng thái nguồn trước khi thử lại (đặc biệt sau submit); mọi bước ghi đều có plan/commit; chi phí lặp lại nằm ở proxy và thời gian, không ở token LLM.

**Cập nhật 01/12:** `chain_run.py` nối 3 giai đoạn và mint session tuần tự; `ap_recycle.py` đã có; 290 application đã nộp. Còn mở: Task Scheduler, cảnh báo Telegram khi `ap_run` exit `2`, và module harvest/payout.
