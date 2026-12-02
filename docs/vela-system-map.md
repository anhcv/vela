# Vela · Sơ đồ hệ thống và danh mục tác vụ

Cập nhật 30/11/2026 · Bản thiết kế để tổ chức lại luồng đang có.

Vela lấy **một quan hệ creator–brand** làm đơn vị vận hành. Một creator có thể có nhiều hồ sơ merchant. Khi một hồ sơ được duyệt và có link, link đó mới trở thành đầu vào của nhánh quảng cáo. Vela ghép kết quả affiliate với chi phí quảng cáo rồi cập nhật lãi/lỗ theo từng quan hệ.

Cập nhật 01/12/2026: thêm hàng đợi profile (`profile_queue.py`), chain 3 giai đoạn (`chain_run.py`), restart an toàn (`sp_restart.py`). Trạng thái: 38/40 tới `waiting_social`, 29/40 nối IG, 290 application (3 approved, 1 link). Xem [status](status.md) và [báo cáo 01/12](reports/2026-12-01-system-status.md).

## Sơ đồ hiện tại (03/12/2026)

**Trạng thái:** 50/50 IG connected · 50/50 creator đủ 10/10 application/tuần · 500 application (4 approved, 495 submitted, 1 declined) · 4 approved brand, 1 affiliate link · 81 brand `left_collabs` đã đóng. Chi tiết và chi phí ở [review 50 profile](reports/2026-12-03-50-profile-review.md).

```mermaid
flowchart LR
    A[Identity CSV + SQLite] --> B[sp_run]
    B --> B1[Shopify trial] --> B2[Create account] --> B3[Verify email] --> B4[Collabs onboarding]
    B4 --> C[sync-creators]
    C --> D[ig_run]
    D --> D1[Buy token 3591/16] --> D2[Clear IG cookies + import] --> D3[Collabs Connect/OAuth]
    D3 --> D4[Professional + category + consent]
    D4 --> E[ap_profile]
    E --> F[ap_run: survey → draft → submit 10]
    F --> G[ap_sync: partnership + link]
    G --> H[links → Ads]
    F --> I[(vela.sqlite3)]
    D --> J[(vela-identities.sqlite3)]
    G --> K[brands closed left_collabs]
```

Các lớp: CLI điều phối (`chain_run`/`sp_run`/`ig_run`/`ap_run`) → domain (`sp/`, `ig/`, `ap/`, `collabs_onboarding`, `applystore`) → runtime (GPM, Playwright, Evomi, Clonefbig, Collabs API, DeepSeek) → state (2 SQLite, token store) → evidence/incidents/logs.

## Sơ đồ đích

```mermaid
flowchart TD
    A[CLI, Telegram hoặc lịch] --> B[Điều phối và hàng đợi]
    B --> C[Creator, Shopify và Collabs]
    C --> D{Cần chủ tài khoản?}
    D -->|Có| E[Xác minh hoặc cấp quyền]
    E -->|Có bằng chứng| B
    D -->|Đã đủ điều kiện| F[Catalog và chọn brand]
    F --> G[Form, bản nháp và hồ sơ merchant]
    G --> H{Hồ sơ đã duyệt và có link?}
    H -->|Còn chờ| B
    H -->|Đủ| P[Partnership có link]
    P -->|Offer cho phép, ngân sách đã duyệt| I[Google Ads]
    P --> J[Đơn, hoa hồng, hoàn và payout]
    I --> K[Số liệu và chi phí Ads]
    J --> L[Sổ cái và đối soát]
    K --> L
    L --> M[Báo cáo và cảnh báo]
    M -->|Lượt tiếp theo| B
```

