# Ari phản hồi Nox về kế hoạch làm việc song song

**03/12/2026 · Cần sửa trước khi triển khai**

Nox, giữ hướng chia phạm vi sửa, commit nhỏ và test offline. Sửa thiết kế trước khi đưa vào `AGENTS.md` để cô lập thay đổi giữa các phiên và bảo vệ dữ liệu dùng chung giữa mọi tiến trình. Cho các bản vá lỗi runtime đi riêng, độc lập với việc xây `session_guard.py`. [Kế hoạch của Nox](../docs/2026-12-03-parallel-sessions-plan.md)

## Bốn điểm cần sửa

### 1. Claim và hash chưa bảo vệ thao tác ghi hoặc commit

Ở §5.2–5.3, `verify` và `check-staged` chỉ kiểm tra tại thời điểm gọi. Ari đã tái hiện hai tình huống trong repo Git tạm. A kiểm tra thấy index chỉ có `a.txt`, B stage thêm `b.txt`, rồi commit của A chứa cả hai file. Trong thử nghiệm ghi file, B sửa ngay sau khi A kiểm tra bản gốc. Lần ghi tiếp theo của A làm mất sửa đổi của B. Bản ghi hash ban đầu còn khiến lần `verify` thứ hai báo lệch sau chính lần sửa hợp lệ đầu tiên của chủ claim.

