# Vela · Cấp quyền Google Ads API (bản 2)

Cập nhật 01/12/2026, sửa theo review của Ari. Dùng một lần; sau đó chỉ kiểm lại khi token
chết hoặc đổi project.

## 0. Điều đã thay đổi (đừng đi tìm developer token)

Từ **09/09/2026**, Google bỏ developer token. Quyền truy cập API gắn theo **Google Cloud
project**, không theo MCC.

| Mức | Dùng được | Giới hạn/ngày | Điều kiện |
|---|---|---|---|
| Test | Chỉ test account | 15.000 | Bật API là có |
| Explorer | Test + production | 2.880 (production) | Bấm xin trên trang Overview, thường tự duyệt |
| Basic | Test + production | 15.000 | Cần brand verification; mở Keyword Planner + tạo account |
| Standard | Test + production | Không giới hạn | ~10 ngày làm việc |

Vela v1 chỉ cần **Explorer**. Explorer chặn: tạo/link account, KeywordPlan, billing,
multi-party approval. Tạo campaign/ad group/keyword/RSA, đọc báo cáo, sửa bid/budget
đều nằm trong Explorer.

Header `developer-token` vẫn gửi được nhưng **bị bỏ qua**. Đừng đưa vào code.

## 1. Biến cần điền

Năm khoá đầu đã có trong `.env` nhưng đang rỗng; ba khoá sau thêm mới.

```dotenv
GOOGLE_CLOUD_PROJECT=vela-ads-prod
GOOGLE_ADS_API_VERSION=v26
GOOGLE_ADS_LOGIN_CUSTOMER_ID=1234567890
GOOGLE_ADS_CUSTOMER_ID=1234567890
GOOGLE_ADS_CLIENT_ID=123456789-abc.apps.googleusercontent.com
GOOGLE_ADS_CLIENT_SECRET=GOCSPX-xxxxxxxxxxxxxxxx
GOOGLE_ADS_REFRESH_TOKEN=1//0gxxxxxxxxxxxxxxxx
```

| Biến | Lấy ở đâu | Bí mật? |
|---|---|---|
| `GOOGLE_CLOUD_PROJECT` | Bước 1 | Không |
| `GOOGLE_ADS_API_VERSION` | Cố định `v26` (baseline v26.2, 11/11/2026) | Không |
| `GOOGLE_ADS_LOGIN_CUSTOMER_ID` | MCC, 10 số, không dấu gạch — Bước 7 | Không |
| `GOOGLE_ADS_CUSTOMER_ID` | Client account chạy campaign — Bước 7 | Không |
| `GOOGLE_ADS_CLIENT_ID` | OAuth client — Bước 5 | Không |
| `GOOGLE_ADS_CLIENT_SECRET` | OAuth client — Bước 5 | **Có** |
| `GOOGLE_ADS_REFRESH_TOKEN` | Bước 6 | **Có** |

## 2. Các bước

### Bước 1 · Google Cloud project

1. Đăng nhập `console.cloud.google.com` bằng **đúng tài khoản Google có quyền vào MCC**
   (tài khoản này sinh refresh token, nên quyền Ads của nó là quyền của Vela).
2. Project picker → **New project** → tên `vela-ads` → **Create**.
3. Ghi lại **Project ID** (dạng `vela-ads-123456`) → `GOOGLE_CLOUD_PROJECT`.

### Bước 2 · Bật Google Ads API

**APIs & Services → Library** → tìm `Google Ads API` → **Enable**.
Bật xong là project có **Test access** (chỉ test account).

### Bước 3 · Xin Explorer access

**APIs & Services → Google Ads API → Overview** → mở **Upgrade access level** →
mức kế tiếp phải là **Explorer** → **Apply for access**. Thường tự duyệt trong vài phút.

Chưa duyệt mà gọi account thật sẽ nhận
`AuthorizationError.CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION`.

### Bước 4 · OAuth consent screen

