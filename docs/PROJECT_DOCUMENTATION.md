# 📖 TÀI LIỆU TOÀN DIỆN VỀ DỰ ÁN GRID TRADING BOT
**Dự án:** Grid Trading Bot (Crypto & Exness / MT5)  
**Ngôn ngữ:** Python 3.12+ | **Quản lý gói:** `uv` / `pip`  
**Ngày lập tài liệu:** 29/08/2026  
**Trạng thái hiện tại:** Đang vận hành thử nghiệm Live/Paper trên Exness MT5 và Backtest trên Crypto  

---

## 📑 MỤC LỤC
1. [Tổng Quan Dự Án](#1-tổng-quan-dự-án)
2. [Kiến Trúc Kỹ Thuật & Sơ Đồ Khối](#2-kiến-trúc-kỹ-thuật--sơ-đồ-khối)
3. [Phân Tích Chi Tiết Từng Module Cốt Lõi](#3-phân-tích-chi-tiết-từng-module-cốt-lõi)
4. [Cơ Chế Giao Dịch & Các Tính Năng Đang Có](#4-cơ-chế-giao-dịch--các-tính-năng-đang-có)
5. [Đánh Giá Hiện Trạng: Điểm Mạnh, Điểm Yếu & Lỗi Tiềm Ẩn](#5-đánh-giá-hiện-trạng-điểm-mạnh-điểm-yếu--lỗi-tiềm-ẩn)
6. [Đề Xuất & Lộ Trình Nâng Cấp Tiếp Theo (Roadmap)](#6-đề-xuất--lộ-trình-nâng-cấp-tiếp-theo-roadmap)

---

## 1. TỔNG QUAN DỰ ÁN

### 1.1. Mục tiêu và sứ mệnh
**Grid Trading Bot** là một hệ thống giao dịch thuật toán tự động theo chiến lược **Lưới (Grid Trading)** hướng sự kiện (Event-Driven Architecture). Hệ thống cho phép:
- **Kiểm thử chiến lược (Backtest):** Chạy giả lập chi tiết trên dữ liệu nến lịch sử (OHLCV) từ file CSV hoặc tải trực tiếp từ sàn.
- **Giao dịch giả lập (Paper Trading):** Kết nối API Sandbox thị trường thật để kiểm tra độ trễ, logic khớp lệnh mà không rủi ro vốn.
- **Giao dịch thật (Live Trading):** Kết nối tiền thật, tự động quản trị rủi ro, phân bổ vốn và xử lý lệnh.

### 1.2. Nền tảng và sàn hỗ trợ
1. **Thị trường Crypto (CCXT Pro):** Kết nối hầu hết các sàn lớn (Binance, Bybit, Kraken, BitMEX...) qua WebSocket thời gian thực.
2. **Thị trường Forex / CFDs / Crypto (MetaTrader 5 - Exness):**
   - Đã được tùy biến và mở rộng trực tiếp để kết nối vào terminal MetaTrader 5 của sàn Exness.
   - Cho phép giao dịch các cặp như `BTCUSD` với đòn bẩy, hỗ trợ cơ chế Short Selling (bán khống) và ký quỹ (Margin Trading).

---

## 2. KIẾN TRÚC KỸ THUẬT & SƠ ĐỒ KHỐI

### 2.1. Cấu trúc thư mục nguồn (`src layout`)
```
grid_trading_bot/
├── config/                                  # File cấu hình JSON runtime
│   └── config.json                          # Cấu hình chính (sàn, cặp tiền, lưới, risk...)
├── docs/                                    # Tài liệu thiết kế & kế hoạch
│   ├── BRIEF.md                             # Ý tưởng Safe Entry & Trailing Grid
│   └── plan.md                              # Kế hoạch triển khai các phase
├── monitoring/                              # Cấu hình giám sát Grafana, Loki, Promtail
├── scripts/                                 # Các script chẩn đoán MT5 & tiện ích
├── src/grid_trading_bot/                    # Mã nguồn chính của bot
│   ├── cli.py                               # CLI entrypoint (Click library)
│   ├── __main__.py                          # Entrypoint cho python -m
│   ├── config/                              # Trình tải, truy xuất và validate config
│   ├── core/                                # Toàn bộ business logic lõi
│   │   ├── bot_management/                  # Vòng đời bot, EventBus, HealthCheck
│   │   ├── domain/                          # Định nghĩa Enums (SpacingType, StrategyType...)
│   │   ├── grid_management/                 # Sinh lưới, quản lý level, định cỡ volume
│   │   ├── indicators/                      # Tính toán ATR, chỉ báo kỹ thuật
│   │   ├── monitoring/                      # Console Dashboard (Rich), cảnh báo Apprise
│   │   ├── order_handling/                  # Quản lý lệnh, OrderBook, BalanceTracker
│   │   ├── risk_management/                 # Trailing SL/TP, ExposureManager
│   │   ├── services/                        # Adapter kết nối sàn (CCXT / MT5 / CSV)
│   │   └── validation/                      # Validate số lượng, giá và quy tắc đặt lệnh
│   ├── strategies/                          # GridTradingStrategy, Backtest Analyzer, Plotter
│   └── utils/                               # Helper logging, đặt tên config, export kết quả
└── tests/                                   # Hơn 360 unit tests và integration tests (Pytest)
```

### 2.2. Sơ đồ luồng hoạt động tổng thể
```mermaid
flowchart TD
    CLI([CLI: grid_trading_bot run]) --> ConfigMgr[ConfigManager & ConfigValidator]
    ConfigMgr --> Bot[GridTradingBot Orchestrator]
    
    subgraph Core Components
        Bot --> EventBus[EventBus (Pub/Sub Engine)]
        Bot --> Strategy[GridTradingStrategy]
        Bot --> BalanceTracker[BalanceTracker (Fiat & Crypto)]
        Bot --> OrderManager[OrderManager]
        Bot --> GridManager[GridManager & PositionSizer]
        Bot --> RiskMgr[ExposureManager & TrailingStopManager]
        Bot --> Monitor[MonitoringService (Rich Dashboard)]
    end

    subgraph Exchange Layer
        Strategy --> ExchangeService{Exchange Service Factory}
        ExchangeService -->|Backtest| BacktestService[BacktestExchangeService (CSV / OHLCV)]
        ExchangeService -->|Live Crypto| CCXTService[CCXT Pro (WebSocket)]
        ExchangeService -->|Live Exness| MT5Service[LiveExchangeService (MetaTrader 5 API)]
    end

    MT5Service -->|Tick Update| Strategy
    Strategy -->|Check Price / Entry / Range| GridManager
    Strategy -->|Place / Cancel Orders| OrderManager
    OrderManager -->|Execute Limit / Market| MT5Service
    MT5Service -->|Order Filled Event| EventBus
    EventBus -->|Trigger Paired Order| OrderManager
```

### 2.3. Các Design Pattern cốt lõi được áp dụng
- **Event-Driven Architecture (EventBus):** Các module không gọi chéo trực tiếp gây coupling mà bắn sự kiện (`ORDER_FILLED`, `ORDER_CANCELLED`, `START_BOT`, `STOP_BOT`).
- **Strategy Pattern:** Cho phép linh hoạt chuyển đổi giữa `SimpleGridStrategy` và `HedgedGridStrategy`, cũng như chiến lược thực thi lệnh (`BacktestOrderExecutionStrategy` vs `LiveOrderExecutionStrategy`).
- **Factory Pattern:** `ExchangeServiceFactory` tạo service tương ứng theo `TradingMode` (Backtest/Paper/Live) và sàn (Exness/CCXT).
- **State Machine (FSM):** Mỗi tầng lưới (`GridLevel`) là một máy trạng thái: `READY_TO_BUY` ➔ `WAITING_FOR_BUY_FILL` ➔ `READY_TO_SELL` ➔ `WAITING_FOR_SELL_FILL`.

---

## 3. PHÂN TÍCH CHI TIẾT TỪNG MODULE CỐT LÕI

### 3.1. Quản lý vòng đời & Điều phối (`core/bot_management/`)
- **`GridTradingBot`:** Khởi tạo toàn bộ dependency injection. Khi chạy Live trên MT5, nó tự động đồng bộ các lệnh mở (`fetch_open_orders`) và các vị thế đang giữ (`fetch_positions`) vào `BalanceTracker` trước khi bắt đầu lắng nghe giá.
- **`EventBus`:** Cơ chế pub/sub bất đồng bộ (`asyncio.Queue`), chịu trách nhiệm dispatch các event và đảm bảo thứ tự xử lý.
- **`BotController`:** Lắng nghe phím bấm CLI trong quá trình chạy (cho phép gõ lệnh pause, stop, resume bot mà không cần kill process).
- **`HealthCheck`:** Định kỳ kiểm tra kết nối với sàn và trạng thái chiến lược, tự động bắn thông báo khẩn cấp nếu phát hiện rớt mạng.

### 3.2. Quản lý lưới (`core/grid_management/`)
- **`GridManager`:** 
  - Tính toán phân bổ giá lưới theo 2 thuật toán:
    - `Arithmetic`: Khoảng cách giá giữa các tầng là cố định (phù hợp biên độ hẹp).
    - `Geometric`: Tỷ lệ phần trăm giữa các tầng là cố định (phù hợp biên độ rộng).
  - Ghép cặp tầng đối ứng (`pair_grid_levels`): Khi mua ở tầng $i$, tự động sinh tầng bán chốt lời tại $i+1$.
- **`PositionSizer` (Định cỡ khối lượng):**
  - `EQUAL`: Khối lượng các tầng bằng nhau.
  - `MARTINGALE`: Càng xa giá trung tâm (càng tụt sâu) càng mua khối lượng lớn hơn (hệ số lũy thừa `multiplier`).
  - `ANTI_MARTINGALE`: Càng xa giá trung tâm càng giảm khối lượng (giảm thiểu rủi ro khi thị trường sập mạnh).
  - `DYNAMIC_VOLATILITY`: Co giãn khối lượng dựa trên ATR (biến động thị trường cao thì giảm size để tránh rủi ro, biến động thấp thì tăng size).

### 3.3. Quản lý lệnh & Tài khoản (`core/order_handling/`)
- **`OrderManager`:** 
  - Quản lý quá trình mua khởi điểm (Initial purchase: mua 50% crypto để sẵn sàng bán các tầng trên).
  - Tự động bắt sự kiện khớp lệnh `ORDER_FILLED`:
    - Khớp lệnh Mua: Đặt ngay lệnh Bán tại tầng trên tương ứng.
    - Khớp lệnh Bán: Đặt lại lệnh Mua tại tầng dưới tương ứng để tiếp tục ăn chênh lệch sóng (vòng lặp vô tận).
- **`BalanceTracker`:**
  - Theo dõi tiền mặt (Fiat - USD) và coin (Crypto - BTC).
  - Quản lý `reserved_fiat` và `reserved_crypto` (tiền bị giam bởi các lệnh Limit đang treo).
  - Hỗ trợ cờ `allow_short_selling` dành riêng cho sàn ký quỹ Exness (cho phép số dư crypto âm).

### 3.4. Quản trị rủi ro nâng cao (`core/risk_management/`)
- **`TrailingStopManager`:**
  - Hỗ trợ Fixed Stop-Loss/Take-Profit thông thường.
  - Hỗ trợ **Trailing Stop Loss**: Khi giá tăng lên đỉnh mới, mức cắt lỗ được nâng theo (`peak - trail_distance`), giúp bảo toàn tối đa lợi nhuận khi thị trường đảo chiều.
- **`ExposureManager` (Kiểm soát phơi bày vốn):**
  - Giám sát tỷ lệ Crypto / Tổng tài sản (Ratio). Nếu vượt quá ngưỡng an toàn (ví dụ 80%), bot sẽ tạm ngưng đặt lệnh Mua để tránh dồn vốn quá mức.
  - Phát hiện **Rapid Fill**: Nếu có quá nhiều lệnh cùng chiều bị khớp liên tiếp trong một khoảng thời gian ngắn (ví dụ 3-5 lệnh trong 60 giây do sập giá bất ngờ), bot sẽ kích hoạt hành động phòng vệ (tạm ngưng hoặc reset lưới).

### 3.5. Tích hợp sàn Exness / MetaTrader 5 (`core/services/live_exchange_service.py`)
- Khởi tạo qua thư viện `MetaTrader5` trên Windows: Đăng nhập trực tiếp bằng `EXNESS_LOGIN`, `EXNESS_PASSWORD`, `EXNESS_SERVER`.
- Xử lý bất đồng bộ: Vì thư viện C-Python `MetaTrader5` là đồng bộ (blocking), toàn bộ lời gọi hàm (`symbol_info_tick`, `order_send`, `orders_get`, `positions_get`) đều được bọc trong `asyncio.to_thread` để tránh block event loop của asyncio.
- Tự động làm tròn Volume về bước 0.01 lot theo chuẩn của Exness.
- Chuẩn hóa mã cặp tiền (`BTC/USD` ➔ `BTCUSD`).

---

## 4. CƠ CHẾ GIAO DỊCH & CÁC TÍNH NĂNG ĐANG CÓ

| Tính Năng | Trạng Thái Code | Mô Tả Hoạt Động |
|-----------|-----------------|-----------------|
| **Simple Grid** | ✅ Hoàn thiện | Mua dưới giá trung tâm, bán trên giá trung tâm. |
| **Hedged Grid** | ✅ Hoàn thiện | Mua bán hai chiều độc lập, thích hợp thị trường co giật mạnh. |
| **Arithmetic / Geometric Spacing** | ✅ Hoàn thiện | Chia bước giá theo số tiền cố định hoặc theo tỷ lệ %. |
| **Sync MT5 Orders & Positions** | ✅ Hoàn thiện | Tự quét lệnh đang mở và vị thế trên MT5 khi khởi động bot. |
| **Trailing Stop Loss & Take Profit** | ✅ Hoàn thiện | Quản trị rủi ro trượt theo đỉnh giá mới. |
| **Dynamic Position Sizing (Martingale / ATR)** | 🟡 Tương đối | Logic tính toán đã có, nhưng phần live ATR đang bị vướng hàm `fetch_ohlcv`. |
| **Relative Limit Start (Safe Entry)** | 🟡 Dở dang | Logic đã có trong `GridTradingStrategy`, nhưng config trong JSON bị sai đường dẫn. |
| **Trailing Grid (Dynamic Grid Reset)** | 🟡 Dở dang | Đã có cơ chế reset toàn bộ lưới khi vượt đỉnh, chưa có cơ chế trượt tịnh tiến êm dịu (Smooth Trailing). |
| **Console Dashboard (Rich)** | 🟡 Đang tạm tắt | Đã code xong giao diện bảng biểu Rich, nhưng dòng kích hoạt trong code đang bị comment out. |

---

## 5. ĐÁNH GIÁ HIỆN TRẠNG: ĐIỂM MẠNH, ĐIỂM YẾU & LỖI TIỀM ẨN

### 5.1. Điểm mạnh nổi bật
1. **Kiến trúc module hóa rất sạch:** Tuân thủ triệt để nguyên lý SOLID, áp dụng Domain-Driven và Event-Driven bài bản. Rất dễ mở rộng và bảo trì.
2. **Hệ thống Test phong phú:** Có đầy đủ Unit test và E2E Integration test với snapshot testing, đảm bảo không bị regression bug khi nâng cấp.
3. **Tính thích ứng cao:** Tích hợp thành công cả Crypto thuần (CCXT) lẫn Forex/CFDs (MT5 Exness), mở ra tiềm năng giao dịch nhiều lớp tài sản (Vàng, Dầu, Cổ phiếu, Tiền tệ, Crypto).

### 5.2. Các lỗi kỹ thuật và điểm bất cập đang tồn tại
1. ⚠️ **Lệch cấu hình `entry_settings` giữa Code và JSON:**
   - Trong `config/config.json`, trường `entry_settings` nằm lồng bên trong `"grid_strategy"`.
   - Nhưng trong `config_manager.py:157`, hàm `get_entry_settings()` lại đọc `self.config.get("entry_settings", {})` (tìm ở root JSON).
   - **Hậu quả:** Bot không bao giờ kích hoạt chế độ Safe Entry (chờ giá hồi 1% mới mua) mà chạy theo mặc định.
2. ⚠️ **Hàm `fetch_ohlcv` bị lỗi `NotImplementedError` trên Live:**
   - `LiveExchangeService.fetch_ohlcv` đang raise `NotImplementedError("fetch_ohlcv is not used in live or paper trading mode.")`.
   - Nhưng khi bật `position_sizing: "dynamic_volatility"`, `OrderManager._calculate_volatility_scalar()` lại gọi `exchange_service.fetch_ohlcv(...)`.
   - **Hậu quả:** Hàm tính toán ATR luôn bị crash exception và fallback về tỷ lệ mặc định `1.0` (mất tác dụng tính size theo biến động).
3. ⚠️ **Console Dashboard đang bị comment:**
   - Tại `src/grid_trading_bot/core/bot_management/grid_trading_bot.py:289-290`:
     ```python
     # self.monitoring_service.start()
     self.logger.info("Dashboard disabled for debugging.")
     ```
   - Người dùng khởi động bot sẽ không thấy bảng giao diện giám sát Rich trực quan mà chỉ thấy log dạng text.
4. ⚠️ **Đồng bộ vị thế MT5 chưa đưa vào chu kỳ lưới (Cycle):**
   - Khi bot khởi động, nó lấy danh sách positions từ MT5 và cộng dồn số lượng vào `BalanceTracker.crypto_balance`.
   - Tuy nhiên, các vị thế này chưa được gán vào `GridLevel` tương ứng. Do đó, bot có thể coi như chưa có lệnh bán đối ứng được setup sẵn cho các lô hàng đã mua từ trước.
5. ⚠️ **Hạn chế của `Dynamic Grid Reset` hiện tại:**
   - Khi giá vượt đỉnh `top_range`, bot hủy tất cả các lệnh cũ và đặt lại toàn bộ lưới mới quanh giá hiện tại. Cách làm này có thể làm đứt gãy các chu kỳ đang chờ chốt lời hoặc bỏ phí các tầng giá tốt.

---

## 6. ĐỀ XUẤT & LỘ TRÌNH NÂNG CẤP TIẾP THEO (ROADMAP)

Dưới đây là 3 giai đoạn nâng cấp được đề xuất nhằm biến bot thành một cỗ máy giao dịch an toàn, tối ưu và sinh lời bền vững:

```mermaid
timeline
    title Lộ Trình Nâng Cấp Grid Trading Bot
    Phase 1 (Sửa lỗi & Ổn định) : Sửa đường dẫn entry_settings trong config : Hoàn thiện fetch_ohlcv cho MT5 (ATR Dynamic Size) : Bật lại Dashboard Rich trực quan : Map vị thế MT5 vào GridLevel
    Phase 2 (Chiến lược nâng cao) : Hoàn thiện Trailing Grid trượt tịnh tiến (không reset cứng) : Bổ sung bộ lọc xu hướng (EMA/RSI Trend Filter) : Tối ưu hóa điểm vào lệnh (Pullback Entry) : Cơ chế DCA an toàn khi sụp giá sâu
    Phase 3 (Giao diện & Đa tài khoản) : Xây dựng Web Dashboard (FastAPI + React/Streamlit) : Hỗ trợ chạy đa cặp tiền đồng thời (Multi-pair) : Bảo vệ ký quỹ Margin Call & Stop Out cho Exness : Tích hợp gửi báo cáo PnL hàng ngày qua Telegram
```

### 🚀 Giai Đoạn 1: Sửa Lỗi Cốt Lõi & Hoàn Thiện Tính Năng Cơ Bản (Ưu tiên cao nhất)
1. **Khắc phục Bug Cấu hình:**
   - Đồng bộ lại `entry_settings` trong `config_manager.py` và `config.json` (cho phép đọc cả ở root lẫn trong `grid_strategy`).
   - Cập nhật `config_validator.py` để validate đầy đủ các cấu hình mới: `entry_settings`, `dynamic_grid`, `position_sizing`, `exposure_control`.
2. **Kích hoạt nến dữ liệu cho MT5:**
   - Viết hàm `fetch_ohlcv` trong `LiveExchangeService` sử dụng `mt5.copy_rates_from_pos(normalized_pair, timeframe_const, 0, count)` để bot lấy được nến thật trên MT5, giúp tính toán ATR và RSI chính xác.
3. **Mở lại Console Dashboard Rich:**
   - Bỏ comment `self.monitoring_service.start()` và bổ sung cơ chế hiển thị song song log và UI mượt mà.
4. **Chuẩn hóa đồng bộ MT5 Position:**
   - Đọc các vị thế đang nắm giữ và tự động dựng các lệnh Sell Limit chốt lời trên lưới tương ứng.

### 🎯 Giai Đoạn 2: Nâng Cấp Trí Thông Minh Chiến Lược (Smart Grid & Trailing)
1. **Trailing Grid Thông Minh (Không Hủy Ngang):**
   - Khi giá vượt biên trên (`Price > top_range`), thay vì hủy hết sạch lưới để tạo lại, bot sẽ **dịch chuyển tịnh tiến**: nâng tầng đáy lên và bổ sung tầng đỉnh mới. Các tầng ở giữa đang có hàng vẫn được giữ nguyên để chờ chốt lời tối đa.
2. **Bộ Lọc Xu Hướng (Trend & Volatility Filters):**
   - **RSI / Stochastics Filter:** Chỉ kích hoạt mở lưới Mua khi RSI < 45 (vùng không bị quá mua).
   - **ADX / EMA Filter:** Khi thị trường bước vào xu hướng tăng hoặc giảm mạnh (Strong Trend), bot tự động chuyển sang chế độ lưới 1 chiều (Trend-following Grid) thay vì giao dịch hai chiều để tránh bị kẹp hàng ngược xu hướng.
3. **Cơ chế DCA & Bảo toàn vốn thông minh:**
   - Khi giá thủng đáy `bottom_range`, thay vì cắt lỗ lập tức gây thiệt hại lớn, bot có thể chuyển sang chế độ **Hedging / Safe Recovery** hoặc giãn khoảng cách lưới (Dynamic Grid Spacing) để trung bình giá an toàn hơn.

### 🌐 Giai Đoạn 3: Hệ Thống Giám Sát, Web UI & Mở Rộng
1. **Giao diện Quản trị Web (Web Dashboard):**
   - Xây dựng Web UI trực quan (sử dụng FastAPI + HTML/JS hiện đại hoặc Streamlit) để theo dõi biểu đồ PnL, vị thế mở, số dư tài khoản từ điện thoại hoặc trình duyệt mà không cần nhìn terminal.
2. **Quản lý đa cặp giao dịch (Multi-Asset Engine):**
   - Cho phép chạy song song nhiều bot trên các tài sản khác nhau (ví dụ vừa đánh `BTCUSD`, vừa đánh `XAUUSD` - Vàng, vừa đánh `EURUSD`) với cơ chế chia sẻ vốn thông minh.
3. **Cảnh báo Telegram tương tác (Interactive Telegram Bot):**
   - Người dùng có thể nhắn tin Telegram để truy vấn: `/status`, `/balance`, `/pause`, `/close_all`.
