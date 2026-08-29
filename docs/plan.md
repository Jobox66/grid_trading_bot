# 📋 KẾ HOẠCH NÂNG CẤP TOÀN DIỆN DỰ ÁN (MASTER UPGRADE PLAN)

**Dự án:** Grid Trading Bot (Crypto & Exness / MT5)  
**Ngày cập nhật:** 29/08/2026  
**Trạng thái tổng thể:** 🟡 Sẵn sàng triển khai  

---

## 📌 TỔNG QUAN CÁC GIAI ĐOẠN

| Phase | Tên giai đoạn | Mục tiêu chính | Trạng thái |
|:---:|---|---|:---:|
| **01** | **Sửa Lỗi Nền Tảng & Ổn Định Hóa** | Khắc phục các bug cốt lõi, hoàn thiện lấy nến MT5, kích hoạt ATR Dynamic Sizing & Rich Dashboard | 🟢 Completed (379/379 tests passed) |
| **02** | **Chiến Lược Lưới Thông Minh & An Toàn** | True Trailing Grid (tịnh tiến không hủy lệnh), Safe Entry, Trend Filter (EMA/RSI), Breakout Protection | 🟢 Completed (379/379 tests passed) |
| **03** | **Giao Diện Quản Trị & Mở Rộng Hệ Thống** | Web Dashboard (FastAPI/Streamlit), Multi-pair trading (BTCUSD, XAUUSD...), Interactive Telegram Bot | ⬜ Pending |

---

## 🚀 CHI TIẾT TỪNG GIAI ĐOẠN

### 🔹 PHASE 01: SỬA LỖI NỀN TẢNG & ỔN ĐỊNH HÓA (CORE FIXES & STABILIZATION)
*Mục tiêu: Đưa toàn bộ các tính năng hiện có về trạng thái hoạt động chính xác 100%, loại bỏ các lỗi tiềm ẩn.*

