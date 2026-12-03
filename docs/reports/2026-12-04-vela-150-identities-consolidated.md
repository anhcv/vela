# Vela · Tổng hợp 150 identity (0001–0150) · số liệu, log, timeline

**Ngày lập:** 2026-12-04 00:01:59 (Asia/Saigon)
**Phạm vi:** 0001–0150 — toàn bộ quá trình tự động hoá onboarding Shopify/Collabs → Instagram → 10 application/tuần.
**Mục đích:** một nguồn số liệu duy nhất để Ari phân tích thêm (hiệu quả, chi phí, nút thắt, chất lượng token, năng suất theo giờ).
**Cách đọc:** mọi con số đều lấy từ SQLite + log/incident trên máy (`§10` liệt kê nguồn và mức tin cậy). Phần `§12` là bảng lỗi thô theo ngày để phân tích nguyên nhân.

---

## 1. Tóm tắt điều hành

| Chỉ số | Giá trị |
|---|---:|
| Identity trong phạm vi | **150** |
| Collabs account `waiting_social` | **144/150** (96.0%) — 141 bản ghi checkpoint + 3 identity đã hoàn tất nhưng checkpoint bị trễ |
| Instagram connected | **122/150** (81.3%) |
| Creator đã dùng đủ quota 10 application | **122/150** (81.3%) — 100/100 dải 1–100, 22/50 dải 101–150 |
| Application đã nộp | **1,220** (1,186 submitted · 15 approved · 19 declined) |
| Affiliate link | **10** |
| Brand approved | **15** brand approve trong 1,220 brand đã nộp |
| Token IG đã mua | **178** (150 cho 1–100 · 28 cho 101–150) |
| Chi phí token | **361,300 VND** (246,050 token còn sống · 115,250 token đã retire) |
| Thời gian dải 0001–0100 | 30/11 14:16 → 03/12 12:20 (≈70 giờ lịch, nhiều phiên) |
| Thời gian dải 0101–0150 | 03/12 19:41 → 22:11 (≈2 giờ 30) |
| Blocker hiện tại | **Clonefbig hết stock + hết số dư** (400 “Số lượng còn lại trong hệ thống không đủ” cho cả product 16 và 3591, sau 402 hồi 20:47 03/12) |

**Tỷ lệ lãng phí token:** 57/178 = **32.0%** (115,250 VND) — chủ yếu `token_invalid` và `account_unusable` từ nguồn token, không phải lỗi tự động hoá.

**Tỷ lệ identity bị bỏ qua (có log):** 7/50 dải mới = 14.0%; dải 1–100 từng bỏ qua 10 ID nhưng đã phục hồi **10/10** trong phiên 03/12 11:15–12:20.

---

## 2. Phễu 150 identity

| Bước | 0001–0100 | 0101–0150 | Tổng | Ghi chú |
|---|---:|---:|---:|---|
| Có trong danh sách duyệt | 100 | 50 | **150** | `data/final_identity_list.csv` |
| Đã cấp GPM profile | 100 | 50 | **150** | tất cả có `profile_id`, không tạo profile mới để retry |
| Shopify account tạo được | 100 | 46 | **146** | `submitted`/`email_verify_pending`/`verified`/`email_found` |
| Collabs `waiting_social` | 100 | 44 | **144** | 141 row checkpoint; 3 ID dải 1–100 đã hoàn tất nhưng thiếu row |
| Instagram connected | 100 | 22 | **122** | `waitlist_ineligible`/`collabs_connected`/`guidelines_done` |
| 10 application/tuần | 100 | 22 | **122** | 122 creator, mỗi creator dùng 10/10 quota |
| 10 application **không declined** | 82 | 22 | **104** | 19 application declined, **toàn bộ ở dải 1–100** (0 ở dải 101–150) |

> **Vì sao hai dòng cuối khác nhau:** quota 10/tuần tính cả application bị declined, nên một creator có 10 application nhưng 1 declined chỉ còn 9 application “sống”. Đây là chênh lệch số liệu cần nhớ khi tính tỷ lệ thành công: 122 creator đã dùng hết quota, 104 creator có ≥10 application không declined.
>
> **Checkpoint trễ (phát hiện khi đối soát):** 3 identity dải 1–100 là **0054, 0063, 0097** không có row `collabs_run` và còn stage Shopify cũ (`trial_opened`/`account_click_pending`) nhưng **đã có IG connected và 10 application** — tức dữ liệu nghiệp vụ đúng, checkpoint bị trễ/xoá trong các lần chạy lại. Vì vậy mọi bảng “hoàn tất” trong báo cáo này ưu tiên bằng chứng cuối (creator + application + IG) thay vì row checkpoint.

---

## 3. Bảng theo từng identity

Cột `App S/A/D` = submitted / approved / declined. Cột `Token` = số token IG đã mua cho identity đó (1 = mua đúng 1 lần; >1 = có mua thay thế).

