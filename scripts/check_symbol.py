import asyncio
import os
import sys
from dotenv import load_dotenv

# Add src to path
sys.path.append(os.path.join(os.getcwd(), "src"))

try:
    import MetaTrader5 as mt5
except ImportError:
    print("MetaTrader5 not installed")
    sys.exit(1)

from grid_trading_bot.config.config_manager import ConfigManager
from grid_trading_bot.config.config_validator import ConfigValidator

async def main():
    load_dotenv()
    
    # Initialize MT5 (simplified, assuming credentials in .env or existing connection)
    # If bot is running, MT5 might be busy? No, MT5 allows multiple connections or finding existing instance.
    if not mt5.initialize():
        print(f"MT5 Init failed: {mt5.last_error()}")
        # building path manually to avoid ConfigManager complexity if possible, 
        # but let's try to reuse logic if needed. 
        # Actually ConfigManager needs file.
        # Let's just rely on auto-finding terminal or .env
        env_login = os.getenv("MT5_LOGIN")
        env_password = os.getenv("MT5_PASSWORD")
        env_server = os.getenv("MT5_SERVER")
        
        if env_login and env_password and env_server:
             if not mt5.initialize(login=int(env_login), password=env_password, server=env_server):
                 print(f"MT5 Init with creds failed: {mt5.last_error()}")
                 return
        else:
            return

    print(f"Connected to MT5: {mt5.terminal_info().name}")
    
    # Search for BTC symbols
    symbols = mt5.symbols_get(group="*BTC*")
    if symbols:
        print(f"Found {len(symbols)} symbols matching *BTC*:")
        for s in symbols:
            print(f"- Symbol: {s.name}, Visible: {s.visible}, Path: {s.path}")
            
            # Check specifically BTCUSD (exact match)
            if s.name == "BTCUSD":
                print(f"  -> BTCUSD Details: Bid={s.bid}, Ask={s.ask}, Last={s.last}")
    else:
        print("No symbols found matching *BTC*")

    # Check for Quote USD
    symbols_usd = mt5.symbols_get(group="*USD*")
    count = 0
    if symbols_usd:
        for s in symbols_usd:
             if "BTC" in s.name:
                 count += 1
                 # Printed above likely
    
    mt5.shutdown()

if __name__ == "__main__":
    asyncio.run(main())
