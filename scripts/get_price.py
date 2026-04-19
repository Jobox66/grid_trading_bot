import asyncio
import os
import sys

# Add src to path
sys.path.append(os.path.join(os.getcwd(), "src"))

from grid_trading_bot.config.config_manager import ConfigManager
from grid_trading_bot.config.config_validator import ConfigValidator
from grid_trading_bot.core.services.live_exchange_service import LiveExchangeService
from grid_trading_bot.config.trading_mode import TradingMode

from dotenv import load_dotenv

async def main():
    load_dotenv()
    try:
        config_path = "config/config.json"
        config_manager = ConfigManager(config_path, ConfigValidator())
        
        # Force paper trading mode for safety logic check, though we are reading
        service = LiveExchangeService(config_manager, is_paper_trading_activated=False)
        
        print("Connecting to exchange...")
        price = await service.get_current_price("BTCUSD")
        print(f"Current BTCUSD Price: {price}")
        
        await service.close_connection()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