| ID | Shopify | Collabs | IG | Token | App S/A/D | Trạng thái / ghi chú |
|---|---|---|---|---|---|---|
| 0001 | email_verify_pending | waiting_social | waitlist_ineligible | 0 | 9/1/0 | xong |
| 0002 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0003 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 9/0/1 | xong |
| 0004 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0005 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 9/0/1 | xong |
| 0006 | verified | waiting_social | waitlist_ineligible | 3 | 10/0/0 | xong |
| 0007 | verified | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0008 | verified | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0009 | verified | waiting_social | waitlist_ineligible | 1 | 9/0/1 | xong |
| 0010 | verified | waiting_social | waitlist_ineligible | 2 | 9/0/1 | xong |
| 0011 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0012 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/1/0 | xong |
| 0013 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 9/0/1 | xong |
| 0014 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0015 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 8/2/0 | xong |
| 0016 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/0/1 | xong |
| 0017 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 8/0/2 | xong |
| 0018 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0019 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/0/1 | xong |
| 0020 | email_verify_pending | waiting_social | collabs_connected | 1 | 10/0/0 | xong |
| 0021 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0022 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0023 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/1/0 | xong |
| 0024 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0025 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0026 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0027 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0028 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0029 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0030 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0031 | email_verify_pending | waiting_social | collabs_connected | 2 | 10/0/0 | xong |
| 0032 | email_verify_pending | waiting_social | waitlist_ineligible | 4 | 10/0/0 | xong |
| 0033 | email_verify_pending | waiting_social | collabs_connected | 4 | 10/0/0 | xong |
| 0034 | email_found | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0035 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0036 | email_verify_pending | waiting_social | collabs_connected | 3 | 10/0/0 | xong |
| 0037 | email_verify_pending | waiting_social | collabs_connected | 2 | 9/1/0 | xong |
| 0038 | email_found | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0039 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0040 | email_verify_pending | waiting_social | collabs_connected | 2 | 10/0/0 | xong |
| 0041 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0042 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0043 | email_verify_pending | waiting_social | collabs_connected | 3 | 10/0/0 | xong |
| 0044 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0045 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0046 | email_verify_pending | waiting_social | collabs_connected | 2 | 10/0/0 | xong |
| 0047 | submitted | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0048 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0049 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0050 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0051 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 8/1/1 | xong |
| 0052 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0053 | email_verify_pending | waiting_social | guidelines_done | 2 | 9/0/1 | xong |
| 0054 | trial_opened | - | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0055 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/1/0 | xong |
| 0056 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0057 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0058 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0059 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0060 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0061 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0062 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0063 | trial_opened | - | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0064 | email_verify_pending | waiting_social | waitlist_ineligible | 3 | 10/0/0 | xong |
| 0065 | email_verify_pending | waiting_social | waitlist_ineligible | 3 | 9/1/0 | xong |
| 0066 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/0/1 | xong |
| 0067 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0068 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0069 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0070 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 8/1/1 | xong |
| 0071 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0072 | email_verify_pending | waiting_social | waitlist_ineligible | 3 | 10/0/0 | xong |
| 0073 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/0/1 | xong |
| 0074 | verified | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0075 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 9/0/1 | xong |
| 0076 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0077 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/0/1 | xong |
| 0078 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0079 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0080 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0081 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0082 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0083 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/1/0 | xong |
| 0084 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/1/0 | xong |
| 0085 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0086 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 8/1/1 | xong |
| 0087 | email_verify_pending | waiting_social | waitlist_ineligible | 4 | 10/0/0 | xong |
| 0088 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0089 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0090 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0091 | submitted | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0092 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0093 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0094 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0095 | email_verify_pending | waiting_social | collabs_connected | 2 | 10/0/0 | xong |
| 0096 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/0/1 | xong |
| 0097 | account_click_pending | - | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0098 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/1/0 | xong |
| 0099 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/0/1 | xong |
| 0100 | email_verify_pending | waiting_social | collabs_connected | 2 | 10/0/0 | xong |
| 0101 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0102 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0103 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0104 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0105 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0106 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 9/1/0 | xong |
| 0107 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0108 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0109 | email_verify_pending | waiting_social | waitlist_ineligible | 3 | 10/0/0 | xong |
| 0110 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0111 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0112 | email_verify_pending | waiting_social | waitlist_ineligible | 3 | 10/0/0 | xong |
| 0113 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0114 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0115 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0116 | email_verify_pending | waiting_social | waitlist_ineligible | 2 | 10/0/0 | xong |
| 0117 | trial_click_pending | - | - | 0 | 0/0/0 | onboarding: trial_click_pending |
| 0118 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0119 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0120 | email_verify_pending | waiting_social | blocked | 0 | 0/0/0 | chờ token |
| 0121 | email_verify_pending | waiting_social | - | 0 | 0/0/0 | chờ token |
| 0122 | email_verify_pending | waiting_social | collabs_connected | 1 | 10/0/0 | xong |
| 0123 | ready_to_fill | - | - | 0 | 0/0/0 | onboarding: ready_to_fill |
| 0124 | email_found | not_started | - | 0 | 0/0/0 | onboarding: email_found (needs_human) |
| 0125 | email_verify_pending | waiting_social | - | 0 | 0/0/0 | chờ token |
| 0126 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0127 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0128 | email_verify_pending | waiting_social | waitlist_ineligible | 1 | 10/0/0 | xong |
| 0129 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0130 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0131 | email_verify_pending | waiting_social | - | 0 | 0/0/0 | chờ token |
| 0132 | email_verify_pending | waiting_social | - | 0 | 0/0/0 | chờ token |
| 0133 | email_verify_pending | waiting_social | - | 0 | 0/0/0 | chờ token |
| 0134 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0135 | email_found | not_started | - | 0 | 0/0/0 | onboarding: email_found (gpm_unavailable) |
| 0136 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0137 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0138 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0139 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0140 | ready_to_fill | - | - | 0 | 0/0/0 | onboarding: ready_to_fill |
| 0141 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0142 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0143 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0144 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0145 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0146 | email_verify_pending | waiting_social | - | 0 | 0/0/0 | chờ token |
| 0147 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |
| 0148 | email_verify_pending | waiting_social | - | 0 | 0/0/0 | chờ token |
| 0149 | ready_to_fill | - | - | 0 | 0/0/0 | onboarding: ready_to_fill |
| 0150 | email_verify_pending | waiting_social | not_started | 0 | 0/0/0 | chờ token |

