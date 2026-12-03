# Vela · Luồng tự động apply brand

Cập nhật 30/11/2026. Thiết kế và runtime của nhánh “creator → brand application → duyệt → link”. API chi tiết ở [collabs-api.md](collabs-api.md); giọng văn và kiểm tra câu trả lời ở [apply-style.md](apply-style.md); trạng thái hiện hành ở [status.md](status.md).

## 0. Cập nhật 01/12/2026

| Mốc | Giá trị |
|---|---|
| Creator đã sync | **29** |
| Application | **290**: 3 approved, 286 submitted, 1 declined |
| Partnership / link | **275** record; **1 affiliate link** |
| Quota tuần | **0** cho 29 account; quota trượt khoảng **07/12** |
| Việc tiếp | 11 account chưa có IG (`0020`, `0031`–`0040`) → sau khi mua token, sync creator và nộp 10 app/account (110 app) để đạt 400 |

AP không cần browser khi đã có session; mint session tuần tự trước để tránh `ProxyCheckFailed`. AI chỉ dùng cho câu free-text theo brand.

## 1. Mục tiêu và ràng buộc thật

Mục tiêu: mỗi tài khoản Collabs rà form của brand trong catalog, soạn câu trả lời có dữ kiện, nộp application, ghi trạng thái, và khi brand duyệt thì lấy affiliate link để chuyển sang nhánh Ads.

Bốn ràng buộc định hình thiết kế:

