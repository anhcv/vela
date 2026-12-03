# Vela làm ads brand thế nào — bản nháp để anh Danh góp ý

**03/12/2026 · trạng thái: đang chạy 8 campaign, 0 impression, chưa có số liệu thật**

Em viết cái này để anh thấy toàn bộ đường đi hiện tại và chỉ chỗ hổng. Phần 8 là
những chỗ em **tự thấy chưa ổn**, phần 9 là câu hỏi cụ thể.

---

## 0. Tóm tắt trong 5 dòng

1. Offer đến từ mail Collabs hoặc từ lượt quét tài khoản; mỗi brand đã duyệt thành một offer trong database.
2. Với mỗi offer: lấy keyword brand từ Keyword Planner, đo AOV từ catalogue thật của shop, ước lượng kinh tế, dựng 1 campaign brand (1 ad group, 3–15 keyword exact, 1 RSA).
3. Bid = **nhỏ nhất** của (giá thị trường, trần đã duyệt, trần kinh tế). Không bao giờ bid trên trần kinh tế.
4. Campaign luôn dựng ở trạng thái PAUSED, đọc lại để xác nhận khớp, rồi mới bật.
5. Theo dõi: guard 5 phút (pause khi vượt 80% ngân sách), bản tin hằng ngày, luật dừng ở 200 click không đơn.

---

## 1. Đầu vào: offer đến từ đâu

| Nguồn | Cơ chế | Nhịp |
|---|---|---|
| Mail "New collab" từ Shopify | Gmail API, đọc đúng người nhận → map alias → identity → sync → export → build | mỗi 2 giờ (schedule) |
| Quét tài khoản (VelaSweep) | Đồng bộ 10 tài khoản cũ nhất mỗi lượt, có timeout từng tài khoản | mỗi 30 phút |

Lý do phải có cả hai: có partnership được duyệt **mà không có mail** (ví dụ
Ymipainting — tài khoản 0065). Mail một mình sẽ bỏ sót.

Sau khi đồng bộ, bảng offer trong database được cập nhật: trạng thái, link affiliate,
điều khoản hoa hồng. Chỉ offer **open + có link** mới đi tiếp.

---

## 2. Nghiên cứu brand

**Keyword** — chỉ brand, đúng như anh dặn:

- 3 keyword lõi: tên miền, tên miền không đuôi, tên brand (ví dụ `charleskeith`, `charleskeith.vn`, `charles and keith`).
- Thêm biến thể brand + sản phẩm (`<brand> shoes`, `<brand> sandals`…).
- Lấy **tối đa 15 keyword**/offer, chỉ **EXACT** (và PHRASE cho vài biến thể), không broad.
- Số liệu: Keyword Planner API (lượt tìm/tháng, giá đấu thầu đầu trang thấp/cao).

**AOV** — đo từ chính trang shop, không đoán:

- Mở shop trong trình duyệt thật (GPM profile), để trang tự gọi `/products.json` — vì Shopify trả **429** cho HTTP thường từ máy này.
- Lấy **median giá của toàn bộ biến thể**, đổi USD→VND theo tỷ giá 25.400.
- Ví dụ đo được: Glamade $36,99; Phone Loops $49; LaceMade $89; ECO FACE $200; Ymipainting $1.145.

**Nội dung quảng cáo** — 1 RSA mỗi campaign:

- 15 headline (gồm headline chứa keyword), 4 description, `path1 = shop`, `path2 = brand`.
- 6 sitelink + 4 callout (gắn ở cấp campaign; đã kiểm tra cả 12 campaign đều đủ 6/4).
  **Hình ảnh bị API từ chối** cho campaign SEARCH nên chỉ lưu làm bằng chứng.
- Copy do model viết từ dữ kiện trang (tên brand, loại sản phẩm), có bộ lọc cấm từ ngữ sai.
- Mục tiêu: **Ad Strength EXCELLENT**. Hiện **5/8 đạt EXCELLENT, 3/8 POOR** dù cấu trúc
  asset giống hệt nhau (xem mục 8, điểm 12).

---

## 3. Đánh giá kinh tế

Ba công thức, tất cả tính bằng VND:

```
commission_per_order = AOV × hoa_hồng(%)
ceiling              = commission_per_order × CVR_giả_định(3%) × 0,9
required_CVR         = bid ÷ commission_per_order
```

Cổng chặn khi build:

