# Vela · Tác vụ định kỳ

**03/12/2026 · rà soát toàn bộ việc nên chạy theo lịch**

Nguyên tắc: **việc lặp chạy bằng Python, không bằng agent**. Mỗi tác vụ dưới đây
là một lệnh CLI có exit code, incident và log; agent chỉ đọc kết quả khi hỏng.
Chia ba lớp theo thứ tự ưu tiên: **an toàn tiền → dữ liệu → nội dung mới**.

---

## 1. Đang có

| Tác vụ | Lệnh | Nhịp | Chi phí | Trạng thái |
|---|---|---|---|---|
| Guard (chặn chi) | `ads_guard.py check --campaign <id> --commit` | 5 phút | 0 token | có, qua `vela_scheduler install` |
| Daily (metrics + reconcile) | `vela_daily.py --due` | 30 phút | 0 token | có, qua `vela_scheduler install` |
| Keepalive phiên Collabs | `ap_keepalive.py --due` | 3–4 giờ | 0 token | có task, chưa bật |
| **Mail collab → campaign** | `collab_mail.py run --commit --ads` | 15 phút | 1 lượt agent | **tạo 03/12, `schedule-70b28c54`** |

## 2. Nên bật thêm

| # | Tác vụ | Lệnh | Nhịp | Vì sao |
|---|---|---|---|---|
| 1 | **Guard cho từng campaign** | `ads_guard.py check --campaign <id> --commit` | 5 phút | hiện chỉ hỗ trợ **một** campaign; đang có 2 cái chạy |
| 2 | Metrics + reconcile hằng ngày | `vela_daily.py --due` | 30 phút | chi phí và coverage; không có nó thì P&L mù |
| 3 | Quyết định (decide) | `ads_decide.py evaluate --offer <id> --from <d> --to <d>` | 1 lần/ngày | đề xuất pause/scale, không tự đổi gì |
| 4 | Sweep trạng thái partnership | `ap_sync.py --all --timeout-seconds 45` | **1 lần/tuần** | mail chỉ báo collab **mới**; sweep bắt decline/đổi trạng thái |
| 5 | Backup SQLite | `vela_backup.py` | 1 lần/ngày | mất `.local` là mất toàn bộ lịch sử |
| 6 | Keepalive | `ap_keepalive.py --due` | 3–4 giờ | giữ phiên Collabs cho `collab_mail`/`ap_sync` |

## 3. Không nên đưa lên lịch

| Việc | Vì sao |
|---|---|
| `ap_sync --all` mỗi 15 phút | mail đã là chỉ mục; sweep 90 tài khoản tốn ~15 phút và 8 tài khoản cần login |
| Tăng bid / budget tự động | là quyết định tiền, cần người duyệt |
| `ap_run --commit` (nộp application) | nộp là hành động thật, theo lô được giao |
| `chain_run` | chạy khi có dải identity mới, không theo giờ |

---

## 4. Lỗ hổng phải biết: scheduler giả định một campaign

`vela_scheduler.py` gọi `active_campaign()` và **từ chối chạy nếu số binding
đang hoạt động khác 1**. Hôm nay có **2 campaign** (Art-O-Rama, Jeans4you), nên
`vela_scheduler install` sẽ báo `need exactly one active campaign binding`.

Ba cách xử lý, chọn một:

1. **Mỗi campaign một task** — `VelaGuard-AOR`, `VelaGuard-J4Y`, đúng lệnh như
   mục 1 với `--campaign`. Đơn giản, không sửa code.
2. **Guard tự lặp mọi binding** — sửa `ads_guard.py check` để nhận
   `--all-bindings`. Gọn hơn khi có 20 campaign, nhưng phải sửa và test.
3. **Một wrapper** đọc bảng `campaign_bindings` rồi gọi guard cho từng id.

Đề xuất: (1) khi còn dưới 10 campaign, (2) khi vượt.

---

## 5. Kiểm tra sức khoẻ bằng một lệnh

```powershell
python scripts/vela_status.py --json          # trạng thái tổng hợp
python scripts/ads_guard.py status --json     # kill switch, lần pause gần nhất
python scripts/vela_scheduler.py status       # task Windows có đang chạy
```

Ba thứ phải xanh trước khi tin vào số liệu: **guard không bị kill**, **coverage
complete**, **binding đúng campaign đang chạy**.

---

## 6. Về `ap_sync`

- **Không cần chạy toàn bộ định kỳ.** `collab_mail.py` đọc mail, map địa chỉ nhận
  → alias → `identity_id`, rồi chỉ sync đúng tài khoản đó (~10–20 giây thay vì
  ~15 phút).
- **Sweep toàn bộ vẫn có chỗ dùng**: mỗi tuần một lần để bắt các thay đổi mà mail
  không báo — application bị decline, partnership bị rút, link bị thu hồi.
- Sweep hôm nay (03/12) là lượt **rà soát đầy đủ** sau khi sửa timeout: nó đi qua
  từng identity, refresh 10 partnership mỗi tài khoản. Đã dừng sau ~35 tài khoản
  vì (a) mail đã lấy đủ collab mới, (b) 8 tài khoản (0011, 0024–0030) cần login
  trình duyệt nên mỗi lượt chỉ tốn timeout. Chúng nằm trong danh sách cần người
  mở profile, không phải lỗi tool.