Với creator mới, lời mời hoặc form của merchant có thể là chính đường vào Collabs. Trong trường hợp đó, tác vụ chọn brand và chuẩn bị form chạy trước khi hồ sơ creator hoàn tất. Luồng có thể tiếp tục ngay khi có bằng chứng của bước đang chờ. Shopify mô tả hai đường vào này trong [hướng dẫn creator](https://help.shopify.com/en/manual/promoting-marketing/collabs/creators/setup).

## Điểm xuất phát và trạng thái

| Hạng mục | Bằng chứng 30/11/2026 (cập nhật 01/12) |
| --- | --- |
| Lứa `0001`–`0040` | **38/40** tới `waiting_social`; **29/40** nối IG `waitlist_ineligible`; còn `0034`/`0035` 405 và 11 ID chờ token. Xem [status](status.md). |
| Gmail và Shopify email | Gmail bắt thư thật cho `0001`, `0006`–`0010`; nhiều ID mới vẫn `email_verify_pending` nhưng email **không chặn** Collabs/IG. |
| Lõi nghiệp vụ | SQLite schema 7, **18.992 brand** (đủ GID, store, category, policy, survey), **16.272 brand trong pool apply**, **29 creator**, **290 application** (3 approved, 286 submitted, 1 declined), **275 partnership record**, **1 affiliate link**. Dry run trên workbook cho đúng 18.992 URL duy nhất. |
| Kiểm thử | **152/152 test local đạt**, gồm test mới cho policy, catalog, draft, quota, brand slot, recycle, partnership, keepalive, API client, watchdog/lease/chain. |

Bằng chứng live là từ lượt đã ghi trong handoff. Phiên này kiểm tra mã, checkpoint, workbook và test local. Hai file SQLite hiện giữ hai nhóm dữ liệu riêng. `vela-identities.sqlite3` giữ identity, GPM và onboarding. `vela.sqlite3` giữ catalog, creator, application, link và sổ cái. **Đã có cầu nối `creators.identity_id`** (01/12: 29 creator đồng bộ); `sync-creators` là bước bắt buộc trước `ap_run`.

## Runtime tự động cho Instagram

Từ 30/11/2026, luồng Instagram được tách thành thư viện `scripts/ig/` và các tool gọi riêng. Runner `scripts/ig_run.py` chạy cả dải mà không gọi model; AI chỉ được gọi khi runner trả exit `2` và có file incident.

| Bước | Tool | AI cần? |
|---|---|---|
| Xem trạng thái | `ig_status.py` | Không |
| Mua token | `ig_buy.py` | Không (chỉ người khi đơn mơ hồ) |
| Nhập cookie, xác nhận login | `ig_import.py` | Không |
| Chuyển professional, cấp quyền, hoàn tất Collabs | `ig_connect.py` | Không (chỉ sửa tool khi `ui_changed`) |
| Chạy cả lô | `ig_run.py` | Không |
| Xử lý sự cố | Agent đọc incident + ảnh | Có |

Chi tiết bảng bước, exit code, log và cách debug từng bước ở [automation-runtime.md](automation-runtime.md). File cũ `instagram_connect.py` vẫn chạy được như shim tương thích.

## Runtime tự động cho Shopify/Collabs

Từ 30/11/2026, luồng identity → Shopify trial → xác thực email → Collabs onboarding được tách thành thư viện `scripts/sp/` và các tool gọi riêng. Runner `scripts/sp_run.py` chạy cả dải mà không gọi model; AI chỉ được gọi khi runner trả exit `2` và có file incident.

| Bước | Tool | AI cần? |
|---|---|---|
| Xem trạng thái | `sp_status.py` | Không |
| Cấp profile GPM | `sp_prepare.py` | Không |
| Điền form, mở trial | `sp_trial.py` | Không |
| Tạo/retry tài khoản | `sp_account.py` | Không (chỉ người khi form lệch) |
| Xác thực email | `sp_email.py` | Không |
| Onboarding Collabs | `sp_collabs.py` | Không (chỉ sửa tool khi UI đổi) |
| Chạy cả lô | `sp_run.py` | Không |
| Chẩn đoán tab/ảnh | `sp_doctor.py` + Agent đọc ảnh | Có |

Chi tiết bảng bước, exit code, incident và danh sách khối sự cố cần xây ở [shopify-runtime.md](shopify-runtime.md).

## Runtime tự động apply brand

Từ 30/11/2026, nhánh chọn brand → đọc form → soạn đáp án → nộp → duyệt → link được gói thành `scripts/ap/` + 8 tool nhỏ. Toàn bộ giao tiếp Collabs đi qua API creator (cookie của profile GPM), không mở browser cho từng brand. AI chỉ soạn câu trả lời free text; rule layer xử lý câu hỏi boilerplate.

| Bước | Tool | AI cần? |
|---|---|---|
| Đồng bộ creator và persona | `vela sync-creators` (hoặc `ap_run` tự gọi) | Không |
| Nhập catalog + policy | `import_brand_workbook.py --full`, `vela enrich-catalog`, `vela policy-scan` | Không |
| Giữ phiên | `ap_keepalive.py --due` | Không |
| Kiểm phiên / quota | `ap_session.py`, `ap_api.py` | Không |
| Đọc form brand | `ap_survey.py` | Không |
| Soạn đáp án | `ap_draft.py` | **Có**, chỉ free text; rule trước |
| Nộp một application | `ap_apply.py --commit` + brand claim | Không (dùng đáp án cache) |
| Đồng bộ duyệt + link | `ap_sync.py` (bảng `partnerships`) | Không |
| Xuất link cho Ads | `vela links` | Không |
| Chạy cả dải | `ap_run.py --commit --workers N` | Không (AI nằm trong bước draft) |
| Báo cáo | `ap_dashboard.py` (tĩnh hoặc `--serve` live) | Không |
| Xử lý sự cố | Agent đọc incident + evidence JSON | **Có** |

Ràng buộc chính: Collabs giới hạn **10 application/tuần/tài khoản**, nên runner xếp hạng brand theo persona và dừng theo quota, không cố phủ hết catalog. Một brand chỉ được **một account** nộp (`brands.applied_creator`); account khác bỏ qua cho tới khi danh sách cạn. Kế hoạch 50 account mới/ngày hướng tới ~500 application/ngày; runner chạy song song theo account với gap ngẫu nhiên và trần toàn cục. Thiết kế, số đo catalog, policy và lệnh chạy ở [brand-apply.md](brand-apply.md); danh mục API ở [collabs-api.md](collabs-api.md).

## Hiện trạng và phân công AI (30/11/2026 — cập nhật 01/12 ở đầu trang)

| Giai đoạn | Bước chính | Tool hiện có | Tự động | AI cần? |
|---|---|---|---|---|
| Identity | Cấp profile GPM, mở tab đăng ký | `prepare_shopify_pilot.py` | Có | Không |
| Shopify | Điền alias, mở trial, tạo tài khoản | `sp_run.py` + `sp_trial`/`sp_account` + engine `shopify_signup.py` | Có, có điều kiện | Không |
| Email | Tìm thư xác thực, mở link | `sp_email.py` + Gmail API | Có | Không |
| Collabs | Onboarding hồ sơ creator | `sp_collabs.py` + `collabs_onboarding.py` | Có | Không |
| Instagram | Mua token → nhập cookie → professional → OAuth → guidelines | `scripts/ig_*` + `ig_run.py` | Có | Chỉ khi incident |
| Brand | Lọc policy, chọn brand/offer, đọc câu hỏi form | `vela policy-scan`, `ap_survey.py`, `ap_status.py` | Có | Không |
| Soạn đáp án | Rule boilerplate + model cho free text | `ap_draft.py` + `apply-style.md` | Có | Có, chỉ free text |
| Merchant | Nộp hồ sơ, theo dõi duyệt và link | `ap_apply.py`, `ap_sync.py`, UI chính thức | Có | Không |
| Báo cáo apply | Thống kê tài khoản, đã gửi, đã duyệt, link | `ap_dashboard.py` | Có | Không |
| Ads | Campaign, số liệu, đối soát | `ads_review.py` | Một phần | Không |
| Sổ cái | Commission, refund, payout, báo cáo | `vela ledger`, `report`, `cohorts` | Có | Không |
| Vận hành | Telegram, backup, chạy thường trú | `telegram_console.py` | Một phần | Không |

**Ranh giới AI:** các bước lặp lại (identity, Shopify, email, Collabs, Instagram, survey, submit, sync, sổ cái, đối soát) chạy bằng Python qua ba runner `sp_run`/`ig_run`/`ap_run`. AI chỉ dùng để soạn đáp án free text, đọc incident giao diện/API và phân tích dữ liệu chưa chuẩn hóa. Người xử lý OTP/MFA, duyệt chi tiền, và mọi câu hỏi application cần dữ kiện chưa có (số liệu audience, cam kết pháp lý).

Chi tiết bảng bước Instagram, exit code và incident ở [automation-runtime.md](automation-runtime.md).

## Tác vụ có thể gọi theo từng khâu

Mỗi hàng là một bước có đầu ra quan sát được. Tên ở cột đầu là tên tác vụ đề xuất cho bộ điều phối. Cột “Hiện có” ghi điểm gọi hiện hữu và phần còn thiếu.

### 1. Creator, profile và onboarding

| Tác vụ | Đầu vào → đầu ra hoặc bằng chứng | Hiện có |
| --- | --- | --- |
| `check_connections` | Dịch vụ cần kiểm tra → kết quả GPM, Gmail hoặc proxy | `check_connections.py`. Có bằng chứng kết nối live từ lượt trước. |
| `prepare_identity` | CSV identity đã xác thực → identity, alias và hard session | `prepare_shopify_pilot.py` nhập danh sách khi khởi tạo DB trống. Cần mapping `identity_id` ↔ `creator_id`. |
| `prepare_profile` | Identity đã chọn → xác nhận đúng GPM profile và tab | `prepare_shopify_pilot.py --identity N` gộp tạo/đối soát profile và mở browser. Đã dùng trong pilot. |
| `read_onboarding_status` | `identity_id` → hai checkpoint Shopify và Collabs | `shopify_signup.py status --identity N`. Hiện trả text. |
| `open_shopify_trial` | Đúng phiên → xác nhận form tài khoản đã tải | Các action `prefill` và `start-trial`. Có bằng chứng live ở pilot. |
| `create_shopify_account` | Form đúng alias và đủ điều kiện → xác nhận Shopify đã nhận đăng ký | `prefill-account` và `create-account`. Trạng thái chờ sau thao tác cần đọc lại màn hình hoặc thư trước khi thử lại. |
| `find_verification_email` | Identity và thời gian gửi → thư xác thực khớp | `wait-email`. Đã nhận được thư thật cho `0001`. |
| `confirm_shopify_email` | Thư khớp, đúng profile → bằng chứng đã xác thực | `verify-email` mở link. Cần xác nhận độc lập từ UI. Action `verified` là ghi nhận sau khi có bằng chứng. |
| `prepare_collabs_onboarding` | Tài khoản và hồ sơ creator hợp lệ → màn hình social | `collabs` gộp chọn tài khoản, ngày sinh, quốc gia, nội dung, loại sản phẩm và Values. Đã tới màn hình social trong pilot. Nếu cần tách tiếp, giữ từng bước dưới một worker browser theo cùng profile. |
| `buy_instagram_token` | Identity và `CLONEFBIG_API_KEY` → token lưu ở `.local`, handle trong CSV/SQLite | `clonefbig_client.py` + `ig_buy.py`. Đã mua cho 29 ID (mốc đầu `0002`–`0005`); 11 ID chờ số dư Clonefbig. |
| `connect_instagram` | Đúng profile, token còn hiệu lực → Instagram professional, Collabs **Connected** | `ig_connect.py` (một identity) và `ig_run.py` (cả dải) + watchdog/health gate. **29/40** ID đã `waitlist_ineligible`. |
| `confirm_instagram` | Checkpoint và ảnh bằng chứng → handle khớp hoặc lệch | `ig_status.py` + incident + ảnh `.local/evidence/ig/<id>/`. 29/40 ID có bằng chứng; 11 ID chưa có token. |

### 2. Brand, hồ sơ merchant và link

| Tác vụ | Đầu vào → đầu ra hoặc bằng chứng | Hiện có |
| --- | --- | --- |
| `register_creator` | Creator và tham chiếu quyền sử dụng → `creator_id` trong sổ nghiệp vụ | CLI `register` sẵn sàng local. Cần gắn với checkpoint onboarding. |
| `import_catalog` | Workbook → CSV chuẩn → catalog SQLite | `import_brand_workbook.py` và `vela import-catalog` sẵn sàng local. |
| `select_brand` | Creator, thị trường và tiêu chí → brand được chọn, nguồn lời mời/form | `vela brands` có tìm/lọc catalog. Cần tiêu chí nghiệp vụ và bằng chứng offer phù hợp. |
| `capture_application_form` | Brand và đường vào hợp lệ → câu hỏi và dữ kiện đã xác minh | Cần bước nhập form chuẩn hóa. Có thể lấy mẫu thật đã ẩn danh từ người vận hành. |
| `draft_application` | Câu hỏi và dữ kiện đã xác minh → JSON nháp hoặc thiếu dữ kiện | `draft_application.py` có offline và adapter DeepSeek/Gemini. Đã test fixture. Chưa nghiệm thu trên form thật trong phiên này. |
| `review_and_submit_application` | Bản nháp đã duyệt → bằng chứng nộp và mốc `submitted` | UI chính thức hoặc kênh được phép. CLI `application` ghi trạng thái quan sát được. Chưa có tích hợp tự nộp. |
| `sync_application_decision` | Nguồn trạng thái được phép → phê duyệt hoặc từ chối | CLI ghi trạng thái và lưu lịch sử. Chưa có connector tự lấy kết quả. |
| `record_affiliate_link` | Phê duyệt và link có nguồn → link gắn đúng creator–brand | CLI ghi được link và phân biệt `approved` với đã có link. Chưa có connector lấy link. |
| `record_offer_terms` | Điều khoản có nguồn → quyền chạy Ads và tham chiếu | `vela terms` đã có. Dùng người kiểm tra quyền paid search, brand bidding, direct link và điều kiện cụ thể của một offer. |

### 3. Ads, đối soát và vận hành

| Tác vụ | Đầu vào → đầu ra hoặc bằng chứng | Hiện có |
| --- | --- | --- |
| `prepare_campaign` | Link, quyền chạy Ads, thị trường và ngân sách → cấu hình campaign chờ duyệt | Chưa có tích hợp ghi MCC. Có thể soạn nháp offline. |
| `launch_or_pause_campaign` | Cấu hình đã duyệt hoặc yêu cầu dừng → trạng thái Ads đọc lại được | Cần adapter Google Ads hoặc ghi nhận thao tác trên UI. `/pause` trên Vela hiện chỉ dừng ghi nghiệp vụ local. |
| `import_ads_metrics` | File export hoặc API được cấp quyền → chi phí, clicks theo ngày/campaign | `ads_review.py` nhận CSV chuẩn. Cần tích hợp MCC chỉ đọc để kéo theo lịch. |
| `import_affiliate_events` | Export/API được phép → commission, hoàn, payout theo event ID | `vela ledger` ghi từng sự kiện xác nhận. Cần bước nhập tự động hoặc nhập lô. |
| `reconcile_profit` | Sự kiện affiliate, chi phí, mapping campaign, cùng kỳ/đơn vị tiền → lãi và phần chưa gán | `ads_review.py` đối soát CSV. `vela report` đọc sổ cái. Dùng một nguồn báo cáo cho mỗi số tổng để tránh cộng trùng. |
| `report_status` | Trạng thái công việc và báo cáo → CLI/Telegram | `status`, `report`, `cohorts` và Telegram console local đã có. Tích hợp Telegram live và chạy thường trú chưa nghiệm thu. |
| `dispatch_and_resume` | Lệnh, lịch hoặc bằng chứng mới → chạy bước đủ điều kiện, lưu và tiếp tục | `shopify_signup.py run` nối một phần onboarding. Chưa có hàng đợi xuyên Collabs, merchant, Ads và sổ cái. |

Thiết kế dùng UI chính thức cho bước chủ tài khoản và dùng nguồn dữ liệu/API được phép cho tự động hóa Collabs. Trước khi cam kết connector creator, xác nhận quyền và kênh hỗ trợ cho từng thao tác trong [điều khoản Collabs](https://collabs.shopify.com/terms). Google Ads có [API reporting](https://developers.google.com/google-ads/api/docs/reporting/overview) để làm nhánh đọc sau khi có quyền trên tài khoản Ads.

## Giao diện chung để ghép các tác vụ

- **Đầu vào.** `task`, ID nghiệp vụ, tham chiếu dữ liệu và `idempotency_key` để một yêu cầu gửi lại vẫn quy về cùng tác vụ. Ví dụ với nhập sự kiện, khóa theo nguồn và event ID. Với nộp hồ sơ, khóa theo creator, brand, và lần nộp được duyệt.
- **Đầu ra.** JSON gồm `status`, `checkpoint`, `evidence_ref`, `reason_code` và `next_check_at` khi cần chờ. Dùng mã trạng thái `done`, `waiting`, `needs_human`, `retryable_error`, `failed`. Đây là giao diện đề xuất. Các lệnh cũ có thể bọc lại, đọc được trạng thái rõ ràng thì giữ nguyên logic bên trong.
- **Khôi phục.** Giữ khóa theo profile với tác vụ browser. Ghi checkpoint trước và sau thao tác ngoài hệ thống. Khi mất phản hồi sau submit hoặc bật Ads, đối chiếu phía nguồn trước lần chạy tiếp. Khi chờ thư, OAuth hay duyệt hồ sơ, lưu checkpoint rồi nhả worker.
- **Bằng chứng.** Liên kết `identity_id` ↔ `creator_id` ↔ hồ sơ creator–brand ↔ mã campaign/mã sự kiện. Mỗi lần cập nhật chỉ ghi bằng chứng cần thiết. Hai DB có thể giữ nguyên trong đợt đầu và nối bằng một mapping được kiểm tra.

## Model và effort đề xuất

| Việc | Model và effort | Cách chạy để tiết kiệm |
| --- | --- | --- |
| Mọi tác vụ đã có đầu vào rõ và quy tắc cố định | **Không dùng model** | Python/SQL chạy trực tiếp. Bao gồm lịch, GPM, kiểm tra trạng thái, chờ thư, catalog, ghi sự kiện, đối soát và lệnh Telegram cố định. |
| Lệnh tự nhiên cho Hermes, phân loại ngoại lệ rõ từ log đã rút gọn | **`deepseek-flash`, `none`** | Một lượt đọc yêu cầu, chọn đúng tác vụ trong danh sách cho phép và chuyển ID. Kết quả đủ rõ thì hiển thị trực tiếp. Kiểm thử quyền gọi và việc tắt thinking trên provider triển khai. |
| Câu hỏi mở trong form | **Offline trước, `deepseek-flash` với thinking tắt khi cần viết** | Adapter DeepSeek hiện đã gửi `thinking.type=disabled`. Chỉ đưa câu hỏi và dữ kiện liên quan đã ẩn danh, gom theo một form. Đầu ra thiếu bằng chứng chuyển về người duyệt. |
| Model đối chứng cho bản nháp | **`gemini-2.5-flash-lite`, mặc định tắt thinking**, nếu dự án API có quyền | Adapter đã có. Dùng cùng bộ form đã ẩn danh để so sánh với DeepSeek. |
| Chẩn đoán thay đổi UI hoặc sai lệch dữ liệu khó | **`deepseek-flash`, `low`** trước. Dùng **`deepseek-v4-pro`, `high`** cho ca khó dành cho người vận hành | Cung cấp checkpoint, thông báo lỗi và bằng chứng sạch của đúng bước. Người vận hành xử lý các tình huống liên quan quyền truy cập, MFA, điều khoản offer hoặc quyết định chi tiền. |

Hermes hỗ trợ cấu hình effort theo model. DeepSeek API chấp nhận `none`, `low`, `high` và `max`. `none` tắt thinking, còn `medium` ánh xạ sang `high`. Dùng thiết lập gốc của provider khi đo. [Cấu hình Hermes](https://hermes-agent.nousresearch.com/docs/user-guide/configuration) · [DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/) · [Gemini thinking](https://ai.google.dev/gemini-api/docs/thinking) · [Quyền truy cập model Gemini](https://ai.google.dev/gemini-api/docs/deprecations).

Đo **chi phí mỗi bản nháp đạt** cùng tỷ lệ đúng schema, tỷ lệ câu bám dữ kiện, thời gian sửa và độ trễ. Ví dụ minh họa nếu mỗi form dùng 800 token đầu vào chưa cache và 200 token đầu ra, 1.000 form dùng một lượt `deepseek-flash` tốn khoảng **0,24–0,48 USD** theo giá trực tiếp ngoài giờ cao điểm và giờ cao điểm. Giá thực tế thay đổi theo độ dài, lượt gọi lại, cache và provider. [Bảng giá DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/).

## So với bản đồ đích

| Điểm trong bản đồ | Hiện trạng 30/11/2026 (cập nhật 01/12) | Khoảng trống |
|---|---|---|
| Điều phối và hàng đợi | `chain_run.py` nối `sp_run` → `ig_run` → `sync-creators` → mint session → `ap_run`; `profile_queue.py` giữ ~8 profile active | Chưa có queue xuyên apply → Ads và scheduler thường trú |
| Nhánh "cần chủ tài khoản?" | Instagram đã tự động bằng token mua sẵn; người chỉ vào khi IG challenge/OTP | Chưa có cảnh báo Telegram khi incident |
| Đơn vị creator–brand | `creators.identity_id` nối hai DB; `applications` khóa creator–brand; `brands.applied_creator` giữ slot một account/brand; `partnerships` lưu link/terms | Chưa chạy một partnership thật tới payout |
| Hồ sơ merchant | **29 creator, 290 application** (3 approved, 286 submitted, 1 declined); pilot đầu `0002` × Ambered Ember PENDING | 11 ID chưa có IG; cần thêm brand để đo tỷ lệ duyệt |
| Link affiliate | 3 approved, **1 link** (`jeans4you.shop/VATHUD6740`, `0015`); `ap_sync` lưu link/code + commission rules | 2 approved chưa có link; chưa có payout thật |
| Phiên Collabs | `ap_keepalive` ping 6h, cookie trượt 24h, cache chỉ mở browser khi chết | Chưa đặt Task Scheduler; cần đo tỷ lệ phiên chết khi mở rộng |
| Ads và đối soát | Có đối soát CSV, chưa nối MCC | Chờ quyền chỉ đọc MCC |
| Báo cáo và cảnh báo | Dashboard HTML/JSON + live `--serve` + incident file | Chưa có kênh cảnh báo tự động |
| Chạy thường trú | Có Telegram console local; `ap_run --all --workers` đã chạy song song | Chưa cấu hình lịch live và Task Scheduler |

## Thứ tự ghép chuỗi

1. **Nối hai nhóm dữ liệu.** Đã thêm `creators.identity_id` và đồng bộ **29 tài khoản**; `ap_status`/`dashboard` đọc chung một DB. Nhánh IG đã nghiệm thu cho **29/40** ID (`0001`–`0019`, `0021`–`0030`); email Shopify vẫn là mốc riêng, không chặn Collabs/IG.
2. **Đi hết một hồ sơ thật.** Catalog, policy, survey, draft, submit và sync đã chạy: **290 application**, 3 approved, 1 link; 10 creator mới `0021`–`0030` đã 10/10. Bản 30/11 chỉ có 1 pilot; nay đã mở rộng. Còn 110 application cho 11 ID chưa có IG.
3. **Nối dữ liệu hiệu quả.** Nhập một export Ads và một bộ commission/hoàn/payout cùng kỳ. Sau khi đối soát đúng bằng file, gắn nguồn Ads chỉ đọc và cân nhắc thao tác ghi campaign với duyệt ngân sách.
4. **Thử chạy liên tục.** Bật bộ điều phối và lệnh Telegram cố định. Nghiệm thu dừng, khởi động lại, chờ rồi tiếp tục, và gửi cùng sự kiện hai lần. Dùng Hermes cho câu lệnh tự nhiên khi luồng gọi script trực tiếp đã ổn định.

Nguồn trong repo · [AGENTS.md](../AGENTS.md), [runbook](operations.md), [handoff Instagram](../handoffs/2026-11-29-instagram.md), [kế hoạch](../PLAN.md).



