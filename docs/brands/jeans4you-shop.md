# Jeans4you.shop — báo cáo ads

File này do `python scripts/ads_brand_report.py write --offer offer-10553191` sinh lại; phần **Ghi chú** ở cuối được giữ nguyên.

## 1. Offer và điều khoản

| | |
|---|---|
| Offer | `offer-10553191` |
| Partnership | 10553191 |
| Trạng thái | open |
| Link | https://jeans4you.shop/VATHUD6740 |
| Hoa hồng catalog | — |
| Commission/đơn | 100.000 VND |

## 2. Giả định

| Giả định | Giá trị | Nguồn |
|---|---|---|
| AOV | 1.000.000 VND | estimated |
| Hoa hồng dùng tính | 10.0% | catalog |
| CVR sàn | 0.03 | quy ước brand |
| Trần kinh tế | 2.400 VND | AOV × R × CVR × 0,9 |
| CVR cần tại bid | —% | bid ÷ commission mỗi đơn |

## 3. Keyword brand

| Keyword | Match | Lượt/tháng | CPC tham chiếu |
|---|---|---:|---:|
| jeans4you | EXACT | 10 | — |
| jeans4you lt | PHRASE | 0 | — |
| jeans4you reviews | EXACT | 10 | — |
| jeans4you shop | PHRASE | 10 | — |
| jeans4you.shop | EXACT | 0 | — |

- Tổng lượt/tháng: **30**
- Bid: **300 VND** (assumed_floor)
- Deployable: **True**

## 4. Campaign

| | |
|---|---|
| Blueprint | `bp-offer-10553191-v04` v4 |
| Tên | VL-J4Y-US-SRCH-BRAND-V04 |
| Campaign id | `24583108551` |
| Ngân sách/ngày | 50.000 VND |
| Lứa | 2026-12-02 → 2026-12-08 |
| Explore | False |
| Trạng thái hiện tại | ENABLED |
| Copy | ai · model deepseek-chat · facts headings |

Headline đang dùng:

- jeans4you
- jeans4you lt
- jeans4you reviews
- jeans4you shop
- jeans4you.shop
- Men's Styles at Jeans4you
- Women's Styles at Jeans4you
- Best Sellers to Browse

## 5. Hiệu suất

| Ngày | Chi phí (VND) | Click | Impression | Đơn | Hoa hồng | ROAS |
|---|---:|---:|---:|---:|---:|---:|

## 6. Ghi chú

<!-- notes: giữ nguyên block này khi chạy lại -->
- (thêm quyết định, thay đổi bid, lý do dừng/scale ở đây)
<!-- /notes -->
