# 🚦 HƯỚNG DẪN CHẠY DEMO TRÊN EXNESS MT5

**Mục tiêu:** Chạy bot trên thị trường thật với tài khoản demo, quan sát nó đặt lệnh và chốt lời theo lưới, rồi đánh giá xem chiến lược có khả thi không.

**Tài liệu liên quan:** [CODEBASE_AUDIT.md](CODEBASE_AUDIT.md) — trạng thái lỗi đã biết · [plan.md](plan.md) — lộ trình

---

## ⚠️ ĐỌC TRƯỚC — 3 điều dễ gây bất ngờ

**1. Bot không có công tắc "demo".** `trading_mode` trong config vẫn là `"live"`, và điều đó là **đúng**. Tính demo đến hoàn toàn từ **tài khoản MT5 trong `.env`**. Nếu bạn điền nhầm tài khoản thật vào đó, bot sẽ giao dịch bằng tiền thật mà không có cảnh báo nào từ phía config.

> Đây chính là lý do bước preflight tồn tại: nó đọc `account_info().trade_mode` từ chính terminal và **báo FAIL nếu tài khoản không phải DEMO**. Đừng bỏ qua bước đó.

*(Vì sao không dùng `paper_trading`? Với Exness, chế độ đó không tạo sandbox nào — nó chỉ dành cho CCXT. Nhưng nó lại khiến `BalanceTracker` dùng `initial_balance` trong file config thay vì số dư thật, nên bot sẽ tính khối lượng theo số tiền tưởng tượng rồi đặt lệnh thật lên tài khoản demo.)*

