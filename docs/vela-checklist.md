# Checklist xây dựng và vận hành Vela

Cập nhật **01/12/2026**. Đây là checklist nghiệm thu, không phải báo cáo đã xong mọi bước. Trạng thái hiện tại: [status](status.md) và [báo cáo 01/12](reports/2026-12-01-system-status.md). Các mục từ “Giai đoạn 1” trở xuống giữ **mốc 30/11** làm lịch sử; mục “Nghiệm thu runtime tối ưu” và “Kế hoạch triển khai còn lại” ở cuối là hiện hành.

## Kết quả cần đạt và thứ tự

- [x] **Giai đoạn 1 (01/12):** 38/40 ID tới `waiting_social`; **29/40** đã nối IG `waitlist_ineligible` (`0001`–`0019`, `0021`–`0030`). Còn `0034`/`0035` 405 và 11 ID chờ token Clonefbig.
- [x] **Giai đoạn 2 (01/12):** 29 creator; **290 application** (3 approved, 286 submitted, 1 declined); 1 affiliate link; 29 account đủ 10/10 tuần. Còn 110 app cho 11 ID chưa có IG.
- [ ] **Giai đoạn 3:** xác nhận điều kiện offer, thử Google Ads trong ngân sách/mức rủi ro, đối soát hoa hồng và chi phí. Chưa nối MCC/Ads.
- [ ] **Giai đoạn 4:** ổn định vận hành, scheduler/Telegram, đo hiệu quả và chỉ mở 50/ngày khi có thêm proxy + số dư token.

Đã có lõi Python/SQLite, CLI nghiệp vụ, bộ nhập catalog, soạn draft offline và adapter DeepSeek/Gemini, đối soát CSV Ads và Telegram console. Giai đoạn 1 có script kiểm tra kết nối, chuẩn bị GPM profile, chạy Shopify và onboarding Collabs với checkpoint riêng cho Shopify và Collabs. Instagram đã có runtime riêng (`ig_run`, watchdog, health gate) và `chain_run` nối 3 giai đoạn. Cách chạy ở [operations](operations.md). Các mục dưới đây là log nghiệm thu **mốc 30/11**, giữ nguyên để đối chiếu.

- [x] GPM Local API trả HTTP 200. Gmail OAuth xác nhận đúng mailbox và thư catch-all mẫu giữ alias gốc trong header To.
- [x] Evomi base proxy trả IP thoát trong PowerShell Windows. Profile DIAG đã mở và các kiểm tra trong trình duyệt trả cùng IP tại US.
- [x] Diễn tập 1 → 2 → 5 và cấp bổ sung lô 1.000 identity đạt trong bộ nhớ.
- [x] Khởi tạo 1.000 alias vận hành và hard session riêng. Gắn identity 0001 với VELA-SHOPIFY-0001 và mở trang đăng ký.
- [x] Đã lưu 1.000 alias vận hành trong SQLite cùng mapping, hard session và lịch sử alias.
- [x] Kiểm thử bỏ chọn marketing tùy chọn, nhận diện nút gộp đồng ý và nhánh đăng nhập Collabs bằng phiên Shopify trên giao diện mô phỏng.
- [x] Đã mở trial và gửi đăng ký identity 0001 với mật khẩu từ biến `SHOPIFY_SHOP_PW`. Shopify đã chuyển tới trang quản trị và gửi thư xác thực đúng alias.
- [x] Đã xác nhận Collabs dùng tài khoản Shopify của identity 0001, hoàn tất onboarding và dừng tại màn hình **Connect your social accounts** (`waiting_social`).
- [x] Sau khi Anh gia hạn Evomi, `0002`, `0003` và `0005` đã chọn đủ 5 categories và 5 product types trên Collabs live rồi dừng tại `waiting_social`.
- [x] `0004` đã phục hồi từ checkpoint trial trong profile cũ, xác nhận trang onboarding Shopify Admin, chọn đủ 5 categories và 5 product types trên Collabs live, rồi dừng ở `waiting_social`.
- [ ] Đối soát kết quả xác thực email. Link đã mở và chuyển tới Shopify Admin, chưa thấy thông báo xác thực rõ ràng.
- [x] Kiểm thử chờ Gmail song song với Collabs và dừng tại Connect your social accounts trên form mô phỏng.
- [x] Thử Playwright/CDP trên Chromium local có nhiều tab. Kiểm tra ô xuất hiện trễ, ô đã có email khác, form mơ hồ, Gmail đến trễ và chạy tiếp từ checkpoint bằng dữ liệu giả lập.
- [x] VELA-SHOPIFY-0001 mở được với proxy đã gán và IP US. Playwright mở lại tab signup bị thiếu và điền đúng ô chính khi trang có hai ô email.
- [x] Vòng chờ Gmail bắt đầu ngay sau khi điền form. Mô phỏng qua lần chờ hết giờ rồi nhận thư ở lần sau mà không cần gõ `submitted`.
- [x] Gmail bắt được thư Shopify thật đúng alias của `0001`. Xác minh email và trạng thái Collabs được nghiệm thu riêng.
- [x] Kiểm thử trên fixture chọn đúng 5 nhóm nội dung và 5 loại sản phẩm, gồm mở **View more** và đọc lựa chọn hiển thị trễ.

