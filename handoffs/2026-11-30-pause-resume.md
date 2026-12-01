# Handoff · Tạm dừng 30/11/2026 20:08

> **Đã tiếp tục lúc 20:57 và chạy hết quota.** Kết quả cuối: **190 application, 19/19 account 10/10, 177 partnership, 0 duyệt**. Xem [handoff 190 application](2026-11-30-190-applications.md) và [status](../docs/status.md). Phần dưới giữ làm lịch sử lúc tạm dừng.

Anh yêu cầu dừng an toàn. Không còn job hay tiến trình Python nào. DB đã backup; trạng thái dưới đây là mốc để tiếp tục khi Anh nói **“làm tiếp”**.

## 1. Trạng thái lúc dừng

| Hạng mục | Giá trị |
|---|---|
| Creator | **19** (`0001`–`0019`, trừ các ID chưa nối IG) |
| Application đã nộp | **160** |
| Đã duyệt / có link | **0 / 0** |
| Partnership record | **142** (PENDING) |
| Quota còn lại | **30 lượt**: `0012` 1, `0015` 4, `0016` 8, `0017` 8, `0018` 6, `0019` 3 |
| Account đã đủ 10 | `0001`–`0011`, `0013`, `0014` (13 account) |
| Catalog policy | 16.276 allowed, 2.535 restricted, 179 prohibited, 2 unknown |
| Survey | 716 brand; 2 `closed`, 11 `mismatch`; 8 brand còn `needs_human` |
| Backup | `.local/archive/vela.sqlite3.paused-20261130T200800.bak`; identity cùng tên |

Bảng account: `0001` 10, `0002` 10, `0003` 10, `0004` 10, `0005` 10, `0006` 10, `0007` 10, `0008` 10, `0009` 10, `0010` 10, `0011` 10, `0012` 9, `0013` 10, `0014` 10, `0015` 6, `0016` 2, `0017` 2, `0018` 4, `0019` 7.

## 2. Việc đã chạy trong phiên thử

- 5 lượt `ap_run --all --commit` (một số bị dừng giữa chừng để sửa lỗi), tổng 160 application.
- `ap_sync` cập nhật 142 partnership PENDING; chưa brand nào duyệt nên chưa có link.
- `ap_keepalive` mint/refresh phiên cho toàn bộ account; cookie trượt 24h.
- Dashboard tĩnh + live (`--serve`) đã chạy.

## 3. Vấn đề gặp và cách đã sửa

| # | Vấn đề | Ảnh hưởng | Cách sửa |
|---|---|---|---|
| 1 | 3 worker cùng mở GPM profile → `gpm_unavailable` | 0001/0003/0005 fail ở lượt đầu | Preflight session tuần tự bằng `ap_keepalive --all --refresh-missing --workers 1`; chạy `ap_run --workers 2` |
| 2 | `TypeError: sequence item 0: expected str instance, list found` khi GraphQL trả `userErrors.field` dạng list | Run 1 báo mọi account blocked dù đã nộp 45 application | Sửa `api.user_error_text` xử lý list cho `field`/`code` |
| 3 | `needs_human` vì option select lệch hoa/thường, options giả trên TEXT, repeated opening | Nhiều account chỉ nộp 1–8 thay vì 10 | Fuzzy option matching, bỏ kiểm tra repeated opening, bỏ options với TEXT, thêm facts cá nhân |
| 4 | Carabux mô tả “adult online site” nhưng category BEAUTY | Đã nộp 1 application không phù hợp | Thêm `policy-description-scan`, chặn answer có ý từ chối; Carabux bị đánh dấu prohibited, không nộp lại |
| 5 | Brand lỗi form/link chết không được đánh dấu | Có thể survey lại nhiều lần | `survey_state` terminal `closed`/`invalid`/`mismatch`/`dead`; reset thủ công `ap_survey --brand ... --reset` |
| 6 | Trùng brand giữa account khi chạy song song | Hai account có thể cùng nhắm một brand | `brands.claim_creator` khóa 90 phút + `applied_creator` one-slot |
| 7 | Quota chưa được đếm khi account mới mint phiên | Có thể bỏ sót lượt | `sync_account` lấy `submittedApplications` mỗi lần chạy |
| 8 | `ap_run` exit 1 dù chạy xong (log run 4) | Không ảnh hưởng dữ liệu, nhưng khó đọc tự động | Cần kiểm tra nhánh return/exception của `main` ở lần chạy tiếp |