---

## 4. Token IG và chi phí

### 4.1 Tổng quan

| Chỉ số | 0001–0100 | 0101–0150 | Tổng |
|---|---:|---:|---:|
| Token đã mua | 150 | 28 | **178** |
| Còn sống (đang gắn) | 99 | 22 | **121** |
| Đã retire | 51 | 6 | **57** |
| Chi phí | 303,900 | 57,400 | **361,300 VND** |
| Token / identity connected | 1.5 | 1.27 | **1.46** |
| Chi phí / identity connected | 3,039 | 2,609 | **2,961 VND** |
| Chi phí / application | 296 | | **296 VND** |

### 4.2 Mua theo ngày

| Ngày | Token mua |
|---|---|
| 2026-11-30 | 36 |
| 2026-12-02 | 39 |
| 2026-12-03 | 103 |

Ngày 30/11 là lô đầu 0001–0020; 02/12 là đợt IG cho 0021–0050 và pilot token; 03/12 gồm 50 token dải 0051–0100 + 10 token recovery + 28 token dải 0101–0150 (trong 61,5 phút: 19:45:37 → 20:47:06).

### 4.3 Sản phẩm và giá

| Product | Số token | Đơn giá | Thành tiền |
|---|---:|---:|---:|
| 16 (có 2FA) | 160 | 2.050 | 328,000 VND |
| 3591 (không 2FA) | 18 | 1.850 | 33,300 VND |
| **Tổng** | **178** | | **361,300 VND** |

### 4.4 Lý do retire

| Lý do | Số token | Diễn giải |
|---|---:|---|
| `token_invalid` | 36 | Instagram xoá session ngay sau import / token chết |
| `account_unusable` | 19 | tài khoản nguồn bị khoá/không dùng được |
| `account_suspended` | 2 | tài khoản bị treo |
| **Tổng** | **57** | 32.0% tổng số token |

### 4.5 Mua thay thế theo identity (dải 0101–0150)

| ID | Token đã mua | Ghi chú |
|---|---:|---|
| 0108 | 2 | thay token sau 1 lần lỗi |
| 0109 | 3 | thay token sau 2 lần lỗi |
| 0112 | 3 | thay token sau 2 lần lỗi |
| 0116 | 2 | thay token sau 1 lần lỗi |

28 token mua cho 22 identity connected (1,27 token/identity); 6 token `token_invalid` bị retire ngay trong phiên.

---

## 5. Application và thương mại

### 5.1 Trạng thái application

| Chỉ số | 0001–0100 | 0101–0150 | Tổng |
|---|---:|---:|---:|
| Application | 1,000 | 220 | **1,220** |
| Submitted | 967 | 219 | 1,186 |
| Approved | 14 | 1 | 15 |
| Declined | 19 | 0 | 19 |
| Tỷ lệ approved | 1.4% | 0.45% | 1.23% |
| Tỷ lệ declined | 1.9% | 0.0% | 1.56% |
| Creator đã dùng 10/10 quota | 100 | 22 | **122** |
| Creator có ≥10 application không declined | 82 | 22 | **104** |

Khoảng thời gian nộp: **2026-11-30T18:00:17 → 2026-12-03T21:49:07**.

### 5.2 Quota

| Quota đã dùng | Số creator |
|---|---|
| 10 | 122 |

Không còn creator nào dưới 10 application (mọi row đều 10). Quota tuần trượt khoảng **07/12** — sau mốc đó mới nộp được vòng mới.

### 5.3 Partnership và link

| Trạng thái partnership | Số lượng |
|---|---|
| PENDING | 1,116 |
| REJECTED | 19 |
| DRAFT | 17 |
| JOINED | 15 |

- Affiliate link: **10**
- Brand approved: **15**; brand đã có application: **1,220**
- Khoảng `applied_on`: 2026-11-30T00:00:00 → 2026-12-03T00:00:00

### 5.4 Brand và sàng lọc

| Nhóm | Số lượng |
|---|---:|
| Tổng brand trong catalog | 18,992 |

| Policy | Số brand |
|---|---|
| allowed | 16,262 |
| restricted | 2,547 |
| prohibited | 181 |
| unknown | 2 |

| Survey state | Số brand |
|---|---|
| none | 16,685 |
| surveyed | 1,597 |
| closed | 650 |
| mismatch | 60 |

### 5.5 Khối lượng thao tác apply (machine-time)

| Action | Số lần |
|---|---:|
| sync | 5047 |
| survey | 2338 |
| draft | 1951 |
| apply | 1657 |
| profile | 69 |

- Tổng bản ghi `apply_attempts`: **11,062**, tổng thời gian đo được **2.96 giờ máy**.
- Outcome: ok=10470, closed=459, ready=69, mismatch=64.
- Lý do nhiều nhất: PENDING=4890, surveyed=2254, drafted=1710, submitted=1218, community_sign_up_disabled=436, needs_human=241, REJECTED=82, JOINED=75.
- Theo ngày: 2026-11-30=2248, 2026-12-01=625, 2026-12-02=970, 2026-12-03=7219.

