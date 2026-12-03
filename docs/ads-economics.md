# Vela · Kinh tế học của affiliate ads

**03/12/2026 · tài liệu học · số thật từ 8 offer đang có**

Tài liệu này giải thích **vì sao** một campaign có lãi hay không, bằng bốn con số
và ba cổng chặn. Đọc xong anh tự trả lời được: offer này có nên chạy, bid bao
nhiêu, và khi nào dừng — mà không cần tin vào cảm giác.

---

## 1. Bốn con số gốc

Mọi thứ bắt đầu từ bốn con số. Không có con số thứ năm.

| Ký hiệu | Tên | Lấy từ đâu | Ví dụ |
|---|---|---|---|
| **AOV** | giá trị đơn trung bình | ước lượng, sau đó là số thật | 1.000.000 VND |
| **R** | % hoa hồng | offer trên Collabs | 10% |
| **CVR** | tỷ lệ click → đơn | đo sau khi chạy | 2% |
| **CPC** | giá mỗi click | Google báo, hoặc bid của mình | 3.000 VND |

Từ đó suy ra hai đại lượng:

```
commission_per_order = AOV × R          # mỗi đơn mình được bao nhiêu
commission_per_click = AOV × R × CVR    # mỗi click đáng giá bao nhiêu
```

Ví dụ AOV 1.000.000, R 10%, CVR 2%:

- mỗi đơn: **100.000 VND**
- mỗi click: 100.000 × 0,02 = **2.000 VND**

Con số thứ hai là **giá trị thật của một click**. Nếu trả ít hơn 2.000 thì lãi,
trả nhiều hơn thì lỗ. Đó là toàn bộ bài toán.

---

## 1b. AOV lấy từ đâu (và vì sao không đoán)

AOV là số duy nhất engine không tự đọc được bằng HTTP: Shopify trả **429** cho
`/products.json` và cả trang sản phẩm khi gọi trực tiếp. Vì vậy Vela đo bằng
**trình duyệt thật** trong GPM profile:

§§§powershell
python scripts/ads_aov.py measure --offer <id> --identity 1
§§§

Trình duyệt mở đúng trang cửa hàng rồi tự gọi `/products.json?limit=250` **trong
ngữ cảnh trang** — cùng cookie, cùng user agent, cùng proxy Mỹ mà shop mong đợi.
Kết quả là **median giá của toàn bộ biến thể** (hàng nghìn giá), đổi sang VND theo
tỷ giá ghi trong `ads_aov.py`, kèm min/max để thấy độ phân tán.

Thứ tự bằng chứng khi build:

| Nguồn | Khi nào dùng | `aov_basis` |
|---|---|---|
| `--aov-vnd` | người chạy chỉ định cho lần build đó | `cli` |
| số đã đo/lưu | mặc định | `operator` |
| median trang (HTTP) | khi bật `--aov-auto` và đo được | `page_*` |
| 1.000.000 | cuối cùng, có cảnh báo | `assumed_default` |

Đo thật ngày 03/12 (median của toàn bộ catalogue):

| Brand | Giá median | AOV (VND) | Số biến thể |
|---|---:|---:|---:|
| ECO FACE | $200 | 5.080.000 | 19 |
| ArtZMiami | $2.699 | 68.554.600 | 1.142 |
| LaceMade | $89 | 2.260.600 | 1.718 |
| Jeans4you | $59,99 | 1.523.746 | 2.670 |
| Phone Loops | $49 | 1.244.600 | 2.147 |
| Taylor Mafia | $38 | 965.200 | 1.620 |

Art-O-Rama và LA CHAISE không đo được (trang chặn) nên vẫn dùng giả định
1.000.000 và **được ghi rõ là giả định** trong report.

## 2. Điểm hoà vốn: CPC lớn nhất được phép trả

Muốn không lỗ thì CPC ≤ giá trị một click:

```
break_even_cpc = AOV × R × CVR
```

Với AOV 1.000.000 và R 10%, bảng dưới cho thấy cổng này co giãn theo CVR mạnh
thế nào:

| CVR | Giá trị 1 click | ROAS nếu trả CPC 3.000 | Kết luận |
|---:|---:|---:|---|
| 0,5% | 500 VND | 0,17 | lỗ nặng |
| 1% | 1.000 VND | 0,33 | lỗ |
| 2% | 2.000 VND | 0,67 | lỗ |
| **3%** | **3.000 VND** | **1,00** | **hoà** |
| 5% | 5.000 VND | 1,67 | lãi |

