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
tick = mt5.symbol_info_tick(symbol)

if tick:
    print(f"\nTime (MT5 Server): {tick.time}")
    print(f"Symbol: {symbol}")
    print(f"Bid:  {tick.bid}")
    print(f"Ask:  {tick.ask}")
    print(f"Last: {tick.last}")
else:
    print(f"Failed to get tick for {symbol}")

mt5.shutdown()
