# Taylor Mafia Surf Store — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10553084` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10553084` |
| Partnership | 10553084 |
| Trạng thái | open |
| Link | https://taylormafiasurfstore.com/BADGER31281616 |
| Hoa hồng catalog | — |
| Commission/đơn | 163.906 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 1.092.708 VND | operator |
| Hoa hồng dùng tính | 15.0% | catalog |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 4.425 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | 0.183% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| taylor mafia surf | EXACT | 0 | — |
| taylormafiasurfstore | EXACT | 0 | — |
| taylormafiasurfstore.com | EXACT | 0 | — |

- Tổng lượt/tháng: **0**
- Bid: **300 VND** (assumed_floor)
- Deployable: **False** — lý do: `volume_too_low`

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10553084-v07` v7 |
| Tên | VL-TM-US-SRCH-BRAND-V08 |
| Campaign id | `—` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-03 → 2026-12-09 |
| Explore | True |
| Trạng thái hiện tại | — |
| Copy | ai · model deepseek-chat · facts headings |

Headline đang dùng:

- taylor mafia surf
- taylormafiasurfstore
- taylormafiasurfstore.com
- Surf-Inspired Streetwear
- Wear Your Own Wave
- Shop Women's Swimwear
- Women's One-Piece Swimsuit
- 40oz Car Tumbler Cup

## 5. Hiệu suất

Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
