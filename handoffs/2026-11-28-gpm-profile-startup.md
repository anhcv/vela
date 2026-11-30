# Handoff: GPM Login không mở được profile

Ngày: 2026-11-28 (Asia/Saigon). Dự án: Vela.
Workspace: D:\Mara\projects\vela
Trạng thái: CHƯA SỬA XONG. Đã tái hiện và khoanh vùng; chưa tìm được nguyên nhân gốc.

## Yêu cầu của người dùng

Người dùng tạo một profile không proxy, bấm “Mở” trong GPM nhưng không thấy trình duyệt chạy. Cần điều tra và khắc phục lỗi này. Không quay lại thiết kế automation quy mô lớn hoặc chọn gói proxy, trừ khi có liên quan trực tiếp.

Ngữ cảnh trước đó: người dùng đang tìm hiểu GPM Login kết hợp proxy Evomi. Profile không proxy phải được kiểm tra độc lập; không đề xuất mua/gán proxy để sửa lỗi khởi động.

## Môi trường đã quan sát

- Windows; GPM Login Global v5.1.8-stable.
- Website ghi trong tiêu đề: https://gpmloginapp.com
- Executable ứng dụng: C:\Users\anhcv\AppData\Local\Programs\GPMLoginGlobal\GPMLoginGlobal.exe
- GPM hiển thị license Lifetime, Unlimited profiles (không lưu khóa).
- Local storage cấu hình: D:\Vela.
- Profile của người dùng: “Profile 4190”, Chromium 158, No Proxy.
- Profile ID của Profile 4190: 84400880-cacd-4bdc-a5d5-a3a6617c0840.
- Thư mục thực tế mở bằng menu GPM: D:\Vela\84400880-cacd-4bdc-a5d5-a3a6617c0840.
- Chromium v158 hiển thị phiên bản 158.0.8127.37.
- Chromium v157 hiển thị phiên bản 157.0.8103.39.
- App update manager báo GPM 5.1.8 và Chromium v158 là phiên bản mới nhất.

Các window ID dưới đây CHỈ là dữ liệu lịch sử, phải lấy inventory mới:
- GPM: 853774.
- File Explorer thư mục profile: 854412.
- Task Manager: 1116764.
- Có Chrome, Firefox, Telegram đang chạy; không tác động các phiên không liên quan.

## Tái hiện và bằng chứng

1. Trong Profiles, bấm “Mở” ở Profile 4190.
2. Trạng thái chuyển “Sẵn sàng” → “Đang mở”.
3. Không thấy cửa sổ trình duyệt GPM xuất hiện trong inventory cửa sổ.
4. Sau một khoảng thời gian, trạng thái quay về “Sẵn sàng”; cột lần chạy cuối hiển thị “1s”.
5. Log GPM lặp lại:

    [ERROR] BrowserStatusWatcher watchdog timeout.
    Profile ID: ...
    Stuck at: Starting

Log ngày 28/11/2026, giờ hiển thị trong ứng dụng:
- Profile 4190: 02:23:14, 02:25:02, 02:27:23.
- Profile chẩn đoán v157: 02:31:00.
- Có lỗi tương tự của profile ID cũ dd4ccd3c-3acf-4b21-8b0b-fbec47edcebe lúc 00:30:36, 00:31:06, 00:31:43, 02:22:46. Chưa xác định profile cũ đó là gì.

Timeout là TRIỆU CHỨNG. Nó chưa chứng minh Chromium crash, antivirus chặn, thiếu DLL, GPU lỗi hay cổng điều khiển bị chặn.

## Những việc đã thử và thay đổi đã tạo

### 1. Tải lại Chromium v158

GPM → biểu tượng Update manager → ChromiumCore v158 → “Tải lại”.
- Download và Installing 100% đã hoàn tất, nút trở lại trạng thái bình thường.
- Mở lại Profile 4190 vẫn lỗi.
- Đây là cài lại core từ trình quản lý GPM; KHÔNG phải đã chạy “Sửa chữa” ứng dụng GPM.

### 2. Thử đối chứng Chromium v157

- Tải ChromiumCore v157 từ Update manager của GPM.
- Tạo profile mới riêng: DIAG-Chromium157-NoProxy.
- Chọn Chrome 157.0.8103.39, proxy None, cấu hình mặc định.
- Profile ID: bf6463a8-1aed-470e-9662-01504a461713.
- Bấm mở: không thấy cửa sổ, sau đó log cùng lỗi watchdog timeout, Stuck at: Starting.
- Profile chẩn đoán và core v157 vẫn còn. Không tự xóa profile người dùng.

### 3. Kiểm tra thư mục dữ liệu

- Dùng menu ba chấm của Profile 4190 → “Mở thư mục profile”.
- File Explorer mở đúng thư mục profile dưới D:\Vela.
- Có 32 items, bao gồm Default, BrowserMetrics, GPUPersistentCache, ShaderCache và các thành phần Chromium.
- Có dữ liệu/thời gian cập nhật quanh lần thử mở; chưa đọc Chromium debug/crash log.
- Một lần nhập D:\Vela thủ công vào Explorer trước đó báo không tìm thấy; sau đó mở bằng menu GPM thành công. KHÔNG dùng lần nhập thất bại đó để kết luận thiếu thư mục hoặc đổi Local storage.

### 4. Kiểm tra cài đặt trình duyệt mặc định

