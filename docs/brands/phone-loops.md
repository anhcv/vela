# Phone Loops — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10577587` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10577587` |
| Partnership | 10577587 |
| Trạng thái | open |
| Link | https://phoneloops.com/AMITALI37007 |
| Hoa hồng catalog | — |
| Commission/đơn | 45.720 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 304.800 VND | operator |
| Hoa hồng dùng tính | 15.0% | catalog |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 1.234 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | 2.699% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| phone loops | EXACT | 1.000 | 9.327 |
| phone loops amazon | PHRASE | 10 | — |
| phone loops com | PHRASE | 10 | 7.856 |
| phoneloops | EXACT | 1.000 | 9.327 |
| phoneloops.com | EXACT | 0 | — |

- Tổng lượt/tháng: **2.020**
- Bid: **1.234 VND** (measured_low)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10577587-v09` v9 |
| Tên | VL-PL-US-SRCH-BRAND-V07 |
| Campaign id | `24591764567` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-03 → 2026-12-09 |
| Explore | False |
| Trạng thái hiện tại | ENABLED |
| Copy | ai · model deepseek-chat · facts headings |

Headline đang dùng:

- phone loops
- phone loops amazon
- phone loops com
- phoneloops
- phoneloops.com
- Phone Loops Cyber Week
- See Phone Loops Now
- Shop Phone Loops

## 5. Hiệu suất

| Ngày | Chi phí (VND) | Click | Impression | Đơn | Hoa hồng | ROAS |
|---|---:|---:|---:|---:|---:|---:|

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
