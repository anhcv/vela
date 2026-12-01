# Báo cáo tổng hợp hệ thống · 30/11/2026

> Báo cáo kế tiếp (01/12/2026): [2026-12-01-system-status](2026-12-01-system-status.md). Báo cáo này giữ nguyên làm mốc lịch sử 30/11.

Báo cáo này gộp ba luồng đang chạy của Vela: tạo tài khoản Collabs, nối Instagram, và apply brand tự động. Số liệu lấy từ SQLite local, API Collabs và lần chạy thật ngày 30/11. Tài liệu kỹ thuật tương ứng: [Shopify runtime](../shopify-runtime.md), [Instagram runtime](../automation-runtime.md), [Apply brand](../brand-apply.md), [API Collabs](../collabs-api.md), [bộ luật viết](../apply-style.md).

> **Cập nhật 21:36 30/11 (đã chạy hết quota):** **190 application**: **2 approved**, 187 submitted, 1 declined; **177 partnership record**, **1 affiliate link** (`jeans4you.shop/VATHUD6740`). 19/19 account đủ 10/10, không còn quota. Survey 812 brand; 24 closed, 10 mismatch. Carabux (adult) bị đánh dấu prohibited sau khi đã nộp. Trạng thái và lệnh tiếp tục ở [handoff 190 application](../../handoffs/2026-11-30-190-applications.md).

## 1. Tóm tắt

- Catalog đã được kiểm tra và nhập lại đầy đủ: **18.992 brand**, 18.990 brand có ngành hàng. Bản cũ chỉ có tên + URL, thiếu GID/store/category.
- Lọc chính sách Google Ads: **179 prohibited** bị loại; **2.539 restricted** bị loại khỏi pool apply (chỉ để review); **pool apply = 16.272 allowed**.
- **19 tài khoản** Collabs đã đồng bộ vào sổ nghiệp vụ, có mapping `identity_id ↔ creator_id` (lô `0007`, `0009`, `0012` vừa nối IG xong).
- API creator của Collabs đã được xác minh live (ping/CSRF + GraphQL), inventory **70 operation**, trong đó 7 operation đã dùng cho apply/sync.
- **Pilot thành công:** `0002` × Ambered Ember nộp lúc 18:00 30/11, partnership `10552292`, trạng thái **PENDING**, quota còn 9/10.
- Dashboard HTML/JSON đã có; 8 thẻ số bấm được ra danh sách brand, bảng 19 tài khoản, bảng cohort tuần, danh sách đã gửi/đã duyệt/link; `--serve` cho bản live tự reload.
- **143 test local đạt**.

Ràng buộc lớn nhất: Collabs giới hạn **10 application/tuần/tài khoản**. Với 19 tài khoản hiện tại, trần tuần là **190 application**; kế hoạch 50 account mới/ngày hướng tới **~500 application/ngày** khi pool account đủ lớn. Brand slot là chính sách của Vela: một brand một account ở vòng đầu; hết pool mới recycle brand declined sau cooldown.

## 2. Hệ thống hiện tại

```mermaid
flowchart LR
    A[Identity CSV + SQLite] --> B[sp_run: Shopify + email + Collabs]
    B --> C[ig_run: token + cookie + Instagram]
    C --> D[vela sync-creators]
    D --> E[ap_survey: đọc form brand qua API]
    E --> F[ap_draft: rule + DeepSeek, cache]
    F --> G[ap_apply: nộp application]
    G --> H[ap_sync: PENDING/APPROVED + affiliate link]
    H --> I[Ads + harvest]
    E --> J[(vela.sqlite3)]
    F --> J
    G --> J
    H --> J
    J --> K[ap_dashboard: HTML/JSON]
```

Hai DB: `vela-identities.sqlite3` giữ identity, GPM, checkpoint onboarding/IG; `vela.sqlite3` giữ catalog, creator, application, link, survey, quota. Cầu nối là `creators.identity_id`.

## 3. Từng bước chạy, tool và AI

