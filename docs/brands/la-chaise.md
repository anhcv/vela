# LA CHAISE — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10578077` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10578077` |
| Partnership | 10578077 |
| Trạng thái | open |
| Link | https://lachaise.co/RAHSTWZV976 |
| Hoa hồng catalog | — |
| Commission/đơn | 254.000 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 2.540.000 VND | operator |
| Hoa hồng dùng tính | 10.0% | operator |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 6.858 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | 2.7% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| chaise gaetano pesce | PHRASE | 10 | — |
| chaise lounge charles eames | PHRASE | 110 | 34.597 |
| chaise reclina rocker | PHRASE | 10 | — |
| charles & ray eames la chaise | PHRASE | 10 | — |
| charles and ray eames la chaise | PHRASE | 170 | 29.624 |
| charles eames la chaise | PHRASE | 170 | 29.624 |
| eames la chaise | PHRASE | 170 | 29.624 |
| eames la chaise for sale | PHRASE | 10 | — |
| eames la chaise price | PHRASE | 10 | — |
| eames la chaise replica | PHRASE | 40 | — |
| la chaise | EXACT | 320 | 51.306 |
| la chaise charles eames | PHRASE | 170 | 29.624 |
| lachaise | EXACT | 70 | — |
| lachaise.co | EXACT | 0 | — |
| vitra la chaise | PHRASE | 50 | — |

- Tổng lượt/tháng: **1.320**
- Bid: **6.858 VND** (measured_low)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10578077-v02` v2 |
| Tên | VL-LC-US-SRCH-BRAND-V02 |
| Campaign id | `24588889101` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-03 → 2026-12-09 |
| Explore | True |
| Trạng thái hiện tại | ENABLED |
| Copy | ai · model deepseek-chat · facts headings |

Headline đang dùng:

- chaise gaetano pesce
- chaise lounge charles eames
- chaise reclina rocker
- charles & ray eames la chaise
- charles and ray eames la
- charles eames la chaise
- eames la chaise
- eames la chaise for sale

## 5. Hiệu suất

Chưa có dữ liệu chi phí. Đọc lại sau 24 giờ chạy.

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
