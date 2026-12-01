---
title: "VELA — Google Ads Automation Engine: Research Report & System Architecture"
date: 2026-12-01
status: research-proposal
project: Vela
version: 1.0
language: vi
---

# VELA — Google Ads Automation Engine

**Research Report & System Architecture — 01/12/2026**

> Phạm vi: Nghiên cứu khả năng Google Ads API, thiết kế một hệ thống AI quản trị quảng cáo nhiều brand, từ keyword research đến deployment, đo lường và tối ưu lợi nhuận affiliate. Bản Markdown lưu trữ từ báo cáo trong cuộc trò chuyện; các widget tương tác được chuyển thành sơ đồ, bảng, công thức và ví dụ tĩnh. Các thông số mặc định và điểm số là đề xuất thiết kế, không phải kết quả pilot. Các thông tin API nhạy cảm theo thời gian cần đối chiếu lại tài liệu chính thức trước khi lập trình.

## 1. Tổng quan và định hướng hệ thống

Google Ads API hỗ trợ phần lớn vòng đời quảng cáo: nghiên cứu từ khóa, forecast, quản lý tài khoản, tạo campaign, quản lý ads, thu thập dữ liệu và tối ưu. Vela nên xây dựng Google Ads Automation Engine như một module API-first độc lập, kết nối với hệ thống affiliate hiện tại bằng dữ liệu brand, affiliate link hợp lệ, đơn hàng và commission. Không chỉ tự động viết và đăng quảng cáo, mục tiêu là chọn cơ hội kinh doanh, kiểm soát chi phí và phân bổ ngân sách nhiều brand.

```mermaid
flowchart TD
  V[VELA Core: Brand database] --> A[Affiliate Engine: Partnerships, links, orders, commission]
  V --> G[Google Ads Engine: Research, campaigns, optimization, cost]
  A --> P[Intelligence and Profit Engine]
  G --> P
  H[Hermes Orchestrator: task queue, scheduler] <--> P
```

Kết hợp chi phí Google Ads với commission đã đối soát từ affiliate platform. Dữ liệu tổng theo brand chỉ là proxy nếu chưa phân biệt được nguồn traffic; không được coi mọi commission là do quảng cáo tạo ra.

## 2. Khả năng Google Ads API

