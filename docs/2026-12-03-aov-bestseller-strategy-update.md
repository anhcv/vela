# Cập nhật chiến lược · AOV phải đo theo sản phẩm bán chạy

**03/12/2026 · thay đổi lớn: 4 campaign bị dừng vì vượt trần kinh tế**

## Vì sao đổi

Trước hôm nay AOV lấy **median giá toàn bộ catalogue**. Cách đó sai vì shop bán
rất lệch: vài món đắt nằm trong catalogue nhưng không ai mua, còn doanh thu thật
đến từ nhóm bán chạy.

Cách mới: dùng chính **thứ tự bán chạy của Shopify**
(`/collections/all?sort_by=best-selling`), lấy **20 sản phẩm đầu**, đọc giá thật
từng món qua `/products/<handle>.js` trong trình duyệt, rồi lấy median.

Chênh lệch rất lớn:

| Brand | Catalogue median | **Bestseller median** | Đổi |
|---|---:|---:|---:|
| ArtZMiami | 68.554.600 | **1.625.600** | −98% |
| Ymipainting | 29.098.240 | **2.946.400** | −90% |
| Phone Loops | 1.244.600 | **304.800** | −75% |
| Glamade | 939.546 | **685.546** | −27% |
| LaceMade | 2.260.600 | **2.006.600** | −11% |
| Art-O-Rama | 582.930 | **557.530** | −4% |
| Taylor Mafia | 965.200 | **1.092.708** | +13% |
| ECO FACE | 5.080.000 | **6.324.600** | +24% |
| Jeans4you | 1.523.746 | **2.298.446** | +51% |

ArtZMiami: median catalogue $2.699, nhưng món bán chạy chỉ **$64**. Ymipainting
$1.145 so với **$116**. Đây là lý do phải đo theo bestseller.

## Hệ quả: bốn campaign vượt trần

| Brand | AOV | Hoa hồng | Trần kinh tế | Bid đang chạy | CVR cần | Xử lý |
|---|---:|---:|---:|---:|---:|---|
| Phone Loops | 304.800 | 15% | **1.234** | 5.041 | 11,03% | **Dừng** |
| Ymipainting | 2.946.400 | 5% | **3.978** | 12.949 | 8,79% | **Dừng** |
| Glamade | 685.546 | 8% | **1.481** | 2.029 | 3,70% | **Dừng** |
| Art-O-Rama | 557.530 | 15% | **2.258** | 3.000 | 3,59% | **Dựng lại ở 2.258, bật** |

Ba campaign đầu đã pause. Art-O-Rama đã dựng lại và bật ở bid **2.258** — và đây
là campaign duy nhất có **gap 0%** với giá chợ (2.077), đúng như Ari đề xuất dùng
làm brand chẩn đoán.

## Còn lại đang chạy

| Brand | Trần | Bid | CVR cần | Ghi chú |
|---|---:|---:|---:|---|
| Art-O-Rama | 2.258 | 2.258 | 2,7% | gap 0% — chẩn đoán chính |
| ECO FACE | 17.076 | 13.716 | 2,17% | gap 4,7%, có dư địa tới 17.076 |
| Jeans4you | 6.206 | 300 | 0,13% | không có giá chợ, bid sàn |
| LaceMade (probe) | 5.418 | 300 | 0,15% | thí nghiệm bid sàn |
| ArtZMiami (probe) | 8.778 | 300 | 0,09% | thí nghiệm bid sàn |

## Chiến lược từ nay

1. **AOV chỉ lấy từ bestseller** (20 sản phẩm đầu theo sort của Shopify). Median
   catalogue chỉ dùng khi shop không có collection, và phải ghi rõ nguồn.
2. **Đo lại AOV sau mỗi lần đổi mùa/collection** — AOV là số sống, không phải hằng số.
3. **Bid vẫn = min(giá chợ, trần duyệt, trần kinh tế)**; nếu AOV đo lại làm trần
   tụt xuống dưới bid đang chạy thì **dừng campaign ngay**, không chờ hết lứa.
4. **Ưu tiên brand có gap thấp**: chỉ Art-O-Rama (0%) và ECO FACE (4,7%) là kinh tế
   cho phép; Phone Loops, Ymipainting, Glamade, LaceMade, ArtZMiami đều có trần
   thấp hơn giá chợ rất xa.
5. **Thang bid theo lời anh Danh**: khi 0 impression, nâng bid từng nấc **2–3 ngày
   một lần**, không nhảy cóc; dừng ở trần kinh tế.