---

## 6. Timeline hợp nhất

### 6.1 Dải 0001–0100 (30/11 → 03/12)

| Thời điểm | Sự kiện | Kết quả |
|---|---|---|
| 30/11 14:16 | Token IG đầu tiên được mua | bắt đầu dải 0001–0020 |
| 30/11 15:00–23:00 | Onboarding Shopify/Collabs + IG các lô đầu | 29 creator, 290 application, 3 approved |
| 01/12 | Hoàn tất 0036–0040, xử lý 405 trial, IG cho 0021–0030 | 38/40 `waiting_social`, 29/40 IG, 290 app |
| 02/12 | Điều tra session IG, profile API `CreatorProfileMutation`, mua 18 token product 3591 | token chết hàng loạt → chuyển sang product 16 |
| 03/12 01:42–05:00 | **Run 0051–0100**: 50 identity, concurrency 6 | 40 connected, 400 app, 10 skip (20%) |
| 03/12 11:15–12:20 | **Recovery 10**: reset IG + token mới cho 0062/0064/0065/0067/0072/0074/0091/0094/0095/0100 | **100/100 IG**, 100 creator, 1.000 application |
| 03/12 12:14 | Application cuối cùng của dải 1–100 | quota dải 1–100 đầy |

### 6.2 Dải 0101–0150 (03/12 19:41 → 22:11)

| Giờ | Sự kiện | Kết quả |
|---|---|---|
| 19:41 | Pre-flight: GPM API 200, 150 identity sẵn sàng, 0101–0150 chưa có profile | — |
| 19:42 | Cấp profile `VELA-SHOPIFY-0101`, chạy canary 1 identity | — |
| 19:45:08 | 0101 Shopify `submitted` | 3,1 phút từ đầu |
| 19:45:20 | 0101 Collabs `waiting_social` | |
| 19:45:37 | Token đầu tiên của dải được mua | |
| 19:47:38 | 0101 IG `waitlist_ineligible` | 5,5 phút end-to-end |
| 19:47:40 | Launch batch 0102–0150, concurrency 6 | 6 chain song song |
| 19:49–19:50 | **Sự cố 1:** 5 identity `gpm_unavailable` (khoá start profile 120s không đủ cho 6 chain xếp hàng) | dừng batch 19:52 |
| 19:53 | Fix: khoá 900s, retry transient 30s, chain bỏ stage sau khi stage trước fail | |
| 19:56 | Test offline 540/540; relaunch | |
| 19:59 | **Sự cố 2:** 0103/0104/0106 `email_state`, 0105/0107 click timeout | |
| 20:05 | Fix: chờ field 30s, goto 40s, retry navigation 1 lần | |
| 20:20 | **Sự cố 3:** `ensure_capacity` ngủ 60s mỗi lần mở browser khi ledger đầy | onboarding 1 identity tới 468s |
| 20:23 | Fix: fail fast + nâng trần slot 12; test 540/540 | |
| 20:24 | Restart batch 0103–0150 | |
| 20:26–20:40 | **Sự cố 4:** tab signup bị ẩn (`visibilityState=hidden`) → Playwright chờ “element stable” vô hạn | probe: click 0,7s sau `bring_to_front` |
| 20:41 | Fix `bring_entry_front()` | 0103–0107 đi tiếp |
| 20:47:06 | **Đơn Clonefbig thành công cuối cùng** | |
| 20:50–21:01 | 12 identity `purchase_ambiguous` (402) → guard `token_pending` kẹt | |
| 21:00 | Probe API: **HTTP 402 “Insufficient balance”** | blocker chính |
| 21:01 | Fix: mọi 4xx là retryable; giải phóng 14 guard | test IG 33/33 |
| 21:03 | **Sự cố 5:** RAM còn 3,3GB — 482 chrome mồ côi (40,7GB) sau các lần kill job | dọn → free 21,5GB |
| 21:04–21:28 | Onboarding pass: `sp_restart` 14 ID + `sp_run` 3 lượt | 32 → 42 `waiting_social` |
| 21:29–21:31 | Dùng token có sẵn nối IG cho 0103/0104/0105/0107 (`--max-repurchase 0`) | +4 connected |
| 21:31–21:49 | Apply 10/10 cho 22 creator connected | **220 application** |
| 21:49–22:11 | Onboarding pass cuối; phát hiện Clonefbig **hết stock** (400) cho cả 2 product | 44/50 `waiting_social` |

### 6.3 Nhịp chạy theo ngày (log máy)

**Shopify/Collabs (`sp_run`)**

| Ngày | Số lượt chạy | Identity xử lý | Ok | Wall (phút) | Số lỗi |
|---|---|---|---|---|---|
| 2026-11-30 | 25 | 43 | 11 | 26.6 | 29 |
| 2026-12-01 | 10 | 20 | 7 | 29.5 | 13 |
| 2026-12-02 | 8 | 14 | 7 | 42.6 | 7 |
| 2026-12-03 | 171 | 270 | 99 | 485.8 | 134 |

Tổng: **214 lượt**, 347 identity-lượt, 9.7 giờ wall cộng dồn.

**Instagram (`ig_run`)**

