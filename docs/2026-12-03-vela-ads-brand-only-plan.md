# Vela · Ads brand-only — kế hoạch thực thi

**03/12/2026 · theo hướng dẫn mentor 02/12 20:37–20:41 · blueprint schema 3**

Bốn câu của anh Danh đổi hẳn phạm vi campaign: **chỉ đánh từ khoá brand**, lấy
tối đa **15 keyword**, ba keyword đầu là **domain / domain rút gọn / tên brand**,
sau đó mới tới **brand + sản phẩm**, và **15 keyword đó phải được chèn vào
headline/description đủ để Ad Strength = Excellent**. Keyword và CPC lấy từ
Keyword Planner API — Vela đã có sẵn tầng đó từ hôm nay.

Kế hoạch này không mở rộng bộ máy. Nó **thu hẹp** bộ máy xuống một campaign một
nhóm, và biến "Ad Strength" từ lời khuyên thành **cổng đo được**.

---

## 0. TL;DR

1. Bỏ 3 bậc CPC. Brand-only = **1 nhóm, 1 RSA, ≤15 keyword**, tất cả là brand.
2. Keyword sinh từ **3 nguồn cố định** (domain, domain rút gọn, brand + biến thể)
   rồi mới ghép brand + sản phẩm từ Planner; thứ tự này là hợp đồng, không phải gợi ý.
3. Copy: **mỗi keyword vào một headline**, các ô còn lại là câu brand; **4
   description đều chứa brand**. Thêm **structured snippet** và **image asset**
   vì đó là hai thứ Google chấm điểm mà campaign cũ chưa có.
4. **Đo Ad Strength sau khi stage** bằng `ad_group_ad.ad_strength` — đã kiểm tra
   chạy được trên account thật: campaign cũ đang là **5 POOR + 1 AVERAGE với 8
   headline**. Đó là bằng chứng chất lượng copy cũ kém, và là thước đo cho bản mới.
5. Trần bid 500 VND hiện tại **không đủ cho cả brand** ở thị trường US. Cần một
   trần riêng cho brand là **3.000 VND/click**, ngân sách **50.000 VND/ngày**
   (tối đa ~16 click/ngày, cả lứa 7 ngày ≤ 350.000 VND). Đây là quyết định duy nhất
   phải xin.

---

## 1. Bốn điều mentor chốt, và delta so với engine hiện tại

| # | Mentor | Engine hiện tại | Đổi thành |
|---|---|---|---|
| B1 | Chỉ chạy kw brand | 3 bậc, brand chỉ là 1/3 | **1 nhóm `core_brand`**, không có product/long tail |
| B2 | 3 kw chính: domain, domain rút gọn, tên brand | sinh từ Planner theo volume | **sinh tất định** từ link + tên brand, luôn đứng đầu |
| B3 | Tối đa 15 kw, phần còn lại là brand + sản phẩm | 3–8 mỗi bậc, tổng ≤24 | **≤15 tổng**, brand+sp lấy từ Planner theo volume |
| B4 | Chèn 15 kw vào headline/description, Ad Strength Excellent | 6 kw headline + AI + pool; chưa có snippet/image | **1 kw = 1 headline**, 4 description chứa brand, + snippet + image |

Điều B2 là thay đổi bản chất: hiện keyword do Planner trả về quyết định, nên
"jeans4you" có thể không xuất hiện nếu Planner không trả. Brand-only thì **tên
miền và tên brand luôn phải có mặt**, kể cả khi Planner không có dữ liệu cho chúng.

---

## 2. Số liệu thật (Keyword Planner, geo US, account 2600015713)

| Brand | Keyword | Lượt/tháng | CPC trang đầu (high) | CPC thấp (low) |
|---|---|---:|---:|---:|
| Jeans4you | `jeans4you` | 10 | — | — |
| | `jeans for you` | 10 | — | — |
| Taylor Mafia | `taylor mafia` | 0 | — | — |
| Art-O-Rama | `art o rama` | 210 | 93.564 | **2.077** |
| | `artorama` | 260 | 88.545 | **5.484** |
| | `art o rama shop` | 50 | 3.014 | **2.683** |
| | `art o rama t shirts` | 40 | 29.161 | 3.004 |

Ba kết luận:

