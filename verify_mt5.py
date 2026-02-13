import sys
import os
import asyncio
from dotenv import load_dotenv

# Add src to path
sys.path.append(os.path.join(os.getcwd(), "src"))

from grid_trading_bot.config.config_manager import ConfigManager
from grid_trading_bot.core.services.live_exchange_service import LiveExchangeService

# Load env manually to be sure
load_dotenv()

async def verify():
    print("--- Verifying Exness (MT5) Connection ---")
    
    # Check simple env vars first
    login = os.getenv("EXNESS_LOGIN")
    server = os.getenv("EXNESS_SERVER")
    password = os.getenv("EXNESS_PASSWORD")
    
    print(f"Checking credentials in environment...")
    if not login or str(login).startswith("Your"):
        print(f"❌ Error: EXNESS_LOGIN seems to be a placeholder: '{login}'")
        print("Please update .env with your actual Exness Account Number.")
        return
    
    if not password or str(password).startswith("Your"):
        print(f"❌ Error: EXNESS_PASSWORD seems to be a placeholder.")
        print("Please update .env with your actual Trading Password.")
        return

    print(f"Login: {login}")
    print(f"Server: {server}")
    print("Password: [HIDDEN]")
    
    print("\nInitializing Service...")
    
    # Mock validator to avoid full config loading issues if config.json is slightly off
    class MockValidator:
        def validate(self, config): pass
        
    config_manager = ConfigManager("base_config_path_ignored", MockValidator())
    # Mocking get_exchange_name to return exness (or rely on config.json if we point to it)
    # Let's just point to real config
    config_manager = ConfigManager("config/config.json", MockValidator())
    
    try:
        service = LiveExchangeService(config_manager, is_paper_trading_activated=False)
        print("✅ Service Initialized.")
        
        print("Attempting to connect to MT5 Terminal...")
        status = await service.get_exchange_status()
        
        if status.get("status") == "ok":
            print("✅ Connection Successful!")
            print(f"Terminal Info: {status.get('info')}")
            
            # Try getting balance
            balance = await service.get_balance()
            print("\nAccount Balance:")
            print(balance.get("free"))
        else:
            print("❌ Connection Failed.")
            print(f"Status: {status}")
            
        await service.close_connection()
        
    except Exception as e:
        print(f"❌ Exception during verification: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(verify())