**ROAS** (return on ad spend) = doanh thu / chi phí = giá trị click / CPC. ROAS
1,00 là hoà; dưới 1 là lỗ; trên 1 là lãi. Vela dùng ROAS để nói chuyện, nhưng
quyết định bid thì dùng break_even_cpc vì nó ra thẳng đơn vị VND/click.

---

## 2b. "CVR cần" — con số quyết định của mỗi offer

```
CVR_cần = bid ÷ commission_per_order
```

Nghĩa là: nếu shop chỉ chốt được ít đơn hơn tỷ lệ này, mỗi click lỗ. Đây là số
duy nhất cần nhìn khi quyết định một offer có nên chạy ở mức bid đó hay không.

| Offer | Commission/đơn | Bid | **CVR cần** |
|---|---:|---:|---:|
| Jeans4you | 152.375 | 300 | **0,3%** |
| Art-O-Rama | 150.000 | 3.006 | **2,0%** |
| Phone Loops | 186.690 | 5.041 | **2,7%** |
| ECO FACE | 508.000 | 13.716 | **2,7%** |

**Bất biến của engine:** bid không bao giờ vượt `commission × 3% × 0,9`, nên
`CVR_cần` **luôn ≤ 2,7%** — thấp hơn mức 3% của brand. Đó không phải may mắn mà là
hệ quả của cách chặn bid. Khi một offer có `CVR_cần` > 3% nghĩa là bid đã vượt
trần kinh tế, tức engine đang sai chứ không phải offer xấu.

## 3. Vì sao Vela còn nhân thêm 0,9

Công thức trên là hoà vốn **lý thuyết**. Chạy thật thì CVR chưa biết, AOV là ước
lượng, và Google tính tiền trước khi mình biết đơn có về hay không. Nên Vela đặt
trần thấp hơn hoà vốn 20%:

```
ceiling = AOV × R × CVR_giả_định × 0,9
```

- **CVR_giả_định**: generic dùng 1%, brand dùng 3% (người tìm đúng tên brand
  thường mua cao hơn nhiều so với người tìm từ khoá chung).
- **0,9**: chừa 10% cho phần sai số (giai đoạn "Học" chấp nhận rủi ro cao
  hơn; trước 03/12 là 0,8).

**Bid không bao giờ vượt trần kinh tế.** Engine lấy
`bid = min(giá thị trường, trần đã duyệt, trần kinh tế)`. Khi giá thị trường cao
hơn trần, bid dừng ở trần và `delivery_gap` ghi lại khoảng cách — nghĩa là có thể
**thua đấu giá** (ít impression) chứ không bao giờ **trả quá** giá trị một đơn.

Đây là con số `max_deployable_cpc_vnd` trong blueprint. Nó là **trần kinh tế**,
khác với **trần bid** (3.000 VND) do người duyệt đặt ra. Một bậc chỉ chạy được
khi bid ≤ **cả hai** trần.

---

## 4. Ba cổng chặn, và chúng trả lời ba câu khác nhau

| Cổng | Câu hỏi | Số dùng | Nếu trượt |
|---|---|---|---|
| **Volume** | Có ai tìm từ khoá này không? | tổng lượt/tháng của nhóm | `volume_too_low` |
| **Trần bid** | Bid có mua được chỗ đứng không? | CPC thị trường (đầu thấp) | `cpc_above_cap` |
| **Trần kinh tế** | Mua được rồi thì có lãi không? | AOV × R × CVR × 0,9 | bid bị **chặn ở trần** |

Ba cổng này độc lập. Một offer có thể có nhu cầu thật, bid đủ cao, mà vẫn bị
chặn vì kinh tế — đó là trường hợp phổ biến nhất, và là trường hợp của 6/8 offer
hiện có.

---

## 5. Đọc số thật của 8 offer

Cột **CVR cần** là tỷ lệ chuyển đổi phải đạt để hoà vốn **nếu trả đúng CPC thị
trường**. Đây là cột đáng nhìn nhất.

| Offer | Hoa hồng | Lượt/tháng | CPC thị trường | Commission/đơn | **CVR cần** | ROAS @CVR 3% |
|---|---:|---:|---:|---:|---:|---:|
| Art-O-Rama | 15% | 370 | 3.006 | 150.000 | **2,0%** | **1,50** |
| Jeans4you | 10% | 30 | (không có) | 100.000 | 0,3% | 10,0 |
| Phone Loops | 15% | 2.020 | 9.327 | 150.000 | **6,2%** | 0,48 |
| ECO FACE | 10% | 30 | 14.396 | 100.000 | **14,4%** | 0,21 |
| LA CHAISE | 10% | 1.320 | 51.100 | 100.000 | **51,1%** | 0,06 |
| LaceMade | 10% | 42.750 | 52.507 | 100.000 | **52,5%** | 0,06 |
| ArtZMiami | 20% | 490 | 121.188 | 200.000 | **60,6%** | 0,05 |
| Taylor Mafia | 15% | 0 | — | 150.000 | — | — |

