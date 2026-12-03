# ArtZMiami — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10577547` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10577547` |
| Partnership | 10577547 |
| Trạng thái | open |
| Link | https://www.artzmiami.com/VIKASJRLEV1ER |
| Hoa hồng catalog | — |
| Commission/đơn | 13.710.920 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 68.554.600 VND | operator |
| Hoa hồng dùng tính | 20.0% | catalog |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 370.195 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | 0.002% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| artzmiami | EXACT | 480 | 121.188 |
| artzmiami com | EXACT | 10 | — |
| artzmiami.com | EXACT | 0 | — |

- Tổng lượt/tháng: **490**
- Bid: **300 VND** (probe)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10577547-v03` v3 |
| Tên | VL-AZM-US-SRCH-BRAND-PROBE |
| Campaign id | `24585624183` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-03 → 2026-12-09 |
| Explore | True |
| Trạng thái hiện tại | ENABLED |
| Copy | ai · model deepseek-chat · facts headings |

Headline đang dùng:

- artzmiami
- artzmiami com
- artzmiami.com
- ArtZMiami New Arrivals
- Elevate Every Detail
- Stainless Steel Art
- Moss Art at ArtZMiami
- Graffiti Art Finds

## 5. Hiệu suất

Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
