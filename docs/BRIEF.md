# 💡 BRIEF: Safe & Optimal Grid Strategy

**Ngày tạo:** 2026-02-15
**Mục tiêu:** Tối ưu hóa điểm vào lệnh (an toàn) và tối đa hóa lợi nhuận trend (optimal).

---

## 1. VẤN ĐỀ CẦN GIẢI QUYẾT
1.  **Rủi ro Entry:** Bot hiện tại mua ngay lập tức (Market Buy) bất chấp giá cao/thấp.
2.  **Giới hạn Lợi nhuận:** Grid range cố định (max 72.000) khiến bot bán non khi giá tăng mạnh (uptrend).

## 2. GIẢI PHÁP ĐỀ XUẤT (Safe & Optimal)

### ✅ Safe Entry: "Relative Limit Start"
Bot sẽ tự động tính điểm vào lệnh dựa trên **giá thị trường lúc khởi động**.
*   **Cơ chế:** Khi bot start, nó lấy `Current_Price`.
*   **Công thức:** `Entry_Price = Current_Price - offset%` (VD: Giá 70k, offset 1% → Mua tại 69.3k).
*   **Lợi ích:** Linh hoạt theo thị trường, không cần sửa config thủ công mỗi lần chạy.

### 🚀 Optimal Exit: "Trailing Grid"
Thay vì range cứng, grid sẽ **tự động trượt lên** khi giá tăng.
*   **Cơ chế:** Khi `Price > Top_Range`, hủy grid cũ, tạo grid mới cao hơn (giữ nguyên độ rộng).
*   **Lợi ích:** Không bao giờ "thoát goods" quá sớm, ăn trọn sóng tăng.

---

## 3. TÍNH NĂNG CHI TIẾT

### 🚀 MVP (Triển khai ngay):
1.  **Config Entry:** Thêm `entry_settings` vào `config.json`.
    *   `mode`: `"price_below"`
    *   `price`: `69000` (Ví dụ)
2.  **Logic Trailing:** Cải tiến `_handle_dynamic_grid_reset`.
    *   Nếu `current_price > top`: Shift grid lên (`new_bottom = old_bottom + shift`).
    *   Không reset khi giá giảm (để gồng lỗ/DCA theo grid cũ - an toàn hơn reset xuống).

### 🎁 Phase 2 (Nâng cao - Làm sau):
1.  **RSI Filter:** Chỉ vào lệnh khi RSI < 30 (bắt đáy).
2.  **Stop Loss lướt:** Dời Stoploss theo profit.

---

## 4. CẤU TRÚC CONFIG DỰ KIẾN
```json
"entry_settings": {
  "enabled": true,
  "mode": "relative_limit", 
  "price_offset_percent": 1.0 // Mua thấp hơn giá hiện tại 1%
},
"dynamic_grid": {
  "enabled": true,
  "mode": "trailing_up"   // Grid chỉ trượt lên, không trượt xuống
}
```

## 5. BƯỚC TIẾP THEO
→ Chạy `/plan` để thiết kế luồng code chi tiết cho tính năng này.
