# Vela · Tinh chỉnh bộ máy Ads theo phương pháp mentor

**02/12/2026 · kế hoạch thực thi · nguồn: [mentor-ads-prep](mentor-ads-prep.md)**

Kế hoạch này không dựng bộ máy mới. Nó giữ nguyên phần Vela đã đúng (API
atomic, intent key, read-back, trần tiền), thay phần Vela đang sai bằng đúng
phương pháp chuẩn bị campaign của mentor, và thêm 4 cổng mà phương pháp mentor
không có — vì mentor chuẩn bị campaign để *chạy được*, còn Vela phải bảo vệ
trần **20.000.000 VND**.

---

## 0. Kết luận trước khi đọc tiếp

1. **Campaign đang chạy không mua được click nào.** `24579313626` ENABLED từ
   01/12, bid **500 VND** trong khi cả 50 keyword đều là từ khoá chung ở thị
   trường US. 500 VND ≈ 2 cent Mỹ. Tính đến 02/12 09:17 giờ account: **0
   impression, 0 VND** ([báo cáo](reports/2026-12-02-vela-ads-implementation-completion.md) §1).
   Đây không phải chậm phân phối, đây là bid dưới sàn đấu giá.
2. **Nguyên nhân gốc là cấu trúc, không phải con số.** Vela dùng **một** bid cho
   **mọi** keyword. Mentor chia 3 bậc theo CPC trang đầu và bid theo bậc — chính
   là để bậc brand (CPC vài trăm đồng) chạy được trong khi bậc generic bị giữ
   lại. Vela trộn 50 keyword vào một bid nên mọi keyword đều thua.
3. **Bản copy hiện tại là 2 mẫu, nhân 3 lần.** `build()` sinh 2 RSA rồi
   deep-copy vào **cả 3** ad group; 6 ad trong account chỉ có 2 nội dung khác
   nhau, không có sitelink, không có callout, không có Path 1/2. Ad Strength
   thấp theo cấu tạo, và ad group mất hẳn tín hiệu "ad khớp keyword".
4. **Đầu vào của pilot là fixture.** Keyword set `ks-offer-10553191-eca80600f719`
   có `source=fixture:jeans-us-20261202`, AOV ghi `estimated`. Mentor bắt buộc
   mỗi keyword phải có `volume` và `toppage_cpc` thật — Vela không có cột CPC
   nên không thể biết bid nào mua được click.

---

## 1. Phương pháp mentor: 12 điều khoản

Rút từ [mentor-ads-prep](mentor-ads-prep.md). Mỗi điều là một luật kiểm được,
không phải lời khuyên.

| # | Điều khoản mentor | Bản chất |
|---|---|---|
| M1 | 1 CLI → 1 CSV Editor; input `brand, domain, dt_ids, keywords(kw,volume,toppage_cpc)` | Hợp đồng đầu vào có bằng chứng CPC |
| M2 | Campaign Search, **PAUSED**, Manual CPC, Max CPC | Trùng Vela — giữ |
| M3 | **6 keyword/ad group**, chia 3 bậc theo CPC trang đầu, bid = max CPC của nhóm | Bậc hoá giá thầu |
| M4 | Final URL = `domain?dt_id=` | Định danh nguồn tiền trong URL |
| M5 | Copy 2 tầng: AI đọc trang đích → JSON; cache SQLite; lỗi key/mạng → fallback, **không crash** | AI là lớp tăng cường, không phải dependency |
| M6 | 15 headline ≤30: keyword **nguyên văn** theo volume giảm dần (≤6), rồi câu AI, rồi pool; lọc tương đồng >0.6; chỉ loại keyword **trùng y hệt** | Thang ưu tiên ô copy |
| M7 | 4 description ≤90; Path1=`shop`, Path2=brand alnum ≤15 | Đủ asset cho Ad Strength |
| M8 | 6 sitelink cấp campaign + 4 callout ≤25 | Ad Strength ≥4 |
| M9 | Cấm hứa freeship / hoàn tiền / promo; cấm mô tả sai loại hàng | Luật cấm trong copy |
| M10 | Dedup cuối trước khi ghi; ô trống dồn ra sau | Editor từ chối **cả** file vì 1 cặp trùng |
| M11 | Tên cột phải đúng Editor, đổi tên = mất cả cột | Ràng buộc của kênh CSV |
| M12 | ≥12 unittest + chạy thật 2 brand + đọc lại bằng pandas | Nghiệm thu bằng số |