| Ràng buộc | Bằng chứng | Hệ quả |
|---|---|---|
| **10 application/tuần/tài khoản** | Help center “weekly application limit”, API `submittedApplicationsLimit: 10` | Mỗi account nộp tối đa 10 brand/tuần; sau 7 ngày quota trượt về và nộp tiếp. Kế hoạch 50 account mới/ngày → khoảng **500 application/ngày** khi pool account đủ lớn |
| **Một brand chỉ một account nộp** | Yêu cầu vận hành 30/11; `brands.applied_creator` | Account đầu tiên nộp sẽ chiếm brand; mọi account khác bỏ qua. Brand đã được duyệt bỏ qua vĩnh viễn. Hết danh sách mới xoay vòng |
| **Creator signup đóng; tài khoản hiện tại vẫn apply được** | `/collabs` báo “Nothing to see here” trước khi apply; `discoveryWaitlistStatus: REJECTED`; 5/5 brand survey trả form thật | Apply đi qua link application của brand, không qua Discover. Chỉ cần Collabs account + IG đã nối |
| **Không có API công khai; điều khoản cấm robot/vượt giới hạn** | [Collabs Terms](https://collabs.shopify.com/terms), [vela-design.md](vela-design.md) | Chạy tuần tự trong mỗi account, có gap ngẫu nhiên, tôn trọng quota; không dùng để vượt waitlist. Đây là ranh giới vận hành, không phải tư vấn pháp lý |

Với **29 account đã sync (01/12/2026)**, trần tuần là **290 application** và hiện đã nộp đủ: **3 approved, 286 submitted, 1 declined**. Con số **19 account / 190 application** là mốc 30/11; tăng thêm 10 creator `0021`–`0030` sau khi nối IG. Khi đủ 40 account, trần là **400 application/tuần**; runner chạy song song theo account (mặc định 3 worker, tối đa 6) và mỗi account tự lấp đầy 10 lượt.

## 2. Bảng bước

| # | Bước | Tool | Đầu vào | Đầu ra / checkpoint | AI? |
|---|---|---|---|---|---|
| 0 | Đồng bộ tài khoản | `vela sync-creators` (hoặc `ap_run` tự gọi) | identity DB + `final_identity_list.csv` | `creators` có identity, handle, persona | Không |
| 1 | Chuẩn bị catalog | `import_brand_workbook.py --full` → `vela enrich-catalog` → `vela policy-scan` | `resources/brand.xlsx` | 18.992 brand đủ metadata + policy | Không |
| 2 | Giữ phiên | `ap_keepalive.py --due` | cookie cache + profile | `session_keepalive`, cookie trượt hạn 24h | Không |
| 3 | Kiểm phiên | `ap_session.py`, `ap_api.py` | profile GPM | cookie cache, quota API, profile | Không |
| 4 | Khảo sát form | `ap_survey.py` | brand pool | `brands.survey_json`, câu hỏi thật, `survey_state` | Không |
| 5 | Soạn đáp án | `ap_draft.py` | survey + persona | `apply_answers` (brand, persona) | **Có**, chỉ free text |
| 5b | Chuẩn hoá profile một lần | `ap_profile.py` | creator + IG handle + CSV facts | `creator_profiles.state=ready`, evidence profile | Không |
| 6 | Nộp | `ap_apply.py --commit` | survey + answers + brand claim | `applications.state=submitted`, `brands.applied_creator`, partnership id, evidence | Không |
| 7 | Đồng bộ kết quả | `ap_sync.py` | API partnerships | `partnerships` (status, link, code, terms), `affiliateLink` | Không |
| 8 | Chạy cả lô | `ap_run.py --commit` | account due | survey → draft → apply → sync, song song theo account | Không (AI trong bước 5) |
| 9 | Báo cáo | `ap_dashboard.py` / `--serve` | SQLite | `reports/dashboard.html` hoặc live 127.0.0.1 | Không |
| 10 | Xử lý sự cố | Agent đọc incident/evidence | `.local/incidents/ap/<id>.json` | sửa tool hoặc dừng | **Có** |

Mỗi tool có CLI riêng, exit code riêng, chạy lại chỉ tiếp tục từ checkpoint. Không có bước nào phụ thuộc agent còn nhớ ngữ cảnh.

### Thứ tự chuẩn: profile trước, application sau

Sau khi Instagram connected, `chain_run.py` chạy `sync-creators` → mint session → `ap_profile.py` → `ap_run.py`. Profile được chuẩn hoá **trước** application đầu tiên vì `CreatorProfileMutation` không phụ thuộc vào việc đã nộp brand nào; menu trái của web chỉ hiện sau application đầu tiên nhưng đó là giới hạn giao diện, không phải API. Chỉ khi profile đã `ready` (hoặc đã bỏ qua hợp lệ) thì runner mới nộp 10 application/tuần.

`ap_profile.py` chỉ điền trường còn trống, không ghi đè giá trị người dùng đã đặt:

| Trường | Nguồn |
|---|---|
| `displayName` | Instagram handle của identity |
| `about` | 1–2 câu theo content category (Beauty/Fashion/Food/Technology/Home), không nêu số liệu audience |
| `contactEmail` | alias email đã xác thực |
| `birthday` | `date_of_birth` trong `final_identity_list.csv` |
| `gender` | `PREFER_NOT_TO_SAY` |
| `location.country` | country code từ CSV (US) |
| `profileVisibility` | `true` |

Kết quả được đọc lại bằng `CreatorProfileQuery`; nếu trường đã gửi không xuất hiện, state là `failed` và incident có `reason=profile_unverified`. Mỗi identity có một dòng `creator_profiles`; chạy lại khi `ready` là no-op. Dùng `--force` chỉ khi cần kiểm tra lại sau khi đổi dữ liệu nguồn.

## 3. Dữ liệu (schema 8)

`vela.sqlite3` giữ toàn bộ nhánh apply để dashboard join một chỗ. `vela-identities.sqlite3` vẫn giữ identity, GPM profile và checkpoint IG/onboarding.

| Bảng / cột | Nội dung |
|---|---|
| `brands` + metadata | `agency_gid`, `agency_id`, `store_id`, `shopify_store_id`, `category_filter`, `product_category`, `categories_all`, `name_status`, `source_rows`, conflict flags |
| `brands` policy | `policy_status` (`allowed`/`restricted`/`prohibited`/`unknown`), `policy_reason`, `policy_checked_at` |
| `brands` survey | `survey_state` (`none`/`surveyed`/`closed`/`invalid`/`mismatch`), `survey_reason`, `survey_attempts`, `survey_questions`, `survey_json`, `survey_at/by` |
| `brands` slot | `applied_creator`/`applied_at` (brand đã có account nộp), `approved_creator`/`approved_at` (đã duyệt), `claim_creator`/`claim_at` (khóa 90 phút khi một worker đang nộp), `recycle_count`/`recycled_at` |
| `creators` | `identity_id`, alias, handle, profile, persona, tên, ngày sinh, country, content/product categories, IG stage |
| `applications` | `state`, `link`, `submitted_at`, `updated_at`, `origin`, `partnership_id`, `provider_status`, evidence, **`cohort_week`** |
| `apply_answers` | cache `(brand_id, persona_key)` + model + token usage |
| `partnerships` | `id`, creator, brand, status/state, applied_on, **affiliate_code**, **affiliate_link**, commission/discount rules, currency, holding period, raw JSON |
| `brand_recycles` | dấu vết mỗi lần mở lại brand: brand, creator cũ, lý do, cohort, thời điểm |
| `apply_quota` | snapshot `limit`/`used` từ API |
| `creator_profiles` | checkpoint profile một lần: `state` (`none`/`ready`/`failed`), `display_name`, `about`, `changed_fields`, payload API, `user_errors`, evidence, `attempts` |
| `session_keepalive` | `last_ok_at`, `last_checked_at`, `next_due_at`, `last_error`, `refreshes` |
| `apply_attempts` | log từng hành động survey/draft/apply/sync với outcome, reason, ms |

Quan hệ: `identity_id ↔ creator_id` nằm ở `creators.identity_id`; `applications` khóa theo `(creator_id, brand_id)`; brand-level slot nằm ở `brands.applied_creator` / `approved_creator`; link dùng cho Ads nằm ở `partnerships.affiliate_link` và được xuất bằng `vela links`.

`ap_sync` coi `JOINED` + `partnershipState=ACTIVE` là **approved** (không chỉ `APPROVED`), gọi thêm `PartnershipProfile` để lấy `affiliateCode`/`affiliateLink`. Có brand approved nhưng chưa cấp link (ví dụ Zero Waste MVMT); link thiếu scheme được chuẩn hóa thành `https://...` trước khi lưu.

## 4. Catalog: kiểm tra file gốc và bản nhập

`resources/brand.xlsx`, sheet 1, có 26 cột nhưng chỉ 9 cột có header và dữ liệu: `AgentId`, `StoreName`, `GID`, `GID_Base64`, `CollabsApplicationLink`, `StoreId`, `ShopifyStoreId`, `CategoryFilter`, `ProductCategory`.

| Số đo | Giá trị |
|---|---|
| Dòng dữ liệu | 45.082 |
| Dòng rỗng | 1.000 |
| Dòng có URL HTTPS hợp lệ | 44.081 |
| Dòng không có URL | 1.001 (1 dòng là **header tiếng Việt lặp giữa sheet** `Trạng thái / Link đăng ký`, 1.000 dòng trống) |
| URL duy nhất | 18.992 |
| Dòng trùng URL | 25.089 |
| Dòng chỉ có URL, không metadata | 22.036 |
| Brand không có metadata | 2 (`Collabs Agency 179174`, `Collabs Agency 69925`) |
| Brand có >1 cặp category | 3.050 |
| Tên phải khôi phục qua GID | 13 |
| Dòng URL lệch GID | 17 (16 brand) |
| Tên xung đột sau khi ghép GID | 0 |

**Bản nhập cũ chỉ đủ URL:** `brands` chỉ có `name`, `application_url`, `external_id`. Thiếu GID, store id, category, độ tin cậy tên. Bản `--full` bổ sung toàn bộ cột trên và giữ nguyên `external_id` hash theo URL để không phá dữ liệu cũ.

Quy tắc ghép: identity lấy từ `GID`/`GID_Base64`/`AgentId` khi ba trường khớp; tên và category lấy theo **GID của URL**, không theo ô URL của dòng. Nhờ vậy 17 dòng lệch URL không gán nhầm category. Xung đột category chọn cặp xuất hiện nhiều nhất và lưu tất cả cặp trong `categories_all`; policy chấm theo worst-case.

## 5. Lọc theo chính sách Google Ads

Nguồn: policy overview, dangerous products, inappropriate/sexual content, counterfeit, dishonest behavior, alcohol, gambling, healthcare, financial. Chi tiết và link ở [policy.py](../src/vela/policy.py); bảng dưới là quy tắc đang chạy.

| Nhóm | Xử lý | Ghi chú |
|---|---|---|
| `TOBACCO_AND_VAPE`, `MATURE` | **prohibited** | Không có đường quảng cáo; brand bị loại khỏi catalog apply |
| Tên chứa vape/nicotine/tobacco, sex toy/porn, firearm/ammo, cannabis/THC/kratom, replica/knockoff | **prohibited** | Tên thắng category |
| `HEALTH_AND_WELLNESS` | **restricted** | Supplement/medical claims cần review; **không vào pool apply** |
| Tên chứa alcohol/wine/beer, CBD/hemp, casino/betting, pharmacy/prescription/clinic/botox/filler, loan/credit/insurance/crypto, lingerie/fetish, spy/tracker/jammer, crossbow/airsoft/paintball | **restricted** | Không vào pool apply cho tới khi có chính sách Ads rõ |
| Các ngành còn lại | **allowed** | Clothing, home, food, sports, beauty, electronics, baby, pet, auto, DIY, garden, photo, music |
| Không có category | **unknown** | Giữ ngoài pool apply |

Kết quả trên 18.992 brand: **16.272 allowed, 2.539 restricted, 179 prohibited, 2 unknown**. **Pool apply = allowed = 16.272**; restricted chỉ hiện trong dashboard để review, không được chọn tự động. Khi cần thử một brand restricted, dùng `ap_apply --allow-restricted` hoặc `ap_survey --include-restricted` một cách có chủ đích.

Lưu ý: đây là bộ lọc theo **ngành sản phẩm của brand**. Nó không thay cho kiểm tra offer (quyền paid search/brand bidding/direct link) và không thay cho việc Google đánh giá landing page/domain. Khi làm module Ads, mỗi offer vẫn phải qua `brands.paid_media` + kiểm tra destination.

### Brand lỗi form / link chết

Trong lúc survey, một brand có thể không còn nhận application hoặc link trong workbook bị sai. Vela đánh dấu terminal để không bao giờ tự nộp lại:

| Trạng thái | Khi nào | Xử lý |
|---|---|---|
| `closed` | `ApplicationQuery` trả `UNAUTHORIZED` (brand đóng/không mở cho account này) hoặc không có `brandSurvey` | Bỏ qua vĩnh viễn trong pool tự động |
| `invalid` | URL/GID không hợp lệ hoặc thiếu `agency_gid` | Bỏ qua vĩnh viễn |
| `mismatch` | Store ID API khác catalog **và** tên brand không có token chung (workbook có store id dạng làm tròn nên chỉ dùng khi cả hai dấu hiệu cùng sai) | Bỏ qua vĩnh viễn; đây là dấu hiệu link trỏ nhầm brand |
| `dead` | Link chết/404 được xác nhận khi kiểm tra thủ công | Bỏ qua vĩnh viễn |

`survey_attempts` tăng mỗi lần kiểm tra và `survey_reason` giữ lý do. Ba trạng thái terminal bị loại khỏi `candidate_rows`, nên account khác cũng không thử lại. Nếu sau này brand mở lại hoặc link được sửa, dùng:

```powershell
python scripts/ap_survey.py --identity 2 --brand "Tên brand" --reset
```

`--reset` xóa marker rồi survey lại; nếu vẫn lỗi, brand quay lại trạng thái terminal. Vì `closed` có thể do account-specific, đây là mức bảo thủ có chủ ý: thà bỏ một brand còn hơn gửi nhầm hoặc lặp lại.

## 6. Quota, chọn brand và xoay vòng

- API trả `submittedApplications`/`submittedApplicationsLimit`; Vela lưu vào `apply_quota` mỗi lần sync.
- Local đếm `applications.submitted_at` trong 7 ngày. `remaining = limit − max(local_7d, api_used)`.
- `ap_run` tính lại mỗi lần chạy; sau 7 ngày các application cũ trượt khỏi cửa sổ nên account tự có 10 lượt mới. Không cần reset tay.
- Chọn brand: policy `allowed`, chưa có `approved_creator`, chưa có `applied_creator`, không bị claim còn hiệu lực, chưa có application của chính account, `survey_state` không thuộc nhóm terminal (`closed`/`invalid`/`mismatch`/`dead`).
- **Một brand một account:** account nộp thành công sẽ được ghi `brands.applied_creator`; mọi account khác bỏ qua brand đó. Brand đã duyệt (`approved_creator`) bỏ qua vĩnh viễn.
- Khi một worker bắt đầu nộp, nó `claim_brand` (khóa 90 phút). Worker khác thấy claim sẽ bỏ qua; claim hết hạn tự mở lại nếu worker chết.
- Điểm ưu tiên: khớp persona (content/product category) +3; brand đã survey +1 khi apply, −2 khi survey; hòa thì hash `(creator, brand, tuần)` để luân phiên.
- Hết danh sách: khi `candidate_rows` rỗng, runner trả `no_candidates`; lúc đó mới cân nhắc recycle brand `declined`/`pending` (xem dưới) và xóa cache đáp án bằng `applystore.clear_answers` để soạn lại.

### Cohort tuần và recycle

- **Quota** là cửa sổ 7 ngày của **từng account**. Sau 7 ngày, application cũ trượt khỏi cửa sổ nên account có 10 lượt mới. Application đó **không biến mất** khỏi brand; brand vẫn giữ application và trạng thái chờ duyệt.
- **Brand slot** là chính sách của Vela, không phải giới hạn của Collabs. Về mặt kỹ thuật, một account khác có quota riêng và có thể nộp cùng brand; Vela chủ động chặn bằng `brands.applied_creator` để lần đầu phủ nhiều brand nhất.
- `applications.cohort_week` ghi tuần gửi (`YYYY-Www`, `%W` UTC) để đo hiệu quả theo tuần và làm mốc recycle. Dashboard có bảng “Theo tuần”.
- Khi pool cạn hoặc đến lịch, chạy `ap_recycle.py`: brand `declined` quá `--declined-after-days` (mặc định 7) được mở slot; brand còn `submitted` mở khi quá `--pending-after-days` (mặc định 14; đặt 0 để không đụng). Brand `approved` **không bao giờ** recycle.
- Recycle xóa `applied_creator/claim`, tăng `recycle_count`, ghi `brand_recycles`, xóa `apply_answers` và đưa survey về `none` để lần sau đọc form mới. Account khác có thể nộp lại; application cũ vẫn nằm trong lịch sử.
- `ap_run --recycle` gọi recycle trước khi chọn brand. Với nhịp 50 account mới/ngày, tuần 1 khoảng 500 application/ngày, tuần 2 1.000/ngày, tuần 3 1.500/ngày; 16.272 brand cạn trong khoảng **18 ngày** lý thuyết. Recycle 7/14 ngày giữ dòng brand quay vòng mà không đụng brand đã duyệt.

## 7. AI, cache và chi phí

- Rule layer xử lý câu hỏi boilerplate (mua trước chưa, niche, nghe từ đâu, cách promote, đồng ý điều khoản) — xem [apply-style.md](apply-style.md).
- Model chỉ nhận câu hỏi free text còn lại + mô tả brand + persona. `deepseek-chat`, thinking tắt, JSON mode.
- Cache theo `(brand_id, persona_key)`. Vì một brand chỉ được một account nộp, cache không tạo ra việc nhiều account gửi cùng một đoạn văn cho cùng brand. Nếu sau này recycle một brand, xóa cache của brand đó để lần nộp sau được soạn mới.
- **Facts cá nhân**: các câu hỏi lặp lại (height, pant/shirt/dress/shoe size, comfort camera, parent of teen, follower range, engagement ratio, country, email/phone/address) được trả lời từ `creators.facts_json` với mặc định deterministic theo identity. Có thể override bằng JSON khi cần; không dùng số liệu audience bịa ngoài range mặc định.
- Mỗi application thường 0–1 lần gọi model, đầu ra dưới 1.000 token. Ở mức 500 application/ngày, chi phí model vẫn rất nhỏ so với proxy; nút thắt là số account, phiên và quota.
- Khi không có key, `--provider offline` chỉ trả lời bằng rule; câu bắt buộc cần AI sẽ dừng ở `needs_human` và không submit.

## 8. Lệnh chạy

```powershell
# Chuẩn bị catalog (một lần, lặp lại an toàn)
python scripts/import_brand_workbook.py resources/brand.xlsx --full --output .local/brand_catalog_full.csv
$env:PYTHONPATH='src'
python -m vela init
python -m vela enrich-catalog .local/brand_catalog_full.csv
python -m vela policy-scan
python -m vela sync-creators

# Giữ phiên: chạy mỗi 3 giờ bằng Task Scheduler. Một ping là request HTTP qua
# proxy của profile, KHÔNG mở browser, nên phủ cả 100 account gần như miễn phí.
python scripts/ap_keepalive.py --due --interval-hours 6 --workers 2 --json

# Kiểm toàn dải trước khi tin phiên còn sống (chỉ HTTP; 100 account ~80s)
python scripts/ap_keepalive.py --audit --workers 4 --json

# Mở browser CHỈ khi đã biết chắc cookie chết, và có trần mỗi lượt
python scripts/ap_keepalive.py --identities 11,55 --refresh --max-refresh 5 --json

# Kiểm phiên một tài khoản (mở browser một lần nếu chưa có cookie)
python scripts/ap_session.py --identity 2 --json

# Khảo sát form (chỉ allowed; thêm --include-restricted nếu muốn review)
python scripts/ap_survey.py --identity 2 --limit 10 --json

# Soạn đáp án (không nộp)
python scripts/ap_draft.py --identity 2 --brand "Ambered Ember" --json

# Profile một lần: plan trước, rồi commit. Chạy được trước application đầu tiên.
python scripts/ap_profile.py --identities 31-50 --json
python scripts/ap_profile.py --identities 31-50 --commit --json

# Xem kế hoạch nộp, không gửi
python scripts/ap_apply.py --identity 2 --brand "Sing That Sh*t" --json

# Nộp thật một brand
python scripts/ap_apply.py --identity 2 --brand "Sing That Sh*t" --commit

# Đồng bộ duyệt + link vào bảng partnerships
python scripts/ap_sync.py --identities 2-5 --json

# Chạy song song nhiều account, mỗi account lấp đầy quota tuần
python scripts/ap_run.py --all --commit --workers 3 --max-applications 500 --json

# Mở lại brand đã từ chối/pending sau cooldown (mặc định 7/14 ngày), không đụng brand approved
python scripts/ap_recycle.py --declined-after-days 7 --pending-after-days 14 --dry-run --json
python scripts/ap_recycle.py --declined-after-days 7 --pending-after-days 14 --json
python scripts/ap_run.py --all --commit --workers 3 --recycle --json

# Xuất link cho Ads
python -m vela links

# Dashboard tĩnh hoặc live
python scripts/ap_dashboard.py --open
python scripts/ap_dashboard.py --serve --port 8788
```

`chain_run.py` tự chạy `sync-creators` → mint session → `ap_profile` → `ap_run`; không cần gọi tay hai lệnh profile/apply khi chạy cả chuỗi. `ap_profile` trả `0` khi mọi identity `ready`/`already`/`skipped`, `2` khi có identity bị chặn (`profile_failed`, `profile_unverified`, `auth_expired`, `gpm_unavailable`), `1` lỗi cấu hình.

Exit code `ap_run`: `0` thành công; `2` có incident/identity dừng (đọc `.local/incidents/ap/<id>.json`); `1` lỗi cấu hình/chương trình. API lỗi theo brand được ghi vào `apply_attempts` và summary, không làm dừng cả tài khoản.

Tham số an toàn của `ap_run`: `--workers` (mặc định 3, tối đa 6), `--min-gap` (mặc định 20 giây, jitter 0.5–1.5×), `--max-applications` (trần toàn cục), `--max-apply` (trần mỗi account, mặc định 10), `--due-hours` (bỏ qua account vừa chạy), `--stop-on-error`.

**Bảo vệ phiên khi Shopify revoke toàn hệ thống.** Shopify có thể huỷ toàn bộ phiên đăng nhập bất kỳ lúc nào; lúc đó 100 cookie cùng chết và cách xử lý ngây thơ là mở 100 browser để đăng nhập lại — đúng khoản proxy đắt nhất của hệ thống. Ba lớp chặn điều đó:

| Lớp | Cờ | Hành vi |
|---|---|---|
| Ping rẻ | `ap_keepalive --due` | Một request GraphQL qua proxy của profile, **không mở browser**; 100 account ~150s |
| Kiểm trước khi chạy | `ap_run --preflight` (tự bật với `--all --commit`) | Probe HTTP toàn dải trước khi mở profile; quá `--preflight-max-dead` (mặc định 5) thì **dừng, không mở browser nào**, exit 2 |
| Cầu dao | `ap_run --max-auth-failures 3` | 3 account liên tiếp `auth_expired` → ngừng nhận account mới, ghi `stopped:auth_circuit` |

`probe` chỉ gọi **dead** khi API trả `AuthError`. Lỗi proxy transient được retry và báo **unknown**, vì đo thật cho thấy 8–13% request đầu tiên fail qua proxy dù phiên còn sống; coi đó là dead sẽ huỷ oan một lượt chạy tốt. Sweep của Task Scheduler **không** refresh: mở browser là hành động có chủ ý, chạy tay với `--refresh --max-refresh N`.

## 9. Debug từng bước

| Việc | Lệnh / file |
|---|---|
| Trạng thái mọi tài khoản | `python scripts/ap_status.py` |
| Kiểm API + form một brand | `python scripts/ap_api.py --identity 2 --brand "..."` |
| Xem câu hỏi đã cache | `sqlite3 .local/vela.sqlite3 "select survey_json from brands where id='...'"` |
| Xem brand bị đánh dấu lỗi | `sqlite3 ... "select name,survey_state,survey_reason,survey_attempts from brands where survey_state in ('closed','invalid','mismatch','dead')"` |
| Reset một brand lỗi để kiểm tra lại | `python scripts/ap_survey.py --identity 2 --brand "Tên brand" --reset` |
| Xem đáp án đã cache | `sqlite3 ... "select answers_json from apply_answers where brand_id='...'"` |
| Xem phiên/keepalive | `sqlite3 ... "select * from session_keepalive"`; cookie cache `.local/collabs-sessions.json` |
| Xem partnership/link | `python -m vela links`; bảng `partnerships` |
| Log chạy | `.local/logs/ap/run-*.jsonl` |
| Evidence nộp | `.local/evidence/ap/<id>/*-apply-<brand>.json` |
| Sự cố | `.local/incidents/ap/<id>.json` |

## 10. Dashboard

`scripts/ap_dashboard.py` sinh một file HTML tự chứa (không CDN) và một JSON:

- 8 thẻ số: tổng brand, pool apply (allowed), restricted, prohibited, đã survey, application đã gửi, đã duyệt, có link. Mỗi thẻ bấm mở danh sách brand.
- Bảng tài khoản: IG stage, persona, quota tuần, số gửi, số duyệt, số link, incident. Bấm một dòng mở danh sách brand đã gửi và đã duyệt.
- Bảng hoạt động gần nhất, phân bố ngành hàng và bảng **theo tuần** (cohort application, approved, declined).

**Số liệu thực tế tại một thời điểm:** file HTML là ảnh chụp tại `generated_at`. Để xem live, chạy `python scripts/ap_dashboard.py --serve --port 8788`: server chỉ bind `127.0.0.1`, đọc SQLite mỗi request và trang tự reload 45 giây; có thêm `/api/summary.json` và `/api/dashboard.json` cho tool khác. Không mở server này ra ngoài loopback.

## 11. So với bản đồ hệ thống

| Điểm trong [bản đồ](vela-system-map.md) | Trước phiên này | Sau phiên này |
|---|---|---|
| Catalog | 18.992 URL, thiếu category/GID | Đủ metadata + policy; pool allowed 16.272 |
| Chọn brand | `vela brands` tìm text | Lọc policy + persona + quota + brand slot + claim |
| Xem form | Người vận hành mở UI | `ap_survey.py` đọc câu hỏi thật qua API |
| Soạn nháp | `draft_application.py` thủ công | `ap_draft.py` rule + model, cache theo brand/persona |
| Nộp hồ sơ | Không có tích hợp | `ap_apply.py` nộp qua API, plan/commit, claim, reconcile |
| Theo dõi duyệt/link | CLI ghi tay | `ap_sync.py` + bảng `partnerships`, `vela links` |
| Phiên | Mở browser mỗi lần | `ap_keepalive` ping 6h bằng HTTP (không browser), `--audit` kiểm toàn dải, refresh có trần `--max-refresh`; `ap_run` có preflight + circuit breaker |
| Báo cáo | CLI `report` | Dashboard tĩnh + live `--serve` |
| AI | Có mặt khi chạy form | Chỉ free text; lỗi → `needs_human` |

## 12. Việc còn mở

1. **3 approved / 1 link (01/12):** Zero Waste MVMT (`0001`) và Cross & Crown (`0023`) approved nhưng chưa có link; Jeans4you (`0015`) có link. Partnership `10552292` (Ambered Ember) vẫn PENDING; chạy `ap_sync` định kỳ để lấy `affiliate_link`. Mốc 30/11 là 2 approved/1 link.
2. **Mở rộng 50 account/ngày:** hiện 29 creator / 290 application; 11 ID (`0020`, `0031`–`0040`) chờ token Clonefbig. Sau khi nạp, chạy `chain_run` cho 11 ID, rồi `ap_keepalive --due`/`ap_run --all` theo lịch. Đo thời gian mint phiên và lỗi proxy.
3. **Xoay vòng sau khi hết danh sách:** `ap_recycle.py` mở brand `declined` sau 7 ngày và `pending` sau 14 ngày (mặc định); brand `closed`/`invalid`/`mismatch` không được recycle tự động. Chưa có lịch tự động; theo dõi tỷ lệ phản hồi để chỉnh cooldown.
4. **Gender enum**: chỉ gửi khi brand yêu cầu; nếu API trả `userErrors`, sửa một lần trong `draft.creator_profile_payload`.
5. **Harvest/payout + Ads** ở phiên sau; `PartnershipsAnalyticsQuery`, `Payouts` đã có trong inventory.
6. **Điều khoản**: pipeline dùng API nội bộ của app. Trước khi tăng quy mô, cần xác nhận lại với Shopify/hỗ trợ và giữ tải trọng như người dùng thật.


