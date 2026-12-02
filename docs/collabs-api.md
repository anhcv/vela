# Vela · Collabs creator API

Cập nhật 30/11/2026. Tài liệu này ghi lại API mà web app Collabs dùng cho tài khoản creator, cách xác thực, và những operation Vela đã dùng hoặc sẽ dùng. Đây **không phải API công khai có tài liệu**; endpoint và operation được đọc từ network của app và bundle JavaScript đang chạy. Trước khi mở rộng, đọc lại [điều khoản Collabs](https://collabs.shopify.com/terms) và giữ tải trọng thấp như một người dùng thật.

Nguồn kỹ thuật: network capture bằng Playwright trên profile `0002` (30/11/2026), bundle `index-w3C9Dlms.js` và 66 chunk trong `cdn.shopify.com/shopifycloud/creators/v1/assets/`. Bản inventory đầy đủ ở `.local/evidence/api/inventory.json` (local, không commit).

## 1. Xác thực và CSRF

| Thành phần | Giá trị quan sát |
|---|---|
| Trang | `https://collabs.shopify.com` |
| GraphQL | `POST https://api.collabs.shopify.com/creator/graphql` |
| Ping/CSRF | `HEAD https://api.collabs.shopify.com/ping` → header `x-csrf-token` |
| Header bắt buộc | `x-csrf-token`, `x-client-type: web`, `content-type: application/json`, `origin: https://collabs.shopify.com`, `referer: https://collabs.shopify.com/` |
| Cookie phiên | `_dovetale_session` (collabs), `signed_user_id` (api), `cf_clearance`/`__cf_bm` (Cloudflare) |
| Token | **một lần**. Mỗi response GraphQL trả token mới; client phải thay token trước request kế tiếp |
| Phiên | `_dovetale_session`/`signed_user_id` sống **24 giờ** và được server trượt hạn sau mỗi request authenticated. `ap_keepalive.py` gọi `UserDataQuery` mỗi ~6 giờ để giữ phiên; browser chỉ mở khi cookie đã chết |
| Sai/thiếu token | HTTP 401 `Can't verify CSRF token authenticity.` → ping lại rồi thử lại một lần |
| Hết phiên | HTTP 401/403 → mở profile, đăng nhập lại, xuất cookie mới |

Vela lấy cookie từ đúng GPM profile (Chrome đang giữ phiên), dùng lại resident proxy của profile và gọi HTTP trực tiếp. Browser chỉ mở khi cần tạo/refresh phiên, không mở cho từng brand. `.local/collabs-sessions.json` cache cookie tối đa 12 giờ; token không lưu ra file.

## 2. Endpoint ngoài GraphQL

| Method | Đường dẫn | Dùng cho |
|---|---|---|
| `HEAD` | `/ping` | Lấy CSRF token, kiểm tra phiên |
| `GET` | `https://collabs.shopify.com/creator/auth/logout` | Đăng xuất (không dùng trong pipeline) |
| `GET` | `https://api.collabs.shopify.com/api/w9/<token>` | Tải W-9 PDF (payout) |
| `WSS` | `wss://api.collabs.shopify.com/cable` | Kênh realtime của app (không cần cho apply) |

## 3. Operation GraphQL (70 tên, 54 document đầy đủ)

Cột “Vela” ghi trạng thái dùng trong repo: **live** = đã chạy thật trong phiên này; **pipeline** = đã nối vào tool, chờ lần submit thật; **inventory** = mới phát hiện, chưa dùng.

### Apply (hồ sơ brand)

| Operation | Loại | Dùng cho | Vela |
|---|---|---|---|
| `ApplicationQuery($brandId: GID!)` | query | Brand, mô tả, câu hỏi form, profile question, `applicationSent` | **live** |
| `ApplicationSurveyMutation($input)` | mutation | Lưu câu trả lời form (`brandId`, `questionAnswers`, `applicationOrigin`) | **live** |
| `ApplicationMutation($input)` | mutation | Nộp hồ sơ (`brandId`, `creatorProfile`) | **live** |
| `AcceptCommunityGuidelinesMutation` | mutation | Chấp nhận guidelines nếu tài khoản chưa có | inventory |
| `BrandSurveyQuery($brandId)` | query | Xem lại câu hỏi/đáp án đã nộp của một brand | inventory |

`ApplicationQuery` trả các field đáng dùng: `brandSurvey{submitted,availableProfileQuestions,availableSocialPlatforms,questions{id,question,questionType,answers,answerOptions,placeholder,required}}`, `node ... on BrandInterface{name,description,applicationSent,shopifyStore{shopifyStoreId}}`, `creatorProfile`, `socialAccounts`. Brand đã đóng/không mở cho tài khoản trả `errors[].extensions.code = UNAUTHORIZED` và `data: null`.

`ApplicationSubmitInput` gồm `brandId` và `creatorProfile` (firstName, lastName, birthday, gender, location). `ApplicationSurveySubmitInput` gồm `brandId`, `questionAnswers[{questionId,answers[]}]`, `applicationOrigin` (`THEME_EXTENSION` cho link workbook).

### Partnership, link và harvest

| Operation | Loại | Field chính | Vela |
|---|---|---|---|
| `PartnershipsQuery` | query | status (`PENDING/APPROVED/REJECTED/SKIPPED`), state, appliedOn, brand, commission rules | **live** (0 partnership) |
| `PartnershipProfile($id)` | query | **affiliateCode, affiliateLink**, commission/discount rules, brand category, holding period, currency | next (link) |
| `PartnershipsAnalyticsQuery` | query | `totalCommissionEarned`, `totalLinkVisits`, `totalOrders` theo partnership | **pipeline** (`aff_harvest`; live `0015` chưa chạy) |
| `PartnershipByIdQuery`, `BrandFilterPartnershipsQuery`, `BrandSurveyQuery` | query | Gift/chi tiết partnership | inventory |
| `Payouts`, `PaidPayoutsQuery`, `PartnershipItemsQuery`, `InDisputesPayoutsQuery` | query | Tổng đã trả, đang giữ, đang tranh chấp, pending theo partnership | **pipeline** (`Payouts` account-level; live `0015` chưa chạy) |

### Brand discovery và sản phẩm

| Operation | Loại | Dùng cho | Vela |
|---|---|---|---|
| `DiscoverBrandProfileQuery($shopifyStoreId)` | query | Brand theo store, `productCategory`, commission range, `networkApplicationsAllowed`, giới hạn application của creator | inventory (dùng để enrich) |
| `BrandsQuery` | query | `brandsNetworkSearch` theo category/từ khoá | inventory |
| `CollectionProducts`, `ProductDetails`, `AffiliateProductCreateMutation`, `ProductsPicked`, `ValidateProductVariants` | query/mutation | Sản phẩm, tạo affiliate product, chọn quà | inventory |
| `SaveBrandMutation`, `UnsaveBrandMutation` | mutation | Lưu/bỏ lưu brand | inventory |

### Hồ sơ, social, onboarding

| Operation | Loại | Dùng cho | Vela |
|---|---|---|---|
| `UserDataQuery` | query | Email, creator id, `submittedApplications`/`submittedApplicationsLimit`, `discoveryWaitlistStatus` | **live** |
| `CreatorProfileQuery` / `CreatorProfileMutation` | query/mutation | Tên, ngày sinh, giới tính, location, `about`, `profileVisibility`; cập nhật hồ sơ | **live** / **live** (`ap_profile`) |
| `SocialAccountsQuery`, `DisconnectMutation` | query/mutation | Tài khoản IG đã nối | inventory |
| `HomePage`, `HomePageVariables` | query | Trang chủ | inventory |
| `Onboarding{Birthday,Location,ContentCategories,ProductCategories,Values}Query/Mutation`, `CreatorProfileCompleteOnboardingMutation` | query/mutation | Hoàn tất onboarding hồ sơ | inventory (onboarding hiện do `sp_*`) |
| `NotificationsQuery/Mutation`, `CreatorAccountRemoveMutation`, `EmailIdentityVerificationInitiateMutation` | query/mutation | Cài đặt tài khoản | inventory |
| `PayoutsEmailUpdateMutation`, `TaxCountryUpdateMutation`, `W9FormCreateMutation`, `CreateHyperwalletAccountMutation`, `HWAccountCreatorQuery` | mutation/query | Payout, tax, Hyperwallet | inventory |
| `GiftsPageQuery`, `GiftChoiceQuery`, `GiftRedeemMutation`, `RedeemGiftQuery` | query/mutation | Gift | inventory |
| `GetWebNotifications`, `AppNotificationsCountQuery`, `MarkNotificationAsOpened`, `MarkNotificationsAsRead`, `NotificationsQuery/Mutation` | query/mutation | Thông báo | inventory |
| `BrandQuery`, `ProductDetailsQuery`, `ProductsQuery`, `SaveProductMutation`, `UnsaveProductMutation`, `ProductListAffiliateProductCreateMutation`, `SaveBrandMutation`, `UnsaveBrandMutation`, `PendingGroupPayoutsQuery`, `PendingGroupTotalQuery`, `PendingPayoutsPartnershipCommissionsQuery`, `PendingPayoutsPartnershipTotalQuery`, `GenerateQrCodeMutation` | query/mutation | Brand/product/payout chi tiết | inventory |

Tổng: **70 operation name** phát hiện từ bundle + network; 54 document GraphQL đầy đủ trích được từ 66 chunk. Vela gọi thật 6 operation cho apply/sync; P1 đã nối `PartnershipsAnalyticsQuery` và `Payouts` vào `aff_harvest`, chưa chạy live cho `0015`.

### 3.1 Profile update (01/12/2026)

`CreatorProfileMutation` nhận `ProfileUpdateInput` với đúng payload UI gửi:

```graphql
mutation CreatorProfileMutation($input: ProfileUpdateInput!) {
  profileUpdate(input: $input) {
    creatorProfile {
      phoneNumber displayName contactEmail birthday gender
      location { city state country }
      address { address1 address2 city postalCode zoneCode countryCode }
    }
    userErrors { code field message }
  }
}
```

```json
{"input": {"creatorProfile": {
  "displayName": "handle", "about": "...", "profileVisibility": true,
  "contactEmail": "alias@example.com", "gender": "PREFER_NOT_TO_SAY",
  "birthday": "1989-07-16", "location": {"country": "US"}
}}}
```

- **Không cần application đầu tiên.** Đã kiểm live trên identity `0031` (0 application, chưa nối IG): `CreatorProfileQuery` trả profile và `profileUpdate` trả `userErrors: []`. Menu trái của web chỉ hiện sau application đầu tiên nhưng đó là gating giao diện; API không bị chặn.
- **Cập nhật từng phần an toàn.** Gửi subset `creatorProfile` không xoá `contentCategories`/`productCategories` hay các field không gửi. `about` trước null, sau update có giá trị; các field khác giữ nguyên.
- **Không có trong response mutation:** `profileVisibility`, `about` (response chỉ trả các field trên). `ap_profile` đọc lại bằng `CreatorProfileQuery` để xác nhận.
- **Giá trị gender đã xác nhận:** `PREFER_NOT_TO_SAY` được chấp nhận; UI hiển thị "Prefer not to say".
- **Giới hạn UI:** trang Settings chỉ mở được khi menu đầy đủ; vì vậy không dùng Playwright cho bước này. Nếu `CreatorProfileMutation` đổi tên field, lỗi GraphQL ghi vào incident `profile_failed`, sửa một lần trong `scripts/ap/profile.py`.

## 4. Tiết kiệm proxy và trường dữ liệu

Mentor nói mỗi partnership có thể trả 80–90 trường. Vela chỉ chọn trường cần cho từng việc:

| Việc | Trường tối thiểu |
|---|---|
| Survey form | `brandSurvey.questions{id,questionType,required,answerOptions,question}`, `availableProfileQuestions`, `node{name,description,applicationSent}` |
| Nộp | `applicationSubmit{partnership{id},submittedApplications,userErrors{code,field,message}}` |
| Duyệt + link | `partnership{status,partnershipState,affiliateOffer{affiliateLink,affiliateCode},partnershipBrand{name,productCategory,shopifyStore{shopifyStoreId}}}` |
| Harvest | `partnershipsForPayouts.nodes{id,partnershipBrand{name},totalCommissionEarned{amount,currency},totalLinkVisits,totalOrders}` |
| Payout | `manualPayouts.totalPending/totalPaid`, `payouts` tổng theo nhóm |

Không lấy ảnh sản phẩm, branding, discount rules chi tiết hoặc gifts khi chưa cần. Một request GraphQL có thể lấy nhiều brand? API không có batch cho `ApplicationQuery`, nên survey là 1 request/brand; `PartnershipsQuery` có phân trang.

## 5. Giới hạn và rủi ro

- **10 application/tuần/tài khoản.** Help center: creator được apply tối đa 10 brand mỗi tuần ([Discover](https://help.shopify.com/en/manual/promoting-marketing/collabs/creators/discover#weekly-application-limit)). API trả `submittedApplicationsLimit: 10`; sau pilot, `0002` có `submittedApplications: 1`. Vela chặn theo cả API và đếm local 7 ngày.
- **Creator signup đang đóng.** Help center ghi Collabs không nhận creator mới; tài khoản đã có vẫn đăng nhập và brand vẫn nhận application. `discoveryWaitlistStatus: REJECTED` không chặn apply qua link brand; nó chặn Discover/marketplace. Điều này khớp với 5 brand đã survey thành công.
- **Không có API công khai.** Điều khoản cấm truy cập bằng robot và vượt giới hạn kỹ thuật. Pipeline này chỉ chạy trên tài khoản của mình, tuần tự, có nghỉ, tôn trọng hạn mức; không dùng để bán dịch vụ hay vượt waitlist.
- **Đổi giao diện/API.** Nếu operation hoặc field đổi, `ap_api.py` trả lỗi GraphQL và incident `api_changed`. Cập nhật `scripts/ap/api.py` sau khi capture lại network.
- **Gender enum:** `ProfileUpdateInput.gender` dùng enum; `PREFER_NOT_TO_SAY` đã xác nhận live qua `ap_profile` (identity `0002`, `0029`, `0031`). Pipeline chỉ gửi gender khi profile còn trống; nếu server đổi enum, incident `profile_failed` ghi `userErrors`.