---

## 2. Đối chiếu với bộ máy Vela hiện tại

| Điều | Vela hiện tại | Kết luận |
|---|---|---|
| M1 | 4 CLI (`ads_econ`, `ads_keywords`, `ads_creative`, `ads_blueprint`) + `ads_deploy` | **Gộp**: copy là hàm của (offer, page, keyword) → đưa vào `ads_blueprint` |
| M2 | Đã đúng: PAUSED, Manual CPC, Search-only, geo/language khoá | **Giữ** |
| M3 | 40–60 keyword, **1 bid 500 VND cho tất cả**, 3 nhóm theo *loại* | **Thay**: 3–8 keyword/nhóm, bid **theo nhóm**, nhóm theo *bậc CPC* |
| M4 | Final URL = link affiliate (`jeans4you.shop/VATHUD6740`) | **Không đổi**: link Collabs đã là định danh; `?dt_id=` sẽ phá attribution |
| M5 | Không có AI; template tất định | **Thêm** tầng AI + cache + fallback |
| M6 | 8 headline sinh từ 1 template, **giống nhau ở cả 3 nhóm** | **Thay** toàn bộ bằng thang 15 ô |
| M7 | 3 description; **không có Path 1/2** | **Thêm** 4 description + 2 path |
| M8 | **Không có sitelink/callout** | **Thêm** 6 + 4 |
| M9 | Không có luật cấm | **Thêm** `BANNED_PATTERNS` |
| M10 | `validate_rsa` chặn trùng trong 1 RSA | **Giữ** + mở rộng sang description/asset |
| M11 | Không áp dụng (đi qua API) | **Bỏ** — đây là lợi thế của Vela |
| M12 | 184 test ads, nhưng 0 test cho luật copy | **Thêm** 20 case ở §7 |

**Điều Vela đang làm tốt hơn mentor, phải giữ:** `validate_only` trước khi ghi,
intent key để chạy lại không nhân đôi campaign, read-back 0 sai lệch, binding
theo `offer_version_id` thay vì tên campaign, trần tiền khoá trong code.

---

## 3. Ba điểm mentor chưa làm, Vela phải làm

Đây là phần "tinh chỉnh phương pháp", không phải copy.

### O1 · Cổng kinh tế theo bậc (mentor không có)
Mentor bid = CPC trang đầu, vì mentor chỉ cần campaign chạy. Vela có trần lỗ,
nên bid phải qua **hai** cửa: CPC thị trường **và** CPC hoà vốn.

```
commission_per_order = AOV × rate = 1.785.000 × 10% = 178.500 VND
break_even_cpc(cvr)  = 178.500 × cvr
cvr 1% → 1.785 VND   cvr 2% → 3.570 VND   cvr 3% → 5.355 VND
```

Với CPC US của từ khoá thời trang chung (thường 0,5–2 USD ≈ 12.000–50.000 VND),
CVR cần để hoà vốn là **7–28%**. Không tồn tại. Nghĩa là bậc generic **không
thể** có lãi ở Mỹ với offer 178.500 VND/đơn, bất kể copy tốt đến đâu. Một engine
trung thực phải nói điều đó trước khi tiêu tiền, không phải sau 7 ngày.

→ `econ.tier_ceiling_vnd()`, blueprint tính `deployable` cho từng bậc.

### O2 · Cổng bằng chứng đầu vào (mentor không có)
Mentor nhận file keyword từ ngoài và tin nó. Vela đã tự sinh fixture rồi deploy
thật. Chặn ở `keywords.py`: `source` bắt đầu bằng `fixture:` → `BlueprintError`
`keyword_source_is_fixture` (exit 2). Cột `toppage_cpc` là **bắt buộc**.

### O3 · Cổng chất lượng đo được (mentor không có)
Mentor khẳng định "Ad Strength cần ≥4" bằng cách dựng đúng, không đo. Vela đọc
ngược `ad_group_ad.ad_strength` sau khi stage PAUSED và ghi vào read-back. Nếu
API v26 không trả trường này, hạ xuống đếm asset (≥4 sitelink, ≥4 callout, ≥12
headline) và ghi rõ lý do trong envelope.

---

## 4. Thiết kế đích (blueprint `schema_version: 2`)