- [x] **Task 1.1: Sửa lỗi đường dẫn cấu hình `entry_settings`**
  - Cập nhật [config_manager.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/config/config_manager.py) để hàm `get_entry_settings()` hỗ trợ đọc cả ở cấp root `self.config.get("entry_settings")` lẫn lồng trong `self.config.get("grid_strategy", {}).get("entry_settings")`.
  - Cập nhật [config/config.json](file:///d:/_Code/00_Project/grid_trading_bot/config/config.json) theo cấu trúc chuẩn thống nhất.
- [x] **Task 1.2: Bổ sung Schema Validator toàn diện**
  - Cập nhật [config_validator.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/config/config_validator.py) để validate đầy đủ các trường:
    - `entry_settings`: `enabled` (bool), `mode` ("immediate", "relative_limit", "rsi_oversold"), `price_offset_percent` (>= 0).
    - `dynamic_grid`: `enabled` (bool), `mode` ("trailing_up", "reset"), `reset_trigger_threshold`, `range_width_percent`.
    - `position_sizing`: `type` ("equal", "martingale", "anti_martingale", "dynamic_volatility"), `multiplier` (>= 1.0).
    - `risk_management.exposure_control`: `max_exposure_ratio`, `rapid_fill_threshold`, `rapid_fill_window_seconds`.
- [x] **Task 1.3: Hiện thực hóa `fetch_ohlcv` cho MT5 / Exness**
  - Cập nhật [live_exchange_service.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/core/services/live_exchange_service.py):
    - Thay thế `NotImplementedError` bằng logic gọi `mt5.copy_rates_from_pos` hoặc `mt5.copy_rates_range`.
    - Ánh xạ timeframe string ("1m", "5m", "15m", "1h", "4h", "1d") sang các hằng số `mt5.TIMEFRAME_*`.
    - Trả về `pd.DataFrame` chuẩn với các cột: `['timestamp', 'open', 'high', 'low', 'close', 'volume']`.
- [x] **Task 1.4: Khắc phục gọi `fetch_ohlcv` trong `OrderManager`**
  - Sửa hàm `_calculate_volatility_scalar` trong [order_manager.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/core/order_handling/order_manager.py):
    - Đảm bảo gọi `fetch_ohlcv` an toàn (sử dụng `asyncio.to_thread` khi hàm là sync hoặc `await` khi là async).
    - Đảm bảo tính toán ATR và trả về `latest_volatility_scalar` thực tế cho `PositionSizer`.
- [x] **Task 1.5: Bật lại Console Dashboard Rich có kiểm soát**
  - Cập nhật [grid_trading_bot.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/core/bot_management/grid_trading_bot.py):
    - Bỏ comment cứng `self.monitoring_service.start()`.
    - Kiểm tra cấu hình `monitoring.console_dashboard.enabled`: nếu `true` thì khởi động Dashboard Rich; nếu `false` thì log ra terminal chuẩn.
- [x] **Task 1.6: Chuẩn hóa đồng bộ trạng thái MT5 khi khởi động**
  - Quét danh sách `positions` từ MT5 và ánh xạ vào `OrderBook` / `GridLevel` để tự động dựng các lệnh chốt lời tương ứng cho các vị thế đã mở từ trước.

---

### 🔹 PHASE 02: CHIẾN LƯỢC LƯỚI THÔNG MINH & AN TOÀN (SMART & SAFE GRID)
*Mục tiêu: Nâng cao hiệu quả giao dịch, bắt sóng tăng dài mà không bị bán non, phòng vệ khi thị trường sập mạnh.*

- [x] **Task 2.1: True Trailing Grid (Tịnh tiến dời lưới không hủy ngang)**
  - Cập nhật [grid_manager.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/core/grid_management/grid_manager.py):
    - Viết phương thức `trail_up(current_price)`: Khi giá phá vỡ `top_range`, nâng cả khoảng `[bottom_range, top_range]` lên theo bước giá.
    - Giữ nguyên các tầng lưới và lệnh đang có vị thế lãi ở giữa.
    - Chỉ hủy các lệnh chờ mua đã trôi quá sâu dưới đáy mới.
    - Bổ sung các tầng bán/mua mới ở vùng đỉnh mở rộng.
  - Cập nhật [grid_trading_strategy.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/strategies/grid_trading_strategy.py) tích hợp luồng xử lý `_handle_trailing_grid_shift`.
- [x] **Task 2.2: Tối ưu hóa Safe Entry (Relative Limit Start + RSI Filter)**
  - Hoàn thiện luồng chờ điểm vào lệnh tối ưu:
    - Chế độ `relative_limit`: Chờ giá pullback đạt `current_price <= entry_target` mới bắt đầu rải lưới.
    - Chế độ `rsi_oversold`: Tích hợp chỉ báo RSI từ [indicator_calculator.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/core/indicators/indicator_calculator.py), chỉ mở lưới Mua khi RSI < 40 (tránh mua đu đỉnh).
- [x] **Task 2.3: Bộ lọc xu hướng thị trường (Trend Filter)**
  - Bổ sung hàm tính EMA trong [indicator_calculator.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/core/indicators/indicator_calculator.py).
  - Tích hợp kiểm tra xu hướng vào chiến lược:
    - Thị trường Sideway: Chạy Hedged Grid / Simple Grid 2 chiều tối đa lợi nhuận.
    - Thị trường Downtrend mạnh: Tạm dừng đặt thêm lệnh Mua ở các tầng sâu hoặc giảm 50% lot size để tránh kẹp vốn.
    - Thị trường Uptrend mạnh: Ưu tiên gom vị thế Long và trailing dời lưới theo sóng.
- [x] **Task 2.4: Cơ chế phòng hộ sụp giá (Breakout / Crash Protection)**
  - Tích hợp [exposure_manager.py](file:///d:/_Code/00_Project/grid_trading_bot/src/grid_trading_bot/core/risk_management/exposure_manager.py) với `GridTradingStrategy`:
    - Khi phát hiện hiện tượng "Rapid Fill" (ví dụ 3-5 lệnh Buy bị khớp liên tục trong 60s do nến sập mạnh), tự động kích hoạt chế độ phòng vệ: ngưng nhồi lệnh mua mới hoặc giãn khoảng cách lưới (Dynamic Spacing).

---

### 🔹 PHASE 03: GIAO DIỆN QUẢN TRỊ & MỞ RỘNG HỆ THỐNG (UI, MULTI-ASSET & TELEGRAM)
*Mục tiêu: Đem lại trải nghiệm trực quan từ xa, cho phép giao dịch đa tài sản trên cùng một nền tảng.*

- [x] **Task 3.1: Xây dựng Web Dashboard thời gian thực**
  - Xây dựng backend REST / WebSocket nhẹ (sử dụng FastAPI) cung cấp API trạng thái bot.
  - Xây dựng giao diện Web hiện đại (HTML/CSS/JS thuần hoặc Streamlit):
    - Biểu đồ nến TradingView tích hợp hiển thị các tầng lưới (Grid Levels).
    - Bảng thống kê PnL, số dư Fiat/Crypto, đòn bẩy đã dùng, Drawdown thời gian thực.
    - Nút bấm điều khiển nhanh: Pause Bot, Resume, Close All Positions, Panic Stop.
- [ ] **Task 3.2: Động cơ giao dịch đa tài sản (Multi-Asset Engine)**
  - Mở rộng kiến trúc để một instance bot có thể quản lý đồng thời nhiều cặp tiền độc lập trên Exness:
    - Ví dụ: Chạy song song `BTCUSD`, `XAUUSD` (Vàng), `EURUSD`.
    - Cơ chế phân bổ vốn an toàn (Capital Allocation): giới hạn margin tối đa cho từng cặp để không ảnh hưởng lẫn nhau.
- [ ] **Task 3.3: Interactive Telegram Bot (Tương tác 2 chiều)**
  - Mở rộng từ `Apprise` 1 chiều thành Telegram Bot tương tác 2 chiều:
    - Lệnh `/status`: Xem trạng thái hiện tại, giá nến, các tầng lệnh đang mở.
    - Lệnh `/balance`: Xem số dư tài khoản Exness, Free Margin, Equity.
    - Lệnh `/pause` và `/resume`: Tạm dừng hoặc tiếp tục bot từ điện thoại.
    - Lệnh `/close_all`: Đóng toàn bộ lệnh và vị thế khẩn cấp.
    - Tự động gửi báo cáo tổng kết PnL vào 23:59 mỗi ngày.
- [ ] **Task 3.4: Quản trị ký quỹ & Bảo vệ tài khoản đòn bẩy Exness**
  - Thiết lập cơ chế giám sát `Margin Level` (%):
    - Cảnh báo vàng khi Margin Level < 200%.
    - Tự động đóng bớt các vị thế xa nhất khi Margin Level < 100% để ngăn chặn Stop Out từ sàn Exness.

---

## 🧪 KẾ HOẠCH KIỂM THỬ & XÁC THỰC

### Lệnh chạy kiểm thử tự động
```powershell
# 1. Kiểm tra cấu hình và validation
& "d:\_Code\00_Project\grid_trading_bot\.venv\Scripts\python.exe" -m pytest tests/config/ -v

# 2. Kiểm tra quản lý lưới và thuật toán Trailing
& "d:\_Code\00_Project\grid_trading_bot\.venv\Scripts\python.exe" -m pytest tests/grid_management/ -v

# 3. Kiểm tra quản lý lệnh và định cỡ volume
& "d:\_Code\00_Project\grid_trading_bot\.venv\Scripts\python.exe" -m pytest tests/order_handling/ -v

# 4. Kiểm thử tích hợp E2E toàn bộ hệ thống
& "d:\_Code\00_Project\grid_trading_bot\.venv\Scripts\python.exe" -m pytest tests/integration/ -v
```

### Lệnh vận hành thực tế
```powershell
# Chạy bot với file cấu hình chính
& "d:\_Code\00_Project\grid_trading_bot\.venv\Scripts\python.exe" -m grid_trading_bot run --config config/config.json
```
