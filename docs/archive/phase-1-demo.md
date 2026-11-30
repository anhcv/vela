# Giai đoạn 1 · Demo một creator trên máy local

Ngày 30/11/2026. Profile `0001` đã vào Collabs và dừng tại **Connect your social accounts**. Bắt đầu kết nối IG từ [handoff Instagram](../../handoffs/2026-11-29-instagram.md). Dải mới đến màn hình social dùng [quy trình Shopify trial → Collabs](../operations.md#quy-trình-chuẩn-cho-lô-identity). Phần dưới lưu thiết kế demo ban đầu, gồm phương án nộp hồ sơ qua lời mời hoặc form merchant. Theo dõi nghiệm thu mới nhất tại [checklist Vela](../vela-checklist.md).

## Điểm bắt đầu

Anh cho biết GPM đang mở. Handoff trước ghi nhận ứng dụng chạy nhưng cửa sổ Chromium của profile không xuất hiện. Phải kiểm tra lại triệu chứng trên đúng profile trước khi quy lỗi cho mạng. DB Vela đã có creators, brands, applications và lịch sử hồ sơ. Chưa có sổ onboarding hoặc kết quả kiểm tra liên kết IG.

Shopify hiện cho creator mới vào qua lời mời trực tiếp hoặc đơn gửi cho một merchant. Qua đường application, có thể phải nối social trong lúc nộp đơn. Trạng thái brand duyệt là mốc riêng. IG cần thuộc loại Creator hoặc Business. Chủ tài khoản thực hiện đăng nhập, xác minh, cấp quyền và các thao tác trên Collabs. Bot thử nghiệm có thể điều khiển một form mô phỏng chạy hoàn toàn local để kiểm tra luồng điều phối; demo này có kết quả riêng với onboarding thật. [Shopify setup](https://help.shopify.com/en/manual/promoting-marketing/collabs/creators/setup) · [Collabs Terms §1](https://collabs.shopify.com/terms)

## Trình tự triển khai đề xuất

Trước lượt tạo GPM, chuẩn bị một lô ban đầu **1.000 identity**: sinh tên họ kiểu Mỹ, địa chỉ tương ứng có đuôi `@insightapps.io`, và một hard session ID riêng cho từng dòng. Khi hết identity chưa dùng, tự sinh thêm một lô, tạm mặc định 1.000. Anh quản lý domain và đã thiết lập catch-all chuyển thư về một mailbox chung, nên không cần tạo hộp thư riêng cho từng địa chỉ. Kiểm tra luồng nhận bằng một email mẫu trong lần thử đầu. Tên dự kiến cần được đối chiếu với creator thật và quyền sử dụng trước khi dùng ở Collabs. Các bước này và tích hợp GPM/Evomi chưa có trong code.

Với identity chưa dùng được giữ chỗ, Vela dự kiến ghép session ID vào cấu hình proxy Evomi, gọi GPM API tạo profile, lưu liên kết identity–session–GPM profile, đánh dấu identity đã dùng và kiểm thử kết nối. Mỗi identity chỉ gắn với một profile, dùng xuyên suốt cho account và application của profile đó, không cấp lại cho profile khác. Một session ID không bảo đảm IP duy nhất hoặc tồn tại mãi. Không tự kết luận đã tạo profile khi API mất phản hồi; giữ identity chờ đối soát GPM trước khi thử lại.

| Thứ tự | Công việc | Bằng chứng hoàn tất |
|---|---|---|
| 1. Chuẩn bị và chọn phạm vi | Sinh một lô identity dự kiến và session ID, lưu để dùng lại. Chọn một identity đã xác minh, một creator thật, một profile riêng và một đường vào. Ưu tiên lời mời hiện có. Nếu chỉ có form, Anh chọn merchant mình muốn gửi đơn thật. | Ghi ID identity, creator, loại đường vào và brand; kiểm tra catch-all bằng một email mẫu và xác minh quyền dùng thông tin creator. Link mời riêng chỉ mở tại máy của chủ tài khoản. |
| 2. Tạo và kiểm tra GPM | Tích hợp dự kiến ghép hard session vào proxy string, gọi GPM API và lưu mapping. Thử trước bằng stub; sau đó tạo tối đa một profile thật cho demo. Mở trang local hiển thị mã lượt thử, kiểm tra proxy; đóng và mở lại. Nếu đã có profile phù hợp thì dùng lại. Nếu GPM bị kẹt ở Starting, ghi lỗi, kiểm lại cửa sổ thật và tiếp tục kiểm thử phần local độc lập. | Một identity được gắn đúng một profile, đúng session; kiểm tra IP và ghi kết quả không lộ proxy string. Thấy đúng mã trong cửa sổ Chromium, đóng và mở lại được profile. Nếu dùng browser thường để thử luồng thật thì ghi rõ GPM vẫn chờ nghiệm thu. |
| 3. Bổ sung điều phối local | Dùng cùng CLI Python và DB hiện có. Đề xuất các lệnh bắt đầu, xem tiến độ, ghi nhận mốc và tiếp tục lượt cũ. Tách thông tin tài khoản khỏi trạng thái brand. | DB demo riêng chạy được trên dữ liệu giả. Migration giữ dữ liệu cũ. Lần gọi lại với cùng khóa trả về cùng lượt. |
| 4. Diễn tập lỗi | Dùng fixture hoặc form local để mô phỏng đường invite/form, từ chối quyền IG và mất kết nối ngay sau submit. Đóng tiến trình, chạy lại cùng lượt. | Kết quả mơ hồ chuyển sang chờ đối soát. Mở lại giữ đúng profile, creator, brand và lịch sử; không tạo trùng hoặc gửi lại. |
| 5. Thử một creator thật | Mở đúng lời mời/form đã chọn. Chủ creator sử dụng email mình kiểm soát và cấp quyền cho đúng IG. Khi đã có tài khoản Shopify, dùng phiên hoặc thông tin đăng nhập của chính chủ. Người vận hành ghi kết quả nhìn thấy vào Vela. | Lưu các mốc quan sát độc lập: Shopify đã đăng nhập, truy cập được hồ sơ Collabs, IG đã hiện đúng handle, invite đã chấp nhận hoặc đơn đã gửi nếu có. |
| 6. Kiểm tra sau khi mở lại | Đóng/mở lại CLI và đọc kết quả từ DB. Chủ tài khoản kiểm tra trạng thái social trên UI khi cần. | Báo cáo tách rõ kết quả local, tình trạng GPM, quyền vào Collabs, liên kết IG và trạng thái merchant. Chỉ xác nhận mục tiêu thật khi có bằng chứng tài khoản Collabs và đúng IG đã nối. |

## Trạng thái và quyền ghi

- Phần đề xuất bổ sung gồm thông tin tên/email tác nghiệp ở local, tham chiếu GPM, handle IG dự kiến và handle đã xác nhận. Sổ mỗi lượt có run ID, chế độ demo/thật, creator ID, brand ID nếu có, đường vào, mốc đang chờ, thời điểm và người/nguồn xác nhận. Không lưu mật khẩu, OTP, cookie, token, URL mời chứa bí mật hoặc ảnh chụp nguyên hộp thư.
- Tận dụng bảng applications cho đơn gửi thật và lịch sử của nó. Một lần chấp nhận lời mời là sự kiện riêng. Chỉ ghi approved hoặc submitted khi có bằng chứng tương ứng. Thông báo pending là kết quả hợp lệ của lượt nộp. Quyền truy cập hồ sơ Collabs và IG connected đều có thể để unknown khi UI chưa chứng minh.
- Trong mỗi DB, đặt unique index có điều kiện để mỗi creator chỉ có một lượt onboarding chưa đóng, kể cả khi đổi đường vào. Mỗi sự kiện có khóa chống ghi trùng. Khi resume sau thao tác bên ngoài có kết quả chưa rõ, đối soát trước bằng biên nhận hoặc trạng thái hiển thị. Hai tiến trình cùng nhận việc phải trả về một lượt.
- Bước chạy bản thật cần một đường vào do Anh chọn và một IG Creator/Business mà Anh có quyền dùng. Khi chưa có hai đầu vào này vẫn thực hiện được kiểm thử GPM, migration và diễn tập offline ở lượt triển khai. Hermes, Telegram, model API và MCC đều có thể bổ sung sau khi nghiệm thu.

## Kết quả review trước triển khai

Một reviewer độc lập đã thông qua phương án sau khi rà bốn điểm: tách DB và khóa lượt chạy qua restart, kiểm tra đúng cửa sổ GPM bằng dấu hiệu local, nghiệm thu riêng từng trục tài khoản và lưu biên nhận tối thiểu. Các chỉnh sửa đã được đưa vào bước 2–6. Review là đánh giá thiết kế. Lượt này chưa chạy demo hoặc tạo tài khoản thật.