| Trường | Giá trị | Ghi chú |
|---|---|---|
| Campaign | `VL-<TOK>-US-SRCH-PROD-V02` | token giữ nguyên |
| Status / bid strategy | `PAUSED` / Manual CPC (enhanced off) | như cũ |
| Budget / caps | 450.000 · 1.000.000 · 20.000.000 VND | **không đổi** |
| Bid trần campaign | `max_cpc_bid_vnd` = trần của bản approve (500) | vẫn là cứng |
| Ad group | `core_brand` · `product_terms` · `long_tail` | đổi tên theo mentor; alias cũ `product`→`product_terms`, `category`→`product_terms` |
| Keyword | 3–8 mỗi nhóm (khuyến nghị **6**), EXACT/PHRASE, mỗi dòng có `search_volume` + `top_of_page_cpc_vnd` | bỏ sàn 40 |
| Bid mỗi nhóm | `cpc_bid_vnd = min(top_cpc, trần)`, null nếu `top_cpc > 0,75 × trần` | bid theo bậc |
| RSA | **1/nhóm**, 15 headline ≤30, 4 description ≤90, `path1="shop"`, `path2=brand alnum ≤15` | bỏ 2 RSA/nhóm |
| Sitelink | 6, text ≤25, desc 1/2 ≤35, cùng Final URL, cấp campaign | mới |
| Callout | 4, ≤25 | mới |
| Negative | 12 PHRASE như cũ | không đổi |

`deployable` là **giá trị suy ra**, không phải người dùng đặt:

```
deployable := len(keywords) >= 3
              and cpc_bid_vnd is not None
              and cpc_bid_vnd <= max_deployable_cpc_vnd
withhold_reason ∈ {"", "too_few_keywords", "cpc_above_ceiling"}
max_deployable_cpc_vnd = commission_per_order × cvr_floor × 0,8   (cvr_floor mặc định 1%)
```

Theo số hiện tại: `max_deployable_cpc_vnd = 1.428 VND`. Bậc `core_brand` (CPC
vài trăm đồng) qua được; `product_terms` và `long_tail` bị **giữ lại**, không
bao giờ bị âm thầm bid bằng trần rồi chết im lặng. Không bậc nào qua được →
`stage` từ chối với `no_deployable_tier`.

---

## 5. Kế hoạch thực thi

Thứ tự bắt buộc: R1 → R2 → R3 → R4. R0 chạy song song được.

### R0 · Dừng và quyết (0,5 giờ, không code)
1. `python scripts/ads_guard.py stop --json` — kill switch dừng campaign không
   thể mua click, ghi `guard_events`. Đọc lại `ads_guard.py status` để xác nhận
   PAUSED. Ghi 0 VND/0 click làm bằng chứng trong `docs/status.md`.
2. Anh chọn một trong ba (xem §9). Không có lựa chọn thì R2/R3 vẫn làm được
   offline, chỉ R4 là chặn.

### R1 · Tầng copy (1,5 ngày)
**File:** `src/vela/ads/creative.py` (viết lại), mới `src/vela/ads/pagefacts.py`,
mới `src/vela/ads/copyai.py`, `src/vela/ads/store.py` (+1 bảng),
`scripts/ads_blueprint.py` (+ lệnh `draft`), xoá `scripts/ads_creative.py`.

1. `pagefacts.read(link)` → cùng một dict tất định, 3 tầng:
   `/products.json?limit=20` (Shopify, có `title`/`product_type`) → JSON-LD
   `Product` trong HTML → heading; cuối cùng suy loại hàng từ token keyword bỏ
   brand. Timeout 10s, cap 1 MB, không theo redirect quá 3 lần. Trả
   `{brand, domain, products[], product_type, facts_source}`.
   *Đây là chỗ Vela làm tốt hơn mentor: đọc dữ liệu có cấu trúc trước, chỉ đưa
   LLM phần fact — rẻ hơn, ít bịa hơn.*
2. `copyai.generate(facts, provider, model)` → JSON `{headlines[], descriptions[]}`.
   Key lấy từ `DEEPSEEK_API_KEY` (đã có trong `.env`, dùng chung với `ap_draft`),
   model từ `VELA_COPY_MODEL` (mặc định `deepseek-chat`), provider
   `--provider deepseek|offline`. **Không hardcode key, không log key.**
   Cache bảng `copy_cache(brand_key, page_hash, provider, model, payload_json, created_at)`,
   khoá `(brand_key, page_hash)` — `page_hash` = sha256 của *facts*, không phải
   HTML thô, nên đổi model vẫn hit cache, đổi sản phẩm thì sinh lại. TTL 30 ngày.