Đọc bảng này đúng cách:

- **Art-O-Rama** cần 2% CVR — hợp lý cho traffic brand. Đây là offer duy nhất có
  cả nhu cầu (370 lượt) và giá click nằm trong tầm với.
- **LaceMade** có 42.750 lượt/tháng, rất hấp dẫn — nhưng CPC 52.507 nghĩa là phải
  chốt **52,5%** số click thành đơn. Không tồn tại. Nhiều traffic không cứu được
  một offer có giá click quá cao.
- **Jeans4you** không có CPC thị trường (quá ít người đấu giá), nên bid sàn 300
  VND. ROAS 10 nghe đẹp nhưng 30 lượt/tháng ≈ 1 impression/ngày — đây là canary,
  không phải nguồn lãi.

---

## 6. Vì sao brand rẻ hơn generic

Cùng một shop, hai loại từ khoá:

| | Generic ("wide leg jeans") | Brand ("art o rama") |
|---|---|---|
| Người tìm | đang so sánh, chưa chọn shop | đã biết shop, đang tìm đúng nó |
| CPC thị trường | 69.471 VND | 2.077–3.006 VND |
| CVR điển hình | 1–2% | 3–8% |
| Volume | rất lớn | nhỏ |
| Đối thủ | mọi retailer | gần như không ai |

Hai chênh lệch nhân với nhau: CPC rẻ 20–30 lần **và** CVR cao 2–4 lần. Đó là lý do
toàn bộ engine chuyển sang brand-only: đó là chỗ duy nhất mà
`AOV × R × CVR` còn lớn hơn CPC.

Cái giá phải trả là **volume**. Brand ads không scale: 370 lượt/tháng là trần của
Art-O-Rama. Muốn scale thì phải có nhiều brand, không phải một brand chạy to hơn.

---

## 7. Bốn đòn bẩy, xếp theo sức mạnh

Khi một offer không có lãi, có đúng bốn thứ để vặn. Xếp theo mức ảnh hưởng:

1. **Chọn offer khác** (AOV × R). Từ 10% lên 20% là gấp đôi giá trị click. Từ AOV
   1 triệu lên 3 triệu là gấp ba. Đây là đòn mạnh nhất và rẻ nhất — không tốn
   đồng quảng cáo nào.
2. **CVR** (copy, landing page, intent). Từ 1% lên 3% là gấp ba. Nhưng CVR chỉ
   nhích sau khi có traffic thật, không sửa được bằng suy nghĩ.
3. **CPC** (brand vs generic, bid, đối thủ). Brand rẻ hơn 20–30 lần, nhưng volume
   nhỏ. Đây là đòn Vela đã dùng.
4. **Budget**. Không làm offer có lãi hơn; chỉ làm nó **nhanh** hơn hoặc **lâu**
   hơn. Tăng budget cho một offer lỗ chỉ là lỗ nhanh hơn.

Sai lầm phổ biến nhất là bắt đầu từ số 4.

---

## 8. Năm hiểu lầm hay gặp

| Hiểu lầm | Thực tế |
|---|---|
| "CPC thấp là lãi" | CPC thấp mà CVR cũng thấp thì vẫn lỗ. Phải so với `AOV × R × CVR`. |
| "Nhiều click là tốt" | Click là chi phí. Chỉ đơn mới là doanh thu. |
| "Bid cao thì thắng" | Thắng auction mà CPC > giá trị click là thua chắc. |
| "Ad Strength cao là lãi" | Ad Strength đo chất lượng mẫu quảng cáo, không đo kinh tế. Nó giúp CTR và Quality Score, không đổi bài toán. |
| "Brand có 0 lượt là không làm được gì" | Đúng — nhưng đó là thông tin, không phải thất bại. Nó nói brand chưa có nhu cầu. |

---

## 9. Xây chiến lược cho mass campaign

"Mass" ở đây nghĩa là **nhiều offer nhỏ**, không phải một offer lớn. Cách nghĩ
khác hẳn.

### 9.1 Danh mục, không phải chiến dịch