| Ngày | Số lượt chạy | Identity xử lý | Ok | Wall (phút) | Số lỗi |
|---|---|---|---|---|---|
| 2026-11-30 | 13 | 20 | 10 | 32.4 | 10 |
| 2026-12-01 | 1 | 2 | 0 | 0.2 | 2 |
| 2026-12-02 | 25 | 46 | 9 | 121.8 | 37 |
| 2026-12-03 | 161 | 235 | 86 | 484.9 | 148 |

Tổng: **200 lượt**, 303 identity-lượt, 10.7 giờ wall cộng dồn.

**Batch `auto_run` (03/12):** 143 bản ghi — 32 `done`, 111 `failed` (gồm cả lần retry). Buổi sáng phục vụ dải 0051–0100, buổi tối phục vụ 0101–0150.

---

## 7. Hiệu quả và năng suất

### 7.1 Dải 0101–0150

| Chỉ số | Giá trị |
|---|---:|
| Wall time | ≈150 phút (19:41–22:11) |
| Identity hoàn tất end-to-end | 22/50 |
| Throughput identity | **8.8 identity/giờ** |
| Application | 220 app trong 118.6 phút → **111.3 app/giờ** |
| Token mua | 28 trong 61.5 phút → **27.3 token/giờ** |
| Thời gian/identity (từ lúc bắt đầu signup đến app cuối) | trung bình **31.7 phút**, min **7.7**, max **114.9** |
| Chi phí token | 57,400 VND |
| Chi phí / identity hoàn tất | 2,609 VND |
| Chi phí / application | 261 VND |

Năm identity nhanh nhất và chậm nhất (phút, từ lúc bắt đầu signup tới application cuối):

**Nhanh nhất**

| ID | Phút |
|---|---|
| 0128 | 7.7 |
| 0127 | 8.5 |
| 0106 | 9.8 |
| 0119 | 11.3 |
| 0118 | 13.4 |

**Chậm nhất**

| ID | Phút |
|---|---|
| 0107 | 114.9 |
| 0105 | 110.9 |
| 0110 | 42.9 |
| 0122 | 41.8 |
| 0103 | 40.1 |

### 7.2 Dải 0001–0100

| Chỉ số | Giá trị |
|---|---:|
| Wall time | 30/11 14:16 → 03/12 12:20 (≈70 giờ lịch, nhiều phiên, có khoảng nghỉ) |
| Trong đó run 0051–0100 | 03/12 01:42–05:00 (3h18) cho 50 identity → **15,2 identity xử lý/giờ** ở concurrency 6, trong đó **12,1 identity hoàn tất/giờ** |
| Recovery 10 identity | 03/12 11:15–12:20 (65 phút) |
| Application | 1.000 app trải trên 66,2 giờ lịch, chạy theo đợt (xem §6.3) — trung bình 15,1 app/giờ |
| Token | 150 cho 100 connected → **1,5 token/identity** |
| Chi phí | 303,900 VND → **3,039 VND/identity** |

### 7.3 So sánh hai dải

| Chỉ số | 0001–0100 | 0101–0150 | Xu hướng |
|---|---:|---:|---|
| Token/identity connected | 1,50 | 1,27 | tốt hơn 15% |
| Chi phí/identity | 3,039 VND | 2,609 VND | tốt hơn ~15% |
| Tỷ lệ skip | 10/100 (đã phục hồi 10/10) | 7/50 (chưa xử lý) | xấu hơn vì 405 trial + hết stock |
| Tốc độ hoàn tất (cùng đơn vị) | 12,1 identity/giờ (40/3,3h) | 8,8 identity/giờ (22/2,5h) | dải sau chậm hơn ~27%; một phần do 6 lỗi hệ thống phải sửa giữa phiên và hết token giữa dải |

> **Lưu ý khi so sánh:** hai con số không cùng cách đo. Dải 1–100 là **throughput của cả run song song** (50 identity xử lý trong 3h18, 40 hoàn tất), không phải thời gian của một identity. Dải 101–150 đo **từng identity** từ lúc bắt đầu signup đến application cuối rồi suy ra tốc độ; giá trị đó bao gồm cả thời gian chờ khoá profile, khởi động browser và thời gian identity nằm trong hàng đợi — chỉ so được khi cùng cách đo.

---

## 8. Lỗi hệ thống đã sửa trong phiên 03/12 tối

| # | Triệu chứng | Nguyên nhân | Sửa | Bằng chứng |
|---|---|---|---|---|
| 1 | `gpm_unavailable` ×5 khi 6 chain cùng start profile | `profile_start.lock` chờ 120s, không đủ cho 6 chain; retry transient chỉ 5s | chờ 900s; retry 30s | live 19:53 |
| 2 | `email_state` / click timeout | tab signup bị ẩn, Chrome không chạy rAF | `bring_entry_front()` + chờ 30s + retry navigation | click 0,7s sau fix |
| 3 | 468s/identity onboarding | `ensure_capacity` ngủ 60s/lần mở browser | fail fast + trần slot 12 | 540/540 |
| 4 | Chain mua token khi chưa có Collabs | `chain_run` chạy stage IG dù onboarding fail | gate theo checkpoint | 540/540 |
| 5 | 12 `purchase_ambiguous` | HTTP 402 bị coi là lỗi vĩnh viễn, guard `token_pending` kẹt | mọi 4xx = retryable; giải phóng 14 guard | 33/33 test IG |
| 6 | RAM 3,3GB, browser “closed” giữa phiên | 482 chrome mồ côi (40,7GB) sau các lần kill job | dọn theo `user-data-dir=D:\Vela\*` | free 21,5GB |
| 7 | `auto_run` không retry dù docstring nói có | thiếu vòng retry | retry 1 lần khi fail | live |

