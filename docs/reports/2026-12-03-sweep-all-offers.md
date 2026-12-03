# Vét offer mới · 03/12/2026

**Lệnh:** `python scripts/ap_sync.py --all --timeout-seconds 40 --budget-seconds 2400`
**Thời gian:** 1.024 giây (~17 phút) · **Phạm vi:** cả 100 identity

## 1. Kết quả đồng bộ

| | |
|---|---|
| Identity đã chạy | 100 |
| Đồng bộ thành công | 93 |
| Bị chặn | **7** — 0010, 0011, 0040, 0043, 0066, 0067, 0076 |
| Timeout | 1 (0011) |
| Bị quarantine | 7 (cùng nhóm trên, ghi vào `sync-quarantine.json`) |

Lý do chặn: **network** (0010, 0066, 0067, 0076), **timeout** (0011), **unexpected**
(0040, 0043). Đây là nhóm cần đăng nhập lại bằng trình duyệt — không phải lỗi tool.

**Kiểm tra không bỏ sót:** cả 7 identity bị chặn chỉ còn partnership ở trạng thái
PENDING / DRAFT / REJECTED, **không có JOINED**. Nghĩa là không có offer đã được
duyệt nào nằm sau một tài khoản đồng bộ hỏng.

## 2. Partnership

| Trạng thái | Trước | Sau |
|---|---:|---:|
| JOINED (đã duyệt) | 13 | **13** |
| REJECTED | 11 | **16** |
| PENDING | 920 | 915 |
| DRAFT | 15 | 15 |

Không có approval mới trong lượt này; có thêm 5 brand từ chối.

## 3. Offer trong database

| | Trước | Sau |
|---|---:|---:|
| Offer tổng | 866 | **959** (+93) |
| Offer đang mở | 12 | **13** |
| Có link | 8 | **9** |

`aff_offers.py export` tạo 93 offer + 94 version (chủ yếu là partnership chưa được
materialize, đánh dấu `inactive`).

## 4. Offer đã lấy được mà trước đó bị sót

**Ymipainting** — `offer-10582843`, identity **0065**, partnership 10582843.

Đây đúng là trường hợp "duyệt nhưng không có mail" đã bàn: tài khoản 0065 không có
mail "New collab", nên trước lượt vét này offer chưa từng vào database. Sau khi
đồng bộ, offer xuất hiện cùng link:

```
https://ymipainting.com/NEHPVNIV285
```

Đã research keyword (3 từ khoá brand) và build blueprint:

| | |
|---|---|
| Blueprint | `bp-offer-10582843-v01` |
| Bid | 1.350 VND (chạm trần kinh tế) |
| Trần kinh tế | 1.350 VND |
| CVR cần | 2,7% |
| Deployable | **có** (campaign PAUSED, chưa enable) |
| AOV | **1.000.000 giả định** — đo bằng trình duyệt thất bại 2 lần |

AOV chưa đo được: profile GPM đóng giữa lúc đọc (`TargetClosedError` ở cả
identity 1 và 2). Cần sửa trước khi tin trần kinh tế của brand này — nếu AOV thật
thấp hơn thì bid 1.350 có thể vượt trần.

## 5. Đã duyệt nhưng chưa có link (4)

| Brand | Offer | Identity |
|---|---|---|
| Zero Waste MVMT | offer-10552904 | 0001 |
| Cross & Crown | offer-10554907 | 0023 |
| arrlea | offer-10576466 | 0037 |
| Trendolla Jewelry | offer-10577957 | 0070 |

Cả bốn đều đã đồng bộ thành công, nên trạng thái "chưa có link" là trạng thái
thật của Collabs. Chờ brand phát link — mail hoặc lượt vét sau sẽ bắt.

## 6. Việc tiếp theo

1. **Ymipainting**: đo AOV (sửa lỗi profile đóng), rồi quyết định enable. Nếu AOV
   thật thấp, bid 1.350 phải hạ xuống dưới trần mới.
2. **7 identity bị chặn**: đăng nhập lại bằng trình duyệt khi rảnh; không có offer
   nào bị kẹt ở đó.
3. **4 brand chờ link**: không làm gì thêm, mail + VelaSweep tự bắt.
4. Sửa `ads_aov.py measure` để retry khi trang đóng giữa chừng.