Báo cáo nghiên cứu ngày 01/12/2026 ghi nhận v26.2 (phát hành 11/11/2026) và nhịp phát hành hai phiên bản mỗi tháng kể từ v26. Đây là thông tin theo thời điểm báo cáo, cần xác minh qua [Release notes](https://developers.google.com/google-ads/api/docs/release-notes) trước khi chọn SDK.

| Tác vụ | Khả năng |
|---|---|
| MCC và client accounts | Có, tùy quyền |
| Tạo client account | Có, tùy access |
| Keyword discovery, historical metrics, forecast | Có |
| Search, Performance Max, Display campaigns | Có |
| Tạo RSA, headlines, descriptions và assets | Có |
| AI asset generation | Có, tùy API feature/access |
| Dry run, đọc Ad Strength, policy status | Có |
| Negative keywords, budget, bidding | Có |
| Reports, search terms, recommendation | Có |
| Import offline conversions | Có, tùy dữ liệu và điều kiện |
| Tự động tối ưu | Cần logic nội bộ |
| Bảo đảm policy approval hoặc lợi nhuận | Không |

Quản trị quảng cáo thông thường không cần GPM hoặc browser automation.

## 3. Thiết lập quyền truy cập Google Ads API

Theo nghiên cứu ban đầu, từ 09/09/2026 Google chuyển quản lý API access từ developer token sang Google Cloud Project. Kiểm tra lại [Access levels](https://developers.google.com/google-ads/api/docs/api-policy/access-levels) và [Quickstart](https://developers.google.com/google-ads/api/docs/get-started/introduction) để xác nhận quy trình xác thực, ngày chuyển đổi và các quota hiện hành.

| Access level | Operations/24h (theo báo cáo) | Production | Keyword Planning |
|---|---:|---|---|
| Test | 15.000 | Không | Tùy tính năng test |
| Explorer | 2.880 | Có | Không |
| Basic | 15.000 | Có | Nếu được cấp quyền |
| Standard | Không giới hạn tổng theo ngày | Có | Nếu được cấp quyền |

Vẫn có rate limit riêng theo service, request và account. Vela cần Basic hoặc cao hơn để dùng Keyword Planner; quyền tạo và liên kết client accounts cần được kiểm tra riêng. Chuẩn bị MCC, Cloud Project, OAuth 2.0 hoặc service account được ủy quyền, Python SDK, test account, Data Manager API và billing profile. API không tính phí sử dụng trực tiếp theo báo cáo; chi phí là ad spend, AI, hạ tầng và nguồn dữ liệu khác. Test account không phát sinh quảng cáo thật.

## 4. Input chuẩn

Bốn trường ban đầu đủ để khởi động nghiên cứu:

```json
{
  "brand_name": "Everleaf Skincare",
  "category": "Beauty & Personal Care",
  "product_types": ["Face Serum", "Moisturizer", "Cleanser"],
  "destination_url": "https://example.com/skincare"
}
```

Everleaf và URL trên là ví dụ giả định, không phải brand thực tế đã xác minh.

| Nhóm dữ liệu mở rộng | Trường cần thu thập |
|---|---|
| Merchant | Brand ID, website, product catalog, price range, USP, customer segments |
| Affiliate | Program ID, affiliate URL, commission rate, approval rate, AOV |
| Market | Countries, languages, currency |
| Permission | Paid search, brand bidding, direct linking, allowed landing pages, terms evidence |
| Tracking | Attribution capability, data access, conversion tracking status |
| Business constraints | Test budget, target margin, risk limits |

Phân biệt `verified`, `inferred`, `estimated`; AI không được biến giả định thành dữ liệu đã xác thực. Không kích hoạt quảng cáo khi thiếu quyền, budget authorization hoặc điều kiện bắt buộc khác.

## 5. Task Library — 35 tác vụ

| ID | Task |
|---|---|
| BR01 | Website & landing page analysis |
| BR02 | Brand positioning analysis |
| BR03 | Product catalog extraction |
| BR04 | Target customer identification |
| BR05 | Competitor research |
| BR06 | Affiliate terms & permission review |
| KW01 | Seed keyword generation |
| KW02 | Keyword Planner discovery |
| KW03 | Search volume & CPC research |
| KW04 | Search intent classification |
| KW05 | Keyword clustering |
| KW06 | Negative keyword generation |
| KW07 | Keyword profitability forecasting |
| CP01 | Campaign type selection |
| CP02 | Ad group architecture |
| CP03 | Targeting configuration |
| CP04 | Budget & bidding strategy |
| CP05 | Conversion tracking plan |
| AD01 | Headlines generation |
| AD02 | Descriptions generation |
| AD03 | Sitelinks & additional assets |
| AD04 | AI ad quality scoring |
| AD05 | Policy & factual accuracy review |
| DP01 | MCC account assignment |
| DP02 | API preflight validation |
| DP03 | Campaign creation |
| DP04 | Ad Strength & policy verification |
| DP05 | Campaign activation |
| OP01 | Performance data harvesting |
| OP02 | Search terms analysis |
| OP03 | Affiliate revenue reconciliation |
| OP04 | Keyword & bid optimization |
| OP05 | Creative optimization |
| OP06 | Budget redistribution |
| OP07 | Profitability & anomaly monitoring |

Không cần 35 LLM agents. API calls, deduplication, validation, tính toán, deployment, reporting và budget enforcement nên do code xác định thực hiện.

## 6. Keyword Intelligence

### 6.1. Google Keyword Planner

| KeywordPlanIdeaService method | Công dụng |
|---|---|
| `GenerateKeywordIdeas` | Tìm keywords từ seed, URL hoặc cả hai |
| `GenerateKeywordHistoricalMetrics` | Search volume và historical metrics |
| `GenerateAdGroupThemes` | Đề xuất nhóm keywords |
| `GenerateKeywordForecastMetrics` | Dự báo clicks, impressions, cost và các chỉ số tương ứng |

Dữ liệu research gồm search demand, biến động theo tháng, competition, top-of-page bid range. CPC forecast không phải CPC thực tế. Xem [Keyword Planning](https://developers.google.com/google-ads/api/docs/keyword-planning/overview).

Pipeline: brand + URL → AI seed keywords (20–50) → Planner expansion → deduplicate/filter → intent classification → clustering → forecast → final keyword portfolio (match types, negative keywords, expected economics).

### 6.2. Search intent

| Keyword minh họa | Intent | Ưu tiên |
|---|---|---|
| buy vitamin c serum | Transactional | Cao |
| vitamin c serum for dry skin | Product-specific | Cao |
| best face moisturizer | Commercial | Trung bình–cao |
| hydrating skincare products | Category | Trung bình |
| what is vitamin c | Informational | Thấp |
| free skincare samples | Low purchase intent | Thấp |
| Everleaf skincare | Branded | Tùy quyền |
| Everleaf discount code | Branded offer | Tùy quyền và ưu đãi thực tế |

### 6.3. Keyword Opportunity Score (100)

| Thành phần | Điểm tối đa |
|---|---:|
| Purchase intent | 30 |
| Expected profitability | 30 |
| Product & landing page relevance | 20 |
| Search demand | 10 |
| Competition opportunity | 10 |

Hard gates: không có quyền sử dụng từ khóa, không phù hợp landing page hoặc không có cơ sở kinh tế thì loại trước khi chấm điểm. Lập ba kịch bản conservative/base/optimistic từ forecast và commission economics; chỉ triển khai khi đủ điều kiện.

## 7. Campaign Strategy Engine

| Campaign type | Phù hợp Vela |
|---|---|
| Search | Rất cao; kiểm soát search intent và CPC |
| Performance Max | Cao khi có tracking và dữ liệu phù hợp |
| Standard Shopping | Có điều kiện: Merchant Center và feed hợp lệ |
| Demand Gen | Trung bình, cần creative |
| Display | Thấp ở giai đoạn đầu |
| YouTube | Giai đoạn sau, cần video |

V1 tập trung Search Ads. Ví dụ cấu trúc (không phải yêu cầu tạo đủ mọi campaign):

```text
Everleaf / US / Search
├── Product Intent
│   ├── Vitamin C Serum
│   ├── Face Moisturizer
│   └── Facial Cleanser
├── Category Intent
│   ├── Hydrating Skincare
│   ├── Dry Skin Products
│   └── Daily Skincare Routine
└── Brand Intent (chỉ khi có quyền)
    ├── Brand Name
    └── Brand Products
```

Mỗi ad group: keyword cùng intent, 1–2 RSA phù hợp, destination URL, negatives. Ngân sách nhỏ thì ưu tiên nhóm có tiềm năng nhất.

| Cấu hình V1 | Đề xuất |
|---|---|
| Network | Search; tắt Search Partners khi test |
| Geo/language | Theo thị trường được phép |
| Match types | Exact + Phrase trước; broad khi tracking phù hợp |
| Bidding | Manual CPC hoặc Maximize Clicks có CPC limit, nếu hỗ trợ |
| Smart Bidding | Khi conversion signal đáng tin cậy |
| Budget | Dựa trên commission economics và authorization |
| Ad schedule / device | Theo dữ liệu thực tế |
| Initial status | PAUSED |

## 8. AI Ads Creative Engine

RSA hỗ trợ tối đa 15 headlines (30 ký tự mỗi headline), 4 descriptions (90 ký tự mỗi description), 2 display URL paths (15 ký tự mỗi path). Còn có sitelinks, callouts, structured snippets, promotion assets và images được phép sử dụng. Xem [RSA API](https://developers.google.com/google-ads/api/docs/responsive-search-ads/create-responsive-search-ads).

Ví dụ creative giả định:

- Headlines: `Vitamin C Face Serum`, `Explore Your Skincare Routine`.
- Description: `Discover vitamin C serums for your daily skincare routine.`
- Sitelinks: Explore Face Serums, Daily Moisturizers, Facial Cleansers, Skincare Collection.

AI cần đa dạng hóa headline theo keyword relevance, mô tả sản phẩm, lợi ích có bằng chứng, CTA và ưu đãi xác minh; không lặp để đạt số lượng. Code kiểm tra độ dài và destination. Không tự bịa claims hoặc giá.

Báo cáo ghi nhận `AssetGenerationService` với `GenerateText`, `GenerateImages` có thể bổ trợ creative tùy campaign/access/version; kiểm tra feature thực tế trước khi dùng. Kết hợp LLM riêng và Google AI, reviewer độc lập.

## 9. Ad Scoring & Review

### Layer 1 — Technical & policy gate

Kiểm tra độ dài assets, URL, destination domain, quyền quảng cáo, claims, product policy, budget authorization và yêu cầu tracking. Lỗi bắt buộc chặn activation.

### Layer 2 — Vela Ad Quality Score

| Tiêu chí | Tối đa | Điểm ví dụ |
|---|---:|---:|
| Keyword relevance | 25 | 23 |
| Landing page alignment | 20 | 19 |
| Purchase intent & persuasion | 20 | 16 |
| Asset diversity | 15 | 13 |
| Clarity & readability | 10 | 9 |
| Factual accuracy | 10 | 9 |
| Tổng | 100 | 89 |

90–100: chuyển validation; 85–89: đạt; 70–84: revise; dưới 70: regenerate. Trọng số và ngưỡng nội bộ, cần hiệu chỉnh theo kết quả thực tế.

### Layer 3 — Google metrics

- Ad Strength: Poor, Average, Good, Excellent (có thể chưa có giá trị); Vela hướng đến Good/Excellent.
- Quality Score: keyword-level diagnostic 1–10.
- Optimization Score: account/campaign optimization recommendations.
- Policy Approval: trạng thái phê duyệt.
- Actual performance: chỉ xuất hiện đầy đủ khi chạy.

Truy vấn `ad_group_ad.ad_strength` sau khi tạo ad. `validate_only` không chấm Ad Strength cho ad chưa tồn tại, cũng không bảo đảm policy approval. Ad Strength không trực tiếp quyết định auction/Ad Rank. Xem [Ad Strength](https://support.google.com/google-ads/answer/9921843?hl=en).

### Layer 4 — Business Performance

Commission, cost, attributable CPA, CVR, profit và reliability của attribution quan trọng hơn điểm creative.

## 10. Tổ chức MCC nhiều brand

MCC là manager account, không chứa campaign trực tiếp. Campaign nằm trong Google Ads client accounts.

| Mô hình | Ưu | Nhược |
|---|---|---|
| Một account tất cả brands | Đơn giản | Khó quản trị khi lớn |
| Account theo market/category | Cân bằng quản lý và mở rộng | Cần routing và phân loại |
| Một account/brand | Tách billing/reporting/access | Nhiều account, phân tán dữ liệu |

Nếu Vela là một advertiser affiliate hợp lệ, cân nhắc nhóm theo market/category. Nếu quản lý thay mặt merchant, dùng account của merchant hoặc account được ủy quyền phù hợp. Không phân tách account để né enforcement hoặc chiếm nhiều vị trí ads trùng lặp.

Theo [MCC limits](https://support.google.com/google-ads/answer/7526520?hl=en), hạn mức active account tùy highest monthly spend trong 12 tháng gần nhất và tính ở top-level manager. Số liệu ghi nhận trong báo cáo: dưới $10.000: 50; $10.000 đến dưới $500.000: 2.500; từ $500.000: không có hạn mức active riêng trong tổng 85.000 accounts (kể cả inactive). Xác minh lại khi triển khai.

```text
VELA-MCC-PRODUCTION
├── VELA-US-BEAUTY-01 (client account)
│   ├── VL-B0001-US-SRCH-PRODUCT-V01
│   ├── VL-B0002-US-SRCH-PRODUCT-V01
│   └── VL-B0003-US-SRCH-CATEGORY-V01
├── VELA-US-FASHION-01
│   ├── VL-B0004-US-SRCH-PRODUCT-V01
│   └── VL-B0005-US-SRCH-CATEGORY-V01
└── VELA-US-HOME-01
    └── VL-B0006-US-SRCH-PRODUCT-V01
```

Có thể phân sub-MCC US, UK, EU khi nhu cầu thực tế yêu cầu. Naming: `VL-{BRAND_ID}-{COUNTRY}-{CHANNEL}-{INTENT}-{VERSION}`. Labels: `BRAND_B0001`, `CATEGORY_BEAUTY`, `VELA_MANAGED`, `STAGE_TESTING`, `STAGE_SCALING`. Database lưu Brand ID ↔ Affiliate Program ID ↔ Customer ID ↔ Campaign ID ↔ Ad Group ID ↔ Ad ID. Không chỉ dựa vào tên.

## 11. Deployment Engine

AI xuất structured Campaign Blueprint, code xây dựng request. Ví dụ schema nội bộ chưa hoàn chỉnh:

```json
{
  "brand_id": "B0001",
  "customer_id": "configured-account-id",
  "campaign_type": "SEARCH",
  "campaign_name": "VL-B0001-US-SRCH-PRODUCT-V01",
  "initial_status": "PAUSED",
  "currency": "USD",
  "daily_budget": 10,
  "target_country": "US",
  "language": "en",
  "bidding": {"strategy": "MAXIMIZE_CLICKS", "max_cpc": 0.30},
  "ad_groups": [{"name": "Vitamin C Serum", "keywords": [{"text": "buy vitamin c serum", "match_type": "EXACT"}], "negative_keywords": [], "responsive_search_ads": []}]
}
```

Budget, permission, complete creatives, URLs và các trường bắt buộc cần hoàn thiện trước deployment. Giá trị chỉ là minh họa.

| Task | API service |
|---|---|
| Create client account | CustomerService |
| Read MCC hierarchy | GoogleAdsService |
| Budget | CampaignBudgetService |
| Campaign | CampaignService |
| Ad group | AdGroupService |
| Keyword | AdGroupCriterionService |
| Geo/language | CampaignCriterionService |
| RSA | AdGroupAdService |
| Assets | AssetService |
| Attach assets | CampaignAssetService |
| Shared negatives | SharedSetService (và các service liên kết) |
| Bulk mutate | GoogleAdsService.Mutate |
| Large batch | BatchJobService |
| Reporting | GoogleAdsService.SearchStream |

Workflow: blueprint → schema/business validation → `validate_only=true` → create PAUSED → read-back & verify IDs → policy/Ad Strength check khi có → launch gate → enable trong budget đã duyệt.

GoogleAdsService.Mutate có thể dùng temporary IDs để liên kết resource trong request; xử lý transaction/partial failure phù hợp. Batch jobs cần kiểm tra từng operation result, tránh duplicate khi retry. Xem [Search campaigns](https://developers.google.com/google-ads/api/docs/campaigns/search-campaigns/getting-started), [Code samples](https://developers.google.com/google-ads/api/samples).

## 12. Conversion Tracking — rủi ro chính

```mermaid
flowchart TD
  G[Google Ads: Click IDs, cost] --> M[Merchant website via authorized affiliate link]
  M --> O[Order on merchant checkout]
  O --> C[Affiliate reporting: Orders and commission]
  C --> V[VELA Attribution Engine]
  G --> V
```

Vela không mặc nhiên sở hữu merchant website/checkout hoặc quyền cài tracking. Shopify Collabs hỗ trợ affiliate links và discount codes nhưng tài liệu công khai không bảo đảm creator nhận được GCLID hay dữ liệu click-level.

| Level | Dữ liệu | Giá trị / giới hạn |
|---|---|---|
| 1 | Brand-level spend vs commission | Khả thi, không chứng minh attribution nếu nhiều nguồn traffic |
| 2 | Campaign-specific tracking/sub-ID nếu được hỗ trợ | Phân biệt nguồn tốt hơn |
| 3 | Click-level conversions được cấp quyền | Hỗ trợ conversion-based Smart Bidding |

Level 1 ví dụ: $100 ads cost, $140 commission không đồng nghĩa $40 profit attributable nếu có organic traffic. Không tự tạo conversions từ dữ liệu tổng hợp không đủ căn cứ. Level 2 cần kiểm tra các parameter/sub-ID do affiliate platform thực sự hỗ trợ. Level 3 cần integration hợp lệ, consent, dữ liệu conversion đủ điều kiện.

Theo nghiên cứu ngày 01/12/2026, integration offline conversion mới từ 15/06/2026 sử dụng Google Data Manager API thay cho `ConversionUploadService.UploadClickConversions`. Xác minh chính sách hiện hành tại [Data Manager API](https://developers.google.com/data-manager/api/devguides/events/google-ads/offline) trước khi triển khai.

Tách các trường `merchant_final_url`, `affiliate_tracking_url`, `tracking_template`, `final_url_suffix`, `resolved_destination`. Kiểm tra display/final destination, parallel tracking, third-party trackers, quyền direct linking. Không dùng bridge pages chỉ để chuyển tiếp người dùng, không giả định mọi affiliate URL đều phù hợp Google Ads. Xem [Destination requirements](https://support.google.com/adspolicy/answer/6368661), [Trademark policy](https://support.google.com/adspolicy/answer/6118).

## 13. Profitability Engine

Mục tiêu là commission thực nhận, không phải tổng merchant sales.

- Net commission/order = AOV × Commission rate × Approval rate.
- Break-even CPC = Net commission/order × Click-to-order CVR.
- Target CPC với margin 25% (tính trên commission, trước overhead) = Break-even CPC × 0,75.
- Expected clicks = Budget / CPC.
- Expected orders = Expected clicks × CVR.
- Expected commission = Expected orders × Net commission/order.
- Expected CPA = CPC / CVR.
- Profit = Commission − Ad spend − Operating cost.
- Commission ROAS = Commission / Ad spend.

### Simulator — default assumptions từ báo cáo

| Input | Giá trị |
|---|---:|
| AOV | $80 |
| Commission | 15% |
| Approval | 90% |
| CVR | 2% |
| CPC | $0,50 |
| Test budget | $300 |

| Output | Giá trị |
|---|---:|
| Net commission/order | $10,80 |
| Break-even CPC | $0,216 |
| Target CPC, 25% margin | $0,162 |
| Expected clicks | 600 |
| Expected orders | 12 |
| Expected CPA | $25 |
| Expected commission | $129,60 |
| Profit trước overhead | −$170,40 |
| Commission ROAS | 0,432x |

Ví dụ đơn $100, commission 10%, CPA $12 → lỗ $2 trước overhead. Mô hình kỳ vọng chưa tính thuế, AI cost, biến động, attribution error và commission delay. Trong bản chat simulator cho phép điều chỉnh AOV $10–300, commission 1–50%, approval 50–100%, CVR 0,1–10%, CPC $0,05–3, budget $50–2.000.

### Brand Opportunity Score (100)

| Tiêu chí | Trọng số |
|---|---:|
| Commission economics | 30 |
| Keyword opportunity | 25 |
| Conversion potential | 20 |
| Landing page quality | 15 |
| Tracking reliability | 10 |

Permission là hard gate độc lập. Research nhiều brand nhưng chỉ test brand đủ điều kiện.

## 14. Performance Monitoring & Optimization

| Resource | Metrics / data |
|---|---|
| Account | Cost, currency, status, optimization score |
| Campaign | Budget, impressions, clicks, conversions |
| Ad group | CPC, CTR, CPA, CVR |
| Ad | Ad Strength, policy, performance |
| Keyword | Cost, CTR, CPC, Quality Score |
| Search term | Search query, clicks, cost, conversions |
| Asset | Metrics, status |
| Segments | Device, geography, date, hour, day of week (tùy report) |

GAQL ví dụ:

```sql
SELECT campaign.id, campaign.name, segments.date,
       metrics.impressions, metrics.clicks, metrics.cost_micros,
       metrics.average_cpc, metrics.conversions, metrics.conversions_value
FROM campaign
WHERE segments.date DURING LAST_30_DAYS
```

Chỉ chọn fields cần thiết; lưu metrics theo đúng account currency/timezone. Search terms không bao phủ mọi search query.

| Trigger | Decision |
|---|---|
| Irrelevant search terms | Review negatives |
| High-cost keywords | Review profitability và CPC |
| Low quality/CTR | Review relevance, creative |
| Good-performing ads | Giữ lại, học từ dữ liệu |
| URL down hoặc partnership expired | Pause campaign liên quan |
| Commission changed | Tính lại break-even CPC |
| Poor performance | Xem xét giảm budget hoặc pause khi đủ dữ liệu |
| Profitable campaigns | Scale có kiểm soát |
| Policy disapproval | Xử lý đúng nguyên nhân |
| Tracking failure | Chặn scaling, kiểm tra dữ liệu |

`RecommendationService` cung cấp recommendations; không tự áp dụng toàn bộ vì mục tiêu Google và lợi nhuận Vela có thể khác. Không thay đổi campaigns liên tục làm nhiễu dữ liệu.

Lifecycle: DISCOVERED → RESEARCHED → QUALIFIED → READY → TESTING → VALIDATED → SCALING. Nhánh PAUSED / REJECTED / ARCHIVED khi không đạt yêu cầu hoặc cần dừng. Xem [Recommendations](https://developers.google.com/google-ads/api/docs/recommendations).

## 15. Portfolio Management & Budget Guard

Ví dụ minh họa dữ liệu portfolio (không phải kết quả thật):

| Brand | Spend | Commission | Profit trước overhead | ROAS | Đề xuất |
|---|---:|---:|---:|---:|---|
| A | $1.000 | $1.800 | $800 | 1,80x | Scale |
| B | $800 | $1.200 | $400 | 1,50x | Scale |
| C | $600 | $780 | $180 | 1,30x | Optimize |
| D | $500 | $450 | −$50 | 0,90x | Investigate |
| E | $400 | $480 | $80 | 1,20x | Optimize |
| F | $300 | $90 | −$210 | 0,30x | Pause review |
| Total | $3.600 | $4.800 | $1.200 | 1,33x | |

Hành động thực tế phụ thuộc attribution, số conversions, commission delay và sample size.

Portfolio allocation minh họa khi đã có brand sinh lời: 60% proven profitable, 25% promising, 10% new tests, 5% reserve. Với $10.000/tháng lần lượt $6.000 / $2.500 / $1.000 / $500. Early-stage cần tỷ trọng test cao hơn.

Budget Guard độc lập kiểm soát campaign, brand, account, MCC, daily/monthly spend. AI chỉ đề xuất trong envelope đã duyệt. Average daily budget không phải hard cap mỗi ngày; với hầu hết campaigns, monthly spending limit thường dựa trên 30,4 lần average daily budget (có ngoại lệ và tác động của budget changes). Campaign total budgets có thể áp dụng cho các campaign/strategy đủ điều kiện. Reporting có độ trễ; pause qua API không phải hard spending cap tuyệt đối.

## 16. Multi-Agent Architecture

```mermaid
flowchart TD
  H[Hermes Orchestrator] --> R[Research Agent]
  H --> K[Keyword Agent]
  H --> S[Strategy Agent]
  H --> C[Creative Agent]
  H --> Q[Reviewer Agent]
  H --> O[Optimizer Agent]
  R --> T[Deterministic Tool Layer]
  K --> T
  S --> T
  C --> T
  Q --> T
  O --> T
  T <--> D[VELA Central Database]
```

| Agent | Trách nhiệm |
|---|---|
| Research | Brand, products, customers, competitor, terms evidence |
| Keyword | Seed, intent, cluster, forecasting analysis |
| Strategy | Campaign structure, targeting, bidding, budget proposal |
| Creative | Headlines, descriptions, assets |
| Reviewer | Scoring, evidence, policy, quality |
| Optimizer | Performance analysis, experiments, scaling proposal |

Tool layer: Google Ads API client, Keyword Planner, Data Manager API, authorized affiliate connector, DB access, deployer, Budget Guard, reporting. AI suy nghĩ và đề xuất; code kiểm tra, thực thi và lưu. Code xử lý API, crawl, deduplicate, calculation, length check, schema validation, budget enforcement, mutations và metrics.

Google Ads MCP Server, Developer Assistant và agent skills có thể dùng cho research/debugging/account analysis; MCP mutation support và confirmation workflow phải kiểm tra theo bản hiện hành. Production ưu tiên Python SDK, REST dùng debug, Hermes orchestrates. Không cấp quyền mutation tùy ý cho LLM. [MCP integration](https://developers.google.com/google-ads/api/docs/developer-toolkit/mcp-server).

## 17. End-to-end Workflow

```mermaid
flowchart TD
  I[Brand input] --> R[Research: brand, keywords, permission]
  R --> Q[Qualification: economics, forecast, opportunity score]
  Q -->|Fail| X[Reject or request missing evidence]
  Q -->|Pass| P[Campaign blueprint]
  P --> C[Generate creative and review]
  C -->|Revise| C
  C -->|Pass| D[Dry run and create PAUSED]
  D --> L[Launch gate and budget guard]
  L --> M[Harvest ads metrics and affiliate data]
  M --> O[Optimization decision]
  O -->|Scale or optimize| L
  O -->|Pause| X
```

Pipeline xử lý song song nhiều brand: Research Queue → Keyword Queue → Strategy Queue → Creative Queue → Deployment Queue. Mỗi stage có concurrency/rate-limit riêng, retry/backoff, cache, persisted status và idempotency. Không cần xong brand A mới bắt đầu brand B. Keyword Planning có hạn mức riêng nghiêm ngặt; tránh gọi lặp cùng seed/market và không vượt quota.

## 18. Vận hành 24/7

| Task | Cadence đề xuất |
|---|---|
| Budget Guard | 5–15 phút |
| URL / campaign status | 30–60 phút |
| Google Ads metrics | 1–3 giờ |
| Affiliate stats | 3–6 giờ, tùy API được phép |
| Commission reconciliation | Hằng ngày |
| Search term / profitability analysis | Hằng ngày |
| Creative review | 3–7 ngày hoặc đủ dữ liệu |
| Budget redistribution | Hằng tuần hoặc đủ dữ liệu |
| Keyword refresh | 7–30 ngày |
| Portfolio review | Hằng tuần |
| API health & quota | Liên tục |

Harvest thường xuyên không đồng nghĩa mutate thường xuyên; tối ưu khi đủ evidence.

## 19. Database Architecture

PostgreSQL đề xuất:

| Table | Nội dung |
|---|---|
| brands | Master data |
| affiliate_programs | Commission, permissions, terms |
| brand_research | Research, evidence |
| landing_pages | URL, content, health |
| keyword_ideas | Research results |
| keyword_metrics | Volume, bid estimates, history |
| keyword_clusters | Intent, groups |
| google_ads_accounts | MCC/client mappings |
| campaign_blueprints | Plans, versions |
| campaigns | Campaign resources |
| ad_groups | Ad group resources |
| ads | Creative, Ad IDs |
| ad_reviews | AI scores, Google scores, policy |
| performance_daily | Daily metrics |
| search_terms | Query data |
| affiliate_orders | Orders and commission |
| conversion_attribution | Mapping to ads, confidence |
| brand_profitability | Profit and attribution caveats |
| budget_allocations | Budget envelope |
| optimization_actions | Changes, rationale |
| task_runs | State, retry, output |
| audit_logs | API and decision history |

Mỗi task có ID, input/output, state, timestamps, model version, rationale. Reconcile ambiguous mutation results trước retry; tránh duplicate. Website content và LLM outputs là untrusted data, không phải system instruction. Không lưu credentials vào logs.

## 20. Project Structure (proposal)

```text
vela/
├── AGENTS.md
├── INIT.md
├── modules/
│   ├── collabs/
│   └── google_ads/
│       ├── clients/
│       │   ├── google_ads_client.py
│       │   ├── keyword_planner.py
│       │   └── data_manager_client.py
│       ├── intelligence/
│       │   ├── brand_research.py
│       │   ├── keyword_research.py
│       │   ├── campaign_strategy.py
│       │   ├── creative_generator.py
│       │   └── creative_reviewer.py
│       ├── deployment/
│       │   ├── account_manager.py
│       │   ├── campaign_builder.py
│       │   ├── validator.py
│       │   └── deployer.py
│       ├── optimization/
│       │   ├── search_terms.py
│       │   ├── bid_optimizer.py
│       │   ├── budget_allocator.py
│       │   └── budget_guard.py
│       ├── reporting/
│       │   ├── metrics_harvester.py
│       │   ├── attribution.py
│       │   └── profitability.py
│       ├── workflows/
│       ├── prompts/
│       ├── schemas/
│       └── tests/
├── orchestration/
├── database/
├── config/
├── docs/google_ads/
├── scripts/
├── handoffs/
└── data/
```

Đây là đề xuất kiến trúc, không phải repo đã được kiểm tra hoặc thay đổi.

## 21. Technology Stack

| Component | Recommendation |
|---|---|
| Language | Python |
| Ads integration | Official Google Ads Python SDK |
| AI orchestration | Hermes |
| LLM | Model-agnostic provider adapter |
| Structured outputs | JSON Schema / Pydantic |
| Database | PostgreSQL |
| Queue | Redis + worker queue |
| Scheduler | APScheduler hoặc Celery Beat |
| Web research | HTTP parser; browser khi cần và được phép |
| Internal API | FastAPI |
| Dashboard | FastAPI + React |
| Logging | Structured JSON logs |
| Deployment | Docker Compose hoặc native services |
| Conversion | Google Data Manager API |

Model rẻ như DeepSeek có thể benchmark cho keyword classification và creative generation; dùng model mạnh hơn cho strategy/review khi cần. Tách model adapter. API worker có thể chạy trên máy Vela hoặc server 24/7 bằng credentials hợp lệ, không cần GPM/rotating proxy.

## 22. Roadmap & MVP

| Phase | Scope | Deliverable |
|---|---|---|
| 0 | API foundation: MCC, Cloud, OAuth, access, test account | Read MCC hierarchy |
| 1 | Brand/permission/tracking qualification | Xác định brand đủ điều kiện |
| 2 | Keyword Intelligence | Một brand → keyword research output |
| 3 | Campaign Factory | Blueprint + RSA + review |
| 4 | Automated Deployment | Campaign PAUSED và verify |
| 5 | Live Test & Performance | Controlled spending, attribution, Budget Guard |
| 6 | Multi-brand Scaling | Queues, allocation, optimization |

MVP: 5 brands đủ điều kiện, thị trường US, Search Ads, 1 MCC, client accounts theo nhu cầu. Tự động research, keywords, strategy, creative, scoring, paused deployment, harvest và profitability report; Budget Guard bắt buộc. Chỉ mở rộng 20/100+ brands sau khi xác nhận pipeline, quyền và dữ liệu đáng tin cậy.

## 23. Feasibility Assessment

| Component | Điểm đề xuất |
|---|---:|
| MCC/account management | 95% |
| Keyword research | 95% |
| Campaign planning | 90% |
| Creative generation | 95% |
| Ad review | 85% |
| Deployment | 95% |
| Harvesting | 95% |
| Affiliate conversion attribution | 45% |
| Autonomous optimization | 75% |
| Portfolio allocation | 85% |

Điểm chủ quan của báo cáo, không phải benchmark thực nghiệm. Phần khó nhất là attribution đáng tin cậy, sau đó tối ưu lợi nhuận; không scale trước khi xác định giới hạn dữ liệu.

## 24. Official References

| Tài liệu | URL |
|---|---|
| Google Ads API | https://developers.google.com/google-ads/api |
| Release notes | https://developers.google.com/google-ads/api/docs/release-notes |
| Access levels | https://developers.google.com/google-ads/api/docs/api-policy/access-levels |
| Quickstart | https://developers.google.com/google-ads/api/docs/get-started/introduction |
| Create account | https://developers.google.com/google-ads/api/docs/account-management/create-account |
| MCC limits | https://support.google.com/google-ads/answer/7526520?hl=en |
| Keyword Planning | https://developers.google.com/google-ads/api/docs/keyword-planning/overview |
| Forecast metrics | https://developers.google.com/google-ads/api/docs/keyword-planning/generate-forecast-metrics |
| Search campaigns | https://developers.google.com/google-ads/api/docs/campaigns/search-campaigns/getting-started |
| RSA | https://developers.google.com/google-ads/api/docs/responsive-search-ads/create-responsive-search-ads |
| Ad Strength | https://support.google.com/google-ads/answer/9921843?hl=en |
| Recommendations | https://developers.google.com/google-ads/api/docs/recommendations |
| Google Ads MCP | https://developers.google.com/google-ads/api/docs/developer-toolkit/mcp-server |
| Data Manager offline conversions | https://developers.google.com/data-manager/api/devguides/events/google-ads/offline |
| Python examples | https://developers.google.com/google-ads/api/samples |
| Destination policy | https://support.google.com/adspolicy/answer/6368661 |
| Trademark policy | https://support.google.com/adspolicy/answer/6118 |

Các link trên được giữ từ báo cáo gốc; phiên lưu trữ không kiểm tra lại từng URL hoặc thông tin phiên bản.

## 25. Kết luận và hướng phát triển

VELA nên là AI-powered Affiliate Performance Marketing System, gồm Affiliate Engine, Brand Intelligence Engine, Campaign Factory, Ads Execution Engine, Attribution & Profit Engine và Portfolio Optimization Engine, điều phối qua Hermes. Lợi thế dài hạn là dữ liệu tích lũy có chất lượng: brand/product/keyword nào hiệu quả, creative nào phù hợp, CPC nào chấp nhận được, và attribution đáng tin cậy đến đâu.

Thứ tự tiếp theo:

1. Thiết lập MCC và Google Cloud API access.
2. Xây dựng Keyword Research Tool độc lập dùng dữ liệu thật.
3. Kiểm tra tracking affiliate orders của một brand được phép.
4. Xây dựng AI Campaign Factory cho brand đó.
5. Deploy campaign PAUSED qua API.
6. Hoàn thiện Budget Guard và chạy live test trong ngân sách được duyệt.
7. Tích hợp workflows vào Hermes.

**Giới hạn:** Chưa kiểm tra MCC thực tế, API access, repo hiện tại, dữ liệu affiliate có thể truy cập hoặc integration conversion. Các trọng số, lịch chạy, ngân sách, schema, model và cấu trúc account là đề xuất cần pilot. Không kích hoạt bất kỳ quảng cáo nào từ báo cáo này. Khả năng attribution affiliate conversion là điều chưa xác minh có ảnh hưởng lớn nhất.
