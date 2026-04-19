import json
import os
import sys
import MetaTrader5 as mt5
from dotenv import load_dotenv

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

def check_mt5_data():
    load_dotenv()
    try:
        # Load config directly to avoid ConfigManager dependencies
        with open("config/config.json", "r") as f:
            config = json.load(f)
            
        creds = {
            "login": int(os.getenv("EXNESS_LOGIN", 0)),
            "password": os.getenv("EXNESS_PASSWORD"),
            "server": os.getenv("EXNESS_SERVER"),
        }
        
        # Initialize MT5
        if not mt5.initialize(
            login=creds["login"],
            password=creds["password"],
            server=creds["server"]
        ):
            print(f"MT5 Init failed: {mt5.last_error()}")
            return

        print(f"Connected to {creds['server']}")

        print("-" * 30)
        print("MT5 CONSTANTS DEBUG:")
        print(f"ORDER_TYPE_BUY (Market): {mt5.ORDER_TYPE_BUY}")
        print(f"ORDER_TYPE_SELL (Market): {mt5.ORDER_TYPE_SELL}")
        print(f"ORDER_TYPE_BUY_LIMIT: {mt5.ORDER_TYPE_BUY_LIMIT}")
        print(f"ORDER_TYPE_SELL_LIMIT: {mt5.ORDER_TYPE_SELL_LIMIT}")
        print(f"POSITION_TYPE_BUY: {mt5.POSITION_TYPE_BUY}")
        print(f"POSITION_TYPE_SELL: {mt5.POSITION_TYPE_SELL}")
        print("-" * 30)
        
        # Check Symbol
        symbol = "BTCUSD"
        symbol_info = mt5.symbol_info(symbol)
        if not symbol_info:
            print(f"Symbol {symbol} not found. Trying with suffixes...")
            # Try to find symbol in all symbols?
            symbols = mt5.symbols_get()
            btc_symbols = [s.name for s in symbols if "BTC" in s.name and "USD" in s.name]
            print(f"Available BTC pairs: {btc_symbols}")
            symbol = btc_symbols[0] if btc_symbols else symbol
        
        print(f"Using Symbol: {symbol}")
        
        # Check Positions (Active trades)
        positions = mt5.positions_get(symbol=symbol)
        if positions is None:
            print(f"Positions Error: {mt5.last_error()}")
        elif len(positions) == 0:
            print("No active positions (open trades).")
        else:
            print(f"Found {len(positions)} active positions:")
            for pos in positions:
                type_str = "BUY" if pos.type == mt5.POSITION_TYPE_BUY else "SELL"
                print(f" - [{pos.ticket}] {type_str} (Type: {pos.type}) Vol: {pos.volume} @ {pos.price_open}")

        # Check Orders (Pending limit/stop)
        orders = mt5.orders_get(symbol=symbol)
        if orders is None:
            print(f"Orders Error: {mt5.last_error()}")
        elif len(orders) == 0:
            print("No pending orders.")
        else:
            print(f"Found {len(orders)} pending orders:")
            for order in orders:
                type_map = {
                    mt5.ORDER_TYPE_BUY_LIMIT: "BUY LIMIT",
                    mt5.ORDER_TYPE_SELL_LIMIT: "SELL LIMIT",
                    mt5.ORDER_TYPE_BUY_STOP: "BUY STOP",
                    mt5.ORDER_TYPE_SELL_STOP: "SELL STOP"
                }
                type_str = type_map.get(order.type, str(order.type))
                print(f" - [{order.ticket}] {type_str} {order.volume_initial} @ {order.price_open}")
                
        mt5.shutdown()
        
    except Exception as e:
        print(f"Script Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    check_mt5_data()