| # | Việc | Tool / lệnh | Checkpoint | AI? |
|---|---|---|---|---|
| 1 | Kiểm GPM, Gmail, proxy | `check_connections.py` | — | Không |
| 2 | Cấp profile GPM, mở signup | `sp_prepare.py` | `identity.profile_id` | Không |
| 3 | Điền alias, mở trial | `sp_trial.py` | `signup_run.stage` | Không |
| 4 | Tạo/retry Shopify account | `sp_account.py` | `signup_run.stage` | Không |
| 5 | Xác thực email | `sp_email.py` + Gmail API | `signup_run.stage=verified` | Không |
| 6 | Onboarding Collabs tới social | `sp_collabs.py` | `collabs_run.stage=waiting_social` | Không |
| 7 | Chạy cả lô onboarding | `sp_run.py` | exit 0/2 + incident | Không |
| 8 | Mua token IG | `ig_buy.py` | `instagram_run.token_purchased` | Không |
| 9 | Nhập cookie, login | `ig_import.py` | `ig_logged_in` | Không |
| 10 | Professional + OAuth + guidelines | `ig_connect.py` | `waitlist_ineligible` | Không |
| 11 | Chạy cả lô IG | `ig_run.py` | exit 0/2 + incident | Không |
| 12 | Đồng bộ creator | `vela sync-creators` | `creators` | Không |
| 13 | Nhập catalog + policy | `import_brand_workbook.py --full`, `vela enrich-catalog`, `vela policy-scan` | `brands` metadata/policy | Không |
| 14 | Kiểm phiên/quota | `ap_session.py`, `ap_api.py` | cookie cache + `apply_quota` | Không |
| 15 | Đọc form brand | `ap_survey.py` | `brands.survey_json` | Không |
| 16 | Soạn đáp án | `ap_draft.py` | `apply_answers` | **Có**, chỉ free text |
| 17 | Nộp application | `ap_apply.py --commit` | `applications.state=submitted` | Không |
| 18 | Đồng bộ duyệt/link | `ap_sync.py` | `applications.state`, `link` | Không |
| 19 | Chạy cả dải apply | `ap_run.py --commit` | exit 0/2 + incident | Không (draft bên trong) |
| 20 | Báo cáo | `ap_dashboard.py` | `reports/*.html|json` | Không |
| 21 | Xử lý sự cố | Agent đọc incident/evidence | `.local/incidents/*` | **Có** |

Nguyên tắc: việc lặp lại chạy Python; agent không nằm trong vòng lặp thành công. Mỗi tool có CLI riêng, exit code riêng, chạy lại từ checkpoint. AI chỉ dùng khi viết câu trả lời brand-specific hoặc đọc sự cố.

## 4. Ranh giới AI và chi phí

| Việc | Xử lý | Chi phí |
|---|---|---|
| Câu hỏi boilerplate (mua trước chưa, niche, nghe từ đâu, cách promote, đồng ý điều khoản) | Rule trong `ap/draft.py` | 0 |
| Câu free text theo brand | `deepseek-chat`, thinking tắt, JSON mode | 1 lần/brand/persona |
| Cache | `(brand_id, persona_key)` | Nhiều tài khoản cùng persona dùng lại |
| Kiểm tra | dash, cụm AI, emoji/link, option, số liệu, độ dài | 0 |
| Không đạt | `needs_human`, không submit | 0 |

Với 120 application/tuần và phần lớn brand chỉ có 1–3 câu free text, chi phí model ở mức vài cent/tuần. Chi phí thật nằm ở proxy, thời gian chạy và giới hạn 10/tuần, không phải token LLM.

## 5. Catalog và policy

File gốc `resources/brand.xlsx` có 45.082 dòng dữ liệu nhưng chỉ 18.992 URL duy nhất; 22.036 dòng chỉ có URL, không metadata; 1.001 dòng không có URL (1 header tiếng Việt lặp + 1.000 dòng trống); 2 brand không có metadata; 16 brand lệch GID giữa URL và cột GID.

Bản nhập cũ chỉ có `name`, `application_url`, `external_id`. Bản mới bổ sung `agency_gid`, `agency_id`, `store_id`, `shopify_store_id`, `category_filter`, `product_category`, `categories_all`, `name_status`, `source_rows`, conflict flags. ID hash theo URL được giữ nguyên nên không phá dữ liệu cũ.

Policy (Google Ads):

| Nhóm | Số brand | Cách xử lý |
|---|---:|---|
| allowed | 16.272 | Vào pool apply, đủ điều kiện xét Ads |
| restricted | 2.539 | Vào pool apply, đánh dấu review trước khi chạy Ads (health claims, alcohol, CBD, gambling, finance, lingerie, surveillance) |
| prohibited | 179 | Bị loại khỏi pool (tobacco/vape, mature, tên vũ khí/ma túy/hàng giả) |
| unknown | 2 | Giữ ngoài pool tới khi có category |