Commit: `d089070` (runtime + test), `f225821`, `30d8508`, `b8c3129` (báo cáo/trạng thái). Test cuối: **541/541 xanh**.

---

## 9. Rủi ro mở và đề xuất

1. **Clonefbig: hết stock + hết số dư.** 22 identity đã `waiting_social` cần 22 token (~45.100 VND) để hoàn tất; 6 identity cần onboarding nốt. Không có cách tự động vượt qua — cần nạp tiền và chờ có hàng.
2. **Nhóm `trial_unconfirmed`** (0117 + 0123/0140/0149 đã về `ready_to_fill`): 4 lần cùng reason ở cùng bước → nên đọc ảnh + body text **một** ID trước khi sửa `retry_trial`, tránh retry mù.
3. **Chrome mồ côi sau kill job** là nguyên nhân gốc của ~8 lỗi “browser closed”/RAM trong phiên. Đề xuất: `auto_run`/`vela_task` dọn chrome theo `user-data-dir` khi kết thúc, hoặc thêm `sp_cleanup.py`.
4. **`purchase_ambiguous` vẫn là trạng thái chết** với lỗi transport; cần `ig_reconcile` đọc `.local/clonefbig/orders` + `trans_id` để đóng guard.
5. **`chain_run` trả “no eligible creator”** khi quota đã 10/10, gây khó hiểu trong log; nên tách thông báo “hết quota” khỏi “không có creator”.
6. **Quota trượt ~07/12**: trước mốc đó không nộp thêm được; sau đó cần `ap_recycle` cho brand declined cũ (7 ngày) / pending (14 ngày).
7. **Chất lượng token:** 57/178 retire (32%). Product 3591 có 18 token, 10 còn sống — nếu còn stock nên ưu tiên 3591 (rẻ hơn 200 VND, ít 2FA hơn), nhưng cần đo lại tỷ lệ sống.

---

## 10. Nguồn dữ liệu, log và độ tin cậy

### 10.1 Nguồn

| Nguồn | Đường dẫn | Nội dung |
|---|---|---|
| Identity DB | `.local/vela-identities.sqlite3` | `identity`, `signup_run`, `collabs_run`, `instagram_run` |
| Nghiệp vụ | `.local/vela.sqlite3` | `creators`, `applications`, `partnerships`, `brands`, `apply_quota`, `apply_attempts`, `creator_profiles` |
| Token store | `.local/instagram-tokens.json` | 178 token (live + retired), `purchased_at`, `product_id`, `trans_id` |
| Order gốc | `.local/clonefbig/orders/*.json` | 178 file = 178 đơn, đối chiếu 1-1 với token store |
| Log chạy | `.local/logs/{sp,ig,ap,auto}` | metrics JSON, run JSONL, auto record từng identity |
| Incident | `.local/incidents/{sp,ig}/<id>.json` | reason + `next_action` + evidence |
| Bằng chứng | `.local/evidence/**` | 4.240 file, 180 MB (ảnh + body text đã lọc) |
| Ads/automation runs | `.local/vela-ads.sqlite3` bảng `runs` | 472 lượt tool định kỳ (guard, daily, scheduler…) |

Bản trích xuất máy đọc được của toàn bộ số liệu trong file này nằm ở `.local/consolidated-150.json` (local, không commit) — cùng cấu trúc bảng với các mục dưới, tiện cho Ari script hoá phân tích.

### 10.2 Kho log hiện có

| Thư mục | Số file | Dung lượng | Khoảng thời gian |
|---|---|---|---|
| `.local/logs/sp` | 645 | 289.6 KB | 2026-11-30T15:27:21 → 2026-12-03T22:11:04 |
| `.local/logs/ig` | 419 | 199.1 KB | 2026-11-30T15:11:01 → 2026-12-03T21:56:42 |
| `.local/logs/auto` | 144 | 508.6 KB | 2026-12-03T01:50:54 → 2026-12-03T20:59:43 |
| `.local/logs/ap` | 77 | 631.0 KB | 2026-11-30T19:26:27 → 2026-12-03T21:49:13 |
| `.local/incidents/sp` | 12 | 4.6 KB | 2026-12-01T01:58:52 → 2026-12-03T21:53:17 |
| `.local/incidents/ig` | 27 | 10.4 KB | 2026-11-30T15:16:14 → 2026-12-03T21:56:42 |
| `.local/evidence` | 4240 | 175717.1 KB | 2026-11-30T14:18:01 → 2026-12-03T22:11:00 |
| `.local/clonefbig/orders` | 178 | 103.9 KB | 2026-11-30T14:16:47 → 2026-12-03T20:47:06 |

### 10.3 Độ tin cậy

