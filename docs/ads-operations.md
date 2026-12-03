# Vela · Vận hành Ads hằng ngày

**03/12/2026 · luồng đọc số, đổi bid, và quyết định**

Mỗi campaign brand là một thử nghiệm nhỏ. Tài liệu này là thứ tự việc phải làm
mỗi ngày, lệnh cụ thể, và ngưỡng để ra quyết định. Không có bước nào cần suy đoán.

---

## 0. Một lần mỗi sáng (3 phút)

```powershell
python scripts/vela_daily.py --due --json        # cost + impression + clicks hôm qua
python scripts/ads_guard.py status --json        # kill switch, lần pause gần nhất
python scripts/vela_scheduler.py status          # 3 task Windows còn Ready không
```

Đọc: **impression có lớn hơn 0 không**. Bằng 0 sau 24 giờ là bid chưa mua được chỗ
đứng — không phải copy sai.

---

## 1. Đọc hiệu suất

```powershell
python scripts/ads_metrics.py collect --campaign <id> --from <d> --to <d> --commit --json
python scripts/ads_reconcile.py run --offer <offer_id> --from <d> --to <d> --commit --json
python scripts/ads_brand_report.py write --offer <offer_id>
```

Lệnh cuối ghi `docs/brands/<brand>.md` — file để anh đọc lại sau sáu tuần và để
share. Phần **Ghi chú** trong file được giữ nguyên qua mọi lần sinh lại; đó là chỗ
ghi lý do của mỗi lần đổi bid.

Ba số cần nhìn, theo thứ tự:

| Số | Ở đâu | Nói điều gì |
|---|---|---|
| Impression | `vela_daily` | Campaign có được tham gia đấu giá không |
| Click | `ads_metrics` | Có thắng đấu giá không |
| Đơn / earned | `ads_reconcile` | Có kiếm được tiền không |

---

## 2. Khi nào đổi bid

```
giá trị 1 click = AOV × hoa hồng × CVR
```

Đo CVR thật từ `offer_performance` (clicks → orders). Rồi:

| Tình huống | Việc | Lệnh |
|---|---|---|
| Impression = 0 sau 24h, keyword ELIGIBLE | bid quá thấp so với thị trường | build lại với `--explore` hoặc `--bid-cap` cao hơn |
| Có click, CVR thật **cao hơn** 3% | tăng bid tới `giá trị click × 0,9` | build lại với `--bid-cap` mới |
| Có click, CVR thật **thấp hơn** 2% | hạ bid hoặc dừng | pause |
| ROAS ≥ 2 và ≥ 5 đơn | tăng budget ×2 | `ads_launch prepare` với `--daily-cap` mới |
| 200 click, 0 đơn | **dừng** | `ads_decide evaluate` đề xuất pause |

Không đổi bid theo "đối thủ đang trả bao nhiêu". Đối thủ có thể đang lỗ.

---

## 3. Đổi bid: quy trình ba bước

1. **Đo.** `ads_metrics` + `ads_reconcile` cho cửa sổ ≥ 3 ngày.
2. **Tính.** `giá trị click = AOV × R × CVR_thật`; bid mới = `min(giá trị click × 0,9, CPC thị trường × 1,1)`.
3. **Build lại và thay campaign.**

```powershell
python scripts/ads_blueprint.py build --offer <id> --aov-vnd <aov> [--explore] --campaign-name VL-<TOK>-US-SRCH-BRAND-V<N+1>
python scripts/ads_deploy.py stage  --blueprint <bp> --commit
python scripts/ads_launch.py pause  --campaign <cu> --commit
python scripts/ads_deploy.py release --campaign <cu> --commit
python scripts/ads_launch.py prepare --offer <id> --start <today> --end <today+6> --daily-cap 50000 --bid-cap-brand <bid>
python scripts/ads_launch.py enable --campaign <moi> --approval <id> --envelope <id> --commit --allow-live
```

Vì sao phải campaign mới: một `offer_version` chỉ có **một** binding đang hoạt
động. Đổi bid trong cùng campaign chưa có đường sửa ad group; dựng campaign mới
rồi retire cái cũ là đường sạch và có read-back.

---

## 4. Theo dõi tự động đang bật

| Task | Nhịp | Làm gì | Hỏng thì |
|---|---|---|---|
| `VelaGuard` | 5 phút | `ads_guard check --all-bindings --commit`: vượt 80% ngân sách ngày thì pause | `.local/logs/guard-task.log`, alert Telegram |
| `VelaDaily` | 30 phút | cost + coverage + reconcile mỗi campaign | `.local/logs/daily-task.log` |
| `VelaKeepalive` | 3 giờ | ping phiên Collabs | `.local/logs/keepalive-task.log` |
| `schedule-70b28c54` (harness) | 15 phút | mail "New collab" → sync đúng identity → build campaign | session riêng của schedule |

---

## 5. Khi có offer mới

1. **Đo AOV trước khi build**: `python scripts/ads_aov.py measure --offer <id> --identity 1`.
   Trình duyệt trong GPM profile đọc catalogue thật của shop; không đoán bằng HTTP vì
   Shopify trả 429.
2. Mail đến → schedule chạy `collab_mail.py run --commit --ads` → sync đúng identity, export, build.
2. Đọc `docs/brands/<brand>.md`: giả định, keyword, bid, lý do deployable/withheld.
3. Nếu deployable → campaign PAUSED đã được tạo; cần `ads_launch prepare` + `enable` để chạy (schedule không tự enable — tiền là quyết định của người).
4. Nếu withheld → đọc `withhold_reason`:
   - `volume_too_low`: brand chưa có người tìm.
   - `cpc_above_cap`: giá thị trường quá cao; thử `--explore` nếu budget mua được ≥ 3 click/ngày.
   - `cpc_above_econ_ceiling`: kinh tế không đủ; cần offer tốt hơn.
   - `budget_too_small_for_cpc`: budget hiện tại không mua đủ click để học.

---

## 6. Dừng khẩn cấp

```powershell
python scripts/ads_guard.py stop --json
python scripts/ads_launch.py pause --campaign <id> --commit --json
```

`stop` ghi `guard_events` và chặn mọi `enable` sau đó cho tới khi `arm`.

---

## 7. Nhịp rà soát

| Việc | Nhịp | Lệnh |
|---|---|---|
| Đọc số + report | mỗi ngày | mục 0 và 1 |
| Quyết định pause/scale | mỗi 3 ngày | `ads_decide.py evaluate` |
| Sweep partnership (bắt offer không có mail) | mỗi 30 phút, batch 10 | `ap_sync.py --batch 10 --timeout-seconds 45` |
| Backup | mỗi ngày | `vela_backup.py` |