| Cổng | Ngưỡng | Ý nghĩa |
|---|---|---|
| Lượt tìm | ≥ 10/tháng | Không có người tìm thì không chạy |
| Số keyword | 3–15 | Đúng hướng dẫn của anh |
| Bid ≥ sàn | 300 VND | Dưới sàn không tham gia được |
| Bid ≤ trần kinh tế | — | Không bao giờ trả quá giá trị một đơn |
| Ngân sách đủ click | ≥ 3 click/ngày | Campaign không đo được thì không phải thí nghiệm |

**Bất biến:** bid ≤ commission × 3% × 0,9 ⇒ **CVR cần ≤ 2,7%**. Nếu campaign nào
hiện CVR cần > 3% thì đó là lỗi engine, không phải offer xấu.

---

## 4. Dựng campaign

- **Cấu trúc:** 1 campaign → 1 ad group `core_brand` → 3–15 keyword → 1 RSA.
- **Ngân sách:** 50.000 VND/ngày, lứa 7 ngày, tổng trần 20.000.000 VND.
- **Nhắm:** US, tiếng Anh, chỉ Search (tắt partner + display).
- **Tên:** `VL-<TOKEN>-US-SRCH-BRAND-V03`.
- **Quy trình bắt buộc:**
  1. `stage` — tạo PAUSED, đọc lại toàn bộ campaign từ Google, so với blueprint; phải khớp tuyệt đối (`differences: []`).
  2. `adopt` — gắn campaign vào offer_version, chặn hai campaign cùng một offer.
  3. `prepare` — ghi approval + envelope: ngày bắt đầu/kết thúc, trần ngày, trần bid.
  4. `enable` — chỉ bật khi có approval đúng ngày, và chỉ bật trạng thái (không sửa gì khác, vì Google chặn sửa ngày bắt đầu sau khi đã chạy).

---

## 5. Chiến lược bid hiện tại

```
bid = min(giá_đầu_trang_thấp, trần_đã_duyệt, trần_kinh_tế)
```

- **giá đầu trang thấp** = ước lượng của Keyword Planner (không phải giá thực trả).
- **trần đã duyệt** = 3.000 VND mặc định; 20.000 VND khi bật chế độ "Học" (`--explore`).
- **trần kinh tế** = công thức mục 3.

Hệ quả: khi giá chợ cao hơn trần kinh tế, campaign vẫn chạy nhưng **bid dừng ở trần**
→ gần như không thắng đấu giá. Em gọi đó là `delivery_gap` và ghi lại.

Ví dụ hôm nay:

| Brand | AOV | Hoa hồng | Trần | Bid | Gap |
|---|---:|---:|---:|---:|---:|
| Art-O-Rama | 1.000.000* | 15% | 4.050 | 3.006 | 0% |
| Jeans4you | 1.523.746 | 10% | 4.114 | 300 | — |
| Phone Loops | 1.244.600 | 15% | 5.041 | 5.041 | 46% |
| ECO FACE | 5.080.000 | 10% | 13.716 | 13.716 | 4,7% |
| Ymipainting | 29.098.240 | 5% | 39.283 | 12.949 | **0%** |
| Glamade | 939.546 | 8% | 2.029 | 2.029 | 93% |
| ArtZMiami | 68.554.600 | 20% | 370.195 | 300 (thí nghiệm) | 99,8% |
| LaceMade | 2.260.600 | 10% | 6.104 | 300 (thí nghiệm) | 99,4% |

(*) Art-O-Rama chưa đo được AOV vì trang chặn; đang dùng giả định 1.000.000.

---

## 6. Theo dõi và luật dừng

| Việc | Nhịp | Hành động |
|---|---|---|
| Guard | 5 phút | Vượt 80% ngân sách ngày → pause campaign đó, xác minh đã dừng |
| Bản tin | 07:30 mỗi ngày | Gửi Telegram: campaign nào chạy, tiêu bao nhiêu, CVR cần, bất thường |
| Thu số | 30 phút | Cost/impression/click + đối soát đơn + Ad Strength |
| Quyết định | mỗi 3 ngày | ROAS ≥ 2 và ≥ 5 đơn → tăng; ROAS < 1 → giảm; **200 click không đơn → dừng** |

---

## 7. Số liệu thật hôm nay

- **15 offer open**, 8 trong đó có campaign đang bật.
- **8 campaign ENABLED**, tổng trần chi 400.000 VND/ngày.
- **0 impression, 0 click, 0 đơn, 0 VND đã tiêu** trên toàn bộ account sau ~20 giờ.
- Ad Strength: **5 EXCELLENT, 3 POOR** (Phone Loops, Glamade, LaceMade) — dù cả 8 đều có
  đúng 15 headline + 4 description, không trùng lặp (xem mục 8, điểm 12).