Nguồn policy: policy overview, dangerous products, inappropriate/sexual content, counterfeit, dishonest behavior, alcohol, gambling, healthcare, financial (link trong `src/vela/policy.py`). Đây là lọc theo ngành của brand; quyền paid search/brand bidding và landing page vẫn phải kiểm tra theo từng offer.

## 6. API Collabs

- Xác thực: cookie phiên trong GPM profile + `HEAD /ping` lấy `x-csrf-token` dùng một lần; token được response xoay vòng; POST `/creator/graphql`.
- Browser chỉ mở để mint/refresh phiên; toàn bộ survey/apply/sync đi HTTP, không mở page cho từng brand.
- 70 operation name phát hiện; 54 document đầy đủ trích từ bundle. 6 operation do Vela gọi thật: `UserDataQuery`, `ApplicationQuery`, `ApplicationSurveyMutation`, `ApplicationMutation`, `PartnershipsQuery`, `CreatorProfileQuery`; thêm 2 operation notification quan sát từ app.
- Roadmap API: `PartnershipProfile` (affiliate link), `PartnershipsAnalyticsQuery` (commission/visits/orders), `Payouts`/`PaidPayoutsQuery` (payout), `DiscoverBrandProfileQuery`/`BrandsQuery` (enrich brand), `CreatorProfileMutation` (chuẩn hoá hồ sơ).
- Giới hạn: 10 application/tuần/tài khoản; creator signup đang đóng nhưng tài khoản hiện tại apply qua link brand được; `discoveryWaitlistStatus=REJECTED` không chặn apply.

## 6.1 Phiên, quota và recycle

- **Phiên Collabs** sống 24 giờ và được server trượt hạn sau mỗi request authenticated. `ap_keepalive.py --due` gọi `UserDataQuery` mỗi ~6 giờ để giữ phiên; browser chỉ mở khi cookie đã chết. Đây là cách rẻ nhất để giữ 50+ account sống qua ngày.
- **Quota** là cửa sổ 7 ngày của từng account. Sau 7 ngày, application cũ trượt khỏi cửa sổ nên account có 10 lượt mới; application đó **không** biến mất khỏi brand.
- **Brand slot** là chính sách của Vela, không phải giới hạn Collabs. Vòng đầu, một brand chỉ một account nộp (`brands.applied_creator`) để phủ nhiều brand nhất. Brand đã duyệt bỏ qua vĩnh viễn.
- **Recycle**: `ap_recycle.py` mở lại brand `declined` sau 7 ngày và `pending` sau 14 ngày (mặc định); brand `approved` không bao giờ recycle. Recycle xóa answer cache và đưa survey về `none` để account khác đọc form mới.
- **Cohort tuần**: `applications.cohort_week` (`YYYY-Www`) là mốc đo và là đầu vào cho chính sách recycle. Dashboard có bảng theo tuần.
- **Tuần tự tăng tốc**: giả định 50 account mới/ngày, mỗi account 10 application/tuần. Tuần 1 có 350 account → 3.500 application/tuần (500/ngày). Sang tuần 2, 350 account cũ gửi tiếp 10 + 350 account mới → 7.000/tuần (1.000/ngày). Tuần 3 là 10.500/tuần (1.500/ngày). Cộng dồn: hết tuần 1 = 3.500; hết tuần 2 = 10.500; còn 5.783 brand → tuần 3 chạy thêm ~3,9 ngày. **Phủ hết 16.283 brand còn lại trong khoảng 18 ngày** nếu giữ nhịp 50 account/ngày và không có brand chết/bị loại. Nếu chỉ tạo 50 account/tuần thì mất khoảng 8 tuần; nếu 80% brand còn sống, rút ngắn còn khoảng 14–15 ngày.
- **Vì sao recycle 7/14**: brand declined quay lại sau 7 ngày, pending sau 14 ngày; mỗi lần recycle xóa cache đáp án nên application mới có bộ trả lời mới, không lặp văn bản. Điều này giữ pool không cạn trước khi mở rộng nguồn brand.
- **Partnership/link**: `ap_sync` lưu `partnerships` (status, affiliate code/link, commission/discount rules); `vela links` xuất danh sách sẵn sàng cho Ads.

## 7. Dashboard

`python scripts/ap_dashboard.py --open` sinh `reports/dashboard.html` (tự chứa, không CDN) + `reports/dashboard.json`.