3. Thang 15 ô, đúng thứ tự mentor:
   ```
   ô 1..6   keyword nguyên văn, sort theo volume giảm dần (KHÔNG theo bid)
            chỉ loại khi trùng y hệt (casefold + gộp khoảng trắng)
            → "dave's" và "daves" đều được giữ
   ô 7..    câu AI, theo thứ tự model trả; loại nếu Jaccard(từ) > 0,6 với câu đã nhận
   ô còn   pool chung, cùng bộ lọc
   cuối    dedup y hệt lần 2, bỏ rỗng, giữ thứ tự, cắt ≤30 tại ranh giới từ
   ```
   Không đủ 15 thì giữ những gì có; <3 thì ném `copy_too_thin`.
4. Description: 4 ô, AI trước + generic sau, ≤90, dedup y hệt.
5. Asset theo đúng cách mentor: **AI trước, generic sau**. LLM trả thêm
   `sitelinks[{text, d1, d2}]` và `callouts[]`; ghép với pool generic cho đủ
   6 + 4; dedup ≤25 ký tự. Cả 6 sitelink cùng trỏ Final URL (affiliate chỉ có
   một đích), Google tự thêm tham số của nó — không nối `&slink=` thủ công.
   ```
   generic sitelink: Shop All | New Arrivals | The Collection | Shop Online | Browse Store | View Products
   generic callout : Shop Online | Full Collection | New Arrivals | Official Store
   ```
6. `BANNED_PATTERNS` áp lên **mọi** text (headline, description, sitelink,
   callout): `free shipping|free delivery|freeship`, `money.?back|refund`,
   `\d+[- ]day`, `guarantee|warranty`, `promo|coupon|discount|\d+% off`,
   `best price|cheapest|lowest price`, `24/7`. Vi phạm → bỏ câu đó; nếu
   tổng còn <3 headline → fallback.
7. Fallback tất định (chạy được khi **không có key**, **AI raise**, **JSON sai
   shape**): headline `{B} Online Store`, `Shop {T} Online`, `{T} For Every Day`,
   `Shop The {T} Collection`, `New {T} Arrivals`, `Official {B} Store`,
   `Shop {B} {T}`, `Explore {T} Styles`, `{T} Made To Last`, `Discover {B}`,
   `Shop {B} Today`, `Everyday {T} Essentials`, `{T} You'll Love`,
   `Shop The Collection`, `Browse {T} Styles`. Mọi lỗi AI → exit 0,
   `copy_source="fallback"`, lý do ghi trong envelope (`no_key`, `ai_error`,
   `bad_shape`, `banned_only`).
8. `ads_blueprint draft --offer X [--provider] [--refresh-copy] [--audit]` thay
   `ads_creative draft`. `--audit` in bảng đếm (15/4/6/4, độ dài, trùng, vi phạm
   luật cấm) để đọc bằng mắt — thay cho bước pandas của mentor.

**Cổng:** 15 test copy §7 xanh; 2 brand thật ra đủ 15/4/6/4; gọi API **1 lần**/brand,
chạy lại **0 lần**; tắt key vẫn ra copy hợp lệ; 3 nhóm có nội dung **khác nhau**.

### R2 · Keyword và bid theo bậc (0,5 ngày)
**File:** `src/vela/ads/keywords.py`, `src/vela/ads/econ.py`,
`src/vela/ads/blueprint.py`, `scripts/ads_keywords.py`, `scripts/ads_blueprint.py`.

1. CSV v2: `keyword,match_type,ad_group,search_volume,top_of_page_cpc`
   (nhận alias `toppage_cpc`). Thiếu cột → `csv_header`; giá trị ≤0 → mới
   `toppage_cpc_invalid`.
2. Luật đếm: 3–8/nhóm, tổng 9–24 (thay 40–60). Nhóm mới
   `core_brand`/`product_terms`/`long_tail` + alias cũ.
3. `econ.tier_ceiling_vnd(commission_per_order, cvr_floor=0.01, max_loss=0.8)`.
4. Blueprint: `cpc_bid_vnd`, `deployable`, `withhold_reason`,
   `max_deployable_cpc_vnd`; validator **tính lại** `deployable` và từ chối nếu
   payload khai khác (`tier_deployable_mismatch`) — chống sửa tay.
