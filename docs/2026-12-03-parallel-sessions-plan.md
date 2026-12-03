# Đề xuất: làm việc song song không giẫm chân (chờ Ari duyệt)

**Ngày:** 03/12/2026 · **Trạng thái:** đề xuất, chưa cài đặt · **Người duyệt:** Ari
**Liên quan:** [review session guard](../../handoffs/2026-12-03-session-guard-review.md), [báo cáo phiên](reports/2026-12-03-session-guard.md)

---

## 1. Mục đích

Anh chạy nhiều phiên làm việc song song trên **cùng một working tree**. Tài liệu này đề xuất cơ chế để các phiên không ghi đè công việc của nhau, và định nghĩa cách hai lỗi critical cùng việc Ari #1 sẽ được sửa **dưới cơ chế đó**.

Đây là đề xuất về **quy trình**, không phải về nghiệp vụ. Nó không thay đổi hành vi của Vela.

## 2. Hiện trạng và bằng chứng

| Sự kiện | Bằng chứng |
|---|---|
| Phiên ads commit chen giữa phiên này | 03/12: commit của tôi lúc 13:21–13:23 (`1d69924`, `5d2e846`, `e340bbb`); phiên khác commit 13:47, 13:52, 13:53, 13:56, 14:24, 14:29, 14:40, 19:20, 19:21 |
| Không phân biệt được phiên qua git | Toàn bộ commit cùng tác giả `A C <a@anhcv.com>` |
| Không có lớp khoá nào cho file | `.local/locks/` chỉ có `profile-start.lock` và lease GPM profile, phục vụ browser, không phục vụ file |
| Trạng thái runtime dùng chung | `.local/vela.sqlite3`, `.local/collabs-sessions.json`, `.local/instagram-tokens.json`, GPM profile |

Ari đã chỉ ra đúng lớp rủi ro này ở finding #6 (hai writer làm mất update cache). Làm việc song song biến lỗi đó từ "lý thuyết" thành "có thể xảy ra hôm nay".

## 3. Bốn kiểu giẫm chân và hậu quả

| # | Kiểu | Cơ chế gây lỗi | Hậu quả |
|---|---|---|---|
| 1 | **Ghi đè im lặng** | Phiên A đọc file; phiên B commit sửa file đó; A ghi lại bằng bản cũ. Công cụ `edit` không phát hiện vì `old_string` vẫn khớp | Mất code của B, không có lỗi, test vẫn xanh |
| 2 | **Staging vơ** | `git add -A` nhặt file dở dang của phiên khác | Commit lẫn hai hành vi; hoặc commit code chưa kiểm |
| 3 | **Tranh trạng thái runtime** | Hai phiên cùng chạy job ghi `.local/collabs-sessions.json` / SQLite / mở GPM profile | Mất update cache; browser bị đóng ngang; phiên Collabs hỏng |
| 4 | **Đụng file hotspot** | Cùng sửa `docs/status.md`, `navigation.md`, `AGENTS.md` | Đè mục của nhau, conflict tay |

## 4. Phương án đã cân nhắc và lý do loại

| Phương án | Vì sao loại |
|---|---|
| Branch mỗi phiên | Hai phiên dùng chung **một** working tree nên không thể checkout hai branch cùng lúc |
| `git worktree` mỗi phiên | Mỗi worktree có `.local/` riêng (gitignore), tức mỗi phiên một SQLite, một cache token, một phiên Collabs — **dữ liệu vận hành tách đôi**. Hỏng đúng thứ đang cần bảo vệ |
| Khoá từng file | Overhead lớn hơn giá trị; phần lớn file chỉ một phiên chạm tới. Khoá theo **khu vực** đủ chặn xung đột thật |
| Chỉ dựa vào kỷ luật, không công cụ | Đã thử: phiên này và phiên ads cùng sửa mà không ai biết |

Kết luận: **một cây làm việc, khoá theo khu vực, kiểm bằng hash.**

## 5. Đề xuất: ba lớp và một lease

### 5.1 Lớp 1 — Claim theo khu vực

Khu vực cố định: `sp` · `ig` · `ap` · `ads` · `src` · `docs`.

```powershell
python scripts/session_guard.py claim ap --note "chan no_session" --files scripts/ap_run.py,scripts/ap_keepalive.py
```

Ghi `.local/locks/claim-ap.json`:

