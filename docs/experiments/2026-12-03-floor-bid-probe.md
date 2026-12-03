# Thí nghiệm · bid sàn có mua được impression không

**Bắt đầu 03/12/2026 19:20 (+07) · đọc kết quả 04/12 và 06/12**

## Câu hỏi

"Giá đầu trang ước lượng" của Keyword Planner cao (ArtZMiami 121.250 VND) có
nghĩa là **đang có cạnh tranh thật** trên từ khoá đó không? Và nếu bid **sát sàn**
(300 VND) thì có hiện quảng cáo không?

Nếu câu trả lời là "có hiện", thì ước lượng cao chỉ là nhiễu và engine đang bỏ qua
những offer thực ra rẻ. Nếu "không hiện", ước lượng đáng tin và cổng chặn hiện tại
là đúng.

## Giả thuyết

- **H1**: bid sàn vẫn hiện, vì không ai tranh → ước lượng cao là nhiễu.
- **H2**: bid sàn không hiện, vì có người bid thật → ước lượng đáng tin.

## Cách làm

Ba campaign brand mới, **cùng bid 300 VND**, cùng 50.000 VND/ngày, cùng cấu trúc
(15 headline, 4 description, 6 sitelink, 4 callout), khác nhau đúng một thứ: giá
thị trường ước lượng.

| Campaign | Brand | Ước lượng đầu trang | Bid | Gap | Campaign id |
|---|---|---:|---:|---:|---|
| VL-AZM-…-PROBE | ArtZMiami | 121.250 | **300** | 99,8% | 24585624183 |
| VL-LM-…-PROBE | LaceMade | 52.507 | **300** | 99,4% | 24585627282 |
| VL-PL-…-V06 (đối chứng) | Phone Loops | 9.327 | 5.041 | 46% | 24589418312 |

Ngoài ra hai campaign đang chạy làm mốc so sánh: Art-O-Rama bid 3.006 (ước lượng
2.077 — **bid cao hơn ước lượng**) và ECO FACE bid 13.716 (ước lượng 14.396).

**Trạng thái lúc bật (19:20):** cả hai campaign SERVING, nhưng keyword còn
`AD_GROUP_CRITERION_UNDER_REVIEW` và ad chưa duyệt xong. **Đồng hồ thí nghiệm chỉ
bắt đầu khi review xong** — đọc lại trạng thái duyệt trước khi kết luận, nếu không
sẽ nhầm "chờ duyệt" thành "bid sàn không hiện".

## Cách đọc

Sau **24 giờ** và **72 giờ**, đọc impression của từng campaign:

| Kết quả | Kết luận |
|---|---|
| Probe có impression, đối chứng cũng có | Ước lượng cao ≠ cạnh tranh; hạ bid là đúng |
| Probe **không** có, đối chứng có | Ước lượng đáng tin; probe bị chặn bởi giá |
| **Tất cả** bằng 0 | Volume là nút cổ chai, không phải giá; phải đổi cách chọn brand (brand phải có lượt tìm thật) |
| Art-O-Rama > 0 nhưng probe = 0 | Giá có ý nghĩa; ước lượng dùng được |

Trường hợp thứ ba là khả năng cao nhất hiện nay: Art-O-Rama bid **cao hơn** ước
lượng của chính nó (3.006 > 2.077) mà sau 17 giờ vẫn 0 impression — nếu giá là nút
cổ chai thì nó đã phải hiện.

## Chi phí

Tối đa 50.000 VND/ngày cho mỗi probe, nhưng chỉ trả khi có click (`300 × click).
Với 0 impression, chi phí bằng 0. Trần cả thí nghiệm: **≤ 700.000 VND** cho 7 ngày,
thực tế gần như bằng 0.

## Lệnh đọc kết quả

```powershell
python scripts/ads_metrics.py collect --campaign 24585624183 --from 2026-12-03 --to 2026-12-06 --commit --json
python scripts/ads_metrics.py collect --campaign 24585627282 --from 2026-12-03 --to 2026-12-06 --commit --json
python scripts/vela_digest.py show
```

## Ghi chú vận hành

- Probe dùng `--bid-vnd 300`, ghi `cpc_source="probe"` trong blueprint để không bị
  nhầm với bid do engine chọn.
- Nếu probe có impression trong 24 giờ đầu, **không** tăng bid ngay: đọc thêm 48
  giờ để biết nó có giữ được phân phối.
- Kết quả ghi vào đây và vào `docs/brands/<brand>.md` phần Ghi chú.
