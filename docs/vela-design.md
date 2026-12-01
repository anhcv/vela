# Vela · Kiến trúc và quyết định sản phẩm

Ngày 28/11/2026, giờ Việt Nam. Chủ vận hành là Anh. Đây là thiết kế cho Shopify Collabs, network đầu tiên của Vela. Xem [bộ máy của mentor](collabs-agent-reference.md) để hiểu nguồn gốc các khâu và [hướng dẫn vận hành](operations.md) để biết chức năng nào chạy được.

## Cập nhật 01/12/2026 — thay đổi so với thiết kế 28/11

- **Tự động hoá đã vượt giả định ban đầu.** Thiết kế 28/11 giả định người vận hành thao tác UI cho profile, đăng ký, nối IG và nộp đơn. Runtime hiện tự làm profile/signup/Collabs/IG; `ap_apply` nộp qua API đã xác minh. Lý do: API Collabs và luồng Shopify đã kiểm chứng live; vẫn giữ ranh giới người cho login/MFA/challenge/OTP.
- **Mốc 1.000 tài khoản/ngày vẫn là giả thuyết.** Thực tế đã chạy 40 identity: 38/40 `waiting_social`, 29/40 IG, 290 application. Giới hạn thật là token Clonefbig, proxy ~8–10 hard session và quota 10 application/tuần/account, không phải năng lực code.
- **Các câu “chưa có trong code” trong bảng 29/11 đã lỗi thời** (profile/identity, IG, apply, sync đã có). Giữ nguyên bảng làm lịch sử; trạng thái hiện tại ở [status](status.md) và [báo cáo 01/12](reports/2026-12-01-system-status.md).
- **Chi phí đắt nhất là token/proxy**, không phải LLM; mọi bước lặp chạy tool Python, AI chỉ draft free-text và đọc incident.

## Mục tiêu và số đo

Anh đã chốt ba mốc, Google Ads là kênh traffic duy nhất cho thử nghiệm, đã có MCC, tổng ngân sách thử Ads là **20.000.000 VND**, bid muốn thử **500–800 VND**. Mức lỗ chấp nhận mỗi ngày còn mở. GPM và proxy Mỹ là cách Anh đề nghị để tách phiên. Việc tách phiên có ích về mặt vận hành trình duyệt nhưng không thay đổi điều kiện truy cập của Shopify. Đơn vị kinh doanh chính là một **partnership giữa creator và brand**. Một brand có thể xuất hiện ở nhiều partnership.

| Mốc | Cách đếm và quyết định nó phục vụ |
|---|---|
| Được duyệt **và có link** | Trong từng lứa hồ sơ theo ngày nộp, đếm cặp creator–brand duy nhất đã được duyệt và có link. Chia cho số cặp đã nộp để tính tỷ lệ có link. Báo riêng đang chờ, bị từ chối, được duyệt nhưng thiếu link. So ở cùng tuổi hồ sơ để tránh kết luận lứa mới kém hiệu quả. |
| Có đơn hợp lệ | Đếm partnership phát sinh ít nhất một đơn hợp lệ và tỷ lệ trên số partnership đã được thử Ads. Định nghĩa đơn, ngày ghi nhận, hoàn một phần/toàn phần theo nguồn. Ghi riêng phần thiếu mapping. |
| Danh mục có lãi | Tổng hoa hồng thuộc về Vela sau điều chỉnh trừ toàn bộ Ads, phần chia creator nếu có, phí và chi phí vận hành. Bao gồm cả brand tiêu tiền không có đơn. Đối chiếu tiền về theo payout riêng để biết vốn đang bị giữ. Mỗi báo cáo phải nói rõ khoản chi nào đã có dữ liệu. |

**1.000 tài khoản/ngày × 10 hồ sơ/tài khoản = 10.000 hồ sơ/ngày** là giả thuyết khối lượng của mentor. Nếu 10%, 25%, 50% số hồ sơ lần lượt được duyệt và có link, một lứa 10.000 hồ sơ cho 1.000, 2.500, 5.000 partnership sau khi có kết quả. Ở mức 25%, 10 lần nộp chỉ cho kỳ vọng 2,5 link/tài khoản. Mục tiêu dài hạn 10.000–50.000 tài khoản × 10 **link thành công** tương ứng 100.000–500.000 partnership, khác với 10 lần nộp mỗi tài khoản. Tỷ lệ thực, thời gian chờ và khả năng tiếp cận creator chưa được đo.

