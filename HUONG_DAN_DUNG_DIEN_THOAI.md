# Dùng SOUND Music Rights System V4.0 trên Android

## Điều cần biết
Đây là ứng dụng web/PWA: điện thoại chỉ cần Chrome, không cần cài Python. Tuy nhiên, để quét audio, gọi API nhận diện và lưu lịch sử, ứng dụng phải được triển khai lên một máy chủ HTTPS có kết nối Internet. Mở riêng file HTML trên điện thoại chỉ xem được giao diện, không có backend để xử lý quét.

## Cách đưa website lên mạng (không cần Python trên điện thoại)
1. Tải ZIP dự án và giải nén trên máy tính, hoặc đưa toàn bộ thư mục dự án lên một GitHub repository riêng tư.
2. Tạo tài khoản dịch vụ hosting hỗ trợ Docker (ví dụ Render), kết nối repository và tạo Web Service từ file `render.yaml`.
3. Chọn triển khai Docker. Blueprint có cấu hình ổ đĩa lưu SQLite; gói hosting có ổ đĩa bền vững có thể tính phí.
4. Trong phần Environment của hosting, thêm API credentials của ACRCloud/AudD/YouTube Data API nếu đã đăng ký. Không chia sẻ các khóa này công khai.
5. Deploy và mở URL HTTPS do hosting cấp bằng Chrome Android.
6. Trong Chrome, mở menu ⋮ và chọn **Thêm vào màn hình chính** hoặc **Cài đặt ứng dụng** nếu được hiển thị.

## Trên Android
- Chọn Audio Scanner để tải tệp âm thanh từ điện thoại.
- Chọn YouTube Scanner để tra metadata công khai của URL video.
- Lịch sử và báo cáo được lưu trên backend.
- PWA có thể lưu vỏ giao diện để mở lại nhanh; chức năng quét vẫn cần Internet.

## Giới hạn cần hiểu rõ
- API nhận diện cần tài khoản/khóa hợp lệ của nhà cung cấp.
- YouTube Scanner hiện chỉ tra metadata công khai, không tải audio và không truy vấn YouTube Content ID.
- Nhận diện tên bài hát không chứng minh quyền sở hữu hay vi phạm bản quyền.
- `render.yaml` là cấu hình triển khai tham khảo; cần tạo dịch vụ hosting và có thể phát sinh phí. Assistant không thể tự tạo tài khoản hoặc xuất bản website lên tài khoản hosting của bạn.
