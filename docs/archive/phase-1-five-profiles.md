# Giai đoạn 1 · Kế hoạch thử 5 profile đến bước social

Cập nhật 30/11/2026. Cả 5 GPM profile `0001`–`0005` đã tới **Connect your social accounts** (`waiting_social`). Dải mới theo [quy trình chuẩn](../operations.md#quy-trình-chuẩn-cho-lô-identity). Các bước kế hoạch bên dưới ghi bối cảnh của đợt thử đầu. Nối Instagram cho `0001` là luồng riêng trong [handoff Instagram](../../handoffs/2026-11-29-instagram.md).

## Phân biệt GPM, trình duyệt và Shopify

- GPM API có thể quản lý profile và khởi động browser; việc tạo hoặc cấu hình profile không đòi hỏi mở cửa sổ để duyệt web. API của một phiên bản GPM Global mô tả thao tác start browser và trả thông tin kết nối automation. Phải kiểm tra phiên bản GPM đang cài, cổng và tính năng thực tế trước khi xây. [GPM API](https://gpmlogin.com/doc?lang=en)
- Các màn hình web cần một browser engine chạy để render và xử lý JavaScript. Headless là browser chạy không có cửa sổ hiển thị; không đồng nghĩa không có browser. Chưa xác minh GPM đang dùng hỗ trợ headless và giữ profile ổn định theo cách này. Bản thử dùng cửa sổ GPM hiển thị để người vận hành quan sát và xử lý xác minh; không coi headless là điều kiện hoàn thành.
- Điều khoản Collabs cấm truy cập hoặc giám sát dịch vụ bằng phương tiện tự động. Do đó tự động hóa phần dữ liệu, quản lý profile và diễn tập form local; thao tác Collabs thật do người có quyền thực hiện trên UI trừ khi có kênh/quyền được Shopify cho phép. Hình thức headless hay có cửa sổ không tự quyết định việc được phép. [Collabs Terms §1](https://collabs.shopify.com/terms)

## Điều kiện cần xác minh trước thử thật

- [x] Anh đã thử thực tế: tạo Shopify account qua `shopify.com/signup` trước, sau đó sử dụng account đó để vào onboarding Collabs. Lấy đó làm luồng thử chính; ghi nhận kết quả từng lượt, không tự coi trang social là tài khoản Collabs đã hoàn tất.
- [x] Lượt `0001`–`0005` đi thẳng từ Shopify trial đến Collabs bằng cùng tài khoản. Link hoặc lời mời merchant thuộc bước nộp hồ sơ. Nếu giao diện thật bất ngờ chặn ở một yêu cầu mới, ghi lại và xử lý đúng bước đó.
- [ ] Màn hình signup cho thấy free trial; lưu thời điểm và nội dung nếu xuất hiện bước yêu cầu xác nhận gói hay thanh toán, dừng trước cam kết chi phí ngoài phạm vi đã duyệt.
- [x] Dùng các dòng danh tính đã duyệt trong `data/final_identity_list.csv`; đối chiếu trực tiếp với mapping. Chỉ hỏi về dòng thiếu, xung đột hoặc chưa được duyệt. Quốc gia lấy theo dữ liệu creator. Dữ liệu mẫu chỉ dùng cho test local và quyền dùng IG được kiểm tra khi kết nối IG.
- [x] Mailbox catch-all dùng Gmail / Google Workspace theo xác nhận của Anh. Cần kiểm tra quyền truy cập và lấy một email mẫu đã che bí mật để kiểm tra thư có giữ địa chỉ nhận ban đầu hay không. Catch-all có thể thay đổi header khi chuyển tiếp.

## Chuẩn bị identity và profile

- [ ] Theo [checklist tổng](../vela-checklist.md), chuẩn bị lô 1.000 identity dự kiến với ID, tên, email `@insightapps.io`, hard session ID và trạng thái cấp phát. Chưa sinh thực tế; lô bổ sung tự tạo khi hết identity chưa dùng.
- [ ] Khi sinh lô, chuẩn bị thêm trường **ngày sinh**, **quốc gia US**, tối đa 5 content categories và tối đa 5 product types trong từng identity; lưu một lần, dùng nhất quán xuyên suốt profile, account và application. Trường ngày sinh dự kiến cho dữ liệu mô phỏng phải lớn hơn 22 tuổi tại ngày sinh lô; kiểm tra lại khi sử dụng theo lịch ngày thực tế. Phân biệt dữ liệu tổng hợp và dữ liệu thật đã xác minh; khi nhập Collabs dùng thông tin phù hợp với người thực tế theo yêu cầu của Shopify.
- [ ] Ảnh thể hiện **tối đa** 5 lựa chọn cho từng nhóm, không khẳng định phải chọn đủ 5. Chọn theo nội dung/sản phẩm creator thực sự có liên quan, không tự nhận là phù hợp chỉ để tăng khả năng được duyệt. Mapping nhãn cụ thể phụ thuộc dữ liệu creator; lưu taxonomy và phiên bản sau khi xác nhận trên UI. `Values` có nút **Skip step**, ưu tiên bỏ qua nếu chưa xác định.
- [ ] Giữ chỗ identity, ghép session Evomi và tạo profile qua GPM API; lưu mapping một identity ↔ một profile, xác nhận kết quả trước khi cấp phát identity khác. Gặp phản hồi tạo không rõ thì dừng để đối soát. Thực hiện trước với API giả lập, rồi thử một profile thật.
- [ ] Mở profile có cửa sổ và xác minh đúng identity/profile, proxy hoạt động và địa chỉ IP trước khi bắt đầu. Khi GPM báo Starting nhưng không có cửa sổ thì ghi lỗi và điều tra, không đánh dấu đã chạy onboarding.
- [ ] Giữ nguyên các tab đang mở trong profile để tiếp tục thao tác; không đóng, thay trang hay dọn session ngoài phạm vi được yêu cầu. Khi có thể, tiếp tục trên browser/profile đang chạy; mở tab xác thực riêng mà không đóng tab hiện hữu. Nếu cần đóng/mở lại, lưu trạng thái và kiểm thử khôi phục tab trên đúng phiên bản GPM trước; không khẳng định cookie, vị trí form chưa submit hay phiên đăng nhập luôn được khôi phục.

## Quy trình cho từng profile — đến trước social

| Bước | Người / hệ thống | Thao tác và bằng chứng |
|---|---|---|
| 1. Đường vào | Người vận hành | Trong profile, mở `https://www.shopify.com/signup`, theo luồng Anh đã thử để tạo Shopify account trước. Ghi identity ID, profile ID và thời điểm; dừng trước cam kết chi phí nếu có. |
| 2. Shopify account | Chủ tài khoản | Trong cửa sổ profile, nhập email identity, tạo/đăng nhập Shopify account theo giao diện thực tế. Anh đề xuất `SHOPIFY_SHOP_PW` trong `.env`; đó là biến để trống dự phòng, không có cơ chế đọc tự động hiện tại. Dùng chung mật khẩu khiến một lần lộ ảnh hưởng tất cả tài khoản; khuyến nghị mật khẩu riêng qua password manager trước khi dùng thật. Không lưu password vào DB/log. |
| 3. Xác thực email | Chủ tài khoản, có thể hỗ trợ tra thư | Tìm thư đúng địa chỉ nhận ban đầu và thời điểm. Đối chiếu thư xác thực Shopify và link trong ảnh, mở tab mới trong chính GPM profile đang đăng ký, dán link và xác nhận kết quả. Ghi trạng thái theo UI, không ghi URL có token hay OTP. Khi không khớp hoặc có nhiều thư phù hợp, dừng để đối soát. |
| 4. Vào Collabs | Chủ tài khoản | Mở `https://collabs.shopify.com/`, chọn đăng nhập bằng Shopify account vừa tạo. Ảnh `Choose an account` là màn hình chọn account, không đủ để xác nhận Collabs đã tạo thành công. |
| 5. Ngày sinh | Chủ tài khoản | Dùng ngày sinh nhất quán trong identity đã đối chiếu với creator. Kiểm tra tuổi >22 theo yêu cầu thử; nếu chưa có dữ kiện thật thì dừng. Màn hình trong ảnh giải thích DOB có thể liên quan sản phẩm giới hạn tuổi. |
| 6. Location | Chủ tài khoản | Chọn quốc gia theo thông tin thực tế, chỉ chọn US khi đúng. Không suy ra từ quốc gia proxy hay thị trường mục tiêu. |
| 7. Content categories | Chủ tài khoản | Chọn tối đa 5 nội dung theo creator và danh sách trong UI; lưu lựa chọn thực tế. |
| 8. Product types | Chủ tài khoản | Chọn tối đa 5 nhóm sản phẩm phù hợp; lưu lựa chọn thực tế. |
| 9. Values | Chủ tài khoản | Chọn theo giá trị thật, hoặc bấm `Skip step` như ảnh nếu không cần chọn. |
| 10. Social | Người vận hành | Khi màn hình `Connect your social accounts` xuất hiện, ghi `chờ social`, thời gian và nguồn xác nhận. Dừng trước kết nối hay `Connect later`; không ghi IG connected hoặc onboarding completed. |

Giao diện có thể đổi hoặc hiển thị khác theo đường vào; thứ tự và nội dung từng bước trên đây dựa vào ảnh Anh cung cấp, không khẳng định sẽ xuất hiện cho mọi tài khoản. Dừng và ghi `cần xử lý` khi có bước mới, challenge, thiếu quyền hoặc không rõ kết quả; không tự tạo lại account sau lỗi mơ hồ.

## Thiết kế hỗ trợ tra mailbox catch-all

- [ ] **Đề xuất:** dùng Gmail API với OAuth và quyền đọc phù hợp cho mailbox chung Google Workspace/Gmail. Xác nhận tài khoản mailbox, OAuth consent và quyền truy cập trước khi tích hợp; lựa chọn IMAP chỉ khi cấu hình tài khoản thực tế hỗ trợ và cần thiết. [Gmail list/get](https://developers.google.com/workspace/gmail/api/guides/list-messages)
- [ ] Mỗi lượt tạo lưu identity email, thời điểm bắt đầu chờ thư, provider message ID và trạng thái. Không lưu password, nội dung toàn bộ hộp thư, OTP hoặc verification URL vào DB, log, ảnh chụp hay báo cáo.
- [ ] Lọc ứng viên theo thời gian, nguồn thư và **địa chỉ nhận ban đầu** trong thông tin nhận/envelope hoặc các header thực tế có mặt. `To`, `Delivered-To`, `X-Original-To` có thể bị sửa, không phải provider nào cũng giữ đủ; xác minh bằng thư mẫu. Địa chỉ mailbox đích chung không đủ để phân biệt identity.
- [ ] Lấy nội dung tối thiểu cần thiết để người được ủy quyền kiểm tra thư. Một header `From` đơn lẻ không chứng minh tính xác thực: đối chiếu kết quả xác thực thư nếu provider cung cấp, sender và đích link với tài liệu/thông báo Shopify tin cậy. Không tự mở link lạ hay theo redirect chưa kiểm chứng.
- [ ] Theo ảnh Anh cung cấp, thư mẫu hiển thị `mailer@shopify.com`, tiêu đề nội dung xác nhận email và link `https://accounts.shopify.com/email-verifications/...` có hạn 24 giờ. Xem đây là mẫu quan sát, không chép token; kiểm tra địa chỉ nhận, thời gian, host và thông tin xác thực thư thực tế. Giữ link trong bộ nhớ tạm, đưa đúng vào tab mới của profile ứng với identity, sau đó xóa khỏi bộ nhớ; không dùng clipboard chung giữa các worker chạy đồng thời.
- [ ] Nếu không xác định chắc người nhận, không có thư, có nhiều thư hợp lệ, hoặc hết thời gian chờ: đánh dấu `chờ xử lý`, yêu cầu đối soát thủ công; không lấy thư của identity khác, không gửi lại liên tục. Dùng message ID và trạng thái để tránh xử lý lặp.
- [ ] Trong trường hợp Gmail, quyền `gmail.metadata` chỉ cho metadata/header, không cho đọc body, và Gmail API không cho dùng `q` với scope này; đọc link trong body cần scope đọc nội dung thích hợp. Chọn ít quyền nhất đáp ứng nhu cầu và giữ token trong kho bí mật. [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) · [messages.list](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list)

## Điều phối song song và sử dụng tài nguyên

- [ ] Mục tiêu là nhiều profile độc lập, không bắt buộc headless. Khi được phép điều khiển tự động, mỗi worker sở hữu riêng một GPM profile, một kết nối browser/tab và identity; không dùng chung chuột, bàn phím, clipboard hay trạng thái đăng nhập. Không mở hai worker đồng thời trên cùng profile. Với Collabs thật hiện giữ thao tác người dùng theo điều khoản ở trên.
- [ ] Dùng hàng đợi, khóa profile và giới hạn số browser mở cùng lúc; phân biệt `đang chạy`, `chờ email`, `cần người xử lý`, `chờ social`, `lỗi cần đối soát`. Lưu checkpoint trước/sau tác động bên ngoài để resume không nhân bản.
- [ ] Bắt đầu đo với một profile, sau đó thử 2 và tối đa 5 profile trên form local và API giả lập, rồi mới chọn mức song song phù hợp máy. Ghi RAM, CPU, thời gian hoàn thành, lỗi mở profile và nhầm mapping; giảm mức song song khi thiếu tài nguyên. Các con số là mốc thử, không phải cam kết máy chịu được.
- [ ] Gmail worker ghép message ID và địa chỉ nhận với đúng identity/profile; nếu thư không khớp hoặc mapping mơ hồ thì dừng lượt, không chuyển nhầm link. Mỗi profile chỉ có một tác vụ chờ xác thực đang hoạt động; kiểm thử thư đến lệch thứ tự.
- [ ] Các bước cần người xử lý challenge/xác minh được đưa vào hàng chờ; người vận hành dùng một cửa sổ tại một thời điểm, còn các tác vụ độc lập được phép vẫn có thể tiếp tục. Không tự vượt CAPTCHA hoặc security challenge.

## Mật khẩu khi mở rộng

- [ ] Trong thử nghiệm theo quyết định Anh có thể dùng `SHOPIFY_SHOP_PW` được điền trong `.env`; không đưa giá trị vào log, DB hay code. Một mật khẩu chung làm nhiều tài khoản cùng bị ảnh hưởng khi bị lộ.
- [ ] Trước khi scale, dùng password manager/vault hỗ trợ quản lý và truy xuất theo chương trình; sinh mật khẩu ngẫu nhiên riêng cho từng account và chỉ lưu **tham chiếu bí mật** cùng identity/profile ID trong Vela. Chọn sản phẩm và quyền truy cập khi xác định môi trường triển khai.
- [ ] Thiết kế chuyển đổi account cũ: đổi mật khẩu theo quy trình Shopify từng account, xác nhận đăng nhập thành công, cập nhật tham chiếu vault, rồi mới bỏ phụ thuộc mật khẩu chung. Xử lý lỗi, backup/restore và luân phiên khóa; không giả định cập nhật `.env` là đã đổi password ở Shopify.

## Kết quả của lứa thử và việc cần chốt

- [ ] Diễn tập 5 lượt bằng DB giả lập và form local; kiểm tra mapping, hết thư, thư trùng, crash sau tạo profile và resume không nhân bản.
- [ ] Thử thật theo thứ tự 1 rồi tối đa 4 lượt còn lại. Bảng trạng thái từng lượt ghi identity/profile, đường vào, Shopify account, xác thực email, từng mốc onboarding, `chờ social` hoặc lý do dừng. Các kết quả phải dựa trên quan sát thật, không giả định năm tài khoản hoàn tất.
- [ ] Báo riêng chi phí proxy/trial nếu có và số lần cần can thiệp. Không tự kết nối IG, gửi application hay khởi chạy tác vụ ping trong lứa này.
- [ ] Năm lượt lấy từ identity list theo yêu cầu Anh. Trước khi thao tác thật, đối chiếu dữ liệu nhận dạng và ngày sinh với người sử dụng tài khoản; chọn category phù hợp và xác định đường mời/form merchant cho từng lượt.