5. `source` bắt đầu `fixture:` → `keyword_source_is_fixture` (exit 2).
6. Ngân sách: đổi `budget_mismatch` (phải **bằng** 450.000) thành
   `budget_above_cap` (phải **≤** trần ngày đã duyệt). Không nới trần, chỉ cho
   phép chạy nhỏ hơn — cần cho hướng A ở §9. `daily_cap_vnd` và
   `total_cap_vnd` giữ nguyên phép so bằng.

**Cổng:** nhập lại keyword set của jeans4you (đã bổ sung `toppage_cpc` thật) →
`core_brand` deployable, 2 nhóm còn lại withheld `cpc_above_ceiling`; build
thành công, `stage` chỉ tạo 1 ad group.

### R3 · Deploy asset (1 ngày)
**File:** `src/vela/ads/deploy.py`, `tests/test_ads_p3_deploy.py`.

1. `build_operations`: bỏ qua nhóm `deployable=false`; không còn nhóm nào →
   `DeployError("no_deployable_tier")`. Thêm `path1`/`path2` vào
   `responsiveSearchAd`; bid ad group = `cpc_bid_vnd`, keyword bỏ
   `cpcBidMicros` để thừa kế.
2. Sitelink: `assetOperation.create` (`sitelinkAsset{linkText,description1,description2}`,
   `finalUrls:[link]`) → `campaignAssetOperation.create` (`fieldType: SITELINK`).
   Callout: `calloutAsset{calloutText}` → cùng cách.
3. `read_snapshot`: thêm `ad_group_ad.ad.path1`, `path2`, `ad_strength`;
   truy vấn `campaign_asset` cho SITELINK/CALLOUT.
4. `compare_snapshot`: so path, sitelink, callout, bid từng nhóm; chỉ so asset
   khi `schema_version == 2` để bản ghi V01 đang sống vẫn đọc được.
5. Ghi `ad_strength` vào `campaign_state` (cột mới) để lịch sử thấy điểm tăng.

**Cổng:** `validate --commit` qua với ≥50 op; stage PAUSED → read-back **0 sai
lệch**; chạy lại → `skipped: already_bound`; hoàn nguyên: campaign V02 pause,
V01 giữ nguyên.

### R4 · Chạy thật (0,5 ngày)
1. Brand 1: `jeans4you` — đủ dữ liệu, deploy thật.
2. Brand 2: một brand `open` chưa có link, chỉ sinh copy offline từ
   `shopify_store_id` để chứng minh tầng page-facts chạy trên domain thứ hai
   (hiện chỉ **1** offer có link trong toàn bộ database, nên không deploy được
   brand 2 — ghi rõ lý do thay vì bịa link).
3. `--audit` cả hai, lưu output vào `.local/incidents/ads/` theo quy ước hiện có.

### R5 · Đo và quyết (sau 72 giờ)
`ads_metrics.py collect` → `ads_reconcile.py run` → `ads_decide.py evaluate`. Ngưỡng:
impression > 0 trong 24h (nếu vẫn 0 → bid sai, không phải copy sai);
CTR < 1,5% → sửa headline; CVR dưới hoà vốn sau ≥100 click → pause nhóm đó.

---

## 6. Những gì cố ý KHÔNG làm

| Không làm | Vì sao |
|---|---|
| Thay API bằng CSV Editor | Mất `validate_only`, intent key, read-back, binding theo version. Mentor tự thừa nhận BatchJob không atomic. |
| `?dt_id=` vào Final URL | Link Collabs đã là định danh; chèn thêm tham số có thể mất hoa hồng. Vela gắn cost↔offer bằng `campaign_bindings`, chính xác hơn khớp tên. |
| Ép tên cột Editor | Không tồn tại trong đường API. Chỉ cần nếu sau này xuất CSV dự phòng. |
| 2 RSA/nhóm | 2 ad yếu chia nhau impression; mentor dùng 1 RSA 15 ô. Giữ khả năng `rsas[]` để sau này A/B, nhưng mặc định 1. |
| 15 ô cứng mỗi lần | Thiếu dữ liệu thì ít ô hơn, miễn ≥3; đừng nhồi câu rác cho đủ 15. |
| Ảnh (`Image`) và asset động | Cần host ảnh và qua duyệt; chấp nhận Ad Strength GOOD thay vì EXCELLENT ở lứa 1. |
| Trả về CSV để "review" | Blueprint JSON + `--audit` đã đọc được; thêm một định dạng nữa là thêm chỗ lệch. |

