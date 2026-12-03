# Glamade — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10578305` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10578305` |
| Partnership | 10578305 |
| Trạng thái | open |
| Link | https://glamadenails.com/NEHAXRAZEVEDOP0BM |
| Hoa hồng catalog | — |
| Commission/đơn | 75.164 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 939.546 VND | operator |
| Hoa hồng dùng tính | 8.0% | catalog |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 2.029 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | 2.699% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| glamade | EXACT | 210 | 27.483 |
| glamadenails | EXACT | 40 | 30.886 |
| glamadenails.com | EXACT | 0 | — |

- Tổng lượt/tháng: **250**
- Bid: **2.029 VND** (measured_low)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10578305-v02` v2 |
| Tên | VL-G-US-SRCH-BRAND-V03 |
| Campaign id | `24586374942` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-03 → 2026-12-09 |
| Explore | True |
| Trạng thái hiện tại | PAUSED |
| Copy | ai · model deepseek-chat · facts headings |

Headline đang dùng:

- glamade
- glamadenails
- glamadenails.com
- Glamade Nails: New Arrivals
- Fall/Winter Glam Is Here
- Shop Glamade Signature Colors
- Ho Ho Ho-liday Glam at Glamade
- Summer 2026 Collection Preview

## 5. Hiệu suất

Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