## Giai đoạn 1 · Chuẩn bị một lần và tạo profile

### 1. Chốt đầu vào trước khi xây và chạy

- [x] Anh xác thực 1.000 identity trong danh sách đầu tiên. Lô bổ sung cần danh sách đã xác thực do Anh cung cấp.
- [x] Anh quản lý `insightapps.io` và đã thiết lập catch-all chuyển thư về một mailbox chung. Các địa chỉ được sinh dùng chung đường nhận thư này, không cần tạo mailbox riêng cho từng identity.
- [ ] Xác nhận người xử lý thư xác minh và khôi phục tài khoản cho lượt thật.
- [x] Luồng onboarding đọc dữ liệu đã duyệt từ `data/final_identity_list.csv`. Khi chạy lô đã giao, chỉ yêu cầu bổ sung ở dòng thiếu, xung đột hoặc chưa được duyệt. Quyền dùng Instagram được kiểm tra tại bước kết nối IG.
- [ ] Xác định loại gói, proxy endpoint, protocol và định dạng xác thực Evomi; kiểm tra khả năng dùng hard session. Chọn vị trí proxy cần thử; IP Mỹ không tự quyết định thị trường bán hàng.
- [x] Xác nhận GPM Global v5.1.8, API local và định dạng HTTP `host:port:user:pass` mở được DIAG. Lỗi Starting lịch sử trên các profile khác được theo dõi riêng.
- [ ] Lưu thông tin nhạy cảm trong `.env` hoặc kho bí mật local; không đưa proxy string, mật khẩu, token, cookie hay OTP vào Git, log hoặc báo cáo. File `.env` hiện đã được ignore nhưng code chưa tự đọc.

### 2. Nhập danh sách identity đã xác thực

