# Art-O-Rama Shop — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10552801` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10552801` |
| Partnership | 10552801 |
| Trạng thái | open |
| Link | https://artoramashop.com?dt_id=3808987 |
| Hoa hồng catalog | — |
| Commission/đơn | 150.000 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 1.000.000 VND | estimated |
| Hoa hồng dùng tính | 15.0% | operator |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 3.600 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | —% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| art o rama | EXACT | 210 | 2.077 |
| art o rama shop | PHRASE | 50 | 2.683 |
| art o rama t shirts | PHRASE | 40 | 3.004 |
| artoramashop | EXACT | 70 | 3.006 |
| artoramashop.com | EXACT | 0 | — |

- Tổng lượt/tháng: **370**
- Bid: **3.000 VND** (measured_low)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10552801-v03` v3 |
| Tên | VL-AOR-US-SRCH-BRAND-V04 |
| Campaign id | `24594220042` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-02 → 2026-12-08 |
| Explore | False |
| Trạng thái hiện tại | ENABLED |
| Copy | ai · model deepseek-chat · facts keywords |

Headline đang dùng:

- art o rama
- art o rama shop
- art o rama t shirts
- artoramashop
- artoramashop.com
- Shop Shirts at Art-O-Rama
- Find Your Next Shirt
- Browse Shirts Today

## 5. Hiệu suất

Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