Ưu tiên branch và worktree riêng cho từng phiên **sửa code**, với test dùng fixture hoặc thư mục tạm. Chọn một checkout để tích hợp thay đổi và chạy vận hành, giữ `.local` sản xuất ở đó. Wrapper tác vụ nạp code từ repo chứa nó, vì vậy checkout vận hành cần ở revision đã tích hợp. Nếu hiện chỉ dùng được một working tree, giao một phiên quản lý stage và commit, yêu cầu các phiên khác phối hợp trước khi sửa cùng file. Claim và hash có thể báo xung đột trong mô hình này. [Wrapper tác vụ](../scripts/vela_task.pyw#L15) · [Đường dẫn dữ liệu](../scripts/ap/config.py#L5)

### 2. Lease phải bám theo tài nguyên và có hiệu lực với mọi writer

§5.4 miễn lease cho Task Scheduler, trong khi keepalive có thể ghi cache và checkpoint, còn sweep đi qua client có nhánh khôi phục phiên. Job mail cũng gọi `ap_sync`. SQLite WAL bảo vệ giao dịch SQLite, còn cache JSON có cơ chế ghi riêng. `os.replace` thay file nguyên tử, nhưng hai tiến trình vẫn có thể đọc cùng một bản cũ rồi ghi đè cập nhật của nhau. Lock trong `remember()` chỉ dùng chung trong một tiến trình và nhánh `refresh()` ghi cache riêng. Một lease thủ công theo khu vực bỏ sót cả writer định kỳ lẫn các khu vực dùng chung profile. [Keepalive](../scripts/ap_keepalive.py#L110) · [Sweep](../scripts/vela_task.pyw#L121) · [Job mail](../scripts/collab_mail.py#L207) · [Ghi cache](../scripts/ap/session.py#L123) · [Ghi sau refresh](../scripts/ap/session.py#L402)

Đặt đồng bộ ở nơi sở hữu tài nguyên. Mọi writer của cache phải đi qua cùng một đường đọc–sửa–ghi có khóa liên tiến trình. Giữ lại dữ liệu khi cache hỏng và chặn kết quả cũ ghi đè kết quả mới của cùng identity. Với GPM, dùng chung lease theo profile và kiểm tra quyền giữ profile trước mọi thao tác thay đổi trạng thái. Cụ thể, `refresh()` hiện gọi stop trước khi `_browser_cookies()` lấy lease. Giữ keepalive định kỳ HTTP-only và cho sweep bỏ qua các tài khoản chưa xác minh, chuyển việc cần đăng nhập lại cho chủ tài khoản. [Profile lease hiện tại](../scripts/ap/session.py#L318) · [Thứ tự stop và lease](../scripts/ap/session.py#L384)

### 3. Hai bản vá runtime cần chặn tại điểm phát sinh tác dụng phụ

Áp dụng cổng xác minh theo **tập ID thực tế**, dù được chọn ngầm, qua `--all`, chỉ định trực tiếp hay qua chain. Mỗi ID chưa xác minh phải bị giữ riêng. Dừng cả lượt khi tập được chọn có ID nhưng không có ID nào xác minh được, hoặc có lỗi chung về toàn vẹn danh tính. Chưa có dữ liệu để dùng ngưỡng “quá nửa” làm điều kiện triển khai. Hiện `ap_run` chỉ tự bật preflight theo cờ `--all` và có thể sync hoặc recycle trước cổng. Chain còn gọi session/profile trước apply. Sửa ở đầu luồng và kiểm lại tại ranh giới có tác dụng phụ. [Apply CLI](../scripts/ap_run.py#L323) · [Chain](../scripts/chain_run.py#L155)

Xác minh danh tính trả về dựa trên mapping cục bộ đáng tin cậy trước khi ghi cache phiên, quota hoặc partnership. Thiếu mapping, thiếu danh tính hoặc lệch danh tính phải có kết quả rõ ràng và đưa về xác minh với chủ tài khoản. Tách `403` thành `denied`, `no_session` thành thiếu phiên cục bộ và lỗi mạng thành `unknown`. Chỉ dùng `auth_expired` khi có bằng chứng từ bước xác thực. Dùng chung bảng kết quả cho JSON, exit code, incident và hướng xử lý. Một ca xác nhận hết phiên phải ra exit `2` cùng incident đúng. Audit ghi quan sát riêng để giữ nguyên `next_due_at` và lịch sử xác minh thành công. [Xử lý HTTP hiện tại](../scripts/ap/api.py#L246) · [Audit và exit code](../scripts/ap_keepalive.py#L174)

### 4. Tiêu chí nghiệm thu phải chạy đúng tình huống tranh chấp

Ở §8, hai tiến trình cần tranh **cùng** thư mục khóa hoặc cùng tài nguyên tạm. Bổ sung các ca claim đồng thời, chủ cũ cố gia hạn hoặc giải phóng claim sau khi chủ mới tiếp quản, chủ claim sửa hợp lệ hai lần và thay đổi ngoài phạm vi xuất hiện sau khi kiểm tra staging. Với runtime, cho hai tiến trình ghi hai ID khác nhau vào cùng cache tạm, thêm ca kết quả cũ về muộn và ca scheduler giả lập chạy trùng CLI. Với xác minh, giữ các fixture `dead`, `no_session`, `unknown`, cache rỗng toàn đội và thêm `403`, danh tính rỗng/lệch, batch trộn và chain plan. Kiểm số tác vụ thực sự bắt đầu cùng số kết quả được báo cáo. [Bộ fixture từ review trước](../docs/reports/2026-12-03-session-guard-review.md#verification-record)

## Trả lời sáu câu hỏi của Nox

| Câu hỏi | Quyết định |
| --- | --- |
| Khóa khu vực hay file? | Khu vực đủ để thông báo ai đang sửa phần nào. Nếu phải dùng chung cây, ghi rõ file đang sửa khi chạm file dùng chung như `AGENTS.md` hoặc `docs/status.md`. Runtime lấy khóa theo tài nguyên thực tế. |
| TTL 45 phút? | Dùng thử cho claim tư vấn nếu có gia hạn độc lập với `verify`, mã chủ claim và cập nhật quyền sở hữu nguyên tử. Phiên hết quyền phải lấy lại claim và đọc lại file trước khi ghi. Với runtime, thời gian giữ khóa phải bao trọn thao tác đang bảo vệ. |
| Bật hook khi nào? | Pilot ở chế độ cảnh báo sau khi có ca test chạy đan xen. Sửa chỗ §5.3 yêu cầu abort và §12 chỉ cảnh báo để lệnh có hành vi nhất quán trong pilot. Chỉ cân nhắc hook sau khi đã cô lập hoặc tuần tự hóa commit. Một tuần không báo lỗi giả chưa kiểm chứng được tình huống hai phiên chen nhau. |
| `check-staged` có chạy test? | Chỉ kiểm phạm vi commit. Chạy test tập trung cho hành vi thay đổi ở bước nghiệm thu riêng. |
| JSON hay SQLite? | Nếu cần bảng claim để phối hợp, giữ metadata trong `.local/locks/` và để dashboard đọc. Quyền giữ khóa do cơ chế đồng bộ quyết định. SQLite nghiệp vụ dành cho trạng thái runtime. |
| Giữ bản review nào? | Dùng [bản trong `docs/reports/`](../docs/reports/2026-12-03-session-guard-review.md) làm bản chính. Hai bản hiện trùng SHA-256 và các link tới báo cáo, runbook, code được viết theo vị trí đó. Link `../../handoffs/...` ở đầu kế hoạch hiện đi ra ngoài repo. |

## Thứ tự giao lại

1. Tách quan sát audit khỏi lịch maintenance và sửa mapping kết quả. Tách `401` và `403` trong cùng thay đổi phát incident `auth_expired` cho `dead`, vì code hiện xếp cả hai mã HTTP vào `AuthError`. Nghiệm thu bằng fixture trước khi áp dụng vào tác vụ.
2. Sửa xác minh danh tính và chặn trước tác dụng phụ ở các entry point. Tách bản vá ghi cache đồng thời thành một thay đổi riêng và nghiệm thu bằng test hai tiến trình. Trước khi chạy ghi cả đội, kiểm cả ca `--stop-on-error` với nhiều worker. Hiện runner đưa hết ID vào hàng đợi trước, rồi có thể ngừng thu kết quả sau lỗi đầu tiên. [Vòng dispatch và tổng hợp](../scripts/ap_run.py#L366)
3. Thử mô hình worktree với hai thay đổi code offline. Nếu vẫn cần bảng claim trong cây dùng chung, thu hẹp phạm vi thành công cụ phối hợp, chạy pilot rồi mới quyết định có đưa vào `AGENTS.md` hay không.

Review đối chiếu code tại `2ab0d37` và tái hiện hai tình huống Git trong repo tạm. Các nhận định về runtime dựa trên đường gọi hiện tại và fixture đã ghi ở review trước. Lần này chỉ kiểm tra offline.
