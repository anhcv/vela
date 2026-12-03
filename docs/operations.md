# Vận hành Vela trên Windows

Đây là file gốc để sửa trình tự thao tác, lệnh chạy, điều kiện dừng và cách khôi phục. Xem [trạng thái](status.md) để biết phiên đang ở đâu và [bản đồ điều hướng](navigation.md) để tìm file liên quan.

Bản local ngày 28/11/2026 dùng Python 3.11 và thư viện chuẩn. Chạy từ thư mục repo. CLI ghi nghiệp vụ vào SQLite. Bot đọc cùng DB. Chương trình đối soát CSV dành cho Ads có thể chạy riêng khi chưa đủ chi tiết để nhập từng đơn vào sổ cái.

## Trạng thái 01/12/2026 và thứ tự chạy

- **38/40** identity tới Collabs `waiting_social` (`0001`–`0033`, `0036`–`0040`); `0034`/`0035` còn 405 trial.
- **29/40** đã nối IG (`0001`–`0019`, `0021`–`0030`); 11 ID chờ token Clonefbig (`0020`, `0031`–`0040`).
- **290 application**: 3 approved, 286 submitted, 1 declined, 1 link; 29 account đủ 10/10; quota trượt ~07/12.
- Chặn: Clonefbig HTTP 402, proxy ~8–10 hard session. Kế hoạch A/B/C ở [PLAN](../PLAN.md); trạng thái chi tiết ở [báo cáo 01/12](reports/2026-12-01-system-status.md).

Chuỗi 3 giai đoạn: `python scripts/chain_run.py --identities N-M --stages onboard,instagram,apply --commit --workers 2 --json`. Trước khi apply song song, chain mint session Collabs tuần tự; `profile_queue.py` giữ tối đa ~8 profile active.
## Giai đoạn 1 trên Windows

| Phần việc | Lệnh hoặc thao tác | Kết quả |
|---|---|---|
| GPM Local API | `python scripts/check_connections.py gpm` | HTTP 200. Giữ API trên localhost. |
| Gmail OAuth và catch-all | `python scripts/check_connections.py gmail` và `python scripts/check_connections.py gmail --catch-all MA` | Đã xác nhận đúng mailbox và alias gốc trong header To. Đổi MA thành mã thư mẫu gồm 6–20 chữ thường hoặc chữ số. |
| Evomi trực tiếp từ Windows | `python scripts/check_connections.py evomi --live` | Đã đạt trong PowerShell của Anh. Lệnh đo đường kết nối từ tiến trình gọi tới gateway. |
| Profile chẩn đoán | `python scripts/check_connections.py gpm-pilot --inspect` | Đã đọc lại đúng HTTP và hard session. DIAG mở được, IP báo US và khớp giữa các trang kiểm tra trong trình duyệt. |
| Diễn tập identity và checkpoint | `python scripts/rehearse_profile_pilot.py` | Đạt mốc 1 → 2 → 5 và cấp bổ sung lô trên SQLite trong bộ nhớ. Alias mô phỏng thuộc miền .invalid. |
| Lượt Shopify thật | `python scripts/prepare_shopify_pilot.py`, sau đó `python scripts/shopify_signup.py run` | Shopify đã nhận đăng ký 0001, mở trang quản trị và gửi thư xác thực. Link xác minh đã được mở một lần và chuyển về Shopify Admin. Nhánh email ở `email_verify_pending`. Collabs 0001 đã hoàn tất onboarding và dừng tại `waiting_social`. |

