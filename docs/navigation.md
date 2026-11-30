# Vela · Bản đồ điều hướng

Bắt đầu ở [AGENTS.md](../AGENTS.md), xem [trạng thái](status.md), rồi mở đúng file cho việc đang làm. Anh có thể sửa trực tiếp các file gốc bên dưới.

## File nào giữ nội dung gì?

| File gốc | Nội dung | Sửa khi |
| --- | --- | --- |
| [README.md](../README.md) | Vela làm gì và các điểm vào chính | Đổi phạm vi dự án hoặc đường dẫn bắt đầu |
| [AGENTS.md](../AGENTS.md) | Hướng dẫn phiên mới, cách nhận việc, giới hạn và quy tắc bàn giao | Đổi cách agent xử lý một yêu cầu hoặc khi nào cần Anh tham gia |
| [status.md](status.md) | Checkpoint hiện tại, bằng chứng, bước đang chờ và nơi tiếp tục | Có kết quả mới, blocker mới hoặc bàn giao lượt đang dở |
| [operations.md](operations.md) | Quy trình Windows, điều kiện chạy/dừng, lệnh, phục hồi, form brand, Ads và Telegram | Chốt hoặc đổi một bước thao tác. Đây là chỗ Anh sửa trình tự và lệnh chuẩn |
| [PLAN.md](../PLAN.md) | Mục tiêu, thứ tự triển khai, quyết định và giới hạn của thử nghiệm | Anh đổi ưu tiên, phạm vi hoặc ngân sách đã chốt |
| [vela-checklist.md](vela-checklist.md) | Tiêu chí nghiệm thu và bằng chứng theo giai đoạn | Thêm tiêu chí hoặc có bằng chứng để đánh dấu đạt |
| [vela-system-map.md](vela-system-map.md) | Sơ đồ luồng, đầu vào/đầu ra của tác vụ, model và effort đề xuất | Đổi cách ghép tác vụ, giao diện gọi hoặc cách chọn model |
| [vela-design.md](vela-design.md) | Lý do thiết kế, rủi ro, giới hạn và quyết định mở rộng | Thay đổi lựa chọn kiến trúc hoặc giả định kinh doanh |
| [signup-troubleshooting.md](signup-troubleshooting.md) | Cách khoanh vùng lỗi đăng ký Shopify | Có triệu chứng, chẩn đoán hoặc cách phục hồi đã kiểm tra |
| [instagram-automation.md](instagram-automation.md) | Thiết kế, trạng thái và bài học của luồng mua token → nhập cookie → nối Instagram cho Collabs | Đổi luồng Instagram, định dạng token hoặc cách xử lý lỗi |
| [automation-runtime.md](automation-runtime.md) | Tách tool, runner không dùng model, exit code, log, incident và phân công AI | Đổi cách chạy lặp lại, thêm bước hoặc xử lý sự cố |
| [shopify-runtime.md](shopify-runtime.md) | Runtime Shopify/Collabs: bảng bước, tool, exit code, incident và các khối sự cố cần xây | Đổi luồng identity → Shopify → email → Collabs hoặc thêm bước |

Khi chốt quy trình, sửa `operations.md` trước. Nếu thay đổi đó ảnh hưởng cách mở phiên thì cập nhật phần chỉ dẫn ngắn trong `AGENTS.md`. Khi chạy ra kết quả, cập nhật `status.md` và tick checklist nếu đã đủ bằng chứng.

## Mở gì theo việc đang làm?

| Việc | Đọc trước | Tham chiếu khi cần |
| --- | --- | --- |
| Chạy một dải identity được giao | [Runtime Shopify/Collabs](shopify-runtime.md) | [Quy trình chuẩn](operations.md#quy-trình-chuẩn-cho-lô-identity), [chẩn đoán signup](signup-troubleshooting.md) |
| Nối Instagram cho `0001` | [Handoff Instagram](../handoffs/2026-11-29-instagram.md) | [Trạng thái](status.md) |
| Nối Instagram tự động cho `0002`–`0005` | [Runtime](automation-runtime.md) | [Runbook](operations.md#instagram-tự-động-giai-đoạn-1), [trạng thái](status.md) |
| Lỗi GPM, Gmail hoặc proxy | [Runbook](operations.md#giai-đoạn-1-trên-windows) | [Handoff API và pilot](../handoffs/2026-11-29-api-setup-and-five-profiles.md), [lịch sử sự cố GPM](../handoffs/2026-11-28-gpm-profile-startup.md) |
| Làm form brand, ghi link hoặc đối soát Ads | [Runbook từ workbook đến partnership](operations.md#từ-workbook-đến-partnership-đầu-tiên) | [Checklist](vela-checklist.md), [sơ đồ hệ thống](vela-system-map.md) |
| Tra tài liệu mentor hoặc lịch sử pilot | [Phân tích Collabs Agent](collabs-agent-reference.md) | [CLI mentor](../resources/collabs_agent_tool.md), [lưu trữ](archive/) |

## Thư mục và đầu vào

| Vị trí | Mục đích |
| --- | --- |
| [docs/](./) | Quy trình, trạng thái, thiết kế và điều hướng đang dùng |
| [docs/archive/](archive/) | Bản nháp ban đầu, kế hoạch pilot cũ và ghi chú rời. Dùng để tra lịch sử |
| [handoffs/](../handoffs/) | Bàn giao theo ngày, bằng chứng đã thấy và cách tiếp tục từng ca |
| [data/](../data/) | `final_identity_list.csv` chứa dữ liệu identity đã xác thực. Mapping GPM thực tế lấy từ SQLite |
| [resources/](../resources/) | Workbook brand gốc, tài liệu mentor và tư liệu tham khảo. `brand.xlsx` là đầu vào bộ nhập catalog |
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
| [corrected_identity_list.py](../scripts/corrected_identity_list.py) | Đọc CSV identity đã xác thực và kiểm tra ID, email và các trường Collabs |
| [troubleshoot_signup.py](../scripts/troubleshoot_signup.py) | Kiểm tra chẩn đoán dành cho luồng signup |
| [rehearse_profile_pilot.py](../scripts/rehearse_profile_pilot.py) | Diễn tập cấp identity và checkpoint bằng dữ liệu giả |
| [import_brand_workbook.py](../scripts/import_brand_workbook.py) | Chuẩn hóa workbook brand thành CSV để nhập catalog |
| [draft_application.py](../scripts/draft_application.py) | Soạn nháp form offline hoặc qua adapter model từ dữ kiện đã xác minh |
| [ads_review.py](../scripts/ads_review.py) | Đối soát chi phí Ads và hoa hồng từ CSV chuẩn |
| [telegram_console.py](../scripts/telegram_console.py) | Lệnh Telegram cố định và tổng hợp theo lịch tùy chọn |