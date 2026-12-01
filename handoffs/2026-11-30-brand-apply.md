# Handoff · 30/11/2026 · Apply brand tự động và dashboard

Bàn giao phiên xây luồng tự động gửi application tới brand, từ trạng thái “đã có account Collabs + Instagram” tới “có tool chạy lặp lại, có dashboard, đã nộp 1 application chờ duyệt”. Đọc trước: [trạng thái](../docs/status.md), [thiết kế apply](../docs/brand-apply.md), [API Collabs](../docs/collabs-api.md).

## 1. Việc đã làm

| Nhóm | Kết quả |
|---|---|
| Catalog | Kiểm tra `resources/brand.xlsx`; bổ sung importer `--full`; nâng schema 6; nhập 18.992 brand với GID, store id, category, tên có nguồn |
| Policy | Bộ lọc Google Ads theo category + tên; 16.284 allowed, 2.529 restricted, 177 prohibited, 2 unknown; **pool apply = allowed 16.284** |
| Tài khoản | `vela sync-creators` tạo **15 creator** từ identity đã nối IG; nối `identity_id ↔ creator_id` trong cùng DB |
| API | Khám phá API creator Collabs: ping/CSRF, GraphQL, 70 operation name; client HTTP tái dùng cookie GPM profile |
| Phiên | `ap_keepalive.py` ping 6h; cookie trượt 24h; browser chỉ mở khi cookie chết |
| Survey | Đọc form thật cho 5 brand của `0002`, lưu câu hỏi/option/description vào `brands.survey_json` |
| Draft | Rule layer + adapter DeepSeek/Gemini, kiểm tra style/shape, cache theo `(brand, persona)`; DeepSeek đã chạy thật cho pilot |
| Submit | `ap_apply.py` có plan/commit, claim brand, đọc `applicationSent` trước khi nộp, ghi state/partnership id/evidence. **Pilot:** `0002` × Ambered Ember, partnership `10552292`, PENDING |
| Sync | `ap_sync.py` đọc partnership, map brand, lưu `partnerships` (status/link/terms); `vela links` xuất cho Ads |
| Recycle | `ap_recycle.py` mở brand declined sau cooldown, xóa answer cache; `brand_recycles` lưu dấu vết |
| Runner | `ap_run.py` chạy dải identity song song (`--workers`), lấp quota, gap ngẫu nhiên, log JSONL, incident, `--recycle` |
| Dashboard | `ap_dashboard.py` sinh HTML tự chứa + JSON; 8 thẻ, bảng 15 tài khoản, cohort tuần; `--serve` live 45s |
| Test | 143 test đạt, gồm policy, catalog, draft, quota, brand slot, recycle, partnership, keepalive, API mock |

## 2. Bằng chứng live

- `python scripts/ap_session.py --identity 2 --json` trước pilot: email `blake.adams@...`, creator id `2931750`, waitlist `REJECTED`, applications `0/10`, IG `zoey.wojciechowski`.
- `ApplicationQuery` cho 5 brand trả 200 và câu hỏi thật; ví dụ Ambered Ember có 5 câu, 4 optional, 1 required (“What makes a brand stand out?”).
- `ap_draft --provider deepseek` cho Ambered Ember: 3 câu free text tự nhiên, 0 `needs_human`, model `deepseek-chat`.
- **Pilot submit 18:00 30/11:** `ap_apply --commit` trả `partnership_id=10552292`, `submitted_total=1`; evidence `.local/evidence/ap/0002/20261130T180017-apply-brand-bce4ff6fcb8aa23e.json`.
- `ap_sync --identity 2` trả `partnerships=1, matched=1, approved=0`, API `submittedApplications=1`, quota còn 9; bảng `partnerships` có record PENDING.
- `ap_keepalive --identities 2` trả ok, cookie `signed_user_id` còn 24h; `session_keepalive` next_due +6h.
- `/collabs` sau pilot mở dashboard thật; `/collabs/pending` có partnership PENDING tên Ambered Ember, `appliedOn: 2026-11-30`.
- Ảnh dashboard: `.local/evidence/dashboard-1.png` … `dashboard-3.png`; ảnh pending: `.local/evidence/probe/0002-20261130T180047-pending.png`.

## 3. File đã thêm/sửa

Thêm:

- `scripts/ap/{__init__,config,state,session,api,draft,runner}.py`
- `scripts/ap_session.py`, `ap_api.py`, `ap_survey.py`, `ap_draft.py`, `ap_apply.py`, `ap_sync.py`, `ap_run.py`, `ap_status.py`, `ap_dashboard.py`
- `src/vela/{applystore,catalog,policy}.py`
- `docs/brand-apply.md`, `docs/collabs-api.md`, `docs/apply-style.md`, `docs/reports/2026-11-30-system-report.md`
- `tests/test_brand_apply.py`

