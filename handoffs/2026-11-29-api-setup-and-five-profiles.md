# Handoff · Chuẩn bị API, sau đó thử 5 profile

Cập nhật 30/11/2026. Đây là lịch sử chuẩn bị và chẩn đoán GPM, Gmail và Evomi. Xem [trạng thái hiện tại](../docs/status.md) và [hướng dẫn mở phiên](../AGENTS.md). Cả `0001`–`0005` đã tới `waiting_social`. Với dải `0006`–`0010` hoặc dải khác được giao, dùng [quy trình chuẩn cho lô identity](../docs/operations.md#quy-trình-chuẩn-cho-lô-identity). Các mục chuẩn bị và kết quả bên dưới ghi theo thời điểm thử. Không ghi khóa, proxy string, token, email xác thực hay mật khẩu vào tài liệu/chat/log.

## Quyết định đã chốt

- Danh sách vận hành hiện hành là `data/final_identity_list.csv` với 1.000 identity đã xác thực. Đọc [runbook](../docs/operations.md) để tiếp tục.
- Anh sở hữu `insightapps.io`, catch-all chuyển về một mailbox Gmail/Google Workspace. Kiểm tra mapping người nhận ban đầu trên thư mẫu trước khi tự ghép thư với identity.
- Luồng Anh đã thử: tạo Shopify account trước qua `shopify.com/signup`, dùng account đó vào Collabs, đi tới bước kết nối social thì dừng. Thử một profile rồi tối đa bốn profile còn lại. Không mặc định đã hoàn tất tài khoản chỉ vì đã tới màn hình social.
- **Giữ các tab đang mở của profile**: không đóng hoặc reset profile, không điều hướng thay tab của người dùng. Khi cần thao tác sau, ưu tiên kết nối vào profile đang chạy. Nếu đóng và mở lại là cần thiết, chỉ làm sau khi đã kiểm thử khả năng khôi phục tab; các form chưa gửi, cookie và session đăng nhập có thể không được khôi phục nguyên trạng.
- Song song: worker riêng cho từng profile, không dùng chung clipboard/chuột để ghép link; giới hạn số worker và đo tải. Các bước thao tác thật trên Collabs có ràng buộc quyền truy cập được mô tả trong [kế hoạch 5 profile](../docs/archive/phase-1-five-profiles.md); chuẩn bị và thử phần local/GPM/mail trước.

## Trạng thái đã kiểm tra trong session này

| Mục | Trạng thái thực tế |
|---|---|
| GPM | Thấy cửa sổ **GPMLogin Global v5.1.8-stable** đang chạy và một cửa sổ GPM-Browser. Không thao tác lên profile hay đóng tab. Command của môi trường thực thi không thấy tiến trình/listener; thử TCP `127.0.0.1:9495`, `:19995`, `:19955` đều không kết nối từ môi trường này. Chưa xác định được Local API URL thật hoặc nguyên nhân: có thể khác cổng hoặc khác phạm vi nhìn thấy. Không kết luận GPM chưa chạy. |
| Gmail project | Đã tạo project Google Cloud **Vela Gmail Integration**, project ID `vela-gmail-integration`, dưới tài khoản Google đang đăng nhập trên Chrome lúc tạo. Đã mở trang Gmail API đúng project. **Chưa bật API, chưa tạo OAuth client, chưa cấp quyền, chưa thử đọc Gmail.** |
| Python | Môi trường command có `google.auth` và `google_auth_oauthlib`; chưa có `googleapiclient`. Chưa cài gói hay sửa dependency của dự án. |
| `.env` | Đã có và Git ignore hoạt động; có các tên `GPM_API_BASE_URL`, `GPM_API_KEY`, `VELA_PROXY_URL`, `VELA_PROXY_LIST_PATH`, `SHOPIFY_SHOP_PW`. Session này thêm `GMAIL_MAILBOX_ADDRESS`, `GMAIL_OAUTH_CLIENT_FILE=.local/gmail-client.json`, `GMAIL_OAUTH_TOKEN_FILE=.local/gmail-token.json` nếu chưa có, không thay giá trị có sẵn. Những biến này là cấu hình dự kiến; **code Vela chưa tự đọc `.env` hay sử dụng chúng**. `.local/` cũng được ignore. |
| Hệ thống | Chưa xây identity generator, GPM adapter, Gmail adapter, kiểm tra proxy hay tạo 5 account. [Kế hoạch chi tiết](../docs/archive/phase-1-five-profiles.md). |

## Checklist · Anh làm / Codex làm

### A. GPM Local API

- [x] **Codex:** xác nhận tên và phiên bản ứng dụng đang hiển thị; không can thiệp các tab đang mở.
- [ ] **Anh:** trong GPM Login Global, mở phần **Settings / Cài đặt**, tìm **Local API / API** và xem địa chỉ, cổng chính xác. GPM có thể ghi cổng khác khi cổng mặc định bận. Để ứng dụng chạy, không đóng GPM-Browser. Nếu giao diện khác, chỉ cần ghi tên mục và URL hiển thị, không chụp phần chứa bí mật.
- [ ] **Anh:** điền địa chỉ gốc mà GPM hiển thị vào `GPM_API_BASE_URL` trong `.env`, ví dụ `http://127.0.0.1:9495` **chỉ là minh họa**, không phải cổng đã xác nhận; dùng đúng định dạng base URL mà phiên bản đó chỉ dẫn. Không đoán cổng.
- [ ] **Anh/Codex:** `GPM_API_KEY` đang là biến dự trù. Tài liệu GPM Global mô tả Local API chỉ phục vụ localhost, không yêu cầu API key; để trống nếu bản cài đặt cũng như vậy, không điền license hay mật khẩu. [Tài liệu API GPM](https://gpmlogin.com/doc?lang=en)
- [ ] **Codex, session sau:** kiểm tra read-only endpoint phù hợp với bản GPM đã xác định, chỉ báo trạng thái và version, không in danh sách profile/raw proxy. Nếu tiếp tục không kết nối, xác định ranh giới môi trường thực thi với máy chạy GPM trước khi đổi firewall hay cài phần mềm. Tuyệt đối không mở Local API ra Internet để khắc phục.
- [ ] **Codex:** viết adapter và kiểm thử giả lập; kiểm tra riêng start/attach/stop và khả năng giữ/khôi phục các tab trên profile thử do Anh chọn. Không dừng profile đang chạy để kiểm thử.

### B. Gmail API và OAuth

- [x] **Codex:** tạo project `vela-gmail-integration`; trang Gmail API đã được mở đúng project. Đây là project Cloud, không phải Gmail mailbox và chưa cấp quyền đọc thư.
- [ ] **Anh:** mở [Gmail API của project Vela](https://console.cloud.google.com/apis/library/gmail.googleapis.com?project=vela-gmail-integration), kiểm tra project ở thanh trên là **Vela Gmail Integration**. Review điều kiện Google hiển thị, sau đó chọn **Enable** nếu đồng ý. Khi trang chuyển sang **Manage**, API đã được bật. Chỉ thực hiện trong project Vela.
- [ ] **Anh:** trong Google Cloud mở **Google Auth Platform / OAuth consent screen**. Nếu chưa cấu hình, chọn **Get started**, điền tên ứng dụng `Vela Gmail`, email hỗ trợ và email liên hệ. Chọn **External** nếu dùng Gmail cá nhân hoặc không có lựa chọn Internal phù hợp; nếu mailbox và project nằm cùng tổ chức Workspace và có Internal thì có thể chọn Internal theo quản trị của tổ chức. Lưu cấu hình; giữ ứng dụng ở chế độ Testing nếu dùng External cho thử nghiệm cá nhân.
- [ ] **Anh:** tại **Audience → Test users**, thêm **tài khoản Gmail thật đang nhận thư catch-all** nếu app là External/Testing. Tài khoản tạo project và tài khoản mailbox có thể khác nhau. Nếu chính sách Workspace chặn, cần quản trị viên Workspace cấp phép. Token của app External ở Testing có thể hết hạn nhanh, nên cần sẵn phương án cấp lại và sau này xem lại trạng thái xuất bản.
- [ ] **Anh:** tại **Data Access / Scopes**, thêm `https://www.googleapis.com/auth/gmail.readonly` khi giao diện yêu cầu. Phạm vi này cho phép đọc nội dung mailbox, không chỉ thư Shopify; chỉ cấp cho ứng dụng và máy bạn tin cậy. Dùng `gmail.metadata` không đủ để đọc link trong nội dung thư.
- [ ] **Anh:** mở **Clients → Create client → Desktop app**, đặt tên `Vela Local` và tạo OAuth client. Tải JSON OAuth về, tự chuyển/đổi tên thành `D:\Mara\projects\vela\.local\gmail-client.json`; nếu `.local` chưa có thì tạo thư mục đó. Không gửi JSON, mã hay mật khẩu vào chat. Đường dẫn dự kiến tương ứng `GMAIL_OAUTH_CLIENT_FILE`.
- [ ] **Anh:** điền `GMAIL_MAILBOX_ADDRESS` trong `.env` bằng địa chỉ Gmail thực nhận catch-all. `GMAIL_OAUTH_TOKEN_FILE` trỏ `.local/gmail-token.json`, là nơi lưu token về sau; **không tự tạo hay paste token**. Mặc định này chỉ là quy ước, code chưa hỗ trợ.
- [ ] **Codex, session sau:** cài/khai báo dependency thích hợp nếu được phép, xây OAuth flow local và kiểm thử trên mailbox thật sau khi Anh đăng nhập/cấp quyền. Giữ token ngoài Git; không in nội dung thư. Kiểm tra một thư mẫu: địa chỉ nhận gốc có còn trong `To`/header hay không, vì catch-all có thể viết lại. Nếu không ghép được chắc chắn, dừng và yêu cầu đối soát. [Gmail Python quickstart](https://developers.google.com/workspace/gmail/api/quickstart/python) · [Scope](https://developers.google.com/workspace/gmail/api/auth/scopes)

### C. Evomi proxy

- [ ] **Anh:** trong Evomi Proxy Generator chọn gói residential đang dùng, country US, giao thức HTTP hoặc SOCKS5 được GPM hỗ trợ; giữ Expert Settings tắt ban đầu. Tạo **base proxy string** theo hướng dẫn Evomi. Để Vela sinh hard session ID riêng cho từng profile, chuỗi gốc phải **chưa có** `_session-`, `_hardsession-`, `_lockedsession-` hay lifetime của session; nếu generator bắt buộc thêm session, cần xem đúng định dạng rồi loại tham số đó trước khi lưu. Không gửi chuỗi thật qua chat.
- [ ] **Anh:** điền đầy đủ chuỗi gốc vào `VELA_PROXY_URL` trong `.env`. Hình thức minh họa: `http://USERNAME:PASSWORD_country-US@HOST:PORT`; dùng endpoint và cấu trúc thực tế Evomi cấp. Username/password trong chuỗi là bí mật. Các ký tự đặc biệt trong thông tin xác thực có thể cần URL-encode; không tự biến đổi nếu chưa chắc, để Codex kiểm tra cấu trúc bằng cách không in secret.
- [ ] **Anh:** để `VELA_PROXY_LIST_PATH` trống khi dùng **một cấu hình gốc** cho toàn bộ profile. Biến này chỉ dự kiến chứa đường dẫn tới file danh sách nhiều proxy khác nhau; không phải nơi đặt proxy link và hiện chưa cần. Nếu sau này dùng, file phải nằm trong `.local/`, không commit.
- [ ] **Codex, session sau:** đọc `.env` bằng trình nạp phù hợp và xác nhận cấu hình mà không in giá trị. Ghép `_hardsession-<ID>` vào **password**, không phải hostname; phát hiện session đã tồn tại và báo lỗi thay vì nối hai lần. Khớp protocol/cổng với Evomi và GPM. Test một profile giả lập trước, rồi kiểm tra kết nối thực tế trong profile thử với sự đồng ý vận hành; một session không bảo đảm IP duy nhất hay IP tồn tại mãi. [Evomi sessions](https://docs.evomi.com/proxy-instructions/residential-proxies/proxy-sessions/)

### D. Trước 5 profile

- [ ] **Anh:** nếu muốn tiếp tục dùng chung mật khẩu cho đợt thử, tự điền `SHOPIFY_SHOP_PW` trong `.env`; để trống nếu chưa muốn. Không gửi qua chat. Chưa có code tiêu thụ biến.
- [x] **Codex:** Đã có danh sách xác thực và mapping identity ↔ GPM profile trong SQLite.
- [ ] **Codex:** xây điều phối cho 1 worker/profile, checkpoint, giới hạn song song, cách phân biệt email chéo và khôi phục sau mất phản hồi. Diễn tập 1 → 2 → 5 trên fixture local; đo tài nguyên.
- [ ] **Codex + Anh:** nghiệm thu kết nối GPM, Gmail, proxy và bảo toàn tab trước; sau đó mới chạy lần đầu theo [kế hoạch 5 profile](../docs/archive/phase-1-five-profiles.md), với mốc dừng tại social. Thông tin đăng ký thật và điều kiện truy cập Shopify xem kế hoạch đó.
- [ ] **Codex:** thiết kế vault/password manager, mật khẩu riêng cho từng account và lộ trình đổi mật khẩu cũ trước khi scale; không giả định sửa `.env` đổi được mật khẩu đã đăng ký.

## Prompt đã dùng cho phiên chuẩn bị API

```text
Đọc README.md, PLAN.md, handoffs/2026-11-29-api-setup-and-five-profiles.md,
docs/vela-checklist.md và docs/archive/phase-1-five-profiles.md. Trước 5 profile, kiểm tra
kết nối GPM, Gmail và Evomi theo handoff; không in hay yêu cầu tôi gửi bí mật.
GPM đang mở: không đóng/reset profile hoặc các tab hiện tại. Tiếp tục từ các mục
chưa nghiệm thu, ghi rõ kết quả kiểm thử và hướng dẫn tôi các bước cần làm.
```

## Kết quả kiểm thử tiếp nối 29/11/2026

| Mục | Kết quả quan sát | Còn chờ nghiệm thu |
|---|---|---|
| GPM | Cửa sổ GPMLogin Global v5.1.8-stable hiển thị Local API là http://localhost:9495. Cấu hình dùng cổng 9495 và để trống API key. GET danh sách profile từ phiên lệnh gặp lỗi socket Windows 10013. Công cụ điều khiển giao diện không bấm được nút Kiểm thử. | Chạy phép thử trên Windows nơi GPM đang mở. Chưa có HTTP 200 hay kết quả start/attach/stop trên profile thử riêng. |
| Gmail | Đã xác nhận có .local/gmail-client.json dạng Desktop cho project vela-gmail-integration. Đã điền biến mailbox. Tại thời điểm kiểm tra chưa có .local/gmail-token.json. Thử tiếp cận Gmail API không xác thực từ phiên lệnh gặp lỗi DNS. | Chủ mailbox cấp OAuth, xác nhận Gmail API đọc được đúng mailbox và đối chiếu header trên một thư catch-all mẫu. Chưa xác nhận được trạng thái Enable từ phiên này. |
| Evomi | Chuỗi trong .env ở dạng scheme://host:port:user:password, có tham số US và chưa có session/lifetime. Kiểm tra offline đạt. Phiên lệnh không phân giải được gateway (11001) trong phép thử TCP không xác thực. | Đổi thông tin xác thực rồi thử một request tới endpoint kiểm tra của Evomi. Sau đó kiểm tra quốc gia và proxy trong profile thử riêng. |
| Dữ liệu Vela | CLI status đọc DB schema 2 có 18.992 brand, 0 creator và 0 application. 18 kiểm thử hiện có đạt. Fixture kiểm tra GPM chỉ đọc, phân tích Evomi, tham số curl và che dữ liệu lỗi cũng đạt. | Chưa chạy lượt Shopify hoặc Collabs. Các tab và profile hiện tại được giữ nguyên. |

Một lần lỗi phân tích Evomi đã hiển thị thông tin xác thực trong đầu ra chẩn đoán, và trình đọc giao diện GPM đã tự hiển thị token MCP. Thay thông tin xác thực Evomi trước khi thử live, cập nhật .env trực tiếp. Đổi token MCP trước khi sử dụng lại, và cập nhật các client MCP đang dùng token cũ nếu có. Các giá trị không được chép vào handoff.

### Chạy lại trên Windows nơi GPM đang mở

Mở PowerShell tại thư mục dự án rồi chạy từng lệnh phù hợp.

- GPM: python scripts/check_connections.py gpm. Phép thử chỉ gọi GET danh sách profile và in trạng thái/phiên bản nếu có. Nếu HTTP 404, dùng nút **Kiểm thử** trong **Cài đặt → API** để đối chiếu đường dẫn mà bản cài hỗ trợ. Giữ Local API trên loopback.
- Gmail: python scripts/check_connections.py gmail --authorize. Tệp JSON Desktop đã đúng chỗ. Chọn đúng mailbox catch-all khi Google mở màn hình consent. Script lưu token local sau khi Gmail xác nhận đúng mailbox. Nếu Google từ chối, kiểm tra Gmail API đã bật và mailbox đã có trong **Audience → Test users** nếu project dùng External/Testing. Để kiểm tra catch-all, gửi một thư mẫu do Anh kiểm soát tới alias mới thuộc insightapps.io, mở **Show original** trong Gmail và kiểm tra alias có còn nguyên trong To, X-Original-To hay Delivered-To. Biên bản chỉ cần tên header và trạng thái khớp.
- Evomi: sau khi thay thông tin xác thực và lưu .env, chạy python scripts/check_connections.py evomi --live. Lệnh thử kết nối proxy và chỉ báo endpoint có trả IP hợp lệ. Quốc gia IP thoát, hard session và GPM routing cần được kiểm tra riêng trong bước thử vận hành.


### Kiểm tra lại Evomi sau khi đổi thông tin xác thực

Anh đã cập nhật VELA_PROXY_URL trong .env. Kiểm tra offline đạt. Kiểm tra live dừng ở curl exit 5, tại bước phân giải tên proxy, trước xác thực. Cùng phiên lệnh cũng không phân giải được hostname đích Evomi hoặc hostname công khai dùng đối chứng. Cần chạy lại trên Windows bằng PowerShell thông thường. Báo cáo chỉ ghi trạng thái và mã lỗi.


Anh chạy lại trên Windows và nhận thông báo thành công từ phép thử Evomi. Endpoint trả về IP thoát hợp lệ qua proxy với cấu hình đã đổi. Kết nối Evomi từ Windows đạt. Quốc gia IP thoát, hard session và đường truyền qua GPM vẫn chờ kiểm tra trên profile thử riêng.


### Nghiệm thu lại sau khi Anh hoàn tất cấu hình GPM và Gmail

Đã thấy token OAuth local. Phép kiểm tra Gmail với token gặp ConnectionError, và cùng phiên lệnh không phân giải được cả Gmail API lẫn tên miền đối chứng. Phép kiểm tra GPM vẫn gặp lỗi socket 10013. Hai kết quả này chưa xác nhận được kết nối live từ Windows. Evomi đã đạt từ Windows theo kết quả Anh cung cấp ở trên.

Trong PowerShell thường tại thư mục dự án, chạy python scripts/check_connections.py gpm và python scripts/check_connections.py gmail để xác nhận HTTP 200. Token Gmail đã có nên dùng lệnh gmail thường.

Để nghiệm thu catch-all qua API, dùng một mã mới gồm 6–20 chữ thường hoặc chữ số. Từ một mailbox khác do Anh kiểm soát, tự gửi thư mẫu với tiêu đề vela-check-MÃ tới vela-check-MÃ@insightapps.io. Khi thư đến, chạy python scripts/check_connections.py gmail --catch-all MÃ. Phép thử chỉ truy vấn metadata, yêu cầu đúng một thư có tiêu đề chính xác và chỉ in tên header giữ được địa chỉ mẫu. Không chạy thử Shopify hay dùng các tab hiện có để nghiệm thu.


### Kết quả live trên Windows và chuẩn bị profile chẩn đoán

| Kiểm tra | Kết quả Anh chạy trên Windows |
|---|---|
| GPM Local API | HTTP 200, phép đọc profile đạt. |
| Gmail OAuth | HTTP 200, mailbox khớp cấu hình. |
| Gmail catch-all | Lần đầu chưa tìm được đúng một thư mẫu. Lần chạy lại đạt, địa chỉ nhận gốc được giữ trong header To. |
| Evomi base proxy | Đạt theo kết quả chạy lại ở trên. |

Script gpm-pilot đã qua kiểm tra offline và mô phỏng tạo profile, tên đã tồn tại, IP thay đổi, lỗi phản hồi và chống tạo trùng. Lần chạy từ phiên lệnh của Codex gặp socket 10013 ở GET danh sách, trước POST. Chưa tạo profile chẩn đoán.

Trên Windows, chạy python scripts/check_connections.py gpm-pilot --create. Script thử cùng một hard session qua hai request Evomi và chỉ gửi POST tạo một profile có tên VELA-DIAG-EVOMI nếu hai IP khớp. Nếu tạo không được xác nhận, đối chiếu tên profile trong GPM trước khi thử lại. File .local/vela-gpm-pilot.attempt ngăn chạy lại mù khi kết quả tạo chưa rõ.

Sau khi tạo, mở đúng profile chẩn đoán từ GPM. Trong profile đó, mở https://ipinfo.io/json và kiểm tra country là US. Mở https://ip.evomi.com/s hai lần, đối chiếu IP giữa hai lần và với trường ip từ trang kiểm tra quốc gia. Chỉ ghi trạng thái mở browser, mã quốc gia và IP có khớp hay không. Giữ các profile và tab cũ. Profile chẩn đoán dùng để nghiệm thu mạng, chưa dùng để tạo tài khoản Shopify.


Anh chạy thành công gpm-pilot --create trên Windows. Hai request Evomi cùng hard session trả cùng IP và GPM xác nhận tạo VELA-DIAG-EVOMI. Giao diện profile hiển thị Route proxy. Kiểm tra cục bộ xác nhận cấu hình gốc và payload dùng HTTP cổng 1000. Dùng python scripts/check_connections.py gpm-pilot --inspect trên Windows để đọc lại proxy đã lưu và đối chiếu với .env trong bộ nhớ. Lệnh chỉ hiện trạng thái, giao thức và có hard session nếu khớp. Chưa có bằng chứng về giao thức được dùng lúc trình duyệt chạy. Chưa sửa profile hoặc xác nhận IP thoát trong GPM.


Anh đã xác nhận gpm-pilot --inspect đọc lại đúng proxy Evomi HTTP và có hard session. Lệnh gpm-pilot --verify thử cùng hard session trước/sau, gọi start cho đúng VELA-DIAG-EVOMI và đối chiếu IP trình duyệt do người vận hành nhập cục bộ với IP Evomi. Trình duyệt phải hiển thị country US. Lệnh không gọi stop/reset, không điều hướng tab hiện có, và không in IP. Bốn ca mô phỏng (khớp, lệch IP, IP Evomi đổi, sai quốc gia) và 18 kiểm thử hiện có đạt. Phiên Codex bị lỗi 10013 ở bước đọc profile trước khi gọi start. Chờ kết quả Windows cho bước trình duyệt.


### Đã sửa lỗi mở profile chẩn đoán

Phiên Codex hiện gọi được GPM Local API và nhận HTTP 200. Winsock 10013 là quyền truy cập socket bị từ chối trong phiên trước; chưa xác định được thành phần cụ thể từng chặn kết nối. Lỗi mở profile trên Windows khác với 10013: Local API trả về success=false với thông báo liên quan đến kiểm tra proxy.

Đã thử trên đúng VELA-DIAG-EVOMI, giữ nguyên hard session. Hai dạng có scheme http://, gồm URI có userinfo và chuỗi host:port:user:pass, đều bị GPM từ chối ở bước kiểm tra proxy. Chuỗi host:port:user:pass không có scheme được lưu và API báo mở thành công. Đã giữ cấu hình hoạt động này. Trong các tab mới của DIAG, IPinfo hiện country US và IP khớp với hai lượt gọi endpoint Evomi từ trình duyệt. Không ghi địa chỉ IP, thông tin xác thực hay cổng debug. Phép đối chiếu độc lập giữa IP trình duyệt với curl qua chính hard session vẫn chưa chạy được từ phiên Codex (curl exit 7 khi thử cổng proxy).

Script dùng dạng đã nghiệm thu khi tạo profile HTTP với thông tin xác thực không có dấu hai chấm. Lệnh đọc lại hỗ trợ cả cấu hình cũ và mới. Script báo riêng lỗi 10013 và lỗi GPM từ chối proxy khi mở. Để vận hành ổn định, chạy tiến trình Vela trên Windows cùng máy với GPM, giữ Local API ở loopback và kiểm tra gpm cùng evomi --live từ chính tiến trình sẽ chạy công việc. Dừng trước khi thao tác profile nếu một trong hai kết nối không đạt.


### Diễn tập local trước lượt đầu tiên

Đã chạy python scripts/rehearse_profile_pilot.py. SQLite trong bộ nhớ mô phỏng lô 1.000 identity, cấp thêm lô khi hết, ánh xạ một identity với một profile và các mốc 1, 2, 5 đều tới trạng thái mô phỏng chờ social. Đã thử mất phản hồi tạo, kết quả đối soát mơ hồ, thiếu thư, sai alias, nhiều thư khớp, và phát lại cùng sự kiện. Script dùng địa chỉ .invalid, không mở form web, gọi mạng hay ghi vào DB Vela. Đây là mô phỏng logic, chưa đo tải khi chạy nhiều browser.

Lần kiểm tra lại xác nhận GPM đọc đúng proxy Evomi HTTP và hard session. Phiên Codex vẫn gặp curl exit 7 khi truy cập gateway Evomi trực tiếp; lần trước Windows đã chạy đạt base proxy. DB Vela hiện có 0 creator và 0 application. Lượt đầu cần creator thật đã xác minh, alias dành cho tài khoản đó và đường vào Collabs hợp lệ; chuẩn bị trong hồ sơ local và xác nhận quyền sử dụng. Chưa bắt đầu lượt Shopify. 

