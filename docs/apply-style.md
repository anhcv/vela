# Vela · Bộ luật viết câu trả lời application

Cập nhật 30/11/2026. File này là nguồn duy nhất cho giọng văn của câu trả lời brand application. `scripts/ap/draft.py` nhúng nguyên tắc này vào prompt và kiểm tra đầu ra; người duyệt cũng dùng cùng danh sách để rà.

## 1. Nguyên tắc

1. **Trả lời đúng câu hỏi.** Không mở bài, không kết bài, không thêm lời chào.
2. **Ngôi thứ nhất, giọng nói thường.** Như nhắn cho một brand mình thích, không như cover letter.
3. **Chỉ dùng dữ kiện có thật.** Persona lấy từ `final_identity_list.csv`: content categories, product types, handle, country. Không bịa số follower, doanh thu, lượt xem, giải thưởng, quan hệ với brand.
4. **Không nhận đã mua/đã dùng** sản phẩm khi chưa có bằng chứng. Câu “Have you made a purchase before?” luôn trả lời theo sự thật.
5. **Ngắn.** 1–2 câu, dưới 45 từ. Câu dài nhất khoảng 300 ký tự.
6. **Cụ thể.** Nhắc đúng ngành hoặc đúng góc của brand (ví dụ “cotton tees”, “game-night game”), không nói chung chung “sản phẩm chất lượng”.
7. **Không bán hàng rẻ tiền.** Không “hype”, không hứa doanh số, không xin discount.

## 2. Cấm tuyệt đối

| Nhóm | Cấm | Thay bằng |
|---|---|---|
| Dấu câu | `—` (em dash), `–` (en dash) | dấu phẩy, dấu chấm, ngoặc đơn |
| Cấu trúc AI | “not only … but also”, “it's not just … it's …”, liệt kê 3 vế đối xứng | một ý chính, một ví dụ |
| Từ sáo | elevate, seamless, unlock, delve, tapestry, testament, furthermore, moreover, additionally, game changer, passionate about, align with my values, leverage, robust, captivate, meticulous, curate, embark, journey | động từ thường: make, show, use, keep, try, like |
| Emoji, hashtag, link, @handle, email, số điện thoại | tất cả | không có |
| Số liệu | follower, view, engagement, doanh thu, tỷ lệ | chỉ dùng số có trong facts; mặc định không có số |
| Đóng vai | “with my X years of experience”, “as a leading creator”, “I am the perfect fit” | mô tả việc mình sẽ làm |
| Hứa hẹn | “guaranteed sales”, “viral”, “100% conversion” | không hứa |

## 3. Cấu trúc câu

- Ưu tiên câu chủ động: “I'd make two short reels showing …”, không “Content would be created …”.
- Dùng contraction: “I'd”, “I'll”, “it's”.
- Xen kẽ câu ngắn và câu có mệnh đề phụ; không mở đầu mọi câu bằng “I”.
- Không dùng bullet trong câu trả lời form.
- Nếu câu hỏi optional và không có dữ kiện: bỏ trống, không viết lan man.

## 4. Bộ trả lời tự động (không gọi AI)

Những câu hỏi lặp lại giữa các brand được trả lời bằng rule trong `scripts/ap/draft.py`:

| Dạng câu hỏi | Trả lời |
|---|---|
| “Have you made a purchase from us before?” (chọn) | `No` nếu có, ngược lại `Not yet, but I plan to!` |
| “If you have purchased …, what did you love?” | bỏ trống (optional) |
| “What is your niche?” / “What do you post about?” | persona: content categories + product types |
| “How did you hear about us?” | `I found you through Shopify Collabs while looking for brands in my space.` hoặc option Instagram/Social |
| “How will you promote …?” | 2 reels + stories với sản phẩm trong routine, link ở bio + highlight |
| “Do you agree to the terms/guidelines?” (chọn) | `Yes`/`Agree` nếu có |

Rule không trả lời được thì mới gọi model. Nếu model không có key hoặc câu trả lời không qua kiểm tra, brand đó dừng ở `needs_human`, không submit.

## 5. Ví dụ

**Câu hỏi:** “In 1 or 2 sentences, tell us why you'd love to be in our Community?”

- Không đạt: “I'm passionate about skincare and would be thrilled to elevate your brand with seamless, authentic content that unlocks your community's potential!”
- Đạt: “I like that Ambered Ember keeps things small and focused on one product. My audience asks me about simple skincare routines, so I'd show how the piece fits into that.”

**Câu hỏi:** “What makes a brand stand out?”

- Không đạt: “A brand stands out through authenticity, quality, and community.”
- Đạt: “A brand that explains one thing clearly and keeps doing it. I trust a shop more when the product page answers the boring questions.”

**Câu hỏi:** “What factors of a skincare product matter most to you?”

- Không đạt: “I prioritize clean ingredients, sustainability, and efficacy.”
- Đạt: “A short ingredient list and a texture that works under makeup. I also check whether the brand says what the product is for.”

## 6. Kiểm tra trước khi lưu

`scripts/ap/draft.py` tự chặn nếu câu trả lời:

1. có dash, emoji, link, email, handle, hashtag;
2. chứa cụm từ AI trong bảng trên;
3. dài quá giới hạn (600 ký tự cho TEXT, 900 cho TEXT_LONG);
4. chứa số không có trong facts;
5. sai kiểu với câu hỏi (select phải đúng option, multiselect phải là list con của options);
6. thiếu câu bắt buộc;
7. trùng cách mở đầu với câu trả lời khác trong cùng form.

Sau khi lưu, người duyệt mở `ap_apply.py --brand "<tên>"` (không `--commit`) để xem toàn bộ đáp án trước khi gửi thật.

## 7. Model

- Provider mặc định: DeepSeek Chat Completions, model `deepseek-chat`, `thinking.type = disabled`, `temperature 0.7`, `response_format = json_object`.
- Prompt chỉ gồm mô tả brand (tối đa 1.400 ký tự), persona facts, và các câu hỏi cần viết. Không gửi email, handle hay thông tin thanh toán.
- Cache theo `(brand_id, persona_key)`; nhiều tài khoản cùng persona dùng lại một bộ đáp án, chỉ khác phần About You.
- Mỗi brand thường cần 1 lần gọi cho 1–3 câu hỏi free text; rule xử lý phần còn lại. Với hạn mức 10 brand/tuần/tài khoản, chi phí model không đáng kể so với proxy.

## 8. Khi nào cần người

- Câu hỏi về số liệu audience, follower, doanh thu, địa chỉ, số điện thoại, mã giảm giá riêng.
- Câu hỏi yêu cầu cam kết pháp lý hoặc xác nhận đã mua/đã dùng.
- Brand yêu cầu nội dung cụ thể (video, hình ảnh) hoặc quyền sử dụng tài sản.
- Model trả lời không qua kiểm tra sau một lần thử lại.