- **Chắc chắn:** số token (đối chiếu store ↔ 178 order file), số application, trạng thái quota, stage checkpoint, danh sách incident.
- **Đo được nhưng phụ thuộc cách đo:** wall time của `sp_run`/`ig_run` (cộng dồn theo lượt, có song song), thời gian/identity của dải 101–150 (gồm cả chờ khoá).
- **Ước tính:** chi phí token theo giá niêm yết (2.050 / 1.850 VND), không gồm phí proxy/điện. Tỷ lệ approved/declined là số chốt tại thời điểm lập báo cáo và còn thay đổi khi merchant phản hồi.
- **Không có trong log:** thời gian chờ giữa các phiên của dải 1–100 (nhiều phiên cách nhau nhiều giờ), lý do chi tiết của từng `token_invalid` (chỉ có reason, không có response body của Instagram).
- **Nhiễu cần biết:** `incident` chỉ giữ **một file/identity** (lần ghi cuối), nên bảng incident §11 là trạng thái cuối chứ không phải toàn bộ lịch sử; lịch sử đầy đủ nằm trong `metrics.failures` theo ngày ở §6.3 và Phụ lục A.
- **Checkpoint trễ:** 3 identity dải 1–100 (0054, 0063, 0097) không còn row `collabs_run` dù đã hoàn tất; đừng dùng riêng bảng checkpoint để tính “bao nhiêu identity đã onboarding” — phải đối chiếu creator + application + IG.
- **Số approved/declined là ảnh chụp:** merchant phản hồi bất kỳ lúc nào, nên tỷ lệ 1,2% approved tại thời điểm lập báo cáo sẽ tăng khi có thêm phản hồi.

---

## 11. Incident còn lại (trạng thái cuối mỗi identity)

> **Đọc kèm cảnh báo:** mỗi identity chỉ có **một** file incident (lần ghi cuối). Nhiều dòng dưới đây là lỗi **đã được phục hồi sau đó** — ví dụ 0033/0036/0037/0040/0043/0046/0053/0095/0100 từng lỗi `collabs_onboarding_required` nhưng hiện đã IG connected và đủ 10 app; 0020 từng `purchase_failed` (402) và đã hoàn tất sau khi nạp tiền. Chỉ các dòng có ID trong 0101–0150 và stage chưa hoàn tất mới là việc đang mở.

| Loại | ID | Reason | Thời điểm | Chi tiết (đã lọc) |
|---|---|---|---|---|
| sp | 0034 | `needs_human` | 2026-12-02T23:06:19 | Collabs screen 'auth' did not advance after 2 recoveries. |
| sp | 0038 | `profile_locked` | 2026-12-01T01:58:52 | Another worker already holds this GPM profile. |
| sp | 0047 | `account_form_missing` | 2026-12-03T00:36:10 | No matching new Shopify account form is ready. |
| sp | 0054 | `account_pending` | 2026-12-03T01:51:45 | Shopify has not enabled Create account after a reload. Check for a pending verification or |
| sp | 0063 | `account_form_missing` | 2026-12-03T02:02:49 | Shopify kept Create account disabled and the form did not survive a reload. Reconcile this |
| sp | 0086 | `profile_locked` | 2026-12-03T02:52:58 | Another worker already holds this GPM profile. |
| sp | 0087 | `profile_locked` | 2026-12-03T02:52:59 | Another worker already holds this GPM profile. |
| sp | 0091 | `account_pending` | 2026-12-03T11:44:52 | Create account is still pending after a verified retry. |
| sp | 0096 | `profile_locked` | 2026-12-03T03:07:38 | Another worker already holds this GPM profile. |
| sp | 0097 | `account_pending` | 2026-12-03T03:07:57 | Create account is still pending after a verified retry. |
| sp | 0124 | `needs_human` | 2026-12-03T21:53:01 | Collabs screen 'auth' did not advance after 2 recoveries. |
| sp | 0135 | `gpm_unavailable` | 2026-12-03T21:53:17 | Collabs did not load through the proxy tunnel (ERR_TUNNEL_CONNECTION_FAILED). |
| ig | 0002 | `collabs_state` | 2026-11-30T15:16:14 | Collabs is not at Connect your social accounts and cannot be advanced. |
| ig | 0020 | `purchase_failed` | 2026-12-01T00:58:29 | Clonefbig rejected the purchase (HTTP 402): Insufficient balance, please top up. |
| ig | 0031 | `token_invalid` | 2026-12-02T11:34:30 | Instagram did not keep the imported session cookies. |
| ig | 0033 | `collabs_onboarding_required` | 2026-12-02T21:51:40 | Collabs is not at Connect your social accounts; finish onboarding first. |
| ig | 0036 | `collabs_onboarding_required` | 2026-12-02T23:11:04 | Collabs is not at Connect your social accounts; finish onboarding first. |
| ig | 0037 | `collabs_onboarding_required` | 2026-12-02T21:52:16 | Collabs is not at Connect your social accounts; finish onboarding first. |
| ig | 0040 | `collabs_onboarding_required` | 2026-12-02T21:58:56 | Collabs is not at Connect your social accounts; finish onboarding first. |
| ig | 0043 | `collabs_onboarding_required` | 2026-12-02T23:11:13 | Collabs is not at Connect your social accounts; finish onboarding first. |
| ig | 0046 | `collabs_onboarding_required` | 2026-12-02T22:54:20 | Collabs is not at Connect your social accounts; finish onboarding first. |
| ig | 0053 | `collabs_onboarding_required` | 2026-12-03T04:02:17 | Collabs is not at Connect your social accounts; finish onboarding first. |
| ig | 0095 | `collabs_state` | 2026-12-03T11:43:08 | Collabs tab is missing. |
| ig | 0100 | `collabs_onboarding_required` | 2026-12-03T11:44:56 | Collabs is not at Connect your social accounts; finish onboarding first. |
| ig | 0120 | `purchase_failed` | 2026-12-03T21:56:42 | Clonefbig rejected the purchase (HTTP 400): Số lượng còn lại trong hệ thống không đủ. |
| ig | 0122 | `unexpected` | 2026-12-03T20:42:23 | Locator.count: Target page, context or browser has been closed |
| ig | 0129 | `purchase_ambiguous` | 2026-12-03T20:50:02 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0130 | `purchase_ambiguous` | 2026-12-03T20:49:40 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0134 | `purchase_ambiguous` | 2026-12-03T20:52:37 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0136 | `purchase_ambiguous` | 2026-12-03T20:55:26 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0137 | `purchase_ambiguous` | 2026-12-03T20:55:25 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0138 | `purchase_ambiguous` | 2026-12-03T20:55:48 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0139 | `purchase_ambiguous` | 2026-12-03T20:56:13 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0141 | `purchase_ambiguous` | 2026-12-03T20:58:01 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0142 | `purchase_ambiguous` | 2026-12-03T20:58:57 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0143 | `purchase_ambiguous` | 2026-12-03T20:59:21 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0144 | `purchase_ambiguous` | 2026-12-03T20:59:00 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0145 | `purchase_ambiguous` | 2026-12-03T20:59:43 | A previous purchase has no confirmed result. Reconcile the order before buying again. |
| ig | 0147 | `purchase_failed` | 2026-12-03T21:01:07 | Clonefbig rejected the purchase (HTTP 402): Insufficient balance, please top up. |

