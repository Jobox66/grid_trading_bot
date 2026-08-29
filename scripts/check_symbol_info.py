import sys

import MetaTrader5 as mt5


def load_env_simple(filepath):
    env_vars = {}
    try:
        with open(filepath) as f:
            for line in f:
                if "=" in line and not line.strip().startswith("#"):
                    key, value = line.split("=", 1)
                    env_vars[key.strip()] = value.strip()
    except:
        pass
    return env_vars


print("Connecting to MT5...")
env = load_env_simple(".env")
login = int(env.get("EXNESS_LOGIN"))
password = env.get("EXNESS_PASSWORD")
server = env.get("EXNESS_SERVER")

if not mt5.initialize(login=login, password=password, server=server):
    print("Initialize failed")
    sys.exit()

symbol = "BTCUSD"
selected = mt5.symbol_select(symbol, True)
if not selected:
    print(f"Failed to select {symbol}")
    sys.exit()

info = mt5.symbol_info(symbol)

if info:
    print(f"\nSymbol: {symbol}")
    print(f"Volume Min: {info.volume_min}")
    print(f"Volume Max: {info.volume_max}")
    print(f"Volume Step: {info.volume_step}")
    print(f"Digits: {info.digits}")
    print(f"Trade Mode: {info.trade_mode}")
else:
    print(f"Failed to get info for {symbol}")

mt5.shutdown()