1. **APIs & Services → OAuth consent screen** → **External** (hoặc **Internal** nếu có Workspace).
2. App name `Vela Ads`, support email, developer email → Save.
3. **Scopes** → thêm `https://www.googleapis.com/auth/adwords`.
4. **Test users** → thêm tài khoản Google ở Bước 1.
5. Sau khi chạy được: **Publish app** → **In production**.
   App ở **Testing** thì refresh token **hết hạn sau 7 ngày** — hệ thống sẽ chết mỗi tuần.
   Chưa verify vẫn dùng được cho tài khoản của mình (chỉ hiện cảnh báo khi cấp quyền).

### Bước 5 · OAuth client — chọn đúng loại

Hai đường, chọn **một**:

**Đường A (khuyến nghị) — Desktop app + loopback.**
1. **Credentials → Create credentials → OAuth client ID → Desktop app** → tên `vela-ads-cli` → Create.
2. Copy Client ID + secret.
3. Không cần khai redirect URI: client Desktop tự cho phép loopback `http://127.0.0.1:<port>`.
4. Lấy token bằng `python scripts/ads_auth.py login` (P0). Không copy tay.

**Đường B (dự phòng) — Web application + OAuth Playground.**
1. **Create credentials → OAuth client ID → Web application**.
2. **Authorized redirect URIs** → thêm `https://developers.google.com/oauthplayground` → Save.
3. Copy Client ID + secret.

> **Không trộn hai đường.** Client **Desktop không khai được** redirect URI của Playground;
> làm vậy sẽ nhận `redirect_uri_mismatch`. Playground yêu cầu **web application client**.

### Bước 6 · Lấy refresh token

Trước P0 chưa có `ads_auth.py` → dùng **Đường B** (Playground). Sau P0 dùng Đường A.

**Đường A — script (ưu tiên):**
```powershell
python scripts/ads_auth.py login
```
Script mở browser, đăng nhập đúng tài khoản ở Bước 1, rồi ghi `GOOGLE_ADS_REFRESH_TOKEN`
vào `.env`. Chạy một lần trên máy sẽ chạy Task Scheduler.

Nếu OAuth client là **Web application** (không phải Desktop), loopback sẽ báo
`redirect_uri_mismatch`. Dùng chế độ dán mã:

```powershell
python scripts/ads_auth.py login --manual --redirect-uri https://developers.google.com/oauthplayground
```

Kiểm tra nhanh biến nào còn thiếu hoặc còn là placeholder:

```powershell
python scripts/ads_auth.py status --json
```

**Đường B — Playground:**
1. Mở `https://developers.google.com/oauthplayground`.
2. Bánh răng ⚙ → tick **Use your own OAuth credentials** → dán Client ID/secret của
   **web application client** ở Đường B.
3. Ô Step 1: nhập scope `https://www.googleapis.com/auth/adwords` → **Authorize APIs**.
4. Đăng nhập đúng tài khoản → **Allow** (nếu cảnh báo "unverified" → **Advanced** → tiếp tục).
5. Step 2 → **Exchange authorization code for tokens** → copy **Refresh token** (`1//…`).

### Bước 7 · Customer ID

1. `ads.google.com` → account switcher.
2. **MCC** `123-456-7890` → bỏ gạch → `GOOGLE_ADS_LOGIN_CUSTOMER_ID`.
3. **Client account** → `GOOGLE_ADS_CUSTOMER_ID`. Chưa có thì tạo trong UI dưới MCC
   (API tạo account bị chặn ở Explorer).
4. Ghi lại **currency** và **timezone** của client account (Admin → Account settings).
5. Billing phải active trước khi ads chạy thật; deploy PAUSED không cần billing.

### Bước 8 · Điền `.env` và kiểm chứng

Điền 7 khoá ở mục 1. `ads_auth.py status` phải trả `checkpoint.placeholders = []`.
Kiểm bằng script P0:

```powershell
python scripts/ads_account.py inspect --customer <CLIENT_ID> --json
```