```json
{
  "area": "ap",
  "session": "lead-1f3c",
  "pid": 41224,
  "started_at": "2026-12-03T19:22:09+07:00",
  "renewed_at": "2026-12-03T19:22:09+07:00",
  "ttl_minutes": 45,
  "note": "chan no_session",
  "files": {
    "scripts/ap_run.py": {"sha256": "…", "mtime": "…"},
    "scripts/ap_keepalive.py": {"sha256": "…", "mtime": "…"}
  }
}
```

**Liveness dùng `renewed_at`, không dùng `pid`.** Kiểm tra tiến trình còn sống trên Windows không đáng tin (Python không có `kill(pid, 0)` tương đương POSIX). Mỗi lệnh `verify`/`check-staged` làm mới `renewed_at`; quá `ttl_minutes` thì claim hết hiệu lực và phiên khác lấy được. `pid` chỉ để người đọc `board` biết ai đang giữ.

Claim của phiên còn sống → lệnh claim thứ hai **fail kèm tên chủ và tuổi claim**. Không tự cướp.

### 5.2 Lớp 2 — Hash guard trước khi ghi

```powershell
python scripts/session_guard.py verify
```

So sha256 hiện tại với sha256 lúc claim. Lệch → **từ chối**, in danh sách file đã đổi, yêu cầu đọc lại.

Đây là **lớp duy nhất** bắt được kiểu 1. Không có nó, mọi thứ còn lại chỉ là trang trí.

### 5.3 Lớp 3 — Staging chỉ định danh

- Không dùng `git add -A`, `git add .`; chỉ `git add <đường dẫn cụ thể>`.
- Trước commit: `python scripts/session_guard.py check-staged` → mọi file staged phải nằm trong `files` của claim; ngoài claim thì abort.
- Giai đoạn 2 (sau 1 tuần chạy): cài `pre-commit` hook gọi đúng lệnh này để **cưỡng chế**.

### 5.4 Runtime lease

Claim bảo vệ **file**; lease bảo vệ **trạng thái chạy**. Tách riêng vì một phiên có thể đang sửa `scripts/ap_run.py` trong khi phiên khác cần chạy `ap_run`.

```powershell
python scripts/session_guard.py lease ap --note "audit 100 account"
python scripts/session_guard.py drop ap
```

Luật: **mọi lệnh mở GPM browser hoặc ghi `.local/*.json` do phiên khởi tạo phải giữ lease khu vực tương ứng.** Task Scheduler không lấy lease (ngắn, idempotent, đã có WAL); nhưng phiên phải tránh chạy tay đúng việc mà task đang chạy.

### 5.5 Hotspot docs

| File | Luật |
|---|---|
| `docs/status.md` | Chỉ thêm **một dòng** trỏ tới handoff của phiên mình. Không viết chi tiết, không sửa mục của phiên khác |
| `docs/navigation.md` | Chỉ thêm dòng |
| `AGENTS.md` | Thuộc khu vực `docs`; sửa phải claim `docs` |
| Chi tiết phiên | `handoffs/YYYY-MM-DD-<topic>.md`, mỗi phiên một file, không ai sửa file của ai |

### 5.6 Test hermetic

