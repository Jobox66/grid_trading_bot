import sys
import os

def load_env_simple(filepath):
    """Simple .env parser to avoid checking dotenv dependency issues"""
    env_vars = {}
    try:
        with open(filepath, 'r') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if '=' in line:
                    key, value = line.split('=', 1)
                    env_vars[key.strip()] = value.strip()
    except Exception as e:
        print(f"Error reading .env: {e}")
    return env_vars

try:
    print("Importing MetaTrader5...")
    import MetaTrader5 as mt5
    
    print("Reading .env...")
    env = load_env_simple(".env")
    
    login = env.get("EXNESS_LOGIN")
    password = env.get("EXNESS_PASSWORD")
    server = env.get("EXNESS_SERVER")
    
    if not login or "Your" in login:
        print("[ERROR] Login is a placeholder or missing. Please update .env")
        sys.exit(1)
        
    try:
        login_int = int(login)
    except ValueError:
        print(f"[ERROR] Login must be a number, got: {login}")
        sys.exit(1)

    print(f"Attempting to initialize MT5 with:")
    print(f"Login: {login_int}")
    print(f"Server: {server}")
    print("Password: [HIDDEN]")
    
    if not mt5.initialize(login=login_int, password=password, server=server):
        print(f"[ERROR] initialize() failed, error code = {mt5.last_error()}")
        mt5.shutdown()
    else:
        print(f"[SUCCESS] MT5 Initialized Successfully!")
        print(f"Terminal Info: {mt5.terminal_info()}")
        
        # Check account info
        account_info = mt5.account_info()
        if account_info:
             print(f"[SUCCESS] Account Info Retrieved: Balance={account_info.balance} {account_info.currency}")
        else:
             print("[ERROR] Failed to retrieve account info.")
             
        mt5.shutdown()
        
except Exception as e:
    print(f"An error occurred: {e}")
