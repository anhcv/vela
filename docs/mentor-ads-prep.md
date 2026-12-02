Viết tool Python CLI camp_writer.py sinh file CSV chuẩn Google Ads Editor import cho campaign Search RSA từ 1 domain Shopify Collabs (brand + landing page), rules sau là BẤT DI BẤT DỊCH:

INPUT: --brand <tên> --domain <x.com> --ids <dt_id1,dt_id2,...> --keywords <csv "kw,volume,toppage_cpc"> --out <file.csv>
OUTPUT: 1 CSV encoding utf-8-sig, đúng header Google Ads Editor (Campaign, Campaign type=Search, Campaign status=Paused, Budget, Networks, Bid strategy type=Manual CPC, Max CPC, Ad group, Keyword, Match type, Final URL=https://{domain}/?dt_id={id}, Ad type=Responsive search ad, Path 1, Path 2, Headline 1-15, Description 1-4, Sitelink text, Callout text, Image). 6 keyword/ad group, chia bậc theo CPC trang đầu (tên nhóm Core Brand / Product Terms / Long Tail), bid theo max CPC của nhóm.

AD COPY 2 TẦNG:
1. AI đọc trang đích: fetch Final URL, gọi LLM (OpenAI-compatible chat completions, key lấy từ env OPENAI_API_KEY, model cấu hình qua env — CẤM hardcode key/account ID vào mã) sinh JSON {tieu_de[], mo_ta[], sitelink[[text,desc1,desc2]], callout[]} bám sản phẩm thật trên page. Cache kết quả theo brand vào SQLite copy_cache.db — chạy lại không gọi API. Lỗi key/credit/mạng → rơi về tầng 2, tool không được crash.
2. Fallback công thức: suy loại hàng = token keyword bỏ brand; headline brand khuôn "Shop {B}", "{B} {hang}", "{B} Online", "{B} Official Site"; pool non-brand trung tính loại hàng ("Official Online Store", "Shop The Full Collection"...).

XẾP 15 HEADLINE (mỗi cái ≤30 ký tự):
- Ưu tiên TỪ KHOÁ NGUYÊN VĂN đứng trước, sorted theo volume giảm dần (không theo bid), tối đa 6 kw/RSA; chỉ loại kw khi trùng Y HỆT với headline đã nhận (biến thể "dave's" vs "daves" là 2 kw hợp lệ, giữ cả hai).
- Chỗ còn lại: câu AI trước → pool chung sau; loại câu có độ tương đồng từ >0.6 với câu đã nhận.
- Trước khi ghi file: dedup cuối — xoá headline/description trùng y hệt trong cùng ad, dồn ô trống ra sau. Editor từ chối CẢ mẫu vì 1 cặp trùng.

DESCRIPTION 4 câu ≤90 (AI + generic). PATH: Path1="shop", Path2=brand alphanumeric ≤15.
SITELINK 6 dòng cấp campaign, Ad Strength cần ≥4: AI trước ghép generic; tên cột PHẢI đúng "Sitelink text"/"Description 1"/"Description 2"/"Final URL" (tên tự đổi = Editor bỏ hết); URL sitelink = Final URL + "&slink=i".
CALLOUT 4 ≤25 ký tự.

LUẬT CẤM TRONG COPY: không hứa freeship/hoàn tiền 30 ngày/promo code (affiliate không kiểm chứng chính sách shop — Google reject); không mô tả đặc thù loại hàng sai (pool câu phải dùng được cho mọi ngành).

KIỂM CHỨNG BẮT BUỘC trước khi báo xong:
- unittest ≥12 case phủ: truncate ≤30, dedup y-hệt vs tương-đồng, max 6 kw/RSA, sitelink đủ 4-6, header đúng thứ tự, fallback chạy khi AI raise, cache hit không gọi API, encoding utf-8-sig.
- Chạy thật 2 brand mẫu sinh CSV, validate bằng pandas đọc lại: đếm dòng, không ô Headline trống xen giữa, không duplicate trong cùng RSA.
Báo cáo cuối: đường dẫn CSV + số campaign/ad group/RSA + output test thật.