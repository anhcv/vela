# Chiến lược tăng bid — thang 3 nấc, 6 ngày

**04/12/2026 · trả lời câu hỏi của Anh về lời khuyên "2–3 ngày tăng 1 lần"**

## Khi nào cần thang bid, khi nào không

| Có ước lượng giá chợ? | Cách làm |
|---|---|
| **Có**, và giá chợ ≤ trần kinh tế | Bid thẳng min(giá chợ, trần). Không cần thang — đã biết đích. |
| **Có**, nhưng giá chợ > trần | Bid ở **trần** ngay, vì thang chỉ dẫn tới cùng chỗ đó mà tốn thời gian. |
| **Không có** ước lượng | **Thang**: bắt đầu thấp, mỗi 2 ngày lên một nấc, tối đa 3 nấc. |

Lý do: khi không biết giá chợ, chỉ có **thực nghiệm** mới tìm ra giá bắt đầu thắng
đấu giá. Nhảy thẳng lên trần không cho biết ngưỡng đó, và nếu ads chạy được ở mức
thấp hơn thì ta đã trả giá cao hơn cần thiết.

## Quy tắc

```
đích  = min(giá chợ, trần kinh tế)     (không có giá chợ → đích = trần)
nấc   = 3 bước, chia đều trong log space từ bid hiện tại → đích
nhịp  = 2 ngày / nấc  ⇒  tổng 6 ngày
dừng  = impression > 0 ở bất kỳ nấc nào (giữ nguyên, không nâng tiếp)
```

Chia trong log space để khoảng cách lớn vẫn đóng trong 3 nấc: 600 → 1.310 → 2.850 →
6.206, thay vì 600 → 1.800 → 5.400 → 6.206 (4 nấc, 8 ngày).

## Lịch đang chạy

| Brand | Nấc 1 (04/12) | Nấc 2 (06/12) | Nấc 3 (08/12) | Đích |
|---|---:|---:|---:|---:|
| Jeans4you | 600 | 1.310 | 6.206 | 6.206 (không có giá chợ) |
| LaceMade | 900 | 1.640 | 5.418 | 5.418 (chợ 52.507) |
| ArtZMiami | 900 | 1.920 | 8.778 | 8.778 (chợ 121.188) |

Kiểm tra bất cứ lúc nào: `python scripts/ads_bid_ladder.py` — in bảng trên, cột
`due` cho biết nấc nào đến hạn.

## Ngân sách ngày có giúp gì không

**Không, lúc này.** Ngân sách chỉ có ý nghĩa khi campaign **đã có impression**: nó
quyết định số click mua được mỗi ngày, tức tốc độ học.

| Tình huống | Ngân sách có tác dụng? |
|---|---|
| Bid thua đấu giá (0 impression) | **Không.** Tăng 50.000 → 500.000 vẫn 0 impression. |
| Có impression, chi < 50% ngân sách | **Không.** Google tự lấy thêm khi có cơ hội. |
| Có impression, chi ≥ 80% ngân sách 2 ngày liền | **Có.** Đây là lúc ngân sách đang chặn. |

Thêm một điểm: với ngân sách ngày, Google được phép chi tới **2×** trong một ngày
(50.000 → tối đa 100.000) miễn là trung bình không vượt. Nên "trần 400.000/ngày cho
8 campaign" thực tế có thể là **800.000** trong một ngày xấu. Guard 5 phút bắt được
nhưng số cost cập nhật theo giờ, nên có thể vượt mốc 80% trước khi pause.

Em đã thử dùng **campaign total budget** (trần cứng cho cả lứa) — API trả
`InvalidRequest` với `period=CUSTOM_PERIOD`, nên hiện chưa dùng được.

**Kết luận:** giữ 50.000/ngày cho mỗi campaign; chỉ tăng khi chi đã chạm 80% ngân
sách hai ngày liền. Tăng ngân sách trước khi có impression là tăng trần rủi ro mà
không mua thêm được gì.

## Kết thúc thang thì làm gì

| Kết quả sau 6 ngày | Kết luận | Việc |
|---|---|---|
| Có impression ở nấc 1–2 | Giá thấp vẫn thắng | Giữ bid, chờ đơn, không nâng tiếp |
| Có impression ở nấc 3 | Giá thật nằm sát trần | Giữ, theo dõi CVR; nếu CVR < 2,7% thì dừng |
| **0 impression ở trần** | **Kinh tế không cho phép** | Dừng brand đó, không nâng nữa |
| Có click, 0 đơn sau 200 click | Offer không chuyển đổi | Dừng theo luật stop-loss |