- 8 thẻ: tổng brand, pool apply, restricted, prohibited, đã survey, application đã gửi, đã duyệt, có link. Bấm mỗi thẻ ra danh sách brand tương ứng.
- Bảng 19 tài khoản: IG stage, persona, quota tuần, số gửi, số duyệt, số link, incident. Bấm một dòng ra danh sách brand đã gửi và đã duyệt của tài khoản đó.
- Bảng **theo tuần** (`cohort_week`) để đo application/duyệt/từ chối theo cohort; bảng hoạt động gần nhất.
- Bảng hoạt động gần nhất: survey/draft/apply/sync, thời gian, outcome.
- Bảng phân bố ngành hàng; bấm ngành để lọc.

Ảnh kiểm tra: `.local/evidence/dashboard-1.png` … `dashboard-3.png`.

## 8. So với bản đồ thiết kế

| Điểm trong [bản đồ](../vela-system-map.md) | Trước 30/11 | Sau 30/11 |
|---|---|---|
| Điều phối | `sp_run`, `ig_run` | thêm `ap_run`, cùng contract exit 0/2 + incident |
| Identity ↔ creator | chưa nối | `creators.identity_id`, 19 tài khoản |
| Catalog | 18.992 URL, thiếu metadata | đủ GID/store/category/policy |
| Chọn brand | tìm text | policy + persona + quota + “chưa ai được duyệt” |
| Đọc form | người mở UI | `ap_survey` qua API, 5 form thật |
| Soạn đáp án | `draft_application` thủ công | `ap_draft` rule + model + cache |
| Nộp | không có | `ap_apply`, pilot PENDING `10552292` |
| Duyệt/link | ghi tay | `ap_sync`, `affiliateLink` sẵn trong client |
| Báo cáo | CLI | dashboard HTML/JSON |
| Hàng đợi chung | chưa | vẫn chưa; mỗi runner một dải |
| ADS/MCC | chưa nối | chưa đổi |
| Harvest/payout | chưa | API đã inventory, chưa nối |

Đã cập nhật: `status.md`, `vela-system-map.md`, `automation-runtime.md`, `navigation.md`, `vela-checklist.md`, `PLAN.md`, thêm `brand-apply.md`, `collabs-api.md`, `apply-style.md` và handoff.

## 9. Bằng chứng live

| Việc | Kết quả |
|---|---|
| Session `0002` | `creator_id=2931750`, waitlist `REJECTED`, IG `zoey.wojciechowski` |
| Survey | 5 brand, 3–5 câu/form; Ambered Ember có 1 câu bắt buộc |
| Draft | 3 câu free text, không dash/cụm AI/số bịa, 0 `needs_human` |
| Submit | partnership `10552292`, `appliedOn=2026-11-30`, status `PENDING` |
| Sync | API `submittedApplications=10` mỗi account, quota 0/10; 177 partnership record (2 approved, 1 link) |
| `/collabs` | mở dashboard thật, tab Pending có Ambered Ember |
| Profile | sau submit, creator profile thành `Blake Adams` thay placeholder |

## 10. Quyết định cần Anh

1. Có giữ quy tắc “một brand đã có tài khoản được duyệt thì các tài khoản khác bỏ qua” cho toàn hệ thống, hay cho phép nhiều creator cùng brand để đo hiệu quả?
2. Có tiếp tục dùng 19 tài khoản hiện tại hay mở thêm lô identity trước khi chạy Ads? Mốc 50 account/ngày cần lịch `ap_keepalive` + `ap_run` và đo tải proxy.
3. Restricted category: chỉ apply và chờ review, hay loại luôn khỏi pool cho tới khi có chính sách Ads rõ?
4. Khi nào bật module harvest/payout và Ads; ngân sách/lỗ dừng cho lứa đầu vẫn chưa chốt.

## 11. Việc tiếp theo

1. Chờ Ambered Ember phản hồi; nếu APPROVED, chạy `ap_sync` và kiểm `affiliateLink`.
2. Chạy thêm brand còn quota (9 lượt) khi Anh giao; bắt đầu đo thời gian/application và tỷ lệ lỗi.
3. Nối `PartnershipsAnalyticsQuery` + `Payouts` để có doanh thu/payout trước khi đối soát Ads.
4. Thêm brand khác ngoài Ambered Ember để đo tỷ lệ duyệt và chất lượng draft.
5. Xác nhận quy tắc reset tuần của giới hạn 10; ghi lại sau 2 tuần quan sát.