- [x] Lệnh chuẩn bị lượt đầu lưu 1.000 alias `@insightapps.io` và hard session vào SQLite local.
- [ ] Bổ sung lệnh nhập thêm lô identity đã xác thực vào DB đang dùng.
- [x] Luồng onboarding đọc `data/final_identity_list.csv` và đối chiếu identity, email với SQLite. Lệnh `export` phản ánh mapping profile trong bản xuất riêng.
- [x] Nhập dữ liệu của identity 0001 từ file final đã xác nhận. Đã kiểm tra các điều khiển trên Collabs live, gồm thẻ checkbox và nhãn nhóm sản phẩm **Beauty** cho **Skin Care** và **Makeup**.
- [ ] **Cần xây:** sinh một hard session ID duy nhất trong Vela cho từng identity, theo định dạng Evomi hỗ trợ gồm 6–10 ký tự chữ/số. ID khác nhau không bảo đảm các session luôn có IP khác nhau.
- [ ] Bổ sung mã lô, creator được liên kết và thời điểm cấp phát. Tên và email đã xác thực lấy từ CSV. SQLite lưu alias, hard session, profile ID và checkpoint.
- [ ] Quản lý trạng thái cấp phát riêng với trạng thái xác minh: `chưa dùng`, `đang giữ chỗ`, `đã dùng` hoặc `chờ đối soát`. Lưu profile ID tương ứng khi đã tạo; thông tin creator và xác minh được theo dõi riêng. Đối chiếu trùng email trên toàn bộ các lô; dùng catch-all hiện có để nhận thư, không tạo mailbox riêng.
- [ ] Khi thêm lô, giữ nguyên mapping và hard session hiện có. Khi hết danh sách đã xác thực, chờ danh sách tiếp theo.
- [ ] Mỗi identity chỉ gắn với một GPM profile và không đưa trở lại danh sách chưa dùng sau khi đã tạo profile, kể cả khi profile ngừng sử dụng hoặc bị xóa. Trong profile đó, dùng cùng identity xuyên suốt các account, Collabs và các application liên quan; lưu liên kết để truy xuất về đúng identity và profile.

**Nghiệm thu:** chạy trên DB kiểm thử. ID và alias phải khớp CSV, session ID phải duy nhất, chạy lại phải giữ nguyên session đã cấp.

### 3. Tạo profile GPM từ identity đã chọn

- [ ] Kiểm thử giữ chỗ đồng thời. Khi Anh giao ID cụ thể, cấp profile còn thiếu cho đúng ID đó và lưu mapping. Email thuộc domain Anh quản lý và dùng catch-all đã thiết lập. Hai tiến trình không được nhận cùng identity.
- [ ] **Cần xây:** đọc cấu hình proxy gốc từ nguồn bí mật, kiểm tra đầy đủ đầu vào; ghép `_hardsession-<session_id>` vào đúng trường password của chuỗi Evomi, giữ các tham số hợp lệ. Không tự ghép thêm một session khi chuỗi gốc đã chứa session; phải báo lỗi cấu hình để xử lý.
- [ ] **Cần xây:** gọi API local GPM để tạo profile, truyền proxy string qua trường được phiên bản GPM hỗ trợ, đặt tên profile theo ID nội bộ và nhận profile ID. Không in payload chứa thông tin xác thực.
- [ ] **Cần xây:** khi nhận kết quả tạo profile, lưu mapping identity ID ↔ session ID ↔ GPM profile ID và đánh dấu identity `đã dùng` trong một giao dịch, cùng thời gian và kết quả. Ràng buộc một-một giữa identity và profile. Cấu hình proxy của GPM cũng có thể chứa thông tin nhạy cảm, cần giới hạn quyền truy cập và sao lưu an toàn.
- [ ] Kiểm tra profile đã dùng đúng proxy: mở profile và kiểm tra IP công khai, quốc gia, khả năng truy cập; ghi kết quả tối thiểu, không ghi chuỗi proxy. Kiểm tra lại sau khi đóng/mở. IP có thể đổi khi node mất; quyết định khi gặp lỗi là dừng và báo, không tự coi là profile lỗi hoặc âm thầm tạo profile khác.
- [ ] Giữ lại các tab đang mở trong GPM profile. Ưu tiên kết nối lại profile đang chạy; khi cần dừng/mở lại phải kiểm tra khả năng khôi phục tab, session và trạng thái form; không đóng, reset hay thay đổi profile đang dùng mà chưa cần thiết.
- [ ] Nếu API trả lỗi, báo rõ trạng thái và bước xử lý. Nếu chưa gọi GPM hoặc đã xác nhận chắc chắn không tạo profile, có thể trả identity về `chưa dùng`; nếu kết quả không rõ, giữ identity ở `chờ đối soát`, không cấp cho profile khác, và tìm profile tương ứng trong GPM trước khi thử lại. Nếu đã tạo profile, giữ mapping và tiếp tục từ bước chưa hoàn tất.
- [ ] Kiểm thử bằng GPM API giả lập và dữ liệu giả trước; sau đó mới nghiệm thu trên tối đa một profile thật. Nếu GPM kẹt ở Starting, ghi nhận và xử lý lỗi GPM riêng, không quy ngay cho proxy.