- **Nhu cầu brand là có thật nhưng rất mỏng.** Chỉ Art-O-Rama có ~520 lượt/tháng;
  Jeans4you 20; Taylor Mafia 0. Với 15 keyword brand, campaign chỉ có nghĩa khi
  brand được tìm.
- **CPC brand rẻ hơn CPC generic 10–30 lần** (2.683 so với 69.471 VND của
  "jeans"), đúng như mentor nói. Nhưng **không rẻ tới 500 VND**.
- `high` bị nhiễu bởi đối thủ lớn (Jerry's Artarama đẩy "art o rama" lên 93.000).
  Vì vậy **brand mode dùng `low` làm tham chiếu**, không dùng `high`.

### Ad Strength của campaign cũ (đọc live hôm nay)

| Ad group | Ad Strength | Headline |
|---|---|---|
| Product | POOR | 8 |
| Product | POOR | 8 |
| Category | AVERAGE | 8 |
| Category | POOR | 8 |
| Long Tail | POOR | 8 |
| Long Tail | POOR | 8 |

Đây là thước đo khách quan cho bản mới: **mục tiêu EXCELLENT, sàn chấp nhận GOOD**.

---

## 3. Hợp đồng đích — brand blueprint `schema_version: 3`

| Trường | Giá trị |
|---|---|
| `mode` | `"brand"` (bắt buộc; `"generic"` giữ schema 2, không deploy trong lần này) |
| Ad group | **đúng 1**: `core_brand` / "Brand" |
| Keyword | **1–15**, EXACT cho 3 keyword đầu, PHRASE cho phần brand+sp |
| Thứ tự | cố định: domain → domain rút gọn → brand → brand+sp (volume giảm dần) |
| Bid nhóm | `min(cap_brand, reference_cpc)`; `reference_cpc = low` của Planner, thiếu thì `floor` (300) |
| RSA | 1: 15 headline ≤30, 4 description ≤90, Path 1 `shop`, Path 2 brand |
| Asset cấp campaign | 6 sitelink, 4 callout, **6 structured snippet**, **≥2 image** |
| Campaign | Search-only, PAUSED, Manual CPC, US/en, lứa 7 ngày |

`reference_cpc` ghi kèm `cpc_source`: `"measured_low"` hoặc `"assumed_floor"` —
để đọc lại biết con số nào là thật, con số nào là giả định.

---

## 4. Bộ sinh keyword brand

Hàm mới `keywordplan.brand_keywords(brand, link, ideas, limit=15)`:

```
1. domain            <- host đầy đủ, bỏ "www."        vd artoramashop.com
2. domain rút gọn    <- host bỏ TLD                    vd artoramashop
3. tên brand         <- bỏ hậu tố chung (shop/store), hyphen -> space
                                                       vd "art o rama"
   + biến thể không dấu cách và có "shop" nếu Planner có volume
                                                       vd "artorama", "art o rama shop"
4. brand + sản phẩm  <- idea của Planner khớp brand token, sort volume desc,
                        tối đa cho đủ 15                vd "art o rama t shirts"
```

Luật:
- **Không bao giờ vượt 15**; cắt từ cuối (phần brand+sp trước).
- Ba keyword đầu **luôn có mặt**, kể cả volume 0, kể cả Planner không trả.
- Dedup theo **chuỗi chuẩn hoá** (casefold, gộp khoảng trắng) — "art o rama" và
  "art-o-rama" là hai keyword khác nhau và đều được giữ, giống luật "dave's" vs
  "daves" của mentor.
- Keyword > 80 ký tự bị loại (Google từ chối).

---

## 5. Copy: 15 headline, 4 description, và Ad Strength

### 5.1 Cách chèn

```
headline[1..n]  = keyword nguyên văn (theo đúng thứ tự trên), cắt ≤30 tại ranh giới từ
headline[n+1..15] = câu brand (AI trước, pool sau), mỗi câu chứa tên brand
description[1..4] = AI trước; mỗi câu PHẢI chứa tên brand hoặc domain
```

Luật kiểm mới: **mọi description phải chứa brand token**, nếu không thì thay bằng
câu pool. Lý do: description không có brand là description chung, Google chấm
"ad relevance" thấp.

### 5.2 Ad Strength — đo, không đoán

Google chấm RSA theo: số headline (12+), headline không trùng, **keyword có mặt
trong headline**, 4 description, và **asset đi kèm** (sitelink, callout, snippet,
image). Sitelink/callout đã có; **snippet và image là hai ô còn trống**.

| Asset | Vì sao | Chi phí |
|---|---|---|
| Structured snippet | Google tính vào Ad Strength, nội dung lấy từ loại hàng | ~40 dòng, không cần ảnh |
| Image asset | Google khuyến nghị và Ad Strength thưởng điểm cho image; campaign cũ chưa có ô này | tải ảnh sản phẩm từ storefront, upload base64 |

**Vòng đo:** stage PAUSED → đọc `ad_strength` → nếu chưa EXCELLENT, đọc lại
danh sách asset đã gắn, thêm ô còn thiếu, stage lại. Không đoán.

### 5.3 Rủi ro chất lượng

15 headline toàn keyword sẽ đọc như spam nếu brand quá yếu. Vì vậy: keyword vào
headline **tối đa 10 ô**, 5 ô còn lại bắt buộc là câu brand tự nhiên. Nếu tổng
keyword < 10 thì phần còn lại lấp bằng câu brand — vẫn đủ 15 ô.

---

## 6. Cổng (thay cho cổng generic)

| Cổng | Generic (schema 2) | Brand (schema 3) |
|---|---|---|
| Số keyword tối thiểu | 3 mỗi bậc | 3 tổng |
| Volume tối thiểu | 100/tháng | **10/tháng tổng**; 0 thì withhold `volume_too_low` |
| Bid | `min(cap, high_cpc)`, withhold nếu `< 0,75 × high` | `min(cap_brand, low_cpc)`, `assumed_floor` khi Planner trống |
| Trần kinh tế | `commission × cvr_floor × 0,8` | **giữ nguyên** — nhưng với brand CPC 2–3k thì cổng này mới thực sự có ý nghĩa |

Với Art-O-Rama: commission rule trong catalog là `value 0` (lỗi dữ liệu Collabs).
Cần một tham số tường minh `--commission-percent 15` cho `ads_blueprint build`,
ghi vào payload là `commission_source: "operator"`. Không tự suy ra từ
`segmentValue` — đoán sai ở đây là trả tiền cho một con số không có thật.

---

## 7. Kế hoạch thực thi

### B1 · Bộ sinh keyword brand (0,5 ngày)
**File:** `src/vela/ads/keywordplan.py` (+ `brand_keywords`, `brand_variants`),
`scripts/ads_keywords.py` (`research --mode brand`), `src/vela/ads/keywords.py`
(cho phép set 3–15, một nhóm duy nhất ở brand mode).

- `brand_variants(brand, link)` → list có thứ tự, tất định.
- `brand_keywords(...)` → ghép 3 chính + idea khớp brand, cắt 15.
- Import chấp nhận set 3–15 keyword **một nhóm** (hôm nay yêu cầu 3–8/nhóm và
  ≥1 EXACT + ≥1 PHRASE — brand set có thể chỉ có 3 keyword EXACT; phải nới).

**Cổng:** với Art-O-Rama ra đúng 3 keyword đầu theo thứ tự domain/short/brand;
tổng ≤15; với Taylor Mafia (0 volume) ra set hợp lệ nhưng cảnh báo `volume_too_low`.

### B2 · Copy brand + asset (1 ngày)
**File:** `src/vela/ads/creative.py` (`assemble_brand`), `blueprint.py`
(schema 3), `deploy.py` (structured snippet + image).

- `assemble_brand(facts, keywords, brand)` → 15/4 với luật §5.
- Snippet: header cố định (`Types`) + 3–10 giá trị lấy từ product type.
- Image: lấy `og:image` của storefront (đã có `pagefacts` fetch), upload
  `assetOperation.imageAsset.data` base64, gắn `fieldType: IMAGE`.
- Read-back thêm `ad_group_ad.ad_strength` + danh sách asset.

**Cổng:** 15/4/6/4, mọi description chứa brand, không headline rỗng; stage PAUSED
→ `ad_strength` đọc được và **≥ GOOD**.

### B3 · Cổng và trần bid brand (0,5 ngày)
**File:** `blueprint.py` (`mode`, `cpc_source`, `reference_cpc`),
`launch.py` (`bid_cap_brand`), `store.py` (+1 cột `bid_cap_brand` trong
`launch_approvals`, **schema v6**), `scripts/ads_launch.py` (`--bid-cap-brand`).

- Approval ghi **hai** trần: `bid_cap` chung (500) và `bid_cap_brand` (3.000).
- Validator từ chối campaign brand có bid > `bid_cap_brand`.

### B4 · Chạy thật (0,5 ngày)
1. `ads_keywords research --offer offer-10552801 --mode brand` → CSV.
2. `ads_blueprint build --offer offer-10552801 --mode brand --commission-percent 15 --aov-vnd ...`
3. Stage PAUSED → đọc Ad Strength → bổ sung asset còn thiếu → stage lại.
4. Chỉ enable khi: approval mới có `bid_cap_brand`, guard armed, và **Anh đồng ý**.

**Tổng: ~2,5 ngày.**

---

## 8. Ma trận test

| Test | Luật |
|---|---|
| `test_brand_keywords_start_with_domain_short_brand` | B2, đúng 3 ô đầu |
| `test_brand_keywords_never_exceed_fifteen` | B3 |
| `test_brand_keywords_keep_hyphen_and_space_variants` | dedup chỉ theo chuỗi chuẩn hoá |
| `test_brand_keywords_survive_an_empty_planner` | 3 chính vẫn có mặt, volume 0 |
| `test_brand_set_of_three_is_accepted` | nới hợp đồng keyword |
| `test_every_description_contains_the_brand` | §5.1 |
| `test_keyword_headlines_are_capped_at_ten` | §5.3 |
| `test_brand_copy_fills_fifteen_slots` | 15/4/6/4 |
| `test_low_cpc_drives_the_brand_bid` | §6 |
| `test_floor_bid_when_the_planner_is_silent` | `assumed_floor` |
| `test_brand_bid_above_the_brand_cap_is_refused` | B3 |
| `test_volume_zero_withholds_the_tier` | §6 |
| `test_structured_snippet_and_image_operations` | B2 |
| `test_ad_strength_is_read_back` | B2 |

---

## 9. Chạy thật — kỳ vọng

| Offer | Keyword brand | Lượt/tháng | Bid đề xuất | Dự kiến 7 ngày |
|---|---|---:|---:|---|
| Art-O-Rama | 3 chính + "t shirts" + "prints" | ≈470 ("art o rama" 210 + "artorama" 260) | 3.000 VND | ~110 impression, 3–6 click |
| Jeans4you | 3 chính | 20 | 500 VND (floor) | ~5 impression |
| Taylor Mafia | 3 chính | 0 | — | `volume_too_low`, không stage |

Chi phí tối đa tuần đầu: **≤ 350.000 VND** (16 click/ngày × 3.000 × 7).

---

## 10. Không làm, và rủi ro

| Không làm | Vì sao |
|---|---|
| Giữ 3 bậc CPC cho brand | Mentor chốt brand-only; 3 bậc làm loãng 15 ô keyword |
| Tự suy commission từ `segmentValue` | Đoán sai thì mọi cổng kinh tế vô nghĩa |
| Chạy generic song song | Trần 500 VND không mua được generic; đốt tiền |
| Đổi sang CSV Editor | Mất read-back và Ad Strength |

| Rủi ro | Xử lý |
|---|---|
| Ảnh storefront bị chặn (429/403 như `products.json`) | Bỏ image, giữ snippet; Ad Strength chấp nhận GOOD |
| Không lên EXCELLENT dù đủ asset | Ghi `ad_strength` thật vào báo cáo, không claim |
| Brand volume 0 | Cổng `volume_too_low` chặn trước khi tiêu tiền |
| Trần brand 3.000 bị từ chối | Giữ 500 và chấp nhận gần như không phân phối, hoặc dừng |

---

## 11. Cần Anh quyết

1. **Trần bid brand 3.000 VND/click, ngân sách 50.000 VND/ngày** (tuần ≤ 350.000
   VND) — có duyệt không? Nếu không, brand-only ở 500 VND sẽ gần như không phân phối.
2. **Art-O-Rama**: commission 15% lấy từ email anh gửi, catalog đang ghi 0. Cho
   phép `--commission-percent 15` (ghi nguồn `operator`) trong lần chạy này?
3. **AOV** để tính cổng kinh tế: Art-O-Rama (art print) và Jeans4you — anh cho một
   con số ước lượng, hoặc tôi dùng mặc định 1.000.000 VND và ghi rõ là giả định.
