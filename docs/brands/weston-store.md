# Weston Store — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10582872` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10582872` |
| Partnership | 10582872 |
| Trạng thái | open |
| Link | https://www.westonstore.com/ANITUV416 |
| Hoa hồng catalog | — |
| Commission/đơn | 152.336 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 3.046.730 VND | operator |
| Hoa hồng dùng tính | 5.0% | catalog |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 4.113 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | 2.7% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| anne weston | PHRASE | 40 | — |
| candice weston | PHRASE | 20 | — |
| danielle weston | PHRASE | 90 | — |
| joanne weston | PHRASE | 10 | — |
| the weston store | PHRASE | 20 | 50.132 |
| weston | EXACT | 90.500 | 6.808 |
| weston fundner | PHRASE | 40 | — |
| weston mill primary | PHRASE | 10 | — |
| weston store | PHRASE | 880 | 51.486 |
| westonstore | EXACT | 880 | 51.486 |
| westonstore.com | EXACT | 0 | — |

- Tổng lượt/tháng: **92.490**
- Bid: **4.113 VND** (measured_low)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10582872-v01` v1 |
| Tên | VL-WS-US-SRCH-BRAND-V01 |
| Campaign id | `24600025843` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-03 → 2026-12-09 |
| Explore | True |
| Trạng thái hiện tại | ENABLED |
| Copy | ai · model deepseek-chat · facts headings |

Headline đang dùng:

- anne weston
- candice weston
- danielle weston
- joanne weston
- the weston store
- weston
- weston fundner
- weston mill primary

## 5. Hiệu suất

Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