## Đường vào Collabs quyết định thiết kế

Shopify ghi rõ hiện creator chỉ tạo được tài khoản Collabs qua lời mời trực tiếp hoặc đơn đăng ký với merchant. Với đường nộp đơn, creator phải được duyệt mới hợp tác được. Hồ sơ Instagram liên kết phải là Creator hoặc Business. Vì vậy mô hình dữ liệu cho phép đơn xuất hiện **trước** partnership và link. Community Guidelines yêu cầu creator thật, nội dung gốc, khán giả do họ xây dựng. [Thiết lập tài khoản](https://help.shopify.com/en/manual/promoting-marketing/collabs/creators/setup) · [Community Guidelines](https://help.shopify.com/en/manual/promoting-marketing/collabs/creators/community-guidelines)

Điều 1 của Collabs Terms cấm truy cập hoặc giám sát bằng robot/phương tiện tự động và vượt giới hạn kỹ thuật. Điều 4 giao cho merchant quyền đặt điều kiện chương trình. Vì thế bản local nhận file do người có quyền cung cấp, soạn nháp từ dữ kiện thật và nhận kết quả nộp/duyệt từ người vận hành. Chủ tài khoản thực hiện bước đăng nhập, liên kết, nộp và lấy link trên giao diện chính thức. Tích hợp trực tiếp chỉ đưa vào thiết kế triển khai khi có kênh được Shopify cho phép với quyền tương ứng. Quyền chạy paid search, brand bidding, direct linking và quyền dùng tài sản sáng tạo phải đọc theo từng offer. Số lượng brand không làm thay đổi từng hợp đồng. [Collabs Terms §1 và §4](https://collabs.shopify.com/terms)

## Một lượt vận hành

### Bản đồ thực thi cập nhật 29/11/2026

Theo trao đổi Anh chuyển từ mentor ngày 28/11, công cụ mẫu dùng trình duyệt khi tạo tài khoản và nối Instagram. Mentor cho biết apply, lấy link và harvest dùng API. Chưa có tài liệu về API, quyền của Vela hay mẫu phản hồi cho những bước này. Con số 80–90 trường là lời mentor mô tả. Chọn trường ngay ở truy vấn chỉ giảm lưu lượng nếu API hỗ trợ, còn lọc sau khi tải chỉ giảm lượng lưu trữ.

| Bước | Cách thực hiện trong Vela (bảng 29/11, giữ lịch sử) |
|---|---|
| Chuẩn bị identity và profile | Dự kiến sinh lô đầu 1.000 identity gồm tên họ kiểu Mỹ, địa chỉ `@insightapps.io` và hard session ID; tự bổ sung lô khi hết identity chưa dùng. Anh quản lý domain và đã thiết lập catch-all về một mailbox chung. Với mỗi identity được giữ chỗ, ghép session ID vào proxy Evomi, gọi GPM API tạo profile, lưu mapping và đánh dấu đã dùng. Mỗi identity chỉ gắn một profile và dùng xuyên suốt cho account và application của profile đó. **Cập nhật 01/12:** bản 29/11 ghi “chưa có trong code”, nay **đã có** (`prepare_shopify_pilot`, `sp_run`, `ig_run`, `chain_run`). Lý do: đã kiểm chứng live 40 identity. Creator thật và quyền dùng danh tính vẫn phải xác minh trước khi dùng Collabs. |
| Ghi nhận creator, email, tham chiếu profile và kết quả liên kết | Code local/DB. Schema hiện có creator ID và tham chiếu ủy quyền. Email, profile và định danh liên kết riêng là phần cần bổ sung. |
| Đăng ký qua lời mời/form merchant, đăng nhập Shopify, xác minh, cấp quyền Instagram | Người sở hữu thao tác trên giao diện chính thức. Qua đường form, đơn đầu tiên có thể đồng thời là bước vào Collabs. Không có khâu nào trong thiết kế buộc phải dùng AI lái chuột. |
| Rà catalog, lọc trùng, phân công brand | Code và SQL. CLI hiện chống trùng theo cặp creator–brand. Quy tắc một brand cho toàn bộ creator cần thêm khóa phân công theo định danh brand chuẩn hóa. Khi lưu draft phải giữ chỗ nguyên tử. Khi trạng thái gửi chưa rõ phải đối soát trước khi mở lại. |
| Xem form, soạn nội dung, gửi | Người vận hành lấy câu hỏi qua UI. Code gửi riêng câu hỏi và dữ kiện đã chọn sang API model để soạn nháp. **Cập nhật 01/12:** người vận hành vẫn duyệt chính sách/brand, nhưng `ap_apply --commit` đã nộp qua API và `ap_sync` đọc kết quả; không cần người bấm nộp từng form. |
| Đọc kết quả duyệt, lấy link, đơn và hoa hồng | Hiện lấy từ UI hoặc file được cung cấp, sau đó nhập local. Nếu có API được cấp đúng quyền thì code đọc trạng thái, link và các trường cần đối soát. |
| Mua traffic | Đề xuất dùng Google Ads API để tạo campaign ở trạng thái PAUSED trong tài khoản quảng cáo con, gắn ngân sách, nhóm, từ khóa, mẫu ads và URL đích được phép. Khi được duyệt mới bật, sau đó đọc clicks và chi phí. MCC quản lý quyền truy cập. Bản hiện tại chỉ phân tích file. [Google Ads Search campaigns](https://developers.google.com/google-ads/api/docs/campaigns/search-campaigns/getting-started) |
| Đối soát và gửi tín hiệu về Google | Code/SQL nối theo partnership, ngày và tiền tệ. Để quy một đơn về click, cần đối ứng do merchant/tracking được phép cung cấp, chẳng hạn mã click đi đến checkout và được trả cùng mã đơn. Chỉ có số liệu tổng thì giữ phân tích ở cấp partnership. Với tích hợp mới dùng Data Manager API để gửi offline conversion, lưu transaction ID, thời điểm, giá trị hoa hồng, tiền tệ và kết quả nhập. Dùng lại ID để điều chỉnh giá trị khi hoàn. Đặt mục tiêu conversion phù hợp nếu dùng Smart Bidding. [Google offline conversions](https://developers.google.com/google-ads/api/docs/conversions/upload-offline) · [Điều chỉnh](https://developers.google.com/data-manager/api/devguides/events/google-ads/conversion-adjustments) |

**Cập nhật 01/12/2026:** câu gốc 28/11 này đã lỗi thời. Runtime hiện tự tạo GPM profile, Shopify account, onboarding Collabs, nối IG (khi có token) và nộp đơn qua API; `ap_sync` lấy trạng thái/link. Vẫn chưa ghi Google Ads và vẫn giữ người cho MFA/challenge/OTP. Lý do thay đổi: API Collabs và luồng Shopify đã kiểm chứng live; giới hạn thật còn lại là token Clonefbig, proxy ~8–10 session và quota 10 application/tuần.

1. **Nhập danh mục.** Lưu bản gốc ở `resources/`. Khi đọc trực tiếp `brand.xlsx`, sheet đầu có 44.081 dòng mà trường link mang scheme HTTPS, chỉ 18.992 chuỗi URL HTTPS phân biệt. Trong nhóm này, 22.036 dòng thiếu tên store. Đây là số đếm chuỗi tại file, chưa xác nhận link còn hiệu lực hay brand đang nhận đơn. Nhập theo nguồn, giữ ID, xử lý trùng và xung đột trước khi phân việc.
2. **Chọn chương trình và chủ hồ sơ.** Người vận hành ghi creator, nguồn quyền sử dụng hồ sơ và brand phù hợp. Lưu phiên bản điều kiện, thị trường, kênh và quyền được xác nhận. Catalog là danh sách cơ hội. Việc có URL chưa cấp quyền mua traffic.
3. **Chuẩn bị và nộp.** Người vận hành cung cấp câu hỏi của từng form và dữ kiện creator đã xác minh. AI chỉ soạn nội dung có dẫn chứng. Trường thiếu đưa về người thật. Người vận hành rà lại, nộp qua UI, ghi nhận kết quả cùng creator và brand. Phân biệt sửa bản nháp với việc nộp lần nữa.
4. **Duyệt và chạy thử Ads.** Nhập quyết định, link và điều kiện còn hiệu lực. Agent Ads chỉ đưa offer đủ quyền paid search vào danh sách xét mua traffic. Lưu cả hạn chế theo keyword/thương hiệu, đích đến, nội dung, lãnh thổ và thời hạn trước khi bật thật. Landing page phải có giá trị riêng, Google nêu trang trung gian chỉ chuyển khách sang site khác là trường hợp bị từ chối. [Google Ads destination policy](https://support.google.com/adspolicy/answer/16427718?hl=en)
5. **Kết sổ.** Nhập chi phí Ads và commission/payout theo nguồn. Merchant có thể xuất Sales report. Hãy kiểm tra dữ liệu thực sự được chia sẻ có chi tiết đến partnership, ngày hay đơn. Nếu chỉ có tổng theo ngày, đối soát đúng mức đó. Commission pending có thể bị hủy khi hoàn đơn, thời gian giữ do merchant đặt là 1–90 ngày. [Xuất Sales report từ phía merchant](https://help.shopify.com/en/manual/promoting-marketing/collabs/merchants/managing-creators) · [Thanh toán cho creator](https://help.shopify.com/en/manual/promoting-marketing/collabs/creators/payments)

## Quyết định về Ads và tiền

20 triệu là trần cho cả đợt thử, chưa phải ủy quyền chi qua phần mềm. Nếu CPC **thực trả bình quân** bằng 500–800 đồng và dùng hết ngân sách, số click là khoảng **25.000–40.000**. Bid đưa vào hệ thống chưa dự báo được CPC thực, lượng impression hay số đơn. Rải đều trên 10.000 partnership chỉ còn 2,5–4 click/partnership. Với mức vốn này, đề xuất dùng lứa nhỏ có quyền chạy rõ ràng và cùng một thị trường để nhận đủ tín hiệu trước khi mở lứa kế.

Ví dụ minh họa cho một offer trả ròng 80.000 đồng/đơn hợp lệ. Ở CPC 800 đồng, tỷ lệ chuyển đổi hòa vốn Ads là 800 / 80.000 = **1%**, trước chi phí vận hành. Nếu phần Vela được giữ chỉ bằng một nửa, ngưỡng thành **2%**. Dùng hoa hồng ròng thực tế để xếp thứ tự offer. Agent Ads có trách nhiệm đo theo lứa và cả danh mục, giải thích đủ dữ liệu hay còn chờ, đề xuất giữ/dừng/thử tiếp kèm số tiền chịu rủi ro. Giai đoạn đầu người vận hành duyệt chi.

Quyết định trước lần bật Ads đầu tiên gồm tổng cam kết mỗi lứa, ngân sách ngày và mức lỗ dừng. Hai mức sau khác nhau do hoa hồng báo trễ. Khi chưa có ngưỡng lỗ, bản chạy đầu chỉ phân tích và đề xuất. Google cho biết với phần lớn campaign, tiền tính trong một ngày có thể tới 2 lần ngân sách ngày trung bình. Cần cộng tất cả campaign và chừa biên cho độ trễ báo cáo nếu muốn giới hạn rủi ro ở cấp danh mục. Với Google Ads API mới, quyền truy cập dựa trên Google Cloud project, OAuth và access level. Developer token trong tài liệu mentor là cơ chế cũ. MCC Anh đã có sẽ dùng để quản lý các tài khoản con. [Giới hạn chi tiêu](https://support.google.com/google-ads/answer/10486637) · [Cơ chế quyền Google Ads API](https://developers.google.com/google-ads/api/docs/api-policy/developer-token)

## Máy chạy và vai trò các agent

| Thành phần | Nhiệm vụ | Khi thành phần dừng |
|---|---|---|
| Codex | Cùng Anh thiết kế, sửa code, chạy kiểm thử, bảo trì repo. Desktop có tác vụ định kỳ với project local khi máy bật và app đang chạy. Web dùng file tải lên/kết nối. CLI có `codex exec` cho script. | Tiến trình Python chạy riêng vẫn dùng được DB và điều khiển qua kênh đã cấu hình. [Scheduled tasks](https://learn.chatgpt.com/docs/automations?surface=app) · [Codex CLI](https://learn.chatgpt.com/docs/non-interactive-mode) |
| Vela core | Quy tắc nghiệp vụ, ID, số liệu và trạng thái pause nằm ở code/SQLite. CLI là điểm vào chung. Chạy nhập, tổng hợp, kiểm tra quyền và lập báo cáo bằng code xác định. | Khởi động lại từ DB. File báo cáo là ảnh chụp tại một thời điểm. |
| Trợ lý hồ sơ | Đọc một bộ câu hỏi và tập dữ kiện được phép dùng. Đề xuất câu trả lời để người vận hành duyệt. Theo dõi câu thiếu dữ kiện, tỷ lệ chấp nhận bản nháp và chi phí. | Vẫn có thể soạn tại local và ghi nhận hồ sơ thủ công. |
| Chuyên viên Ads | Nối spend với partnership, kiểm tra quyền traffic và độ trễ doanh thu, nêu nơi đang đốt vốn và trả báo cáo danh mục. Pha sau mới nối MCC ở chế độ đọc, rồi mới cân nhắc thay đổi campaign có hạn mức. | Google tiếp tục chạy campaign đã bật. Pause local chỉ tác động Vela. Cần lối tạm dừng trực tiếp trong Google Ads. |
| Telegram hoặc Hermes | Bản đầu có bot lệnh cố định. Hermes là lựa chọn khi Anh muốn hỏi tự nhiên và dùng model linh động. Chỉ cấp cho bot những thao tác Vela đã định nghĩa. Một bot token do một tiến trình polling quản lý. | Worker nghiệp vụ local vẫn dùng độc lập. Telegram gián đoạn thì xem CLI. |

**Có cần Hermes riêng?** Giai đoạn xây dựng có thể chỉ dùng Codex. Muốn điều hành từ điện thoại khi chat đóng thì cần một tiến trình thường trú trên máy. Có thể chọn Telegram console của Vela hoặc gateway Hermes gọi cùng CLI. Hermes hỗ trợ Telegram long polling đi ra, allowlist theo user ID và lịch chạy script không gọi LLM. Một lịch chỉ có một chủ sở hữu. Trên Windows native, chế độ tự khởi động chuẩn của Hermes gắn với **lúc đăng nhập**. Nếu yêu cầu phục hồi sau mất điện khi Anh đang đi xa, phải thử khởi động lại máy mà chưa đăng nhập. Chưa xác minh Hermes của Anh cài native hay WSL. [Telegram](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/telegram) · [Windows native](https://hermes-agent.nousresearch.com/docs/user-guide/windows-native) · [Cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron)

## Chọn model theo chi phí một bản nháp đạt

Giá đối chiếu ngày 28/11/2026. Ví dụ cùng 10.000 lượt văn bản, mỗi lượt 2.000 token input chưa cache và 300 token output tính phí. Tổng là 20 triệu input, 3 triệu output. Không gồm thuế, tool, retry, lưu cache hay các vòng hội thoại khác. Một hồ sơ thật có thể cần nhiều lượt.

| Dịch vụ | USD / 1M input chưa cache | USD / 1M output | Tiền cho ví dụ | Công việc phù hợp |
|---|---:|---:|---:|---|
| DeepSeek `deepseek-flash`, thấp điểm | 0,15 | 0,60 | 4,80 USD | Soạn tương tác hoặc xử lý lô vào giờ rẻ |
| Cùng model, cao điểm | 0,30 | 1,20 | 9,60 USD | Phản hồi ngay khi cần |
| Gemini `gemini-2.5-flash-lite`, Standard | 0,10 | 0,40 | 3,20 USD | Model đối chứng cho bản nháp tương tác |
| Cùng Gemini, Batch API | 0,05 | 0,20 | 1,60 USD | Phân loại/soạn nháp có thể chờ, mục tiêu trả kết quả 24 giờ |

Giờ cao điểm DeepSeek theo giờ Việt Nam là 08–11 giờ và 13–17 giờ, thứ Hai đến thứ Sáu trừ ngày lễ Trung Quốc. Giá cache hit đầu vào là 0,003/0,006 USD mỗi triệu token thấp/cao điểm. Giá Batch đòi hỏi gửi qua Batch API riêng. Script tương tác dùng Standard. Đề xuất chấm mù cùng 100 form đã ẩn danh qua hai model. Đếm bản dùng được, dữ kiện sai, phút biên tập, độ trễ và tổng chi phí kể cả chạy lại. Đổi provider qua cấu hình sau khi đo. Các việc như cộng chi phí, lọc trùng, Telegram status dùng code thuần. [DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing/) · [Gemini pricing](https://aistudio.google.com/docs/pricing#gemini-2.5-flash-lite) · [Gemini Batch](https://aistudio.google.com/docs/batch-api)

## Dữ liệu, bảo trì và các ngưỡng nâng cấp

| Vị trí | Chủ sở hữu và nội dung |
|---|---|
| `README.md`, `PLAN.md` | Điểm vào session và tiến độ hiện tại. Cập nhật khi thay đổi phạm vi hay hoàn tất một mốc. |
| `docs/`, `handoffs/` | Tài liệu tham chiếu, quyết định kiến trúc, runbook và vấn đề đang điều tra. Handoff cũ về GPM là ca riêng. |
| `resources/` | Bản gốc của mentor và workbook. Không ghi đè khi nhập. |
| `src/vela/`, `scripts/`, `tests/` | Mô hình và CLI chung, bộ chuyển đổi theo nguồn, kiểm thử hồi quy cho ID, tiền và quyền. Khi đổi định dạng công bố phiên bản schema và lệnh migration trước khi triển khai vào DB có dữ liệu. |
| `.local/` | DB, CSV đã nhập/xuất, số liệu và báo cáo thực. Để ngoài Git. Dữ liệu cá nhân, khóa và dữ liệu thanh toán chỉ cấp cho đúng tiến trình. |

Một máy, ít tiến trình ghi: SQLite là lựa chọn đầu. Dùng khóa ổn định cho creator, brand, partnership và sự kiện tài chính. File Excel chỉ là đầu vào/xuất báo cáo. Trong phiên bản có worker tự động, thêm bảng jobs với khóa chống tạo trùng, hạn giữ việc, trạng thái, lần thử và mốc sửa cuối, cùng nhật ký tác động bên ngoài. Với tác động đã gửi mà mất phản hồi, chuyển chờ đối soát. Chỉ thử lại sau khi xác nhận kết quả cũ. Chuyển PostgreSQL khi cần nhiều máy cùng ghi, có nghẽn khóa đo được hoặc yêu cầu phục hồi cao hơn khả năng một máy. Tránh tạo một browser, DB hay agent riêng cho mỗi creator.

Số partnership mục tiêu dùng để test kích thước dữ liệu. Với 500.000 partnership và 1% có biến động mỗi ngày, có 5.000 partnership cần cập nhật/ngày. Đo bản ghi/giây, thời gian chờ, lỗi trùng và thời gian khôi phục trên dữ liệu mô phỏng trước khi mua thêm máy. Trước khi tăng media spend, cần đo được chi phí/partnership có link, chi phí/đơn hợp lệ, lãi theo lứa đã qua kỳ hoàn và số ngày vốn bị giữ. Một phần trăm là giả định thử tải.

## Những quyết định còn mở

1. Anh có mẫu đã ẩn danh của **một form, một link đã duyệt, điều khoản paid search và một dòng đối soát sale/payout** từ cùng một partnership không? Chúng quyết định schema, nội dung AI được dùng và độ chính xác khi nối Ads.
2. Ngày đầu Anh chấp nhận **mất tối đa bao nhiêu đồng**, tổng mức cam kết mỗi đợt là bao nhiêu, và số ngày chờ hoa hồng trước khi đánh giá? Đề xuất chốt bằng VND trước khi bật chi tiêu. Ngưỡng lỗ bằng tiền khác với bid.
3. Hermes cài native hay WSL, máy có cần tự phục hồi **trước khi ai đó đăng nhập Windows** và Anh muốn nhận thông báo nào qua Telegram? Đề xuất ban đầu là lỗi nhập, chạm hạn mức, báo cáo ngày và partnership bị dừng.
4. Quyền dữ liệu/quyền dùng kênh, thị trường, tiền tệ nguồn và phần chia Vela thực giữ của lứa thử là gì? Một biên bản mẫu giúp tách lãi của Vela khỏi tiền của đối tác.