**2. Dừng bot KHÔNG hủy lệnh chờ.** `stop` / Ctrl+C chỉ dừng tiến trình. Các lệnh limit đang treo và vị thế đang mở **vẫn nằm nguyên trên MT5**. Bạn phải tự dọn trong terminal — xem [Bước 6](#bước-6--dừng-bot-và-dọn-dẹp).

**3. Vị thế có sẵn chưa vào chu kỳ lưới.** Nếu tài khoản demo đang có lệnh mở từ trước, bot cộng đúng vào số dư nhưng **chưa gán vào tầng lưới** để tự dựng lệnh chốt lời. Hãy bắt đầu với tài khoản demo sạch.

---

## Bước 1 — Chuẩn bị MetaTrader 5

1. Cài **MetaTrader 5** (bản desktop Windows) nếu chưa có.
2. Mở tài khoản **demo** Exness: trong MT5 chọn `File > Open an Account` → chọn Exness → **Demo Account**. Ghi lại **login**, **password**, **server** (ví dụ `Exness-MT5Trial8`).
3. Đăng nhập tài khoản demo đó trong terminal.
4. **Bật Algo Trading** — nút trên thanh công cụ phải chuyển sang xanh. Không bật thì mọi lệnh đều bị từ chối.
5. Thêm symbol vào **Market Watch**: chuột phải trong bảng Market Watch → `Symbols` → tìm `BTCUSD` → Show.

> **Lưu ý tên symbol:** Exness thường thêm hậu tố tùy loại tài khoản — `BTCUSDm`, `XAUUSDm`… Nếu Market Watch hiện `BTCUSDm` thì phải sửa `pair.symbol` trong config cho khớp. Preflight sẽ tự gợi ý tên đúng nếu tìm không thấy.

**Terminal MT5 phải luôn mở trong suốt lúc bot chạy.** Thư viện `MetaTrader5` giao tiếp qua terminal, không phải qua API web.

---

## Bước 2 — Tạo file `.env`

```powershell
copy .env.example .env
```

Mở `.env` và điền:

```ini
EXNESS_LOGIN=12345678            # login tài khoản DEMO
EXNESS_PASSWORD=your_password
EXNESS_SERVER=Exness-MT5Trial8   # đúng y hệt tên server trong MT5
```

`.env` đã nằm trong `.gitignore` — sẽ không bị commit.

---

## Bước 3 — Chạy preflight (không đặt lệnh nào)

```powershell
uv run python scripts/preflight_demo.py --config config/config_exness_demo.json
```

Script này **chỉ đọc**, không đặt/sửa/hủy bất kỳ lệnh nào. Kết quả mong đợi:

```
OK    Config loads and passes validation
OK    Credentials present (login=..., server=Exness-MT5Trial8)
OK    Connected to MT5 terminal
OK    Account type: DEMO  <-- no real money at risk
OK    Balance 10000.00 USD | Equity 10000.00 | Free margin 10000.00
OK    Leverage 1:200 | Trading allowed: True
OK    Symbol 'BTCUSD' available and visible
OK    Live price 95432.10 (bid ... / ask ..., spread ...)
OK    Volume constraints: min=0.01 max=200.0 step=0.01 contract_size=1.0

      Sizing preview: balance 10000.00 / 6 grids / price 95432.10 = 0.017466 -> snapped 0.01
OK    Order size 0.01 lots is valid (~954.32 USD notional per grid level)
WARN  Live price 95432.10 is OUTSIDE range [68000, 72000], but dynamic_grid is on
      so the grid will auto-recenter at startup.
OK    Stop-loss armed (type=trailing, trail=0.02, threshold=0)
OK    No pre-existing positions or orders on BTCUSD — clean start

=== 0 failure(s), 1 warning(s) ===
Preflight passed. Safe to start the bot.
```

### Các lỗi thường gặp

| Thông báo | Nguyên nhân & cách xử lý |
|---|---|
| `MT5 initialize failed` | Terminal chưa mở, hoặc sai login/password/server. Kiểm tra tên server viết đúng từng ký tự |
| `Account type: REAL` | **Dừng lại.** Bạn đang trỏ vào tài khoản thật. Đổi `.env` sang tài khoản demo |
| `Trading is disabled` | Chưa bật nút **Algo Trading** trong MT5 |
| `Symbol 'BTCUSD' not found` | Sai tên symbol. Script sẽ in danh sách tên gần đúng — copy tên đó vào `pair.symbol` |
| `Symbol not in Market Watch` | Thêm symbol vào Market Watch (Bước 1.5) |
| `No live tick` | Thị trường đang đóng cửa. Crypto chạy 24/7 nên hiếm gặp; Forex/Vàng thì nghỉ cuối tuần |
| `Order size ... below the broker minimum` | Số dư quá nhỏ so với `num_grids`. Giảm `num_grids` hoặc nạp thêm tiền ảo vào demo |

**Chỉ chạy tiếp khi `0 failure(s)`.**

---

## Bước 4 — Lần chạy đầu (smoke test, ~20–30 phút)

```powershell
uv run grid_trading_bot run --config config/config_exness_demo.json
```

### Cần thấy gì trong 60 giây đầu

Theo đúng thứ tự:

```
Starting Grid Trading Bot in live mode with strategy: simple_grid
Enabling Short Selling/Margin mode for Exness
Connected to Exness via MT5 Server: ...
TrailingStopManager initialized — ... SL: enabled=True, type=trailing ...   ← xác nhận SL đã armed
Fetched balances - Quote: USD: 10000.0, Base: BTC: 0.0
Syncing open orders from exchange...
Successfully synced 0 open orders from exchange.
Post-sync crypto balance: 0.0
Starting MT5 polling for BTCUSD
Price ... is outside grid range [...] at startup. Dynamic grid is enabled —
    auto-resetting grid to center on current price.
Grids and levels initialized. Central price: ...
Performing initial crypto purchase: 0.0x at price ...
Initial crypto purchase completed.                        ← LỆNH THẬT ĐẦU TIÊN
Placing initial buy limit order at grid level ...
Placing initial sell limit order at grid level ...
```

Dòng **`Initial crypto purchase completed`** là lệnh thật đầu tiên. Nếu thay vào đó bạn thấy `Error while performing initial purchase` thì dừng lại và gửi tôi log.

### Đối chiếu ngay với MT5

Mở tab **Trade** trong terminal MT5. Phải thấy:

- **1 vị thế** BTCUSD (lệnh mua khởi điểm, ~50% vốn)
- **Vài lệnh chờ** limit — mua ở dưới giá, bán ở trên giá

Số lệnh chờ khớp với số tầng lưới nằm về mỗi phía của giá hiện tại. Với `num_grids: 6`, thường là 2–3 lệnh mua + 2–3 lệnh bán.

> Nếu MT5 trống trơn trong khi log báo đã đặt lệnh → sai symbol hoặc Algo Trading chưa bật.

### Lệnh gõ được trong lúc chạy

Config demo để `console_dashboard.enabled: false`, nên bạn gõ được lệnh trực tiếp:

```
Enter command (quit, orders, balance, stop, restart, pause):
```

| Lệnh | Tác dụng |
|---|---|
| `orders` | Liệt kê lệnh bot đang theo dõi |
| `balance` | Số dư fiat/crypto kèm phần đang bị giữ (reserved) |
| `pause` | Tạm dừng đặt lệnh mới |
| `stop` | Dừng bot **(không hủy lệnh trên sàn)** |
| `restart` | Dừng rồi khởi động lại |
| `quit` | Thoát |

> **Đánh đổi:** bật `console_dashboard` sẽ có giao diện Rich đẹp hơn nhưng **mất toàn bộ lệnh gõ** — chỉ còn Ctrl+C. Lần chạy đầu nên để tắt.

---

## Bước 5 — Theo dõi

### 5.1. Đọc log

```powershell
# Xem log mới nhất
uv run python scripts/read_debug_log.py --lines 200

# Theo dõi trực tiếp
Get-Content logs\*.log -Wait -Tail 30
```

File log nằm ở `logs/bot_BTC_USD_LIVE_strategySIMPLE_GRID_...<timestamp>.log` — mỗi lần chạy một file mới.

### 5.2. Dấu hiệu bot đang chạy đúng

Chu kỳ lưới hoàn chỉnh trông như thế này trong log:

```
Simulated/real fill for BUY order at price 94800
Buy order completed at grid level 94800. Transitioning to READY_TO_SELL.
Paired buy grid level 94800 with sell grid level 95200.
Placing sell limit order at grid level 95200 ...
   ... (giá tăng) ...
Sell order completed at grid level 95200. Transitioning to READY_TO_BUY.
Placing buy limit order at grid level 94800 ...
```

**Mua thấp → bán cao hơn một tầng → đặt lại lệnh mua ở tầng cũ.** Đó là một vòng ăn chênh lệch. Mỗi vòng như vậy là một lần chốt lời nhỏ.

### 5.3. Những dòng cần chú ý

| Log | Ý nghĩa | Có phải vấn đề? |
|---|---|---|
| `Could not handle Order completion - No grid level found` cho lệnh MARKET | Lệnh mua khởi điểm không thuộc tầng lưới nào | ❌ Bình thường, chỉ là mức log đặt hơi cao |
| `Skipping grid level ... Above/Below current price` | Không đặt lệnh mua trên giá hiện tại | ❌ Bình thường |
| `Trailing Up: Shifting grids by N steps` | Giá phá đỉnh, lưới trượt lên | ❌ Đúng thiết kế |
| `⚠️ RAPID FILL detected` | Nhiều lệnh cùng chiều khớp liên tiếp — giá đang chạy mạnh | ⚠️ Theo dõi thêm |
| `🛑 OVER-EXPOSED LONG` | Tỷ trọng crypto vượt 70%, tạm ngưng mua | ⚠️ Cơ chế phòng vệ đang hoạt động |
| `Insufficient balance ... far below the required cost` | Hết tiền để đặt thêm lệnh mua | ⚠️ Giảm `num_grids` hoặc nạp thêm demo |
| `MT5 Order Failed: ...` | Sàn từ chối lệnh | ✅ **Cần xử lý** — xem bảng dưới |
| `computed volume ... below the broker minimum` | Khối lượng tính ra quá nhỏ | ✅ **Cần xử lý** — giảm `num_grids` |
| `Failed to sync state from exchange` | Đồng bộ lúc khởi động lỗi | ✅ **Cần xử lý** — gửi tôi log |

### 5.4. Kiểm tra định kỳ (mỗi 30–60 phút)

Gõ `balance` rồi đối chiếu với tab **Trade** trong MT5:

- Số vị thế trong MT5 có khớp với hiểu biết của bot không?
- `reserved_fiat` / `reserved_crypto` có tăng vô hạn không? (nếu tăng mãi mà không giảm là dấu hiệu rò rỉ — hãy báo tôi)
- Equity trong MT5 so với lúc bắt đầu

---

## Bước 6 — Dừng bot và dọn dẹp

```
Enter command: stop
```
rồi
```
Enter command: quit
```

**Sau đó bắt buộc dọn thủ công trong MT5** — bot không tự làm:

1. Tab **Trade** → chuột phải từng **lệnh chờ** → `Delete`
2. Chuột phải từng **vị thế đang mở** → `Close Position`

Nếu bỏ qua bước này, lần chạy sau bot sẽ khởi động với vị thế cũ còn treo — mà như đã nói ở đầu, những vị thế đó chưa được gắn vào chu kỳ lưới.

---

## Bước 7 — Đánh giá kết quả

Sau khi dừng, bot in ra bảng Performance Summary. Đọc theo thứ tự ưu tiên:

| Chỉ số | Ý nghĩa |
|---|---|
| **ROI** | Lãi/lỗ tổng, tính trên chuỗi giá trị tài khoản — **đáng tin nhất** |
| **Buy and Hold Return %** | Nếu chỉ mua và giữ thì được bao nhiêu. **Grid chỉ đáng dùng khi thắng được con số này**, hoặc thua ít hơn nhưng drawdown thấp hơn rõ rệt |
| **Max Drawdown** | Sụt giảm sâu nhất — đây mới là con số quyết định bạn có chịu nổi chiến lược không |
| **Number of Buy / Sell Trades** | Buy và Sell nên xấp xỉ nhau. Lệch nhiều = lưới đang gom hàng một chiều |
| **Grid Trading Gains** | Lãi từ giao dịch, đã tính cả giá trị hàng còn tồn |
| **Total Fees** | Trên demo Exness thường bằng 0, nhưng spread thì vẫn có thật |

> **Với phiên demo vài giờ, ROI gần như vô nghĩa** — mẫu quá nhỏ. Cái cần xác nhận ở giai đoạn này là **cơ chế chạy đúng**: lệnh vào đúng giá, ghép cặp đúng, chu kỳ đóng trọn vẹn, số dư khớp với MT5.

---

## Bước 8 — Lần chạy thứ hai (theo dõi dài, có dashboard)

Khi lần 1 đã sạch, bật giao diện Rich để quan sát lâu hơn:

```jsonc
// config/config_exness_demo.json
"console_dashboard": { "enabled": true, "refresh_interval": 5 }
```

Dashboard gồm 5 khung: **Account Health** (số dư, PnL) · **Grid Status** (giá, biên, số lệnh đang mở) · **Dynamic Strategy** (hệ số biến động) · **Net Positions** (vị thế ròng, giá vào trung bình) · **Active Orders** (8 lệnh gần nhất).

Nhớ rằng khi bật dashboard thì **Ctrl+C là cách duy nhất để dừng**.

Hoặc dùng Web Dashboard, xem được từ điện thoại trong cùng mạng LAN:

```powershell
uv run grid_trading_bot run --config config/config_exness_demo.json --web --port 8000
```
Mở <http://127.0.0.1:8000>.

---

## Điều chỉnh config sau lần chạy đầu

| Hiện tượng | Chỉnh gì |
|---|---|
| Lệnh khớp quá thưa, cả buổi không có vòng nào | Giảm `range_width_percent` (0.02 → 0.01) để lưới dày hơn |
| Lệnh khớp quá dày, phí/spread ăn hết lãi | Tăng `range_width_percent`, hoặc giảm `num_grids` |
| Hết tiền giữa chừng | Giảm `num_grids`, hoặc nạp thêm tiền ảo |
| Giá chạy khỏi lưới liên tục | `dynamic_grid.mode` đang là `trailing_up` — chỉ trượt lên. Đổi sang `reset` nếu muốn bám cả hai chiều |
| Muốn vào lệnh khôn hơn | Bật `entry_settings` với `relative_limit` (chờ hồi 1%) hoặc `rsi_oversold` |
| Muốn size theo biến động | Đổi `position_sizing.type` sang `dynamic_volatility` |

Sau mỗi lần sửa config, **chạy lại preflight** trước khi khởi động.

---

## ✅ Checklist trước khi nghĩ đến tài khoản thật

Đây là bước rất khác về mức độ rủi ro. Chỉ cân nhắc khi **tất cả** đều đúng:

- [ ] Demo chạy liên tục nhiều ngày không có lỗi `MT5 Order Failed` nào chưa lý giải được
- [ ] Số dư bot theo dõi luôn khớp với MT5 sau mỗi lần kiểm tra
- [ ] `reserved_fiat` / `reserved_crypto` có tăng có giảm, không tăng một chiều
- [ ] Đã chứng kiến trailing stop-loss kích hoạt thật ít nhất một lần
- [ ] Đã chứng kiến trailing grid trượt lên và các tầng ở giữa vẫn giữ nguyên vị thế
- [ ] ROI vượt Buy & Hold trên một giai đoạn đủ dài, **hoặc** drawdown thấp hơn đáng kể
- [ ] Đã dừng và khởi động lại bot nhiều lần mà không để lại lệnh mồ côi
- [ ] Đã đọc [CODEBASE_AUDIT.md](CODEBASE_AUDIT.md) §0.3 và chấp nhận các hạn chế còn lại
- [ ] Bắt đầu bằng số vốn mà bạn mất hoàn toàn cũng không sao

> Hạn chế còn lại đáng lưu ý nhất khi lên tài khoản thật: **vị thế có sẵn chưa vào chu kỳ lưới**, và **`_on_order_cancelled` chưa đặt lại lệnh** khi sàn hủy ngoài ý muốn.

---

## Tra cứu nhanh

```powershell
# Preflight (chỉ đọc, an toàn tuyệt đối)
uv run python scripts/preflight_demo.py --config config/config_exness_demo.json

# Chạy demo
uv run grid_trading_bot run --config config/config_exness_demo.json

# Kèm web dashboard
uv run grid_trading_bot run --config config/config_exness_demo.json --web --port 8000

# Xem log
uv run python scripts/read_debug_log.py --lines 200
Get-Content logs\*.log -Wait -Tail 30

# Backtest lại trước khi đổi tham số
uv run grid_trading_bot run --config config/config_backtest.json --no-plot

# Kiểm tra sức khỏe mã nguồn
uv run python -m pytest -q
uv run ruff check .
```
