# Handoff · Tự động kết nối Instagram cho Collabs (0002–0005)

Cập nhật 30/11/2026. Điểm vào phiên mới là [AGENTS.md](../AGENTS.md). Trạng thái hiện hành ở [status.md](../docs/status.md). Thiết kế và quyết định ở [instagram-automation.md](../docs/instagram-automation.md).

## Kết quả

| Identity | Handle Instagram | Trạng thái | Mua token | Bằng chứng |
|---|---|---|---|---|
| `0001` | `amitali53076` | `waitlist_ineligible` (làm tay trước đó) | không có trong kho local | Ảnh chụp do Anh cung cấp; đã backfill từ `.local/instagram-observation-0001-2026-11-30.json`. Chưa đối chiếu live trong phiên này. |
| `0002` | `zoey.wojciechowski` | `waitlist_ineligible` | 1 lần | `.local/evidence/ig/0002/*-collabs-waitlist.png` |
| `0003` | `rajib29105` | `waitlist_ineligible` | 2 lần (token đầu bị Instagram từ chối) | `.local/evidence/ig/0003/` |
| `0004` | `mirniapatidar72691` | `waitlist_ineligible` | 1 lần | `.local/evidence/ig/0004/` |
| `0005` | `sarayxpatidarpebx` | `waitlist_ineligible` | 2 lần (token đầu bị Instagram từ chối) | `.local/evidence/ig/0005/` |

Tổng cộng 6 token đã mua cho 4 identity; 2 token bị từ chối được thay trong giới hạn 2 lần mua lại. Mốc `waitlist_ineligible` nghĩa là Collabs đã hiện Instagram **Connected** đúng handle và màn hình **You don't meet the requirements, yet**; đây là hoàn tất giai đoạn tạo tài khoản Collab, không phải được duyệt chương trình.

## Hệ thống đã dựng

| Thành phần | Vai trò |
|---|---|
| `scripts/clonefbig_client.py` | Gọi `POST https://clonefbig.com/api/buy_product` với `action=buyProduct`, `id=16`, `amount=1`, `coupon=`, `api_key`. Lưu nguyên JSON vào `.local/clonefbig/orders/` trước khi trả token. Lỗi mạng được đánh dấu `ambiguous` để không mua lại mù. |
| `scripts/ig/` | Thư viện tách bước: `state` (checkpoint, token store, CSV), `token`, `browser` (GPM/CDP), `buy`, `import_cookies`, `connect`, `pipeline`, `report`. |
| `scripts/ig_*.py` | Tool gọi riêng: `ig_buy`, `ig_import`, `ig_connect`, `ig_status`, `ig_run` (runner cả lô, có `--json`, `--dry-run`, incident). `instagram_connect.py` cũ là shim tương thích. |
| `.local/instagram-tokens.json` | Kho token thật, quyền 600, đã git-ignore. Token bị thay chuyển sang mục `retired`. |
| `data/final_identity_list.csv` | Thêm `instagram_handle` và `instagram_token_ref`; không chứa chuỗi bí mật. |
| `tests/test_instagram_connect.py` + `tests/test_ig_pipeline.py` | 29 kiểm thử offline: parser token, cookie, mapping category, checkpoint, payload mua, CSV, thứ tự bước, incident, dry-run, retry token. Toàn bộ 57 kiểm thử của repo đạt. |

Lệnh chạy:

```powershell
python scripts/ig_run.py --identities 2-5 --json
python scripts/ig_status.py --identity 5
python scripts/ig_buy.py --identity 6
python scripts/ig_import.py --identity 6
python scripts/ig_connect.py --identity 6
```

Runtime tách tool và phân công AI ở [automation-runtime.md](../docs/automation-runtime.md). `instagram_connect.py` cũ vẫn chạy như shim tương thích.

## Bài học từ lần chạy live

1. **Cookie phải ghi theo domain `.instagram.com`**, không phải host-only `www.instagram.com`. Bản host-only gây `ERR_TOO_MANY_REDIRECTS` với tài khoản `0003`.
2. **Nút Connect điều hướng cùng tab** sang Instagram, không mở popup. Sau Allow, Instagram quay lại chính tab đó; tab Collabs cũ biến mất.
3. **Collabs không giữ tiến độ onboarding khi đóng tab** — mở lại là về bước ngày sinh. Script tự chạy lại onboarding từ CSV trước khi Connect.
4. **Instagram phủ lớp SVG trong suốt** nên click chuột thật bị timeout; phải dùng `el.click()` trong trang.
5. **Màn category** có danh sách gợi ý; ô Search lọc rất chặt và có label chứa `/`. Script thử danh sách chưa lọc trước, rồi từ khoá đầu, rồi fallback `Personal blog / Product/service / Art`, cuối cùng chọn mục đầu tiên hiển thị. Không còn chặn vì thiếu category.
6. **Tab Instagram có thể trắng** (splash screen hoặc trang consent treo). Script reload tối đa 1 lần rồi mở tab mới cùng URL.
7. **GPM đôi khi từ chối proxy đúng lúc start**; script gọi start trước với 3 lần thử rồi mới attach CDP.
8. **Kiểm tra tài khoản đăng nhập** bằng `og:title` dạng `Tên (@handle)`; tiêu đề tab chỉ là "Instagram".
9. **Token đầu của `0003` và `0005` không dùng được**; script thử lại cùng token một lần rồi mới mua thay, tối đa 2 lần mua lại.

## Việc còn lại

- Đối chiếu live `0001` (handle `amitali53076`) nếu cần bằng chứng mới; hiện chỉ có ảnh chụp và file quan sát, không có token trong kho local.
- Cập nhật checklist giai đoạn 1 khi Anh xác nhận mốc.
- Bước tiếp theo của dự án là hồ sơ brand/merchant, không nằm trong handoff này.

## Ranh giới

- Không in, không ghi token/cookie vào chat, log, ảnh chụp hay tài liệu.
- Không mua lại khi lỗi chưa rõ nguyên nhân; chỉ mua lại khi Instagram từ chối token rõ ràng.
- Không tự vượt challenge/OTP của Instagram.
