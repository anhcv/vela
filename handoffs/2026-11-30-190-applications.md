# Handoff · 190 application cho 19 account (30/11/2026)

Tiếp tục từ [handoff tạm dừng](2026-11-30-pause-resume.md). Đã chạy nốt quota sau khi sửa các lỗi option/facts/policy. Trạng thái hiện tại ở [status](../docs/status.md).

## 1. Kết quả

| Hạng mục | Giá trị |
|---|---|
| Account | **19**, tất cả **10/10** quota |
| Application | **190** (187 submitted, 2 approved, 1 declined) |
| Được duyệt | **2** (Zero Waste MVMT `0001`, Jeans4you.shop `0015`) |
| Partnership | **177** record (172 PENDING, 2 JOINED, 1 REJECTED, 2 DRAFT) |
| Affiliate link | **1**: `https://jeans4you.shop/VATHUD6740` |
| Survey | 812 brand; 24 closed, 10 mismatch |
| Policy | 16.272 allowed, 2.539 restricted, 179 prohibited |
| Cohort | `2026-W48` |
| Test | 143/143 |

Thời gian: application đầu 11:00Z, cuối khoảng 14:24Z (3h24 gồm nhiều lần dừng/sửa). Riêng đợt resume 20:57–21:25 nộp 30 application còn lại.

## 2. Lỗi gặp và đã sửa trong lượt này

| # | Vấn đề | Số lượng / ảnh hưởng | Cách sửa |
|---|---|---|---|
| 1 | GPM fail khi 3 worker cùng start profile | 0001/0003/0005 fail lượt đầu | Preflight session tuần tự; chạy `--workers 2` |
| 2 | `userErrors.field` dạng list gây `TypeError` | Run 1 báo mọi account blocked dù đã nộp 45 | Sửa `api.user_error_text` |
| 3 | `needs_human` do option select lệch hoa/dấu, options giả trên TEXT, repeated opening | Hàng chục brand bị bỏ | Fuzzy option, bỏ options với TEXT, bỏ repeated opening, facts cá nhân |
| 4 | Carabux mô tả adult nhưng category BEAUTY | 1 application xấu | `policy-description-scan` + chặn answer từ chối; Carabux prohibited |
| 5 | `COMMUNITY_SIGN_UP_DISABLED` bị retry | 21 brand | Đánh dấu `closed`, không thử lại |
| 6 | `UNAUTHORIZED` | 3 brand | `closed` |
| 7 | Link trỏ nhầm brand | 10 brand | `mismatch`, không nộp |
| 8 | Claim còn treo sau khi kill process | Account 17–19 không lấy được brand | Giải phóng claim + `--claim-ttl-minutes 5` |
| 9 | Cookie cache ghi đồng thời gây `PermissionError` | Account 15 block | Khóa cache + file tạm duy nhất |
| 10 | `JOINED` partnership không được map là approved, link không lấy | 2 brand | Thêm `JOINED -> approved`, gọi `PartnershipProfile`, chuẩn hóa link thiếu scheme |
| 11 | `ap_run` exit 1 ở vài lượt dù xong | Không ảnh hưởng dữ liệu | Cần kiểm tra `main`/PowerShell; ghi nhận |

## 3. Vấn đề còn mở

1. **Carabux** đã nộp trước khi bị policy description chặn; brand đã prohibited, không nộp lại. Không có API rút application.
2. **13 partnership chưa match brand** (177/190): store id workbook dạng placeholder, tên khác (BFM vs Brazilian Folk Magik, INSTINCTS vs Coastal Lane…). Cần map tay trước khi dùng link cho Ads.
3. **6 `needs_human`**: 5 option select còn lệch, 1 câu AI chứa “curate”. Xử lý tiếp bằng fuzzy/rule hoặc reset cache.
4. **`ap_run` exit 1**: cần tái hiện; scheduler phải đọc exit code 0/2 chuẩn.
5. **Quota cạn đến 07/12**; đã có **2 approved / 1 link**, 187 còn submitted chờ phản hồi.
6. **Task Scheduler** chưa đặt; chạy tay thêm vài lượt.

## 4. Việc tiếp theo

- Chờ 7 ngày (khoảng **07/12**) để quota trượt.
- Chạy `ap_recycle.py --declined-after-days 7 --pending-after-days 14`, sau đó `ap_run --all --commit --workers 2 --recycle`.
- `ap_sync --all` định kỳ để lấy APPROVED/link; `vela links` xuất cho Ads.
- Map 13 partnership unmatched trước khi dùng Ads.
- Giữ dashboard `ap_dashboard.py --serve --port 8788`.

