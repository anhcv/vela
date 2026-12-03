# Ymipainting — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10582843` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10582843` |
| Partnership | 10582843 |
| Trạng thái | open |
| Link | https://ymipainting.com/NEHPVNIV285 |
| Hoa hồng catalog | — |
| Commission/đơn | 1.454.912 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 29.098.240 VND | operator |
| Hoa hồng dùng tính | 5.0% | catalog |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 39.283 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | 0.89% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| ymipainting | EXACT | 20 | 12.949 |
| ymipainting com | EXACT | 0 | — |
| ymipainting.com | EXACT | 0 | — |

- Tổng lượt/tháng: **20**
- Bid: **12.949 VND** (measured_low)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10582843-v03` v3 |
| Tên | VL-Y-US-SRCH-BRAND-V03 |
| Campaign id | `24591301166` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-03 → 2026-12-09 |
| Explore | True |
| Trạng thái hiện tại | PAUSED |
| Copy | ai · model deepseek-chat · facts headings |

Headline đang dùng:

- ymipainting
- ymipainting com
- ymipainting.com
- Ymipainting Wall Art
- New Arrival Wall Art
- Shop Ymipainting Art
- Trending Colors for 2026
- Top Picks This Month

## 5. Hiệu suất

Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