**Nghiệm thu:** một identity gắn đúng profile và session đã lưu; chạy lại không tạo profile mới; mở/đóng/mở lại được, có kết quả kiểm tra proxy, và không lộ bí mật. Chưa kiểm thử thì ghi là chưa nghiệm thu.

### 4. Vào Shopify Collabs và nối Instagram

- [x] Đã chạy trực tiếp bằng cùng Shopify trial account vào Collabs cho `0001`–`0005` và dừng ở `waiting_social`. Áp dụng [quy trình chuẩn](operations.md#quy-trình-chuẩn-cho-lô-identity) cho dải được giao tiếp theo. Link/lời mời merchant thuộc bước nộp hồ sơ brand.
- [x] `0006`–`0010` đã tạo Shopify account, xác thực email và dừng tại `waiting_social` ngày 30/11. `0006`–`0009` xác nhận qua link đã dùng và Admin không còn nhắc xác minh; `0010` thấy badge **Verified** trên account profile. Ảnh ở `.local/evidence/collabs/`.
- [x] Đã tách luồng Shopify/Collabs thành thư viện `scripts/sp/` và 8 tool gọi riêng, runner `sp_run.py` có JSON, exit code, incident và log; chạy cả dải không gọi AI. Bộ kiểm thử 69 bài. Chi tiết ở [shopify-runtime.md](shopify-runtime.md). Chưa nghiệm thu live một lô mới từ đầu.
- [x] Script dùng alias trong danh sách đã duyệt và đọc thư qua mailbox catch-all. Checkpoint phân biệt đã cấp alias, đã tạo Shopify account, trạng thái email và trạng thái Collabs.
- [x] Đã kết nối Instagram qua giao diện chính thức của Collabs cho `0001`–`0005` và đối chiếu handle hiển thị. `0001` làm tay; `0002`–`0005` chạy bằng `instagram_connect.py`. Bằng chứng ở `.local/evidence/ig/<id>/` và [handoff tự động Instagram](../handoffs/2026-11-30-instagram-automation.md).
- [x] **Đã xây:** checkpoint `instagram_run` lưu identity, profile, handle, các mốc, lý do dừng và tham chiếu bằng chứng; token nằm ở `.local/instagram-tokens.json`, không vào DB, CSV, log hay ảnh.
- [x] Đã đóng/mở lại profile nhiều lần trong quá trình chạy; kiểm tra lại đăng nhập Instagram và Collabs trước mỗi bước, ghi rõ khi phải nhập lại cookie. Không đặt ping định kỳ và không tự giám sát Collabs ngoài lúc chạy tác vụ.

**Nghiệm thu:** tách kết quả diễn tập local với kết quả thật; chỉ đánh dấu hoàn tất khi có bằng chứng truy cập Collabs và đúng IG đã nối. Pending hoặc chưa rõ vẫn là trạng thái hợp lệ, không tự nâng thành thành công. Chi tiết và xử lý khôi phục ở [phase-1-demo](archive/phase-1-demo.md).

## Giai đoạn 2 · Brand, hồ sơ và affiliate link

- [x] Dùng catalog đã nhập, bổ sung GID/store/category và lọc policy Google Ads: 18.990/18.992 brand có category; 179 prohibited, 2.539 restricted, 2 unknown. **Pool apply = allowed = 16.272**; restricted bị loại khỏi pool. Chi tiết số đo ở [brand-apply.md](brand-apply.md#4-catalog-kiểm-tra-file-gốc-và-bản-nhập).
- [x] **Đã xây quy tắc phân công:** một brand chỉ bị loại khỏi pool khi **đã có tài khoản được duyệt** (`brands.approved_creator`); mỗi cặp creator–brand chỉ nộp một lần; quota 7 ngày chặn theo API + local. Xem `applystore.candidate_rows`.
- [x] Câu hỏi form lấy qua API creator (`ApplicationQuery`), lưu `brands.survey_json`; chỉ gửi model phần free text, không gửi email/handle.
- [x] Soạn đáp án: rule layer cho câu boilerplate, `deepseek-chat` (thinking tắt) cho câu còn lại, cache theo `(brand, persona)`, kiểm tra dash/cụm AI/option/số liệu trước khi lưu. Chưa nghiệm thu chất lượng vì `.env` chưa có khoá.
- [x] Nộp qua đúng phiên API của tài khoản (`ap_apply --commit`); trước khi nộp đọc lại `applicationSent` để tránh nộp trùng; ghi `applications.submitted_at`, partnership id và evidence JSON.
- [x] Đồng bộ kết quả bằng `ap_sync`: PENDING/APPROVED/REJECTED/SKIPPED, `affiliateLink`, `brands.approved_creator`.
- [ ] **Nghiệm thu thật:** một lần `ap_apply --commit` + `ap_sync` cho `0002` × 1 brand; xác nhận partnership PENDING, sau đó một brand APPROVED và link. Chưa chạy trong phiên 30/11.

**Nghiệm thu:** xem lại được một hồ sơ với câu hỏi, nguồn dữ kiện, draft, trạng thái có bằng chứng, điều kiện và link nếu đã nhận. Phần duyệt và cấp link phụ thuộc merchant.

### Nghiệm thu apply runtime (30/11/2026)

- [x] API live cho `0002`: `UserDataQuery` trả `submittedApplications=0`, `limit=10`, `discoveryWaitlistStatus=REJECTED`; `ApplicationQuery` trả form thật cho 5 brand; `PartnershipsQuery` trả 0.
- [x] Session tái sử dụng cookie từ GPM profile qua HTTP, không mở browser cho từng brand; cache `.local/collabs-sessions.json`.
- [x] Dashboard sinh từ SQLite: 8 thẻ, 15 tài khoản, danh sách brand theo từng chỉ số, bảng cohort tuần; `--serve` cho bản live.
- [x] Chạy `ap_draft` với DeepSeek thật: 3 câu free text cho Ambered Ember, 0 `needs_human`, không có dash/cụm AI/số bịa.
- [x] **Pilot submit:** `ap_apply --commit` cho `0002` × Ambered Ember thành công, partnership `10552292`; `ap_sync` xác nhận PENDING và quota 1/10. Ảnh `/collabs/pending` đã lưu.
- [x] **Profile một lần (02/12):** `CreatorProfileMutation` chạy live trước application đầu tiên (`0031`, 0 app, `userErrors=[]`); `ap_profile` cập nhật `0002`, `0029`, `0031`; schema 8 có `creator_profiles`; 13 test mới.
- [ ] Chạy `ap_run --commit` cho một dải và đo thời gian/chi phí mỗi application.
- [ ] Xác nhận quy tắc reset của giới hạn 10 application/tuần (lịch hay rolling) bằng hai tuần quan sát.

## Giai đoạn 3 · Google Ads và đối soát

- [x] **P0:** OAuth refresh chạy nền không cần browser; `ads_account inspect` trả đúng child `2600015713` (VND, America/New_York, ENABLED, `production_access: proven`); MCC bị từ chối làm target; 205 test xanh 5/5.
- [x] **P1 (02/12):** một nguồn báo cáo affiliate có scope/ngày/currency được chứng minh và replay được; 275 offer / 3 JOINED / 1 link `retained` / 2 chờ link / 19 application thiếu partnership / 4 DRAFT; chuỗi 4 capture 100 → 120 → 110, replay capture 120 hai lần = 1 dòng, partial 900 không tiến watermark; `aff_link check` 0 request tracking; 266 test xanh 5/5.
- [x] **P2 (02/12):** 3+ kịch bản CVR với break-even CPC (357/500/714/1.071 VND); keyword set ghi source/ngày/metric_type; blueprint từ chối headline >30 ký tự, trùng, thiếu URL, >15 headline; **hai test riêng** từ chối bid 501 và 1.000 VND; RSA template hợp lệ offline; 305 test xanh 3/3.
- [x] **P3 (02/12):** campaign `24579313626` `VL-J4Y-US-SRCH-PROD-V01` staged **PAUSED**, read-back **0 khác biệt** (budget 450k VND/ngày, bid 500 VND, US/English/Search, 50 keyword, 12 negative, 6 RSA), binding 1, rerun `already_bound`; validate-only 75 operation. Bước test account được owner miễn (production-only); timeout/crash drills có test offline.
- [x] **P4 (02/12):** 7/7 ngày cost coverage complete, VND/America_New_York, 0 micros khi campaign PAUSED; thiếu dòng chỉ là 0 khi coverage complete; **fixture 2550 đã cô lập**; genuine 2 capture complete cho `0 orders/0 visits/0 VND`, coverage complete; dashboard HTML/JSON; 331 test xanh 3/3.
- [x] **P5 (02/12):** 14 drill test xanh (overspend pause verified, kill switch reload, lost pause chặn enable, stale spend, account midnight, restore disarmed); campaign `24579313626` ENABLED 2026-12-01 → 2026-12-07, budget 450k/ngày, bid 500, approval+envelope active, billing APPROVED; guard armed, spend 0 lúc enable.
- [x] **P6 (02/12):** A→B sau B→A không bị hash cũ chặn; action re-check state/envelope/expiry/guard; pause/bid/negative verify bằng read-back; `VelaGuard` 5' và `VelaDaily` 30' đã cài, **cả hai auto chạy 9:17 result 0**; backup/restore bản copy integrity ok; **Telegram live đã gửi** (test `message_id=3`, flush 3 incident, 0 remaining); `vela_status`/`ads_decide` live.

**Nghiệm thu:** giải thích được tiền Ads, hoa hồng sau điều chỉnh và các khoản còn thiếu cho một lứa; quyết định giữ/dừng có dữ liệu và người duyệt. Chưa có quyền, ngưỡng lỗ hoặc dữ liệu thì tiếp tục chuẩn bị, chưa bật campaign.

## Giai đoạn 4 · Vận hành và mở rộng

- [ ] Chọn Telegram console hoặc Hermes; kiểm thử quyền điều khiển, báo lỗi, tắt/mở lại và lưu ý pause Vela không dừng campaign trên Google.
- [ ] Kiểm tra backup/restore DB, quyền thư mục bí mật và khôi phục sau restart; thử phục hồi trước đăng nhập Windows nếu đó là yêu cầu vận hành.
- [x] Tách luồng Instagram thành tool gọi riêng và runner không dùng model: `scripts/ig_*`, checkpoint `instagram_run`, incident JSON, log JSONL, `--dry-run`, exit code 0/2. Đã chạy lại idempotent cho `0002`–`0005`; 57 test local đạt. Chi tiết ở [automation-runtime.md](automation-runtime.md).
- [ ] Đo thời gian xử lý một hồ sơ, số lần xác minh/đăng nhập lại, proxy gián đoạn, chi phí proxy và AI, tỷ lệ duyệt có link, tỷ lệ đơn hợp lệ và lãi sau điều chỉnh.
- [ ] Chỉ tăng số creator, profile, brand hoặc ngân sách sau khi có số đo thật, năng lực hỗ trợ và quyền tương ứng. Mốc 1.000 tài khoản/ngày và 10.000 hồ sơ/ngày hiện là giả thuyết, chưa phải năng lực đã kiểm chứng.

## Nghiệm thu runtime bằng lô thật (30/11/2026 — mốc lịch sử)

> Các mục dưới là mốc 30/11. Trạng thái hiện tại 01/12 nằm ở mục “Nghiệm thu runtime tối ưu” phía trên.

- [x] Lần đầu chạy `sp_run` từ đầu cho một lô **chưa hoàn tất** (`0011`–`0020`): 8/10 ID tới `waiting_social`, 4 lượt runner, tổng 15m08s.
- [x] Runner tự mở trial sau khi bổ sung `retry-trial` (9/10 ID qua bước trial, trước đó 0/10).
- [x] Runner tự tạo Shopify account cho 8/10 ID sau khi sửa nhận diện trial checkout và nút **Create account** chưa bật.
- [ ] Xác thực email Shopify trên lô mới: **0/10**, 8 ID kẹt `email_verify_pending`. Đây là lỗ hổng còn mở, không phải mốc đã đạt.
- [x] Chạy `ig_run` cho 8 ID đủ điều kiện: 6 ID `waitlist_ineligible`, mỗi ID mua 1 token, 0 lần mua lại.
- [ ] Hoàn tất Instagram cho `0013`, `0019` (còn `ui_changed`; token đã có, chạy lại bằng `--max-repurchase 0`).
- [ ] Gỡ chặn `0012` (Shopify 403 khi tạo account) và `0020` (chưa qua trial click). Hai ID này cần người.
- [x] Đo tỷ lệ script/AI cho lô này: 75/100 stage-instance hoàn tất, 54 thuần script (54% tổng, 72% phần hoàn tất), 21 cần code-fix, 25 không hoàn tất.
- [ ] Đo lại tỷ lệ này sau khi sửa `email_pending` và bảng ánh xạ nhãn category.
- [ ] Bổ sung bảng ánh xạ nhãn UI ↔ CSV cho Collabs và Instagram (bằng chứng: `0013` in "0 matched CSV preferences").

## Bài học vận hành (30/11/2026)

- [x] Gom toàn bộ lỗi đã gặp vào [agent runbook](agent-runbook.md), kèm triệu chứng, nguyên nhân và cách phòng ngừa.
- [x] Sửa các lỗi lặp lại thành code: `retry-trial`, `account_form_ready`, `unused_accounts_entry`, `settle_bot_check`, nhận diện `connection_check`, nhận diện "professional account"/"creator account is ready", cookie consent, parking tab treo, fallback click checkbox.
- [x] Nâng giới hạn mua lại token lên 3 và thêm `scripts/ig_recover.py` cho tài khoản bị treo/đăng xuất.
- [x] Xác minh proxy tách biệt theo profile: 5/5 profile có session riêng và /24 riêng (`scripts/sp_ipcheck.py`).
- [x] Watchdog 60s/màn + worker pool có khoá profile: đã làm ngày 01/12 (runtime_guard.py, runtime_pool.py, sp_run/ig_run --workers 1..3); 151 test xanh.
- [x] Hàng đợi profile theo hạn mức proxy (profile_queue.py + sp_release.py) và chain 3 giai đoạn (chain_run.py); mint session Collabs tuần tự trước khi apply song song.
- [x] Restart an toàn ID kẹt tạo account (sp_restart.py): chỉ reset khi không có thư/Admin/trial checkout; 0020 đã qua, 0031 còn 405.

## Nghiệm thu runtime tối ưu (01/12/2026)

- [x] 0021-0030: **10/10** đạt waiting_social + IG waitlist_ineligible; **10/10 application mỗi account** (100 app mới).
- [x] Toàn hệ thống: **290 application**, 3 approved, 1 declined, 1 affiliate link; 29 creator đủ 10/10.
- [x] 38/40 ID đã tới waiting_social; 29/40 đã nối IG.
- [x] N=2 (0027-0030): chậm nhất **4,05 phút/ID**, trung bình 3,65 phút/ID.
- [x] 0 mua token trùng, 0 purchase_ambiguous; 0022 thay 1 token token_invalid qua health gate.
- [x] Watchdog/phục hồi/unknown_screen/needs_human/lease/focus/metrics có test offline; chạy live không cần thao tác browser tay.
- [ ] ≥90% ID không cần AI can thiệp trên một lô sạch: chưa chứng minh; lô 0031-0034 bị giới hạn proxy/số dư token.
- [ ] IG cho 0020, 0031-0040: **chặn bởi Clonefbig HTTP 402** (hết số dư), cần nạp tiền rồi chạy ig_run (11 token).
- [ ] SP cho 0034/0035: còn 405 trial; cần cooldown/người kiểm tra.
- [ ] Apply đủ 10 cho 20, 31-40 sau khi có IG: 11 account × 10 = 110 app còn lại để đạt 400.

## Kế hoạch triển khai còn lại (01/12/2026)

### A. Đóng 0001–0040

- [ ] Nạp Clonefbig và mua 11 token IG cho 0020, 0031–0040 (mua theo lô, không mua trùng).
- [ ] 0034/0035: chạy lại sau cooldown; nếu vẫn 405, người mở profile kiểm tra.
- [ ] Chạy IG 11 ID, sync creator, nộp 10 app/account (110 app) → tổng 400.
- [ ] Nghiệm thu 40/40 waiting_social, 40/40 IG, 400 application, 0 mua trùng.

### B. Vòng quota tuần

- [ ] Giữ 40 phiên bằng ap_keepalive --due trước 07/12.
- [ ] Recycle declined 7 ngày / pending 14 ngày; chạy 400 application/tuần.
- [ ] Đo approve/link, thời gian/ID, tỷ lệ token chết và chi phí AI.

### C. Mở 50 account/ngày

- [ ] Chỉ mở khi có thêm hard session proxy và số dư token.
- [ ] Giữ N=2 onboarding; AP 3 worker sau khi đo; đặt Task Scheduler cho chain_run/keepalive.
- [ ] Theo dõi RAM/proxy/incident; không tăng N=3 trước bằng chứng.

## Quyết định cần Anh review

1. Quy tắc tên email và hậu tố khi trùng cụ thể là gì? Lô đầu đã chốt 1.000; lô bổ sung tạm mặc định 1.000.
2. Ai sẽ xử lý thư xác minh và khôi phục tại mailbox catch-all chung?
3. Chọn Instagram cho bước kết nối riêng: đã dùng tài khoản mua qua clonefbig cho `0002`–`0005`, `0001` làm tay; xem [trạng thái](status.md). Còn mở: quyền sử dụng tài khoản khi mở rộng lô.
4. Gói Evomi, endpoint, protocol, khu vực proxy và phiên bản/API GPM chính xác là gì? Chọn cách xử lý khi hard session đổi hoặc mất IP.
5. Apply brand đi qua link application của brand (không qua Discover) vì creator signup đang đóng. Có đồng ý giữ ranh giới: chỉ dùng tài khoản của mình, tuần tự, tôn trọng 10 application/tuần/tài khoản, không dùng API để vượt waitlist không?
6. Sau demo, quy tắc “brand đã có một tài khoản được duyệt thì mọi tài khoản khác bỏ qua” đã được cài. Có giữ quy tắc này cho toàn hệ thống, hay cho phép nhiều creator cùng brand để so sánh hiệu quả? Ngân sách ngày, mức lỗ dừng và quyền chạy paid search của offer đầu tiên vẫn chưa chốt.
7. Khoá model nào dùng cho bước draft: DeepSeek `deepseek-chat` (đã dùng cho pilot), Gemini `gemini-2.5-flash-lite`, hay chạy rule-only? `DEEPSEEK_API_KEY` đã có; Gemini vẫn trống.