---

## 12. Phụ lục A — Lỗi theo ngày (từ metrics của runner)

### A.1 Shopify/Collabs

| Reason | Tổng | 2026-11-30 | 2026-12-01 | 2026-12-02 | 2026-12-03 |
|---|---|---|---|---|---|
| gpm_unavailable | 36 | 14 | 3 | 1 | 18 |
| trial_unconfirmed | 27 | 5 | 3 | 0 | 19 |
| profile_locked | 27 | 0 | 1 | 0 | 26 |
| unexpected | 26 | 3 | 2 | 2 | 19 |
| account_pending | 25 | 2 | 1 | 1 | 21 |
| account_form_missing | 12 | 1 | 2 | 2 | 7 |
| email_state | 11 | 1 | 0 | 0 | 10 |
| needs_human | 8 | 0 | 0 | 1 | 7 |
| tabs_ambiguous | 6 | 0 | 0 | 0 | 6 |
| collabs_state | 5 | 3 | 1 | 0 | 1 |

### A.2 Instagram

| Reason | Tổng | 2026-11-30 | 2026-12-01 | 2026-12-02 | 2026-12-03 |
|---|---|---|---|---|---|
| profile_locked | 34 | 0 | 0 | 1 | 33 |
| collabs_onboarding_required | 29 | 0 | 0 | 7 | 22 |
| unknown_screen | 28 | 4 | 0 | 2 | 22 |
| collabs_state | 21 | 0 | 0 | 3 | 18 |
| purchase_failed | 19 | 0 | 2 | 0 | 17 |
| token_invalid | 15 | 0 | 0 | 12 | 3 |
| Error | 14 | 0 | 0 | 6 | 8 |
| purchase_ambiguous | 13 | 0 | 0 | 1 | 12 |
| GPM reported a browser start, but Pla… | 6 | 0 | 0 | 1 | 5 |
| ui_changed | 4 | 3 | 0 | 0 | 1 |
| GPM rejected the proxy. Review the pi… | 2 | 0 | 0 | 2 | 0 |
| account_suspended | 2 | 0 | 0 | 2 | 0 |
| network_timeout | 2 | 0 | 0 | 0 | 2 |
| Reached the repurchase limit. Review … | 2 | 0 | 0 | 0 | 2 |
| not_connected | 1 | 1 | 0 | 0 | 0 |
| connect_not_opened | 1 | 1 | 0 | 0 | 0 |
| connect_button_missing | 1 | 1 | 0 | 0 | 0 |
| unexpected_final_screen | 1 | 0 | 0 | 0 | 1 |

---

## 13. Phụ lục B — Lệnh tái lập

```powershell
Set-Location D:\Mara\projects\vela
$env:PYTHONPATH='src'; $env:PYTHONUTF8='1'; $env:VELA_SKIP_PROXY_CHECK='1'

# canary 1 identity
python scripts/auto_run.py --identities 101 --concurrency 1 --timeout 2100 --json

# batch (sau khi đã có token, hoặc chấp nhận skip khi hết stock)
python scripts/auto_run.py --identities 102-150 --concurrency 6 --timeout 2100 --json

# chỉ onboarding (không cần token)
python scripts/sp_run.py --identities N-M --workers 2 --json --seconds 90 --retry-transient 2

# kiểm tra tổng hợp
python scripts/ap_status.py --identity 101
python -m unittest discover -s tests
```

**Lệnh chạy tiếp khi có token (22 identity đã `waiting_social`):**

```powershell
python scripts/auto_run.py --identities 120,121,125,129,130,131,132,133,134,136-139,141-148,150 --concurrency 5 --timeout 2100 --json
```

**6 identity cần xử lý onboarding riêng:** 0117 (`trial_click_pending`), 0123/0140/0149 (`ready_to_fill`, đã restart), 0124/0135 (`email_found` — đã có email, chờ verify/Collabs).