GPM → Cài đặt → Trình duyệt:
- Ô Chrome start parameters chỉ có placeholder “--param1 --param2 --param3”, không thấy cờ tùy chỉnh/headless.
- URL khởi động hiển thị chuỗi mẫu Google/Facebook, chưa xác nhận đó là giá trị hay placeholder.
- Không lưu thay đổi tại màn hình này.
- Tùy chọn “Sử dụng GPU” trong Cài đặt chung đang tắt; mô tả cho biết nó áp dụng render giao diện GPM. Không coi nó là GPU flag của Chromium.
- Chưa kiểm tra đầy đủ extension mặc định, cấu hình từng profile, cổng remote debugging hoặc launch command thực tế.

### 5. Task Manager

- Mở bằng Ctrl+Shift+Escape.
- Công cụ báo Task Manager có integrity/quyền Windows cao hơn helper, accessibility chỉ đọc được tiêu đề.
- Một lần lấy state mất khoảng 228 giây; tránh lặp lại cách này.
- Screenshot nhìn thấy GPMLoginGlobal và Chrome thường, nhưng KHÔNG đủ dữ liệu xác định tiến trình Chromium GPM hoặc PID/command line.
- Không kill process, không đổi quyền, không tắt Defender/firewall.

## Kết luận hiện tại

Đã xác nhận:
- Lỗi xảy ra ở giai đoạn khởi động/nhận trạng thái trình duyệt.
- Không có proxy cấu hình trên các profile đang thử.
- Cả v158 đã tải lại và profile mới dùng v157 đều gặp cùng triệu chứng.
- Thư mục profile có tồn tại và được ghi dữ liệu.

Suy luận có cơ sở nhưng CHƯA CHỐT:
- Giảm khả năng lỗi riêng Profile 4190 hoặc riêng bản v158.
- Cần phân biệt Chromium thoát/crash sớm với việc GPM không kết nối/theo dõi được Chromium.

Chưa có bằng chứng quy trách nhiệm cho antivirus, quyền thư mục, GPU, thiếu runtime, port conflict hay license.

## Hướng điều tra tiếp theo

Ưu tiên bằng chứng, không tiếp tục tải lại cùng core nhiều lần:

1. Lấy inventory ứng dụng/cửa sổ và trạng thái GPM hiện tại.
2. Theo dõi PID, executable path, parent PID, command line và exit của Chromium trong đúng lần bấm mở. Nếu dùng CLI, giữ các lệnh ban đầu chỉ đọc; không in dữ liệu nhạy cảm không liên quan.
3. Kiểm tra Windows Application / Windows Error Reporting ở thời điểm thử mở; lấy faulting application/module/exception nếu có. Kiểm tra Protection History nếu có bằng chứng executable bị chặn; không tự tắt bảo vệ.
4. Tìm log debug/crash của core/profile và launch arguments thực tế. Không đọc cookie/password/token.
5. Nếu Chromium sống nhưng không có cửa sổ: kiểm tra headless/ẩn cửa sổ, remote debugging endpoint và việc GPM nhận trạng thái.
6. Nếu Chromium thoát: dựa vào exception/module để thử sửa runtime/core/tương thích.
7. Có thể khởi động lại GPM rồi thử một lần có quan sát. Chưa restart GPM trong phiên trước.
8. Chức năng Update manager → “Sửa chữa” ở hàng GPM Login Global là bước ứng dụng cung cấp nhưng CHƯA THỰC HIỆN; không báo nhầm đã sửa ứng dụng.
9. Xác minh thành công bằng cửa sổ GPM browser thật xuất hiện và dùng được, không chỉ trạng thái “Đang mở”.

Không chuyển phiên bản của profile người dùng đã có dữ liệu một cách tùy tiện; profile DIAG đã có để đối chứng.

## Lưu ý khi dùng Computer Use

- App native Avalonia: getAXState thường báo “Accessibility state unavailable”; screenshot + tọa độ vẫn dùng được.
- Cửa sổ có thể đổi vị trí/kích thước. Lấy screenshot mới trước khi click.
- Có thể cần focus/raise hoặc Win+Up để đưa GPM lên trước; screenshot đôi khi chụp cả cửa sổ ChatGPT/Explorer đè lên.
- Menu/dropdown có thể có screenshot riêng; dùng đúng screenshotId.
- Không tái sử dụng window ID hoặc accessibility index cũ nếu chưa xác nhận.
- Thông báo UI “Sẵn sàng”, “Phiên bản mới nhất” không chứng minh trình duyệt khởi chạy được.

## Kết quả cần đạt trong session mới

Tìm nguyên nhân gốc có bằng chứng và sửa nếu nằm trong phạm vi được phép. Nếu bị chặn, báo rõ dữ liệu đã có, giả thuyết còn lại và bước cần người dùng thực hiện. Không nói đã sửa xong khi chưa mở được browser.

## Prompt tiếp tục gợi ý

Đọc handoff này và tiếp tục điều tra lỗi GPM Login Global 5.1.8 không mở được profile. Cả Chromium 158 tải lại và profile DIAG Chromium 157 đều timeout “Stuck at: Starting”. Ưu tiên thu thập lỗi Chromium/Windows và launch process, tránh lặp lại thử nghiệm đã làm. Giữ nguyên profile của tôi và xác minh browser thực sự mở được trước khi kết luận.

