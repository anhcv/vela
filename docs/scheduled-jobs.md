# Vela · Tác vụ định kỳ

**03/12/2026 · đã bật đủ, và đã sửa lỗ hổng một campaign**

Nguyên tắc: **việc lặp chạy bằng Python**. Bốn task Windows dưới đây chạy bằng
`pythonw` (không cửa sổ, không token LLM). Chỉ một việc cần agent: đọc mail và
dựng campaign, vì nó phải quyết định khi dữ liệu mơ hồ.

---

## 1. Đang chạy (Windows Task Scheduler)

| Task | Nhịp | Lệnh | Làm gì |
|---|---|---|---|
| **VelaGuard** | 5 phút | `ads_guard.py check --all-bindings --commit` | vượt 80% ngân sách ngày của **bất kỳ** campaign nào thì pause campaign đó |
| **VelaDaily** | 30 phút | `vela_daily.py --due` | cost + coverage + reconcile cho **từng** campaign, watermark riêng |
| **VelaKeepalive** | 3 giờ | `ap_keepalive.py --due` | ping phiên Collabs |
| **VelaSweep** | 30 phút | `ap_sync.py --batch 10 --timeout-seconds 45` | sync 10 tài khoản cũ nhất, bỏ qua tài khoản đang bị quarantine |

Cài lại sau khi đổi máy hoặc đổi code: `python scripts/vela_scheduler.py install`.
Kiểm tra: `python scripts/vela_scheduler.py status`.

## 2. Đang chạy (harness schedule)

| Schedule | Nhịp | Việc |
|---|---|---|
| `schedule-70b28c54` | 15 phút | `collab_mail.py run --commit --ads`: mail "New collab" → sync đúng identity → export → research/import/build → ghi report brand |

Đây là việc **duy nhất** cần agent, vì phải đọc mail và quyết định. Nó không tự
enable campaign — tiền là quyết định của người.

## 3. Không đưa lên lịch

| Việc | Vì sao |
|---|---|
| `ap_sync --all` mỗi 15 phút | `VelaSweep` đã quét cuốn chiếu 10 tài khoản/30 phút; quét cả 100 tài khoản một lượt là 15 phút và gặp tài khoản cần login |
| Tăng bid / budget tự động | quyết định tiền, cần người duyệt |
| `ap_run --commit` (nộp application) | nộp là hành động thật, chạy theo lô được giao |
| `chain_run` | chạy khi có dải identity mới |

## 4. Lỗ hổng đã sửa: scheduler giả định một campaign

Trước 03/12, `vela_scheduler` gọi `active_campaign()` và **từ chối cài** khi có
nhiều hơn một binding. Hôm nay có **3 campaign** đang chạy, nên đây là lỗi chặn.

Đã chọn cách (2) trong ba cách đã nêu: **guard tự lặp mọi binding**.

- `ads_guard.py check --all-bindings`: đọc `campaign_bindings WHERE effective_to IS NULL`, chạy một lượt cho từng campaign, gộp kết quả.
- `vela_daily.py`: bỏ yêu cầu "đúng một binding"; mỗi campaign có watermark riêng theo `scope=campaign_id`.
- `vela_task.pyw`: task guard gọi `--all-bindings`; thêm task `sweep`.

Thêm 100 campaign chỉ cần thêm binding; không sửa code, không thêm task.

## 5. Sweep để không sót offer (trường hợp profile 65)

Mail không phủ hết: một số partnership được duyệt mà không có mail "New collab".
Vì vậy **VelaSweep** vẫn cần, nhưng chạy theo kiểu cuốn chiếu để không treo:

- Mỗi 30 phút lấy **10 tài khoản cũ nhất** (`--batch 10`), không phải cả 100.
- Mỗi tài khoản chạy như **tiến trình con** với timeout 45 giây; quá hạn thì **kill** (thread không kill được nên trước đây một tài khoản treo làm cả lượt dừng).
- Tài khoản timeout **3 lần** bị đưa vào **quarantine 24 giờ** (`.local/state/sync-quarantine.json`), lượt sau bỏ qua. Hết 24 giờ thử lại.
- Đo thực tế: 10 tài khoản = 94 giây (6 sync, 4 timeout bị quarantine).

Như vậy toàn bộ 100 tài khoản được phủ trong ~5 giờ, không lần nào treo, và tài
khoản hỏng không tiêu thời gian của lượt sau.

## 6. Kiểm tra sức khoẻ bằng một lệnh

```powershell
python scripts/vela_status.py --json
python scripts/ads_guard.py status --json
python scripts/vela_scheduler.py status
```

Ba thứ phải xanh trước khi tin số liệu: **guard không bị kill**, **coverage
complete**, **binding trỏ đúng campaign đang chạy**.

## 7. Việc còn thiếu (đề xuất, chưa làm)

| Việc | Vì sao | Cách làm |
|---|---|---|
| Backup SQLite hằng ngày | mất `.local` là mất toàn bộ lịch sử | thêm task `vela_backup.py` vào scheduler (5 dòng) |
| Cảnh báo khi Ad Strength tụt dưới GOOD | copy xuống hạng là mất Quality Score | đọc trong `ads_brand_report` hằng ngày, so với lần trước |
| Tổng hợp Telegram hằng ngày | anh đang phải mở terminal | `vela_daily` đã có `vela_alert`, chỉ cần bật |
