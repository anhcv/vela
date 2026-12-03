# Vela · Bản đồ điều hướng

Bắt đầu ở [AGENTS.md](../AGENTS.md), xem [trạng thái](status.md), rồi mở đúng file cho việc đang làm. Anh có thể sửa trực tiếp các file gốc bên dưới.

Tra [tên agent Nox và Iris (Vela)](../AGENTS.md#tên-agent) và [hướng dẫn Telegram](operations.md#telegram-và-chế-độ-chạy-liên-tục).

## File nào giữ nội dung gì?

| File gốc | Nội dung | Sửa khi |
| --- | --- | --- |
| [README.md](../README.md) | Vela làm gì và các điểm vào chính | Đổi phạm vi dự án hoặc đường dẫn bắt đầu |
| [AGENTS.md](../AGENTS.md) | Hướng dẫn phiên mới, cách nhận việc, giới hạn và quy tắc bàn giao | Đổi cách agent xử lý một yêu cầu hoặc khi nào cần Anh tham gia |
| [status.md](status.md) | Checkpoint hiện tại, bằng chứng, bước đang chờ và nơi tiếp tục | Có kết quả mới, blocker mới hoặc bàn giao lượt đang dở |
| [operations.md](operations.md) | Quy trình Windows, điều kiện chạy/dừng, lệnh, phục hồi, form brand, Ads và Telegram | Chốt hoặc đổi một bước thao tác. Đây là chỗ Anh sửa trình tự và lệnh chuẩn |
| [PLAN.md](../PLAN.md) | Mục tiêu, thứ tự triển khai, quyết định và giới hạn của thử nghiệm | Anh đổi ưu tiên, phạm vi hoặc ngân sách đã chốt |
| [vela-checklist.md](vela-checklist.md) | Tiêu chí nghiệm thu và bằng chứng theo giai đoạn | Thêm tiêu chí hoặc có bằng chứng để đánh dấu đạt |
| [agent-runbook.md](agent-runbook.md) | Runbook cho agent khi runner trả exit 2: mã lý do → lệnh xử lý → điều cấm | Gặp lỗi mới hoặc đổi cách xử lý một lỗi cũ |
| [vela-system-map.md](vela-system-map.md) | Sơ đồ luồng, đầu vào/đầu ra của tác vụ, model và effort đề xuất | Đổi cách ghép tác vụ, giao diện gọi hoặc cách chọn model |
| [vela-design.md](vela-design.md) | Lý do thiết kế, rủi ro, giới hạn và quyết định mở rộng | Thay đổi lựa chọn kiến trúc hoặc giả định kinh doanh |
| [signup-troubleshooting.md](signup-troubleshooting.md) | Cách khoanh vùng lỗi đăng ký Shopify | Có triệu chứng, chẩn đoán hoặc cách phục hồi đã kiểm tra |
| [instagram-automation.md](instagram-automation.md) | Thiết kế, trạng thái và bài học của luồng mua token → nhập cookie → nối Instagram cho Collabs | Đổi luồng Instagram, định dạng token hoặc cách xử lý lỗi |
| [automation-runtime.md](automation-runtime.md) | Tách tool, runner không dùng model, exit code, log, incident và phân công AI | Đổi cách chạy lặp lại, thêm bước hoặc xử lý sự cố |
| [shopify-runtime.md](shopify-runtime.md) | Runtime Shopify/Collabs: bảng bước, tool, exit code, incident và các khối sự cố cần xây | Đổi luồng identity → Shopify → email → Collabs hoặc thêm bước |
| [brand-apply.md](brand-apply.md) | Runtime apply brand: dữ liệu catalog, policy Google Ads, quota, tool, dashboard, so với bản đồ | Đổi luồng survey/draft/submit/sync hoặc thêm tool |
| [ads-credentials-setup.md](ads-credentials-setup.md) | Cấp quyền Google Ads API: Cloud project, OAuth client, refresh token, xác minh child account | Đổi project, access level, hoặc cách lấy token |
| [ads-economics.md](ads-economics.md) | Kinh tế học affiliate ads: AOV, CVR, CPC, ROAS, ba cổng, chiến lược bid/budget cho nhiều offer | Cần hiểu vì sao một offer lãi/lỗ hoặc đặt trần bid |
| [scheduled-jobs.md](scheduled-jobs.md) | Tác vụ định kỳ: bốn task Windows, một schedule harness, nhịp và cách kiểm tra | Quyết định chạy tự động cái gì |
| [2026-12-03-parallel-sessions-plan.md](2026-12-03-parallel-sessions-plan.md) | Đề xuất chống giẫm chân giữa các phiên song song: claim khu vực, hash guard, staging guard, runtime lease | Chờ Ari duyệt trước khi cài; áp dụng cho 2 lỗi critical + Ari #1 |
| [ads-operations.md](ads-operations.md) | Vận hành Ads hằng ngày: đọc số, đổi bid ba bước, ngưỡng dừng, việc khẩn cấp | Mỗi ngày làm gì, khi nào đổi bid |
| [experiments/2026-12-03-floor-bid-probe.md](experiments/2026-12-03-floor-bid-probe.md) | Thí nghiệm bid sàn: ước lượng cao có phải cạnh tranh thật, cách đọc kết quả | Cần biết vì sao có campaign bid 300 |
| [reports/2026-12-03-sweep-all-offers.md](reports/2026-12-03-sweep-all-offers.md) | Vét toàn bộ 100 identity: 13/13 offer đã duyệt, 4 chờ link, 7 account bị chặn | Kiểm tra có sót offer nào không |
| [mentor-system-overview.md](mentor-system-overview.md) | Hệ thống của mentor: kiến trúc, vòng đời account, nhánh Ads, điểm hay/dở | Cần đối chiếu thiết kế với mentor |
| [2026-12-01-vela-ads-implementation-plan-review.md](2026-12-01-vela-ads-implementation-plan-review.md) | Review độc lập kế hoạch Ads: launch approval, dữ liệu affiliate, trần chi, phục hồi | Có review mới hoặc cần đối chiếu quyết định |
| [2026-12-02-vela-ads-lean-plan.md](2026-12-02-vela-ads-lean-plan.md) | Kế hoạch tinh chỉnh Ads theo phương pháp mentor: đối chiếu, thiết kế đích, R0–R5 | Chuẩn bị campaign, chỉnh bộ máy Ads |
| [2026-12-03-vela-ads-brand-only-plan.md](2026-12-03-vela-ads-brand-only-plan.md) | Kế hoạch brand-only: 3 keyword chính, ≤15 keyword, Ad Strength Excellent, trần bid riêng | Chạy hoặc chỉnh campaign brand |
| [reports/2026-12-03-brand-ads-run.md](reports/2026-12-03-brand-ads-run.md) | Báo cáo brand ads: 2 campaign ENABLED, số thật, 7 lỗi live đã sửa | Cần trạng thái hoặc quyết định cho brand ads |
| [reports/2026-12-03-ads-lean-run.md](reports/2026-12-03-ads-lean-run.md) | Báo cáo chạy thật schema 2: 3 offer có link, CPC đo được, vì sao không bậc nào deployable | Cần số thật hoặc quyết định trần bid |
| [collabs-api.md](collabs-api.md) | API creator của Collabs: xác thực CSRF, endpoint, 70 operation name, field tối thiểu, giới hạn | Đổi API, thêm operation hoặc cập nhật inventory |
| [apply-style.md](apply-style.md) | Bộ luật viết câu trả lời application, cấm cụm AI, rule boilerplate, ví dụ | Đổi giọng văn, model hoặc tiêu chí duyệt đáp án |
| [reports/2026-11-30-system-report.md](reports/2026-11-30-system-report.md) | Báo cáo tổng hợp ba luồng (mốc 30/11) | Tra lịch sử |
| [reports/2026-12-01-system-status.md](reports/2026-12-01-system-status.md) | Trạng thái 01/12: 38/40 SP, 29/40 IG, 290 app, blocker token/proxy, kế hoạch A/B/C | Có mốc tổng kết mới |
| [reports/2026-12-03-50-profile-review.md](reports/2026-12-03-50-profile-review.md) | Tổng kết 50/50 IG, 500 application, 4 approved/1 link, chi phí token, sơ đồ và tối ưu | Review hiện tại |
| [reports/2026-12-03-51-100-run.md](reports/2026-12-03-51-100-run.md) | Run 0051–0100: 40/50 IG, 400 application, timeline, 10 skip, chi phí và hiệu quả | Mốc chạy batch 100 |
| [reports/2026-12-03-recovery-10.md](reports/2026-12-03-recovery-10.md) | Phục hồi 10 identity skip: reset IG + token mới → 100/100 IG, 1000 application | Kết quả cuối 1–100 |
| [reports/2026-12-03-session-guard.md](reports/2026-12-03-session-guard.md) | Báo cáo phiên: anti-bot/Cloudflare trên 100 identity, vì sao CF ít xuất hiện, keepalive chỉ phủ 2/100, preflight + cầu dao chống revoke | Ari review; trước khi tin cơ chế phòng CF |
| [reports/2026-12-03-session-guard-review.md](reports/2026-12-03-session-guard-review.md) | Ari review báo cáo phiên guard: 7 finding, 5 workstream, các fixture tái hiện | Bản chuẩn duy nhất; đọc trước khi sửa ap/session |
| [handoffs/2026-11-30-pause-resume.md](../handoffs/2026-11-30-pause-resume.md) | Trạng thái tạm dừng, lỗi đã gặp, lệnh và checklist khi Anh nói “làm tiếp” | Mỗi lần tạm dừng/bàn giao |
| [handoffs/2026-11-30-190-applications.md](../handoffs/2026-11-30-190-applications.md) | Kết quả chạy hết quota: 190 application, 2 approved, 1 link, lỗi và việc tiếp theo | Sau lượt chạy 19 account |
| [handoffs/2026-11-30-runtime-50day.md](../handoffs/2026-11-30-runtime-50day.md) | Đo N=1/N=2, watchdog, worker pool, proxy queue, lỗi runtime | Tra kết quả tối ưu runtime |
| [handoffs/2026-12-01-deployment-plan.md](../handoffs/2026-12-01-deployment-plan.md) | Trạng thái 01/12 và kế hoạch đóng 0001–0040 | Bàn giao phiên hiện tại |
| [handoffs/2026-12-02-instagram-token-session-investigation.md](../handoffs/2026-12-02-instagram-token-session-investigation.md) | Điều tra token 3591/session IG bị logout, 10 token đã mua, mọi thử nghiệm và hướng điều tra tiếp | Session khác tiếp tục IG |

Khi chốt quy trình, sửa `operations.md` trước. Nếu thay đổi đó ảnh hưởng cách mở phiên thì cập nhật phần chỉ dẫn ngắn trong `AGENTS.md`. Khi chạy ra kết quả, cập nhật `status.md` và tick checklist nếu đã đủ bằng chứng.

## Mở gì theo việc đang làm?

| Việc | Đọc trước | Tham chiếu khi cần |
| --- | --- | --- |
| Chạy một dải identity được giao | [Runtime Shopify/Collabs](shopify-runtime.md) | [Quy trình chuẩn](operations.md#quy-trình-chuẩn-cho-lô-identity), [chẩn đoán signup](signup-troubleshooting.md) |
| Nối Instagram cho `0001` | [Handoff Instagram](../handoffs/2026-11-29-instagram.md) | [Trạng thái](status.md) |
| Nối Instagram cho một dải (hiện 29/40) | [Runtime](automation-runtime.md) | [Runbook](operations.md#instagram-tự-động-giai-đoạn-1), [trạng thái](status.md) |
| Lỗi GPM, Gmail hoặc proxy | [Runbook](operations.md#giai-đoạn-1-trên-windows) | [Handoff API và pilot](../handoffs/2026-11-29-api-setup-and-five-profiles.md), [lịch sử sự cố GPM](../handoffs/2026-11-28-gpm-profile-startup.md) |
| Chạy trọn chuỗi 3 giai đoạn | [chain_run.py](../scripts/chain_run.py) và [báo cáo 01/12](reports/2026-12-01-system-status.md) | [PLAN](../PLAN.md), [status](status.md), [brand-apply](brand-apply.md) |
| Làm form brand, ghi link hoặc đối soát Ads | [Runtime apply brand](brand-apply.md) và [API Collabs](collabs-api.md) | [Bộ luật viết](apply-style.md), [checklist](vela-checklist.md), [sơ đồ hệ thống](vela-system-map.md) |
| Chuẩn bị campaign theo phương pháp mentor | [Kế hoạch lean](2026-12-02-vela-ads-lean-plan.md), [báo cáo chạy thật](reports/2026-12-03-ads-lean-run.md) | [Cấp quyền API](ads-credentials-setup.md), [status](status.md) |
| Chạy Ads hoặc chuẩn bị pilot Ads | [Kế hoạch Ads cuối cùng](../handoffs/2026-12-01-vela-ads-final-implementation-plan.md) | [Cấp quyền API](ads-credentials-setup.md), [mentor system](mentor-system-overview.md), [review của Ari](2026-12-01-vela-ads-implementation-plan-review.md) |
| Tra tài liệu mentor hoặc lịch sử pilot | [Phân tích Collabs Agent](collabs-agent-reference.md) | [CLI mentor](../resources/collabs_agent_tool.md), [lưu trữ](archive/) |

## Thư mục và đầu vào

| Vị trí | Mục đích |
| --- | --- |
| [docs/](./) | Quy trình, trạng thái, thiết kế và điều hướng đang dùng |
| [docs/archive/](archive/) | Bản nháp ban đầu, kế hoạch pilot cũ và ghi chú rời. Dùng để tra lịch sử |
| [handoffs/](../handoffs/) | Bàn giao theo ngày, bằng chứng đã thấy và cách tiếp tục từng ca |
| [data/](../data/) | `final_identity_list.csv` chứa dữ liệu identity đã xác thực. Mapping GPM thực tế lấy từ SQLite |
| [resources/](../resources/) | Workbook brand gốc, tài liệu mentor và tư liệu tham khảo. `brand.xlsx` là đầu vào bộ nhập catalog. `hcapcha SKILL.md` là skill giải hCaptcha bằng mắt — lưu trữ, **không dùng trên đường tự động**; xem [runbook mục 6b](agent-runbook.md) |
| [scripts/](../scripts/) | Các lệnh độc lập để gọi từng khâu, được liệt kê bên dưới |
| [src/vela/](../src/vela/) | CLI nghiệp vụ và logic SQLite. `cli.py` nhận lệnh, `store.py` quản lý schema và nghiệp vụ |
| [tests/](../tests/) | Fixture và kiểm thử local. Lệnh chạy nằm trong [runbook](operations.md#kiểm-thử-và-khởi-đầu-session-mới) |
| `.local/` và `.env` | DB vận hành, file cục bộ, cấu hình và bí mật. Tra tên file và cách dùng trong runbook. Giữ giá trị nhạy cảm ngoài tài liệu và Git |

## Script theo chức năng

| File | Chức năng |
| --- | --- |
| [check_connections.py](../scripts/check_connections.py) | Chẩn đoán GPM, Gmail và Evomi |
| [prepare_shopify_pilot.py](../scripts/prepare_shopify_pilot.py) | Chuẩn bị identity, gắn hoặc cấp GPM profile và mở tab signup |
| [shopify_signup.py](../scripts/shopify_signup.py) | Engine đọc checkpoint, chạy Shopify/Gmail/Collabs và xuất identity |
| [sp_run.py](../scripts/sp_run.py) | Runner Shopify/Collabs cho một dải identity, không gọi model |
| [sp_status.py](../scripts/sp_status.py), [sp_doctor.py](../scripts/sp_doctor.py) | Đọc checkpoint và chẩn đoán tab/ảnh |
| [sp_prepare.py](../scripts/sp_prepare.py), [sp_trial.py](../scripts/sp_trial.py), [sp_account.py](../scripts/sp_account.py), [sp_email.py](../scripts/sp_email.py), [sp_collabs.py](../scripts/sp_collabs.py) | Tool gọi riêng từng bước onboarding |
| [collabs_onboarding.py](../scripts/collabs_onboarding.py) | Logic đọc dữ liệu và thao tác từng màn hình Collabs, được script signup gọi |
| [clonefbig_client.py](../scripts/clonefbig_client.py) | Mua token Instagram qua clonefbig và lưu đơn local, không in bí mật |
| [instagram_connect.py](../scripts/instagram_connect.py) | Mua token, nhập cookie, chuyển Instagram professional và nối vào Collabs |
| [ig_inventory.py](../scripts/ig_inventory.py) | Kiểm kê token đã mua (connected/chưa gán/retired), không in token; dùng trước khi mua hoặc chuyển token |
| [corrected_identity_list.py](../scripts/corrected_identity_list.py) | Đọc CSV identity đã xác thực và kiểm tra ID, email và các trường Collabs |
| [troubleshoot_signup.py](../scripts/troubleshoot_signup.py) | Kiểm tra chẩn đoán dành cho luồng signup |
| [rehearse_profile_pilot.py](../scripts/rehearse_profile_pilot.py) | Diễn tập cấp identity và checkpoint bằng dữ liệu giả |
| [import_brand_workbook.py](../scripts/import_brand_workbook.py) | Chuẩn hóa workbook brand thành CSV đầy đủ (`--full`) hoặc CSV 3 cột để nhập catalog |
| [ap_session.py](../scripts/ap_session.py), [ap_api.py](../scripts/ap_api.py) | Kiểm phiên Collabs và chẩn đoán API/form của một tài khoản |
| [ap_keepalive.py](../scripts/ap_keepalive.py) | Ping giữ phiên 24h cho các account đã có cookie; chạy định kỳ bằng Task Scheduler |
| [ap_survey.py](../scripts/ap_survey.py) | Đọc câu hỏi form, mô tả brand và lưu survey cache |
| [ap_draft.py](../scripts/ap_draft.py) | Soạn/cache câu trả lời theo rule + model |
| [ap_apply.py](../scripts/ap_apply.py), [ap_sync.py](../scripts/ap_sync.py) | Nộp một application và đồng bộ duyệt/link vào bảng `partnerships` |
| [ap_profile.py](../scripts/ap_profile.py) | Chuẩn hoá profile một lần qua `CreatorProfileMutation` (display name, about, DOB, gender, location, visibility) trước khi nộp application |
| [ap_recycle.py](../scripts/ap_recycle.py) | Mở lại brand declined sau cooldown để account khác nộp vòng sau |
| [ap_run.py](../scripts/ap_run.py), [ap_status.py](../scripts/ap_status.py) | Chạy cả dải (song song theo account) và đọc trạng thái không mở browser |
| [ap_dashboard.py](../scripts/ap_dashboard.py) | Sinh dashboard HTML/JSON từ SQLite; `--serve` cho bản live tự làm mới |
| [chain_run.py](../scripts/chain_run.py) | Chuỗi 3 giai đoạn: sp_run → ig_run → sync-creators → mint session → ap_profile → ap_run |
| [profile_queue.py](../scripts/profile_queue.py), [sp_release.py](../scripts/sp_release.py) | Hàng đợi profile theo hạn mức proxy; trả browser ID đã xong |
| [sp_restart.py](../scripts/sp_restart.py) | Restart onboarding Shopify an toàn, không tạo profile/identity mới |
| [runtime_guard.py](../scripts/runtime_guard.py), [runtime_pool.py](../scripts/runtime_pool.py) | Watchdog/phục hồi; lease, focus mutex, DB WAL |
| [draft_application.py](../scripts/draft_application.py) | Soạn nháp form offline hoặc qua adapter model từ dữ kiện đã xác minh |
| [collab_mail.py](../scripts/collab_mail.py) | Đọc mail "New collab", map sang identity, sync và export; `--ads` dựng campaign |
| [ads_auth.py](../scripts/ads_auth.py), [ads_account.py](../scripts/ads_account.py) | Cấp quyền Google Ads (refresh token) và đọc account qua MCC |
| [ads_review.py](../scripts/ads_review.py) | Đối soát chi phí Ads và hoa hồng từ CSV chuẩn |
| [telegram_console.py](../scripts/telegram_console.py) | Lệnh Telegram cố định và tổng hợp theo lịch tùy chọn |