Sửa: `src/vela/store.py` (schema 6, application timestamps/origin/partnership/cohort, creators link, brand slot/recycle, survey error states), `src/vela/cli.py` (enrich/policy/creators/quota/dashboard/links), `scripts/import_brand_workbook.py` (`--full`, metadata, counts), `docs/{status,navigation,vela-system-map,automation-runtime,vela-checklist}.md`, `PLAN.md`.

Không sửa: các thay đổi đang dở của phiên trước ở `scripts/ig/connect.py`, `scripts/shopify_signup.py`, `scripts/sp/*`, `tests/test_instagram_connect.py`, `tests/test_sp_runtime.py`.

## 4. Cách chạy lại

```powershell
$env:PYTHONPATH='src'
python -m vela catalog-audit
python -m vela policy-scan --dry-run
python scripts/ap_status.py
python scripts/ap_survey.py --identity 2 --limit 5
python scripts/ap_apply.py --identity 2 --brand "Ambered Ember" --json   # plan
python scripts/ap_dashboard.py --open
```

Nộp thật chỉ khi có `--commit`. Dừng/khôi phục: đọc `.local/incidents/ap/<id>.json`; log ở `.local/logs/ap/`; evidence ở `.local/evidence/ap/`.

## 5. Điều còn chờ / quyết định

1. **Merchant phản hồi partnership `10552292`.** Khi brand duyệt, chạy `ap_sync --identity 2` để lưu `affiliate_link`, rồi `python -m vela links` để xuất cho Ads.
2. **Quota còn 9** cho `0002` trong cửa sổ hiện tại. Khi chạy đủ lô, dùng `ap_run --all --commit --workers 3`; mỗi account tự lấp 10 lượt/tuần, request cũ trượt khỏi cửa sổ sau 7 ngày.
3. **Recycle:** `ap_recycle.py` mở brand `declined` sau 7 ngày, `pending` sau 14 ngày; chưa đặt lịch. Mỗi lần recycle xóa answer cache để application mới có bộ trả lời mới.
4. **Keepalive:** chạy `ap_keepalive --due` mỗi 3 giờ bằng Task Scheduler; account chưa có cookie cần `ap_session`/`ap_run` mint lần đầu. 14/15 account hiện chưa có cookie cache.
5. **Gender enum** chưa xác minh. Pipeline chỉ gửi `creatorProfile.gender` khi brand yêu cầu `GENDER`; nếu `userErrors` báo enum, sửa một dòng trong `draft.creator_profile_payload`.
6. **API nội bộ**: đã đọc từ app, không phải API công khai. Trước khi tăng quy mô, xác nhận lại với Shopify/hỗ trợ; giữ tải trọng như người dùng thật.
7. **Harvest/payout**: `PartnershipsAnalyticsQuery`, `Payouts`, `PaidPayoutsQuery` mới ở inventory; nối khi có partnership approved và cần số liệu doanh thu.

## 6. Bài học

- Mỗi brand một browser page là quá đắt. Cookie + CSRF + HTTP GraphQL nhanh hơn và ổn định hơn; browser chỉ cần một lần để mint/refresh phiên.
- Token CSRF là one-use và được response xoay vòng; client phải cập nhật sau mỗi response, nếu không sẽ 401 hàng loạt.
- `ApplicationQuery` trả `UNAUTHORIZED` cho brand đã đóng; brand được đánh dấu `closed` vĩnh viễn cho pipeline, không phải lỗi tool.
- Catalog cũ đủ URL nhưng thiếu category; policy chỉ có thể chạy sau khi nhập `--full`. Đừng coi “18.992 brand” là “18.992 brand có thể apply”.
- Giới hạn 10/tuần biến bài toán từ “quét hết” thành “xếp hạng + chạy cuốn chiếu”; dashboard phải hiển thị quota, nếu không sẽ hiểu sai tiến độ.
- Rule layer xử lý phần lớn câu hỏi; chi phí AI chỉ còn ở câu free text. Đây là điểm tiết kiệm chính, không phải chọn model rẻ hơn.
- `ApplicationMutation.creatorProfile` cập nhật luôn hồ sơ creator: sau pilot, profile `Blake Adams` thay cho placeholder. Có thể dùng chính đường này để chuẩn hoá tên cho các account còn lại khi apply.

