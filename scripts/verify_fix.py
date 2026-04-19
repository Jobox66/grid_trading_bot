
import sys
import os
from pathlib import Path

# Add src to sys.path
src_path = Path("src").absolute()
sys.path.insert(0, str(src_path))

try:
    from grid_trading_bot.core.order_handling.order_book import OrderBook
    
    print(f"OrderBook imported from: {sys.modules['grid_trading_bot.core.order_handling.order_book'].__file__}")
    
    ob = OrderBook()
    if hasattr(ob, "get_open_buy_orders"):
        print("✅ SUCCESS: OrderBook.get_open_buy_orders exists.")
    else:
        print("❌ FAILURE: OrderBook.get_open_buy_orders MISSING.")
        print(f"Available attributes: {dir(ob)}")

    if hasattr(ob, "get_open_sell_orders"):
        print("✅ SUCCESS: OrderBook.get_open_sell_orders exists.")
    else:
        print("❌ FAILURE: OrderBook.get_open_sell_orders MISSING.")

except ImportError as e:
    print(f"❌ ImportError: {e}")
except Exception as e:
    print(f"❌ Unexpected error: {e}")