---

## 7. Ma trận test (20 case mới)

`tests/test_ads_p2_creative.py` (thay 7 case cũ):

| Test | Luật |
|---|---|
| `test_headline_truncated_at_word_boundary` | ≤30, không cắt giữa từ |
| `test_exact_duplicate_dropped_but_variant_kept` | M6: "dave's" ≠ "daves" |
| `test_similar_sentence_dropped_above_point_six` | M6: Jaccard >0,6 loại |
| `test_keyword_headlines_capped_at_six` | M6 |
| `test_keyword_headlines_sorted_by_volume_not_bid` | M6 |
| `test_fifteen_slots_filled_without_blanks` | M10 |
| `test_four_descriptions_within_ninety` | M7 |
| `test_paths_shop_and_brand_alnum` | M7 |
| `test_six_sitelinks_and_four_callouts` | M8 |
| `test_banned_claims_never_appear_in_any_asset` | M9 |
| `test_ai_raises_falls_back_without_crash` | M5 |
| `test_cache_hit_makes_zero_http_calls` | M5 |
| `test_offline_provider_needs_no_key` | M5 |
| `test_groups_get_different_copy` | hồi quy lỗi 2 mẫu × 3 nhóm |

`tests/test_ads_p2_keywords.py` + `test_ads_p2_blueprint.py`:

| Test | Luật |
|---|---|
| `test_keyword_csv_requires_toppage_cpc` | O2 |
| `test_fixture_source_refused` | O2 |
| `test_tier_withheld_when_cpc_above_ceiling` | O1 |
| `test_deployable_flag_cannot_be_tampered` | O1 |
| `test_stage_refuses_when_no_tier_deployable` | O1 |
| `test_assets_and_paths_read_back` | O3 |

---

## 8. Rủi ro

| Rủi ro | Xử lý |
|---|---|
| `ad_strength` không có trong v26 | Hạ xuống đếm asset, ghi `ad_strength_source="derived"` |
| `/products.json` bị tắt | Rơi xuống JSON-LD, rồi heading, rồi keyword — 3 tầng |
| AI sinh câu vi phạm | Luật cấm chạy **sau** AI, không tin output model |
| Sitelink bị từ chối duyệt | 6 text trung tính, cùng đích; bị từ chối thì bỏ asset, campaign vẫn chạy |
| Đổi schema làm hỏng V01 | Nhánh theo `schema_version`; V01 giữ nguyên payload |

---

## 9. Việc Anh phải quyết

Số liệu: 178.500 VND/đơn hoa hồng (AOV ước tính). Để hoà vốn ở CVR 1%, CPC
phải ≤ 1.785 VND (~7 cent Mỹ) — thị trường US Search cho từ khoá thời trang
chung không có mức đó. Ba hướng:

| | Hướng | Hệ quả | Việc cho engine |
|---|---|---|---|
| A | **Chỉ chạy bậc brand**, ngân sách 50.000 VND/ngày, bid 500–1.428 VND | Chạy được, có lãi nếu brand có tìm kiếm; bảo vệ link khỏi đối thủ bid tên brand | R1–R3 đủ; 50.000 nằm dưới trần 1.000.000 nên không cần approve mới |
| B | **Nâng trần bid** cho bậc generic (2.000–5.000 VND) và chấp nhận lỗ có kiểm soát để lấy dữ liệu | 20 triệu / 3.000 VND = ~6.700 click, đủ mẫu; nhưng ROAS ~0,1 | Cần approve mới với `bid_cap_native` cao hơn |
| C | **Dừng Search US**, chờ offer có hoa hồng ≥ 500.000 VND/đơn | Không đốt tiền vào cấu trúc không thể có lãi | R1–R3 vẫn làm, chưa deploy |

Đề xuất: **A**. Nó dùng đúng ngân sách đã duyệt, không cần approve mới, và trả
lời được câu hỏi hẹp nhưng thật: *engine mới có mua được click đúng giá không?*
Nếu A cho impression > 0 và CVR ≥ 3%, đó là bằng chứng để mở B.