Test không đọc `.local/vela.sqlite3` thật, không gọi mạng; DB tạm + fixture. Đây vừa là yêu cầu của Ari (#5, tái lập được 491) vừa là điều kiện để hai phiên chạy test ra cùng kết quả.

## 6. Luật sẽ thêm vào AGENTS.md (bản nháp)

1. Đầu phiên: `session_guard claim <khu vực> --note "<việc>"`. Khu vực đang bị giữ → dừng, báo Anh.
2. Đọc file trước, `verify` trước mỗi lần ghi. Lệch hash → đọc lại, không ghi.
3. Chỉ `git add <đường dẫn>`; chạy `check-staged` trước commit.
4. Commit trước và sau mỗi thay đổi có nghĩa; message nêu hành vi; WIP dùng tiền tố `wip:`.
5. Trước job mở browser/ghi `.local`: `lease <khu vực>`.
6. Không sửa file của phiên khác; không `git commit --amend` trên commit không phải của mình.
7. Cuối phiên: `release`.

## 7. Áp dụng ngay: ba commit sau khi Ari duyệt

| Commit | Nội dung | Gate |
|---|---|---|
| **0** | `scripts/session_guard.py` + test + `docs/parallel-sessions.md` + mục trong `AGENTS.md` | Test offline: claim trùng, hết TTL, verify lệch hash, check-staged ngoài claim |
| **1** | Sửa 2 lỗi critical: (a) `no_session`/`unknown` bị coi là chưa xác minh, không đưa vào lượt chạy, quá nửa dải thì dừng và báo; (b) `dead` → incident `auth_expired` + exit 2; audit không đẩy `next_due_at` | 4 fixture: dead, no_session, unknown, cache rỗng toàn dải |
| **2** | Ari #1: xác minh `creator_id`/`email` với mapping local trước mọi write; 401→`auth_expired`, 403→`denied`, subject rỗng→`unverified`; một bảng outcome dùng chung cho exit/JSON/incident | 0 write khi subject rỗng hoặc lệch |

Ba commit tách rời để Ari review từng cái. Không commit nào chứa thay đổi của commit khác.

## 8. Tiêu chí nghiệm thu (đo được, offline)

| # | Tiêu chí |
|---|---|
| 1 | Hai claim cùng khu vực: claim thứ hai fail, in tên chủ và tuổi claim |
| 2 | Claim quá TTL: phiên khác claim được, không cần thao tác tay |
| 3 | `verify` fail khi một file trong claim đổi sha256 |
| 4 | `check-staged` fail khi có file staged ngoài claim |
| 5 | `release` giải phóng; `board` không còn hiện |
| 6 | Guard không đọc/ghi `.local/vela.sqlite3` (không đụng dữ liệu nghiệp vụ) |
| 7 | Toàn bộ test chạy không cần mạng và không cần `.local` thật |
| 8 | Hai phiên mô phỏng (hai thư mục claim) chạy đúng kịch bản 1–5 |

## 9. Rủi ro của chính cơ chế này

| Rủi ro | Cách chặn |
|---|---|
| Overhead làm phiên chậm | 2 lệnh/phiên; `claim` gộp luôn snapshot hash nên không phải chạy thêm |
| Claim chết giữ chỗ (phiên bị kill) | TTL 45 phút + `board` hiển thị tuổi + `release --force --reason` |
| Hai phiên claim hai khu vực nhưng cùng sửa một file | File ngoài khu vực phải claim thêm khu vực của nó; `check-staged` bắt được |
| Phiên không tuân thủ (kể cả agent khác) vẫn ghi đè | Không chặn được bằng quy trình; hook là lớp cưỡng chế duy nhất. Nói rõ: cơ chế này **giảm** xác suất, không **loại bỏ** |
| Guard tự nó thành điểm nghẽn khi task Scheduler chạy | Task không lấy claim/lease; guard chỉ áp cho phiên |

## 10. Những gì đề xuất này KHÔNG giải quyết

- Không sửa lỗi Ari #6 (cache race) — nó chặn được *hai phiên cùng ghi*, nhưng hai writer trong **cùng** một process vẫn cần lock thật.
- Không phát hiện xung đột ngữ nghĩa (hai người sửa hai file nhưng hiểu sai nhau).
- Không thay review. Ari vẫn phải đọc.
- Không giải quyết dữ liệu vận hành đã lệch giữa các phiên (nếu có) — chỉ ngăn lệch mới.

## 11. Câu hỏi cho Ari

1. Khoá theo **khu vực** hay cần xuống mức **file**? Tôi cho rằng khu vực đủ, nhưng Ari đã thấy `ap_run.py` và `ap_keepalive.py` bị sửa cùng lúc trong cùng một phiên.
2. TTL **45 phút** có hợp lý? Ngắn quá thì claim hết hạn giữa lúc đang sửa; dài quá thì giữ chỗ vô ích.
3. Nên cưỡng chế bằng `pre-commit` hook ngay, hay chờ một tuần chạy advisory?
4. `check-staged` có nên **bắt buộc chạy test** trước commit, hay chỉ kiểm phạm vi file?
5. Có nên ghi claim/lease vào SQLite thay vì file JSON, để `vela_dashboard` hiển thị? Tôi nghiêng về file JSON trong `.local/locks/` vì đơn giản và không đụng schema.
6. Repo đang có **hai bản** của review Ari (`handoffs/2026-12-03-session-guard-review.md` và `docs/reports/2026-12-03-session-guard-review.md`). Giữ bản nào?

## 12. Ước lượng và rollout

| Việc | Ước lượng |
|---|---|
| Commit 0 (guard + test + doc) | 1,5–2 giờ |
| Commit 1 (2 lỗi critical) | 2–3 giờ |
| Commit 2 (Ari #1) | ~1 ngày |

Rollout: chạy advisory 1 tuần (chỉ cảnh báo, không chặn commit), đo số lần `verify` fail thật. Nếu không có false block thì bật hook. Nếu có false block, sửa ngưỡng trước khi cưỡng chế.