Mã curl 7 là lỗi thiết lập kết nối tới máy đích hoặc proxy. Lần thử từ Codex đo đường mạng riêng của tiến trình chẩn đoán để khoanh vùng lỗi. Vela không cần chạy qua Codex. Nếu tiến trình Vela sẽ gọi thẳng gateway, chạy phép thử Evomi từ chính tiến trình đó trên Windows. Với lượt thao tác trong GPM, xác nhận IP thoát trong đúng profile. Kết quả curl 7 của phiên Codex và kết quả thành công của trình duyệt đo hai đường kết nối khác nhau. [Mã lỗi curl](https://curl.se/libcurl/c/libcurl-errors.html)

Thông tin identity đã xác thực nằm trong `data/final_identity_list.csv`. Khi khởi tạo DB trống, script lấy ID và alias từ CSV và cấp hard session cho từng ID. SQLite lưu alias vận hành, mapping GPM và checkpoint. Lệnh `python scripts/prepare_shopify_pilot.py --refresh-aliases` đối chiếu alias với CSV cho lượt chưa gửi, đồng thời giữ ID, hard session, profile và lịch sử email. Nếu đã gửi bằng một địa chỉ cũ, đối soát trước khi đổi.

Lệnh `python scripts/prepare_shopify_pilot.py --identity 2` cấp profile cho một identity cụ thể. Khi chạy lại, lệnh kiểm tra mapping và mở tab signup nếu thiếu. Nếu GPM chưa xác nhận tạo profile, đối soát profile đã giữ chỗ trước khi thử lại.

Trong VELA-SHOPIFY-0001, script dùng alias đã cấp để vào Shopify trial. Sau khi Shopify tạo tài khoản, nhánh Collabs dùng cùng phiên để tiếp tục onboarding từ identity list final. Nhánh Gmail theo dõi xác thực thư riêng.

Giai đoạn 1 không cần mô hình AI. Các script dùng Playwright, Gmail API và checkpoint SQLite. Bước soạn câu trả lời cho form brand có thể dùng bản offline hoặc tùy chọn DeepSeek/Gemini. Kiểm tra Gmail cần thư viện OAuth của Google và requests.

### Quy trình chuẩn cho lô identity

Luồng đã chạy thành công cho `0001`–`0005` (mốc đầu 30/11) là **Shopify trial → đăng nhập Collabs bằng cùng tài khoản Shopify → Connect your social accounts**. **Cập nhật 01/12:** 38/40 ID đã tới `waiting_social`; `0034`/`0035` còn 405. Khi Anh giao dải mới, mục tiêu mặc định vẫn là `waiting_social` cho từng ID được giao. Lời mời hoặc link merchant là đầu vào của giai đoạn nộp hồ sơ brand. Chỉ yêu cầu ở giai đoạn này nếu giao diện thực tế hiển thị đó là điều kiện bắt buộc.

1. Từ thư mục gốc, lấy các dòng đã duyệt trong `data/final_identity_list.csv`. Đối chiếu ID, alias, tính đầy đủ của tên, ngày sinh, quốc gia và mapping trong `.local/vela-identities.sqlite3`. Đọc trực tiếp dữ liệu đã duyệt, giữ nguyên quốc gia và tên trên dòng, và tiếp tục mà không hỏi lại để xác nhận chung. Nếu có lỗi, chỉ báo ID và trường thiếu hoặc xung đột, tránh in dữ liệu cá nhân.
2. Xử lý tuần tự từng ID. Xem `status` trước. Nếu ID chưa được cấp profile, dùng `prepare_shopify_pilot.py --identity N` để cấp profile và hard session đã lưu. Nếu profile đã có, gắn lại đúng cửa sổ và tiếp tục từ checkpoint, giữ các tab đang mở.
3. Chạy `shopify_signup.py run --identity N --accept-bundled-marketing --create-account` cho một ID, hoặc `python scripts/sp_run.py --identities N-M --json` cho cả dải. Dùng cùng Shopify account để vào Collabs trực tiếp. Script lấy danh mục và loại sản phẩm theo CSV, mở **View more** nếu cần, rồi dừng tại `waiting_social`. Email chạy song song và có thể còn `email_verify_pending` khi đã tới mốc social; runtime ghi danh sách này ở `email_pending`.
4. Nếu một ID bị chặn, lưu trạng thái và báo đúng màn hình. Đối soát tab hoặc thư trước khi thử lại thao tác đã gửi. Giữ mọi ID khác trong phạm vi chạy nếu chúng có thể tiếp tục độc lập. Kết nối Instagram và nộp hồ sơ brand là hai bước riêng.

Ví dụ cho `0006`. Chỉ chạy lệnh `prepare` nếu chưa có mapping GPM.

```powershell
python scripts/shopify_signup.py status --identity 6
python scripts/prepare_shopify_pilot.py --identity 6
python scripts/shopify_signup.py run --identity 6 --accept-bundled-marketing --create-account
python scripts/shopify_signup.py status --identity 6

# Cả dải, không gọi AI: runner tự gọi từng bước và ghi incident khi dừng
python scripts/sp_run.py --identities 6-10 --json
```

### Chạy song song (tối đa 3 worker)

Chỉ tăng sau khi đã chạy 1–2 ID sạch và bộ test xanh. Mỗi worker mở một SQLite connection riêng (WAL + busy_timeout 5s + retry khi "database is locked") và giữ lease `.local/locks/<profile>.lock` cho đúng một profile GPM. Worker sau khởi động chậm 15–30s; giữa hai ID trong cùng worker nghỉ 3–10s.

```powershell
python scripts/sp_run.py --identities 22-26 --workers 1 --json
python scripts/sp_run.py --identities 27-30 --workers 2 --json
```

- Không dùng worker pool cho `scripts/ap_*`: apply brand có quota 10/tuần và phải tuần tự trong từng account.
- `bring_to_front` chỉ đi qua mutex `.local/locks/focus.lock` và chỉ khi gặp challenge/Cloudflare; vòng lặp bình thường không lấy focus.
- JSON cuối batch có `metrics`: n/median/p90 từng bước, lỗi theo reason, số lần phục hồi, token/ID, số lần chờ focus. Bản đầy đủ ở `.local/logs/{sp|ig}/metrics-*.json`.
- Dừng dải tự động khi 3 ID cùng một reason (`SAME_REASON_LIMIT`); đây là lỗi tool, không phải lỗi tài khoản.

### Hàng đợi profile theo hạn mức proxy

Proxy/GPM từng bị coi là chỉ cho **8–10 hard session đồng thời**. Kiểm lại 02/12: **Evomi không giới hạn session/concurrency** (FAQ), và lỗi thật là **GPM `ProxyCheckFailed`** — bước kiểm proxy trước khi mở profile của GPM trả false-negative khi start dồn dập. Gọi `/profiles/start/{id}?skip_proxy_check=true` thì **20/20 profile mở thành công**; trình duyệt vẫn đi qua proxy, proxy chết sẽ lộ ra ở bước tải trang. Vì vậy:

- `shopify_signup.start_profile` mặc định thêm `skip_proxy_check=true` (`VELA_SKIP_PROXY_CHECK=0` để tắt). Không còn chờ/retry `ProxyCheckFailed`; kiểm tra mạng thật ở page load hoặc `sp_ipcheck`.
- `scripts/profile_queue.py` giữ ledger `.local/profile-slots.json`; `ensure_capacity` mặc định 8, đặt `VELA_MAX_PROFILES=20` sau khi xác nhận máy đủ RAM.
- Mọi lần start đi qua `profile_start.lock`; không start song song nhiều profile mới.
- Không reset profile, không tạo profile mới chỉ để retry. ID kẹt người dùng `needs_human`.
- Trước khi apply song song, mint session Collabs **tuần tự** bằng `ap_session.py`; `ap_run` sau đó chỉ đi HTTP.

**Nâng lên 20:** đặt `VELA_MAX_PROFILES=20` và tăng `--workers` (hiện cap 3 ở `sp_run`/`ig_run`, 6 ở `ap_run`); test 2–3 profile trước. RAM 31,7 GB, 12 vCPU; 20 Chrome ~19,8 GB nên còn ~12 GB cho OS/Python — theo dõi RAM, tránh mở 20 browser cùng lúc với Ads/Chrome thường. Không cần nâng gói Evomi; chỉ cần kiểm GPM plan nếu GPM báo giới hạn browser (khác `ProxyCheckFailed`).

### Mở profile xem tay

Nút **Mở** trong GPM luôn chạy proxy check trước khi start. Với Evomi hard session bước này trả `ProxyCheckFailed` giả (đo 03/12: proxy trả HTTP 200 nhưng GPM vẫn fail), nên cửa sổ có thể hiện rồi tắt, hoặc không hiện. Mở bằng helper thay vì nút UI:

```powershell
python scripts/gpm_open.py --identity 49
```

Helper start bằng `skip_proxy_check=true`, bỏ profile khỏi ledger slot (để `release_one` không tự đóng) và không stop/reset profile. `release_one` chỉ stop profile do runtime tự start và có trong `.local/profile-slots.json`; browser mở tay không có lease/ledger nên được bỏ qua. Nếu vẫn không thấy cửa sổ, chờ 15–30 giây cho Chrome cũ thoát hẳn rồi thử lại; log `Stuck at: Starting` là watchdog của GPM, không phải profile hỏng.

### Chuỗi 3 giai đoạn

```powershell
python scripts/chain_run.py --identities 21-30 --stages onboard,instagram --workers 1 --json
python scripts/chain_run.py --identities 21-30 --stages apply --commit --workers 2 --json
```

`chain_run` gọi lần lượt `sp_run` → `ig_run` → `vela sync-creators` → mint session tuần tự → `ap_profile` → `ap_run`. Không gọi model. Bước `ap_profile` chạy **một lần** cho mỗi identity ngay sau khi mint session và trước application đầu tiên; profile API không phụ thuộc menu web. Nếu Clonefbig hết số dư, bước IG trả `purchase_failed` (HTTP 402) và chain dừng ở exit 2; không mua lặp.

Khi cần chạy riêng bước profile (ví dụ backfill 0001–0030 đã nộp đủ quota):

```powershell
python scripts/ap_profile.py --identities 1-30 --json            # plan, không ghi
python scripts/ap_profile.py --identities 1-30 --commit --json   # ghi một lần
python scripts/ap_profile.py --identity 29 --force --commit --json
```

### Xử lý passkey, xác minh email và form treo

Bốn màn hình dưới đây từng làm lô `0006`–`0010` dừng lại. Script hiện xử lý hoặc báo đúng bước:

1. **Create a passkey** xuất hiện sau khi tạo tài khoản và sau khi chọn tài khoản Collabs. Script bấm **Not now** rồi đi tiếp. Tab passkey cũ còn mở không còn chặn lượt Collabs mới.
2. **Xác minh email** chuyển tới `accounts.shopify.com/accounts/<id>/personal`. Script đọc badge **Verified** cạnh đúng alias và ghi `verified`, không cần thao tác tay. Mở lại link đã dùng sẽ báo link invalid; đó là link đã tiêu thụ, không phải lỗi xác minh mới.
3. **Collabs shell trắng** (chỉ còn dòng "Skip to content"): script tải lại tab một lần rồi chờ OAuth.
4. **Create account chưa mở Admin**: script chờ thử thách Cloudflare tối đa khoảng 150 giây và nhận cả trial checkout. Nếu checkpoint vẫn `account_click_pending`, đối soát form và thư rồi chạy lệnh sau; lệnh chỉ bấm lại khi form đúng alias còn mở và chưa có Admin.

```powershell
python scripts/shopify_signup.py retry-account --identity 10
```

5. **Trial bấm xong nhưng không xác nhận** (tab dừng ở `admin.shopify.com/signup` báo "Method Not Allowed", hoặc không có form Accounts): runner tự chạy bước `retry-trial` — chỉ bấm lại khi chưa có Admin, chưa có form Accounts đúng alias và chưa có thư; tối đa 2 lần cho mỗi ID (`signup_run.trial_retries`). Chạy tay khi cần:

```powershell
python scripts/shopify_signup.py retry-trial --identity 20
```

Với lô lớn, dùng runtime không gọi AI ở [shopify-runtime.md](shopify-runtime.md) thay vì chạy từng lệnh tay.

### Chạy luồng hỗ trợ đăng ký

Tài liệu CLI của mentor mô tả lệnh chạy một lượt `signup`, lô hữu hạn `signup-canary` và bộ điều phối `signup-driver`. Vela áp dụng việc lưu tiến độ riêng theo identity/profile và giới hạn một lượt chạy khi nghiệm thu ban đầu. Tài liệu tham chiếu chưa có mã nguồn của phần nhập form. [CLI mentor](../resources/collabs_agent_tool.md) · [Phân tích Vela](collabs-agent-reference.md)

```powershell
# Bước cài đặt một lần. Dùng Chromium có sẵn trong GPM.
python -m pip install --target .local/playwright-python "playwright>=1.60,<2"
python scripts/shopify_signup.py run --identity 1 --seconds 120
# Gửi bước tạo tài khoản theo lựa chọn của chủ tài khoản:
python scripts/shopify_signup.py run --identity 1 --accept-bundled-marketing --create-account
python scripts/shopify_signup.py status --identity 1
```

1. Playwright gắn qua CDP trên localhost vào đúng Chromium profile đã gán. Nếu GPM không giữ tab signup sau khi mở lại và chưa có trang Shopify nào khác, lệnh mở một tab đăng ký mới. Trang Shopify có ô email chính và ô thứ hai ở cuối trang. Lệnh điền ô chính, giữ các tab khác, và dừng để đối soát nếu dữ liệu hoặc màn hình hiện tại khác dự kiến.
2. Script bỏ chọn ô marketing riêng nếu tùy chọn. `--accept-bundled-marketing` cho phép nút trial gộp nhận marketing. Script lưu `trial_click_pending` trước khi bấm và `trial_opened` khi Shopify chuyển màn hình. Khi form tạo tài khoản có đúng alias, script đọc `SHOPIFY_SHOP_PW` từ `.env` vào trường mật khẩu và không in giá trị. `--create-account` tự bấm nút tạo tài khoản nếu thông báo trên form khớp màn hình đã kiểm tra. Script lưu `account_click_pending` trước thao tác và `submitted` khi Shopify mở store onboarding hoặc trial checkout; thử thách Cloudflare sau khi bấm có thể giữ trang khoảng 90 giây. Nếu chưa rõ kết quả ở một checkpoint `pending`, kiểm tra browser hoặc thư trước khi thử lại.
3. `run` chờ Gmail và thử nhánh Collabs song song sau khi mở trial. Gmail lọc thư theo mốc lần thử, alias, người gửi và tiêu đề. Một thư phù hợp cập nhật Shopify tới `email_found`. Thời gian chờ mặc định 120 giây. Lệnh đọc nội dung chỉ của thư đã khớp, kiểm tra xác thực DMARC rồi mở một link trực tiếp tới miền xác minh Shopify trong cùng profile. Shopify chuyển link hợp lệ tới trang account profile có badge **Verified**; script dùng badge này làm bằng chứng. Nếu chưa thấy badge, lượt giữ `email_verify_pending` để đối soát. Script không in link hoặc tự mở lại.
4. Collabs dùng phiên Shopify trong profile đã gán và có thể chạy song song với nhánh Gmail. Script đọc dòng tương ứng trong `data/final_identity_list.csv`, đối chiếu ID và email với mapping, rồi điền dữ liệu theo từng màn hình. Tới **Connect your social accounts**, script ghi `waiting_social` và dừng. Đã xác nhận checkpoint này trên profile 0001.
5. Chạy lại `run` để tiếp tục. Dùng `collabs` khi chỉ cần chạy nhánh trình duyệt và `wait-email` khi chỉ cần đọc Gmail. `status` hiển thị hai checkpoint riêng.

Sau lần GPM từ chối proxy trước đó, mở lại profile 0001 thành công với nguyên cấu hình và hard session. Hai trang kiểm tra trong chính trình duyệt trả cùng IP, quốc gia US. Phiên Codex vẫn gặp lỗi quyền socket khi gọi thẳng gateway từ tiến trình chẩn đoán, trong khi GPM đi qua proxy được. Nếu lỗi tái diễn, đọc thông báo GPM trước khi thay cấu hình và giữ checkpoint hiện tại.

### Đọc identity list và xuất trạng thái gắn profile

```powershell
python scripts/shopify_signup.py export
python scripts/shopify_signup.py collabs --identity 1
python scripts/shopify_signup.py status --identity 1
```

`export` tạo `data/identity-export.csv` từ danh sách đã xác thực và cập nhật `profile_assigned` theo SQLite trong bản xuất. Có thể truyền đường dẫn khác cho `export`. Lệnh bảo vệ file hiện có khỏi bị ghi đè.

Điền ngày sinh thực theo `YYYY-MM-DD` và quốc gia theo nhãn trên Collabs vào dòng sẽ chạy. Mỗi nhóm `content_categories` và `product_types` nhận 1–5 nhãn đúng trên giao diện, phân cách bằng `|`. `skip_values=yes` bấm **Skip step**, `no` dừng tại Values để chọn. `identity_id` và `email` phải khớp SQLite. Trạng thái `profile_assigned` phản ánh lúc xuất, còn GPM profile được xác định từ SQLite lúc chạy.

Ở hai bước nội dung và loại sản phẩm, script bấm **View more** nếu chưa tìm đủ 5 nhãn ưu tiên. Script ưu tiên tên khớp CSV, rồi dùng ánh xạ nhóm sản phẩm nếu tên cụ thể không xuất hiện. Script giữ các mục đã chọn, bổ sung theo thứ tự hiển thị và xác nhận đúng 5 mục trước khi bấm **Next**. Nếu màn hình cung cấp dưới 5 mục, script dừng tại bước đó.

**Mốc 30/11:** sau khi Anh gia hạn Evomi, `0002`–`0005` đã xác nhận 5 lựa chọn mỗi nhóm và tới `waiting_social` trên live. Với `0004`, Shopify Accounts tải chậm, nhưng lần đối soát sau đã thấy Shopify Admin và tìm được thư đúng alias. Khi Collabs mở tab trắng, tải lại đúng tab rồi chạy `python scripts/shopify_signup.py collabs --identity 4` đã tiếp tục thành công. Shopify còn ở `email_verify_pending`. Chạy tuần tự để tab đang thao tác được đưa lên trước.

Collabs dùng ngày sinh và quốc gia theo dòng đã xác thực trong CSV. Hồ sơ cũ đã lưu bằng `set-collabs-profile` vẫn dùng được khi chưa có CSV final.

## Instagram tự động (giai đoạn 1)

Runner không gọi model. Một lệnh cho cả dải:

```powershell
python scripts/ig_run.py --identities 2-5 --json
python scripts/ig_run.py --identities 27-30 --workers 2 --json
```

Exit `0` là cả dải ở `waitlist_ineligible`; exit `2` là có identity dừng (đọc `.local/incidents/ig/<id>.json`); exit `1` là lỗi cấu hình. Log từng sự kiện ở `.local/logs/ig/run-*.jsonl`. Runner tự thử lại `network_timeout` một lần (`--retry-transient`), các lý do khác dừng ngay để không che lỗi.

Từng bước gọi riêng khi cần chẩn đoán:

```powershell
python scripts/ig_status.py --identity 2
python scripts/ig_buy.py --identity 2
python scripts/ig_import.py --identity 2
python scripts/ig_connect.py --identity 2
python scripts/ig_connect.py --identity 2 --inspect
python scripts/ig_run.py --identities 2 --dry-run
```

`run` gồm ba bước: mua token Instagram qua clonefbig (`id=16`, `amount=1`), nhập cookie vào profile GPM, rồi đi luồng chuyển professional + cấp quyền + hoàn tất onboarding Collabs. Mỗi bước đọc checkpoint bảng `instagram_run` nên chạy lại là tiếp tục, không làm lại bước đã xong. `scripts/instagram_connect.py` vẫn là shim tương thích cho cách gọi cũ. Bảng bước và phân công AI ở [automation-runtime.md](automation-runtime.md).

Token mua về chỉ nằm trong `.local/instagram-tokens.json` (đã git-ignore). `data/final_identity_list.csv` giữ `instagram_handle` và `instagram_token_ref`, không chứa chuỗi bí mật. Ảnh bằng chứng từng mốc ở `.local/evidence/ig/<id>/`.

Điều kiện trước khi chạy: `python scripts/check_connections.py gpm` trả HTTP 200 và profile `VELA-SHOPIFY-000N` mở được. Nếu GPM báo lỗi proxy lúc start, chạy lại một lần; nếu vẫn lỗi, kiểm tra `python scripts/check_connections.py evomi --live` rồi mới thao tác tiếp.

Trạng thái cuối của giai đoạn 1 là `waitlist_ineligible`: Collabs hiển thị Instagram **Connected** đúng handle và màn hình **You don't meet the requirements, yet**. Đây là mốc hoàn tất tạo tài khoản Collab, không phải đã được duyệt chương trình.

Trước khi mở luồng Collabs, runner kiểm tra nhanh session Instagram (cookie `sessionid`/`ds_user_id`, path `/accounts/suspended`, `/accounts/login`, challenge) để không đi hết flow rồi mới vỡ. Nếu session chết, runner tự retire token và mua thay trong giới hạn `--max-repurchase` (mặc định **3**, tổng tối đa 4 token/ID). Các reason được tự thay: `token_invalid`, `account_suspended`, `handle_mismatch`, `account_missing`, `login_challenge`; hết lượt thì incident `needs_human`.

Khi identity dừng ở `blocked`, chạy `status` để đọc `reason`: `token_invalid`, `login_challenge`, `unknown_screen`, `needs_human`, `connect_not_opened`, `collabs_state`, `ui_changed`, `category_missing`… Token chỉ bị retire khi gặp các reason ở trên; lỗi màn hình/giao diện cần đối soát tab thật trước khi chạy lại.

Mỗi màn hình có watchdog 60s (blank 20s). Không reload tab OAuth: thang phục hồi là (a) Esc/đóng overlay, (b) bấm lại nút chính một lần, (c) đưa tab IG về `about:blank` rồi bấm Connect lại từ Collabs; tối đa 2 lần/ID rồi `needs_human`. Màn không nhận diện được chụp ảnh + body text đã lọc vào `.local/evidence/ig/<id>/unknown-screen-*.{png,txt}` và dừng với `unknown_screen`, không chờ hết giờ.

```powershell
python scripts/ig_run.py --identities 3 --max-repurchase 0
```

`--max-repurchase 0` khóa mua lại cho lần chạy đó, dùng khi muốn kiểm tra token hiện có mà không phát sinh chi phí.

## Từ workbook đến partnership đầu tiên

Luồng tự động hiện hành, chạy từ thư mục gốc:

```powershell
Set-Location D:\Mara\projects\vela
$env:PYTHONPATH = 'src'
$env:PYTHONUTF8 = '1'
python -m vela init
python scripts/import_brand_workbook.py resources/brand.xlsx --full --output .local/brand_catalog_full.csv
python -m vela enrich-catalog .local/brand_catalog_full.csv
python -m vela policy-scan
python -m vela sync-creators
python scripts/ap_session.py --identity 2 --json
python scripts/ap_survey.py --identity 2 --limit 10 --json
python scripts/ap_draft.py --identity 2 --brand "Ambered Ember" --json
python scripts/ap_apply.py --identity 2 --brand "Ambered Ember" --json          # plan
python scripts/ap_apply.py --identity 2 --brand "Ambered Ember" --commit       # nộp thật
python scripts/ap_sync.py --identity 2 --json
python -m vela links
python scripts/ap_dashboard.py --open
python scripts/ap_dashboard.py --serve --port 8788                            # live, tự reload 45s
python scripts/ap_keepalive.py --due --interval-hours 6 --workers 2 --json    # mỗi 3 giờ, HTTP-only
python scripts/ap_keepalive.py --audit --workers 4 --json                     # kiểm toàn dải, không browser
python scripts/ap_keepalive.py --identities 11,55 --refresh --max-refresh 5 --json  # mở browser có trần
python scripts/ap_run.py --all --commit --workers 3 --max-applications 500 --json
```

`init` tạo hoặc nâng schema trong giao dịch (hiện **schema 8**, thêm `creator_profiles`; bản 30/11 ghi schema 6, đã nâng khi bổ sung policy/catalog). Default DB là `.local/vela.sqlite3`. Nhập lại cùng catalog không nhân bản brand. `--full` bổ sung GID, store id, category và policy; `policy-scan` mặc định ghi, thêm `--dry-run` để chỉ xem. `ap_run.py` không có `--commit` thì chỉ plan. Mỗi tài khoản bị chặn ở 10 application/tuần; một brand chỉ được một account nộp (`brands.applied_creator`) và account khác bỏ qua. `ap_profile.py` chuẩn hoá profile một lần trước khi nộp; trạng thái ở `creator_profiles`, evidence ở `.local/evidence/ap/<id>/*-profile.json`. `ap_keepalive` chỉ ping account đã có cookie; account chưa có phiên sẽ được `ap_session`/`ap_run` mở browser lần đầu. Task `VelaKeepalive` chạy `--due` trên **toàn bộ creator** và **không** refresh: ping là HTTP qua proxy nên rẻ, còn mở browser là thao tác có chủ ý (`--refresh --max-refresh N`), tránh việc một lần Shopify revoke biến thành 100 lần mở profile. `ap_run --all --commit` tự preflight phiên và dừng nếu quá `--preflight-max-dead` (mặc định 5); cầu dao `--max-auth-failures 3` ngừng nhận account sau 3 lần `auth_expired` liên tiếp. Đọc [brand-apply.md](brand-apply.md) trước khi tăng `--max-apply`/`--workers`.

Luồng thủ công cũ vẫn dùng được để diễn tập hoặc khi cần ghi tay:

```powershell
python scripts/import_brand_workbook.py resources/brand.xlsx --output .local/catalog.csv
python -m vela import-catalog .local/catalog.csv
python -m vela status
python -m vela brands --limit 5
```

File nguồn thực tế cho 18.992 URL duy nhất. Có 17 dòng mang ID lệch với URL. Bộ nhập khôi phục 13 tên bằng đối chiếu ID trên toàn bảng, còn 2 tên mang nhãn `unverified`. Đây là mức nhất quán nội bộ. Người vận hành kiểm tra đúng chương trình trước khi ứng tuyển.

Ví dụ sau dùng biến giữ ID do lệnh `brands` trả về. Thay các giá trị minh họa bằng tham chiếu của mình khi ghi nhận sự kiện có thật. Dùng DB riêng qua `python -m vela --db .local/demo.sqlite3 init` và cùng đối số `--db` trước mọi lệnh con nếu muốn diễn tập.

```powershell
$creator = 'creator-demo'
$brand = 'ID-brand-tu-lenh-brands'
python -m vela register $creator 'owner-record-001'
python -m vela application $creator $brand draft
python -m vela application $creator $brand submitted
python -m vela application $creator $brand approved
python -m vela application $creator $brand approved --link 'https://example.org/affiliate-link'
python -m vela terms $brand allowed 'offer-terms-version-001'
python -m vela partnerships $creator
python -m vela cohorts
```

Ghi `submitted` sau khi người vận hành nộp qua UI. `approved` cho phép thiếu link. Trạng thái có thể đi đến `declined` hoặc `ended`. Chỉ dùng `terms ... allowed` sau khi xem quyền paid search. Giá trị `allowed` ở cấp chương trình là bước sàng lọc. Quyền cụ thể theo creator, keyword và đích đến cần được kiểm lại cho chiến dịch. `cohorts` đếm theo ngày Vela lần đầu ghi nhận `submitted` (giờ Việt Nam). Hồ sơ đi thẳng từ lời mời tới duyệt xuất hiện trong dashboard nhưng không nằm trong mẫu số hồ sơ đã nộp. DB nâng từ schema 1 chỉ có lịch sử từ lúc bắt đầu ghi sự kiện.

## Bản nháp theo câu hỏi thật

Bản tự động dùng `ap_survey` + `ap_draft` (xem trên): câu hỏi lấy từ API, rule trả lời boilerplate, model chỉ viết free text, cache theo brand/persona. Phần dưới là đường thủ công cho một form đã ẩn danh hoặc khi cần adapter độc lập.

Lưu JSON mẫu vào `.local/form.json` ở UTF-8, thay bằng câu hỏi và dữ kiện đã xác minh của creator.

```json
{
  "verified_facts": {"F1": "I publish Vietnamese-language product reviews."},
  "questions": [
    {"id": "Q1", "text": "How do you introduce products to your audience?", "fact_ids": ["F1"]},
    {"id": "Q2", "text": "How many monthly viewers do you reach?", "fact_ids": []}
  ]
}
```

```powershell
python scripts/draft_application.py --input .local/form.json --output .local/draft-offline.json
```

Offline ghép các dữ kiện đã chọn. Để AI diễn đạt riêng cho từng câu, cấu hình `DEEPSEEK_API_KEY` hoặc `GEMINI_API_KEY` trong môi trường riêng của tiến trình, duyệt phần dữ liệu gửi ra ngoài rồi dùng một trong hai lệnh sau. Mỗi câu trả về có nguồn dữ kiện đi kèm. Người vận hành so nghĩa của câu trả lời với nguồn trước khi dùng, nhất là các tuyên bố định tính. Câu thiếu căn cứ mang trạng thái `needs_evidence`. File đầu ra phải là tên mới.

```powershell
python scripts/draft_application.py --input .local/form.json --output .local/draft-deepseek.json --provider deepseek --send-redacted
python scripts/draft_application.py --input .local/form.json --output .local/draft-gemini.json --provider gemini --send-redacted
```

## Sổ cái và báo cáo danh mục

```powershell
python -m vela ledger sale-001 $creator $brand commission 80000 2026-11-20
python -m vela ledger ads-001 $creator $brand ad_cost 35000 2026-11-20
python -m vela ledger refund-001 $creator $brand refund 10000 2026-11-23 --sale sale-001
python -m vela ledger payout-001 $creator $brand payout 70000 2026-11-28
python -m vela report --since 2026-11-01 --until 2026-11-28 --by-partnership
```

Trong ví dụ, đóng góp sau Ads là **35.000 VND**. Payout 70.000 VND là dòng tiền. Dùng mã sự kiện ổn định từ nguồn, có tiền tố thương hiệu hoặc hệ thống nếu ID chỉ duy nhất trong nguồn đó. Nhập lại cùng ID/nội dung là thao tác an toàn. DB từ chối sửa tiền bằng cách tái dùng ID. Mỗi `commission` đại diện một đơn đã xác nhận, hoàn hết làm mất một đơn hợp lệ. Không nhập một hàng báo cáo tổng hợp như thể đó là một đơn.

Để phân tích cả chi phí chưa gán partnership, dùng hai bảng CSV chuẩn hóa. Công cụ yêu cầu VND nguyên, cùng múi giờ và ngày kế toán giữa hai nguồn. Khi nguồn là ngoại tệ, lưu chứng cứ tỷ giá và quy đổi trước. Không ghép trực tiếp báo cáo khác ngày tài khoản Ads. CSV Ads là tổng theo một tài khoản Ads, campaign và ngày. CSV commission là từng sự kiện duy nhất, đã loại pending. Ví dụ CSV dưới đây là dữ liệu giả.

```csv
date,timezone,currency,customer_id,campaign_id,partnership_id,paid_search,clicks,cost_vnd
2026-11-20,Asia/Ho_Chi_Minh,VND,ads-1,camp-1,p-1,allowed,50,35000
```

```csv
date,timezone,currency,event_id,partnership_id,kind,amount_vnd
2026-11-20,Asia/Ho_Chi_Minh,VND,order-1,p-1,valid_order,0
2026-11-20,Asia/Ho_Chi_Minh,VND,comm-1,p-1,commission,80000
2026-11-23,Asia/Ho_Chi_Minh,VND,adj-1,p-1,reversal,10000
2026-11-28,Asia/Ho_Chi_Minh,VND,cash-1,p-1,payout,70000
```

```powershell
python scripts/ads_review.py --ads .local/ads.csv --commissions .local/commissions.csv --start 2026-11-01 --end 2026-11-28
```

`partnership_id` trống là chưa ánh xạ. Nhiều ứng viên có thể phân cách bằng `|`. Chi phí đó vẫn nằm trong tổng danh mục. Quyền `paid_search` của file phân tích là `allowed`, `denied` hoặc `unknown`. CLI DB dùng `forbidden` cho trường hợp bị cấm. Kết quả JSON nêu số đơn, reversal, tiền về và đề xuất xem xét. Báo cáo CSV và báo cáo DB là hai cách nhìn có thể cùng chứa một nguồn tiền. Không cộng kết quả của hai báo cáo. Phí vận hành, thuế, chia lợi ích và chuyển đổi tiền tệ chưa được công cụ tự hạch toán.

## Telegram và chế độ chạy liên tục

**Iris (Vela)** là tên agent vận hành qua Telegram, dùng Hermes làm framework. Xem [tên agent](../AGENTS.md#tên-agent).

Bản local có lệnh `/status`, `/report`, `/pause`, `/resume`. Thử không cần token ngay trên máy:

```powershell
python scripts/telegram_console.py --db .local/vela.sqlite3 --local /status
python scripts/telegram_console.py --db .local/vela.sqlite3 --local /report
```

Để kết nối thật, thiết lập `TELEGRAM_BOT_TOKEN` và `VELA_TELEGRAM_USER_ID` (ID số của chủ bot) cho tài khoản Windows chạy Vela, mở chat riêng với bot, rồi chạy:

```powershell
python scripts/telegram_console.py --db .local/vela.sqlite3 --daily-hour 20
```

Console nhận lệnh qua kết nối đi ra, chỉ xử lý tin nhắn riêng từ ID đã cấu hình. Lệnh cố định chạy không tốn token AI. `--daily-hour 20` là ví dụ tùy chọn, gửi tổng hợp lũy kế sau 20 giờ Việt Nam ngày đó. Có thể bỏ đối số để chỉ trả lời khi được hỏi. Bot lưu vị trí đã nhận. Nếu máy chết đúng lúc Telegram đã nhận phản hồi nhưng DB chưa ghi vị trí, có thể thấy tin nhắn lặp. Pause/resume đặt trạng thái đích nên phát lại cùng lệnh vẫn an toàn. `/pause` chặn ghi nghiệp vụ trong Vela. Campaign đã bật ở Google vẫn có thể tiếp tục tiêu tiền.

Để chạy sau mất điện, dùng Windows Task Scheduler cho **một** tiến trình console. Chọn Python thật từ `(Get-Command python).Source`, thư mục làm việc là thư mục dự án và đối số dùng đường dẫn tuyệt đối tới script cùng DB. Chọn trigger At startup, tài khoản quyền thường có quyền đọc config/ghi DB, Run whether user is logged on or not, khởi động lại khi lỗi và bỏ giới hạn thời lượng tác vụ. Kiểm tra thiết lập sleep, nguồn và mạng. Dùng VPS hoặc máy luôn bật khác nếu máy cá nhân phải ngủ. Nếu dùng Hermes, dùng gateway riêng với bộ lệnh Vela được giới hạn. Mỗi bot token chỉ có một bộ nhận Telegram. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates) · [Hermes trên Windows](https://hermes-agent.nousresearch.com/docs/user-guide/windows-native)

**Nghiệm thu 24/7 trên máy đích** gồm hỏi status khi khóa màn hình, khởi động lại khi chưa đăng nhập, thử mất mạng rồi phục hồi, xác nhận duy nhất một báo cáo ngày, pause qua điện thoại rồi kiểm tra trạng thái bằng CLI. Khi máy mất điện hoàn toàn, bot trên chính máy đó không gửi được báo mất điện. Nếu đó là yêu cầu thì thêm heartbeat từ máy ra một điểm giám sát bên ngoài. Cấu hình live, lịch Windows và nghiệm thu này vẫn đang chờ.

## Sao lưu và khôi phục

Đặt quyền Windows cho thư mục DB và sao lưu vào nơi Anh kiểm soát, tốt nhất có bản ngoài ổ hệ thống. Dùng SQLite backup API để lấy snapshot cả khi có WAL. Ví dụ sau tạo file mới và mở bản sao ở chế độ chỉ đọc để kiểm tra tính toàn vẹn:

```powershell
@'
from contextlib import closing
from pathlib import Path
import sqlite3
import uuid

backup = Path(".local", f"backup-{uuid.uuid4().hex}.sqlite3").resolve()
with closing(sqlite3.connect("file:.local/vela.sqlite3?mode=ro", uri=True)) as source:
    with closing(sqlite3.connect(backup)) as destination:
        source.backup(destination)
with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as check:
    print(backup, check.execute("PRAGMA integrity_check").fetchone()[0])
'@ | python -
```

Thử khôi phục bằng cách mở **bản sao** qua `python -m vela --db <duong-dan-ban-sao> status` rồi đối chiếu `report` với bản gốc. Trước khi đổi DB production, dừng mọi tiến trình đang giữ DB. Khóa API nằm ngoài repo. Log và Telegram chỉ dùng số liệu tổng cùng ID vận hành. Sự kiện nhạy cảm được truy qua tham chiếu của người có quyền.

## Kiểm thử và khởi đầu session mới

```powershell
python -m unittest discover -s tests -v
```

Đọc [PLAN](../PLAN.md), [bản thiết kế](vela-design.md) rồi tài liệu này. Kiểm tra `status` trước khi nhập dữ liệu. Hệ thống lõi hiện hỗ trợ dữ liệu VND, thao tác Collabs do người thật thực hiện và báo cáo từ dữ liệu đã đưa vào. Mẫu xuất thật, quyền chạy paid search, mức lỗ ngày, API keys và nghiệm thu reboot là những đầu vào còn mở. Mỗi lần hoàn tất một mốc, cập nhật trạng thái, điều kiện kiểm chứng và việc tiếp theo trong PLAN.