Nghĩa là: **chưa có gì được kiểm chứng.** Mọi con số kinh tế ở trên là giả định có
cơ sở, không phải kết quả.

---

## 8. Chỗ em thấy còn hổng

**(a) Chiến lược**
1. **Cannibalization.** Nếu brand đã đứng organic #1, mua ads brand là trả tiền cho traffic vốn đã đến. Em chưa có cách đo phần "tăng thêm thật".
2. **Dồn hay rải ngân sách.** 50.000 VND/ngày cho 8 campaign ≈ 2 USD mỗi cái. Có nên dồn vào 1–2 brand để đủ mẫu không?
3. **Chạy campaign có gap 93%** (Glamade) — theo luật thì hợp lệ, nhưng gần như chắc chắn 0 impression. Có nên bỏ hẳn ngưỡng gap tối đa?

**(b) Đo lường**
4. **0 impression chưa phân biệt được nguyên nhân**: volume thấp, bid thua, hay ad chờ duyệt. Em chưa đọc Impression Share và chưa dùng ad preview.
5. **CVR 3% là giả định**, chưa có số thật cho ngành hàng nào.
6. **AOV = median giá catalogue**, không phải AOV thật: không tính bundle, ship, giảm giá, đổi trả, mua nhiều món.
7. **Hoa hồng chưa trừ hoàn/hủy.** Collabs trả sau cửa sổ đổi trả, nên ROAS thật thấp hơn ROAS em tính.
8. **Không có tracking nội bộ**: không biết click nào ra đơn; chỉ có tổng theo link từ Collabs.

**(c) Vận hành quảng cáo**
9. **Chỉ 1 ad group + 1 RSA.** Có nên tách theo dòng sản phẩm để headline khớp truy vấn hơn?
10. **Landing page là link affiliate → trang chủ**, không deep link vào đúng sản phẩm. Có cách nào trỏ sâu hơn không?
11. **Không dùng**: negative keyword, chiến lược cho typo (hiện chỉ EXACT, có vài PHRASE cho biến thể brand), lịch chạy theo giờ, Target Impression Share.
12. **Ad Strength không đạt EXCELLENT ở 3/8 campaign** dù cùng 15 headline/4 description,
    cùng unique. Em chưa biết Google chấm theo tiêu chí gì (độ khớp keyword–headline?
    độ đa dạng ý? landing page?) nên chưa sửa được một cách có cơ sở.
13. **Luật dừng 200 click vs lứa 7 ngày**: 50.000/ngày ÷ ~2.000/click ≈ 25 click/ngày → 7 ngày chỉ ~175 click, **chưa đủ 200**. Hai con số này đang lệch nhau.

---

## 9. Câu hỏi cụ thể cho anh

1. Với brand search, **có nên chạy khi bid bắt buộc phải thấp hơn giá chợ nhiều** (gap > 50%) không, hay là bỏ để đỡ nhiễu?
2. **CVR 3%** cho brand search US có đúng không, hay nên hạ xuống 2% cho ngành thời trang/nail?
3. **Cannibalization**: có cách nào đo phần tăng thêm thật khi chạy brand ads không (ví dụ tắt 7 ngày rồi so)?
4. **Dồn ngân sách**: 1 brand × 400.000/ngày hay 8 brand × 50.000/ngày, cái nào học nhanh hơn?
5. **1 ad group hay nhiều ad group** cho 15 keyword brand?
6. **Có nên bid trên tên đối thủ** (ví dụ "lacemade alternative") không, hay tuyệt đối chỉ brand?
7. **AOV**: dùng median giá catalogue có ổn không, hay nên lấy giá sản phẩm chủ lực?
8. **Luật dừng**: 200 click hay nên là "200 click hoặc 7 ngày, cái nào đến trước"?
9. **Có nên dùng Target Impression Share** (ví dụ 60% top) thay vì manual CPC, khi chưa có conversion tracking?
10. **Thời điểm tăng bid**: chờ đủ 200 click mới tăng, hay tăng theo Impression Share thấp sau 48 giờ?
11. **Ad Strength**: cùng 15 headline/4 description mà 5 cái EXCELLENT, 3 cái POOR. Anh
    có biết tiêu chí thật Google dùng, và có đáng đổi nội dung để đạt EXCELLENT không
    (hay chỉ cần đủ asset là được)?