Script phải trả về `currency_code`, `time_zone`, `descriptive_name`, `status`,
`account_type: production` và `production_access: proven` của **đúng child account**,
không chỉ danh sách accessible customers. `customer_id` trả về phải trùng ID đã hỏi.

Nếu cần kiểm trước khi có script: dùng Playground (Đường B) → **Step 3** → gọi
`GET https://googleads.googleapis.com/v26/customers:listAccessibleCustomers`; kết quả phải
có MCC. Đây chỉ là kiểm token, **không** chứng minh quyền trên child account.

**Kiểm tra không cần người (đúng tài khoản Windows sẽ chạy Task Scheduler):**

```powershell
python scripts/ads_auth.py check --json       # exit 0, liệt kê customer
python scripts/ads_account.py inspect --json  # exit 0, production_access: proven
```

Nếu lệnh mở browser hoặc trả `auth_expired`, token chưa dùng được cho chạy nền.

## 3. Lỗi thường gặp

| Hiện tượng | Nguyên nhân | Xử lý |
|---|---|---|
| `invalid_grant` | Token hết hạn (Testing 7 ngày) hoặc bị thu hồi | Publish app, làm lại Bước 6 |
| `invalid_client` | Sai client ID/secret hoặc secret đã rotate | Tạo lại secret |
| `redirect_uri_mismatch` | Dùng Desktop client với Playground | Dùng **web application** client cho Playground |
| `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION` | Project còn Test access | Làm Bước 3 |
| `USER_PERMISSION_DENIED` | Tài khoản Google không có quyền trên account đó | Thêm user vào MCC |
| `CUSTOMER_NOT_FOUND` | Sai ID, còn dấu gạch, hoặc không nằm dưới MCC | Bỏ gạch; kiểm quan hệ MCC ↔ client |
| Danh sách accessible chỉ có MCC | Chưa link client, hoặc query sai customer | Kiểm Bước 7; query `customer` qua MCC |

## 4. Bí mật

- `GOOGLE_ADS_CLIENT_SECRET` và `GOOGLE_ADS_REFRESH_TOKEN` **không** dán vào chat, log,
  ảnh, commit hay tài liệu. Chỉ nằm trong `.env`.
- Customer ID, project ID, tên account không phải bí mật.
- Token lộ ⇒ xoá OAuth client (mọi token chết), tạo mới, làm lại Bước 5–6.
- **Quyền thư mục quan trọng hơn quyền file.** `ads_auth.py login` ghi `.env` bằng cách thay file nguyên tử; file mới thừa hưởng ACL của **thư mục**, không giữ ACL riêng của file cũ. Trên Windows, kiểm tra bằng `icacls .`: nếu thư mục repo cấp Modify cho nhóm rộng, hãy đặt repo trong thư mục chỉ user hiện tại truy cập, hoặc siết ACL thư mục trước khi đăng nhập. Đây là đánh đổi có chủ ý: ưu tiên chống hỏng file khi mất điện hơn là giữ ACL riêng của `.env`.

## 5. Cần Anh xác nhận sau khi xong

| Hạng mục | Giá trị |
|---|---|
| Access level của project | Test / Explorer / Basic |
| `GOOGLE_ADS_LOGIN_CUSTOMER_ID` | |
| `GOOGLE_ADS_CUSTOMER_ID` | |
| Currency / timezone của client account | |
| Refresh token dùng được ở chế độ chạy nền | Có / Không |
| Có tạo test account riêng | Có / Không |

Nguồn: [Developer token (đã sunset)](https://developers.google.com/google-ads/api/docs/api-policy/developer-token) ·
[Access levels](https://developers.google.com/google-ads/api/docs/api-policy/access-levels) ·
[Cloud project setup](https://developers.google.com/google-ads/api/docs/oauth/cloud-project) ·
[Desktop OAuth loopback](https://developers.google.com/identity/protocols/oauth2/native-app) ·
[OAuth Playground](https://developers.google.com/oauthplayground/) ·
[REST headers](https://developers.google.com/google-ads/api/rest/auth)