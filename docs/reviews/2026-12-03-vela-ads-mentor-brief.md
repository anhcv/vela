# Vela làm ads brand — nhờ anh góp ý

**03/12/2026.** Em đang chạy 8 campaign brand cho 15 offer, **0 impression, 0 VND đã tiêu** sau một ngày. Nên phần "kết quả" chưa có gì; em cần anh xem **cách tiếp cận** và chỉ chỗ hổng.

## Đang ở đâu

- 14 brand được duyệt, 9 có link, 15 offer open, **8 campaign đang bật**.
- Tổng trần chi 400.000 VND/ngày (50.000/campaign), lứa 7 ngày.
- Toàn bộ account: **0 impression, 0 click, 0 đơn**.

## Cách em đang làm

1. **Nhận offer** — mail Collabs, cộng thêm quét tài khoản 30 phút/lần (vì có brand duyệt mà không có mail).
2. **Keyword** — chỉ brand: tên miền, tên miền không đuôi, tên brand, rồi brand + sản phẩm; tối đa 15 từ, EXACT/PHRASE, từ Keyword Planner.
3. **AOV** — mở shop bằng trình duyệt thật, đọc `/products.json`, lấy median giá toàn bộ biến thể. Ví dụ: Phone Loops $49, ECO FACE $200, Ymipainting $1.145.
4. **Đánh giá** — 1 ad group, 15 headline, 4 description, 6 sitelink, 4 callout; dựng PAUSED, đọc lại từ Google cho khớp rồi mới bật.
5. **Theo dõi** — guard 5 phút pause nếu vượt 80% ngân sách; bản tin Telegram mỗi ngày; 200 click không đơn thì dừng.

## Bid

```
trần kinh tế = AOV × hoa hồng × 3% (CVR) × 0,9
bid          = min(giá đầu trang thấp, trần duyệt, trần kinh tế)
```

Nghĩa là **không bao giờ trả quá giá trị một đơn**, kể cả khi giá chợ cao hơn.

| Brand | AOV | HH | Trần | Bid | Gap với chợ |
|---|---:|---:|---:|---:|---:|
| Ymipainting | 29,1 tr | 5% | 39.283 | 12.949 | 0% |
| ECO FACE | 5,1 tr | 10% | 13.716 | 13.716 | 5% |
| Phone Loops | 1,24 tr | 15% | 5.041 | 5.041 | 46% |
| Glamade | 0,94 tr | 8% | 2.029 | 2.029 | 93% |

## Em thấy đang hổng

1. **0 impression chưa rõ vì sao** — volume thấp, bid thua, hay ad chờ duyệt? Em chưa đọc Impression Share.
2. **Có thể đang trả tiền cho traffic vốn đã đến** (brand organic #1) mà không đo được phần tăng thêm.
3. **50.000/ngày mỗi brand ≈ $2** — quá nhỏ để học. Chưa biết nên dồn hay rải.
4. **AOV và CVR 3% đều là xấp xỉ**; hoa hồng chưa trừ hoàn/huỷ.
5. **Ad Strength: 5 EXCELLENT, 3 POOR** dù cấu trúc giống hệt — chưa biết Google chấm theo gì.
6. **Luật dừng 200 click không bao giờ chạm** trong lứa 7 ngày (~175 click).

## Sáu câu hỏi

1. Brand search mà bid buộc phải thấp hơn giá chợ nhiều (gap > 50%) thì nên chạy hay bỏ?
2. CVR 3% cho brand search US có hợp lý không, hay nên 2%?
3. Có cách nào đo phần traffic **tăng thêm thật** của brand ads không?
4. 1 brand × 400.000/ngày hay 8 brand × 50.000/ngày, cái nào học nhanh hơn?
5. Có nên dùng Target Impression Share thay manual CPC khi chưa có conversion tracking?
6. Ad Strength POOR khi đã đủ 15 headline/4 description — có đáng sửa nội dung, hay cứ chạy?