## 4. Quyết định giữ nguyên khi làm tiếp

1. Mỗi brand chỉ một account nộp; brand đã duyệt bỏ qua vĩnh viễn.
2. Recycle **7 ngày** cho `declined`, **14 ngày** cho `pending`; cho phép recycle pending; approved không bao giờ.
3. Restricted bị loại khỏi pool apply.
4. Câu hỏi cá nhân được populate bằng facts mặc định; có thể override `creators.facts_json`.
5. Trả lời không được chứa ý từ chối (“I'll pass”, “mismatch”, “adult content”…) — nếu có thì dừng `needs_human`, không submit.
6. 50 account mới/ngày → tuần 1 500 app/ngày, tuần 2 1.000/ngày, tuần 3 1.500/ngày; phủ 16.283 brand còn lại khoảng **18 ngày** lý thuyết. Con số thực tế sẽ thấp hơn do brand chết/duyệt chậm.
7. Task Scheduler để sau khi chạy tay vài lượt.

## 5. Khi Anh nói “làm tiếp”

```powershell
Set-Location D:\Mara\projects\vela
$env:PYTHONPATH='src'; $env:PYTHONUTF8='1'
python scripts/ap_status.py
python scripts/ap_keepalive.py --all --due --json
python scripts/ap_run.py --all --commit --workers 2 --max-applications 30 --survey-per-account 8 --min-gap 12 --json
python scripts/ap_sync.py --all --json
python scripts/ap_dashboard.py
```

Sau khi hết 30 lượt: chờ mốc 7 ngày để quota trượt, rồi:

```powershell
python scripts/ap_recycle.py --declined-after-days 7 --pending-after-days 14 --dry-run --json
python scripts/ap_run.py --all --commit --workers 2 --recycle --json
```

Kiểm tra trước khi chạy:
- `ap_status.py` phải thấy đúng số đã nộp/remaining.
- Nếu phiên quá 24h, `ap_keepalive --all --refresh-missing` (mở browser tuần tự).
- Nếu `ap_run` trả exit 2, đọc `.local/incidents/ap/<id>.json`; không chạy lại mù.
- `reports/dashboard.html` và `--serve` để xem tiến độ.

## 6. Việc còn mở

1. **Carabux**: application đã gửi trước khi bị chặn; brand đã prohibited, không nộp lại. Không có API rút application; theo dõi phản hồi.
2. **8 brand needs_human**: sau khi sửa fuzzy/facts, chạy lại sẽ tự regenerate vì cache needs_human bị bỏ.
3. **30 lượt quota**: chạy nốt khi Anh cho phép.
4. **Chờ duyệt**: 142 partnership PENDING, chưa có link; `ap_sync` sẽ lấy link khi APPROVED, `vela links` xuất cho Ads.
5. **Exit code 1 của `ap_run`**: cần tái hiện và sửa để scheduler đọc đúng.
6. **Task Scheduler**: sau vài lượt chạy tay.
7. **Harvest/payout + Ads**: phiên sau.

## 7. File trạng thái

- [docs/status.md](../docs/status.md) — mốc tạm dừng và lệnh tiếp tục.
- [docs/brand-apply.md](../docs/brand-apply.md) — thiết kế/runtime apply.
- [docs/reports/2026-11-30-system-report.md](../docs/reports/2026-11-30-system-report.md) — báo cáo tổng hợp.
- `.local/logs/ap/manual-run-1..5.log` — log từng lượt.
- `.local/tmp/pause-snapshot.txt` — snapshot số liệu lúc dừng.
