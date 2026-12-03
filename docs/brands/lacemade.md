# LaceMade — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10578198` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10578198` |
| Partnership | 10578198 |
| Trạng thái | open |
| Link | https://lacemade.com/NEHAALI62717 |
| Hoa hồng catalog | — |
| Commission/đơn | 100.000 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 1.000.000 VND | cli |
| Hoa hồng dùng tính | 10.0% | catalog |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 2.700 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | 2.7% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| lacemade | EXACT | 33.100 | 52.507 |
| lacemade aurora dress | PHRASE | 30 | — |
| lacemade com | PHRASE | 90 | 26.408 |
| lacemade corset | PHRASE | 390 | 20.618 |
| lacemade dress | EXACT | 4.400 | 26.188 |
| lacemade dresses | PHRASE | 4.400 | 26.188 |
| lacemade reddit | PHRASE | 260 | 30.676 |
| lacemade shanghai | PHRASE | 10 | — |
| lacemade shanghai corset | PHRASE | 0 | — |
| lacemade.com | EXACT | 0 | — |
| shops like lacemade | PHRASE | 70 | 18.323 |

- Tổng lượt/tháng: **42.750**
- Bid: **2.700 VND** (measured_low)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10578198-v03` v3 |
| Tên | VL-L-US-SRCH-BRAND-V03 |
| Campaign id | `—` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-03 → 2026-12-09 |
| Explore | False |
| Trạng thái hiện tại | — |
| Copy | ai · model deepseek-chat · facts keywords |

Headline đang dùng:

- lacemade
- lacemade aurora dress
- lacemade com
- lacemade corset
- lacemade dress
- lacemade dresses
- lacemade reddit
- lacemade shanghai

## 5. Hiệu suất

Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