Mỗi offer là một vé. Một vé có:
```
kỳ vọng = click × (commission_per_click − CPC)
```
Với offer lỗ, kỳ vọng âm — nên **số offer thử được quan trọng hơn số tiền mỗi
offer**. 20 offer × 50.000 VND/ngày cho thông tin tốt hơn 1 offer × 1.000.000
VND/ngày, vì mỗi offer là một giả thuyết độc lập.

### 9.2 Ngân sách học vs ngân sách scale

| Giai đoạn | Mục tiêu | Budget | Tiêu chí chuyển |
|---|---|---|---|
| **Học** | biết CVR thật | 50.000/ngày, 7 ngày | có ≥ 30 click và ≥ 1 đơn |
| **Scale** | tăng click khi lãi | ×2 mỗi 3 ngày | ROAS ≥ 1,2 trong 3 ngày liền |
| **Dừng** | cắt lỗ | 0 | 100 click không đơn, hoặc ROAS < 0,5 sau 100 click |

Con số 100 click không phải mê tín: với CVR 2%, xác suất 0 đơn trong 100 click
là `0,98^100 ≈ 13%` — vẫn còn khả năng may rủi, nên 100 click là **ngưỡng cảnh
báo**, 300 click mới là bằng chứng.

### 9.3 Bid: đặt theo kinh tế, không theo đối thủ

```
bid = min(giá_thị_trường, trần_duyệt, break_even_cpc × 0,9)
```

Không bao giờ bid theo "đối thủ đang trả bao nhiêu". Đối thủ có thể lỗ; mình
không cần lỗ theo. Nếu `break_even_cpc × 0,8` thấp hơn giá thị trường thì kết
luận là **offer này không chạy được**, không phải "cần bid cao hơn".

Với brand, giá thị trường thường thấp nên công thức này tự cho ra bid hợp lý. Với
generic, nó gần như luôn cho ra "không chạy được" — đó là câu trả lời đúng.

### 9.4 Phân bổ vốn

Khi có nhiều offer cùng đạt cổng, xếp theo **ROAS kỳ vọng**, không theo volume:

1. Offer có `commission_per_click / CPC` cao nhất → nhận budget trước.
2. Chỉ mở offer mới khi offer cũ đã có ≥ 30 click (đủ để biết nó có sống không).
3. Giữ 20–30% tổng budget cho "vé mới" — vì offer tốt nhất thường không phải cái
   mình đoán trước.

### 9.5 Khi nào tăng trần bid

Chỉ khi **CVR thật** cao hơn giả định. Ví dụ Art-O-Rama chạy 3%:

- Nếu đo được CVR 6% → giá trị click = 150.000 × 6% = 9.000 → có thể bid tới
  7.200, tức mở được nhiều chỗ đứng hơn.
- Nếu đo được CVR 1% → phải hạ bid xuống 1.200, hoặc dừng.

Dữ liệu quyết định trần, không phải cảm giác.

---

## 10. Kiểm tra một offer mới trong 3 phút

1. **Lấy AOV** (ước lượng cũng được). **Lấy R** từ Collabs.
2. Tính `commission_per_order = AOV × R`.
3. Chạy `ads_keywords.py research --mode brand`, đọc **lượt/tháng** và **CPC thị
   trường** (đầu thấp).
4. Tính `CVR cần = CPC / commission_per_order`.
5. So với thực tế:
   - **< 3%** → đáng chạy.
   - **3–8%** → chỉ chạy nếu brand mạnh và landing page tốt.
   - **> 8%** → không chạy. Không có copy nào cứu được.

Bước 4 là toàn bộ tài liệu này trong một dòng.

---

## 11. Thuật ngữ

| Từ | Nghĩa |
|---|---|
| AOV | Average Order Value — giá trị đơn trung bình |
| CVR | Conversion Rate — % click thành đơn |
| CPC | Cost Per Click — giá một click |
| ROAS | Return On Ad Spend — doanh thu / chi phí quảng cáo |
| break-even CPC | CPC lớn nhất còn hoà vốn |
| trần bid | mức bid tối đa được duyệt (3.000 VND cho brand) |
| trần kinh tế | CPC tối đa còn lãi (AOV × R × CVR × 0,9) |
| commission/order | tiền hoa hồng một đơn |
| deployable | bậc đạt cả ba cổng và được phép tạo campaign |

---

## 12. Một câu để nhớ

> Mỗi click có một giá trị bằng `AOV × R × CVR`. Mọi quyết định bid, budget và
> chọn offer đều là so sánh với con số đó.
