import asyncio
import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from grid_trading_bot.core.bot_management.notification.notification_content import NotificationType as GlobalNotificationType

if TYPE_CHECKING:
    from grid_trading_bot.core.order_handling.balance_tracker import BalanceTracker
    from grid_trading_bot.core.grid_management.grid_manager import GridManager
    from grid_trading_bot.core.order_handling.order_manager import OrderManager


class MonitoringService:
    """
    Service for monitoring bot health, displaying a console dashboard,
    and generating periodic reports.
    """

    def __init__(
        self,
        balance_tracker: "BalanceTracker",
        grid_manager: "GridManager",
        order_manager: "OrderManager",
        config_manager: Any,
        notification_handler: Any,
    ):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.balance_tracker = balance_tracker
        self.grid_manager = grid_manager
        self.order_manager = order_manager
        self.config_manager = config_manager
        self.notification_handler = notification_handler
        
        self.console = Console(force_terminal=True)
        self.is_running = False
        
        # Configuration
        cfg = getattr(self.config_manager, "config", {})
        monitoring_config = cfg.get("monitoring", {}) if isinstance(cfg, dict) else {}
        self.dashboard_enabled = monitoring_config.get("console_dashboard", {}).get("enabled", True)
        self.refresh_interval = monitoring_config.get("console_dashboard", {}).get("refresh_interval", 5)
        
        self.notification_enabled = monitoring_config.get("notifications", {}).get("enabled", True)
        self.notification_interval_minutes = monitoring_config.get("notifications", {}).get("health_report_interval_minutes", 60)

    def start(self):
        """Starts the live monitoring dashboard and notification loop if enabled."""
        self.is_running = True
        
        if self.dashboard_enabled:
            self.logger.info("Starting Console Dashboard...")
            asyncio.create_task(self._run_dashboard_loop())
            
        if self.notification_enabled:
            self.logger.info(f"Starting Scheduled Health Reports (Interval: {self.notification_interval_minutes}m)...")
            asyncio.create_task(self._run_notification_loop())

    def stop(self):
        """Stops the monitoring service."""
        self.is_running = False

    async def _run_dashboard_loop(self):
        """Async loop to update the dashboard."""
        try:
            # layout = self._generate_layout()
            with Live(self._generate_layout(), refresh_per_second=4, screen=False, console=self.console) as live:
                while self.is_running:
                    live.update(self._generate_layout())
                    await asyncio.sleep(self.refresh_interval)
        except Exception as e:
            self.logger.error(f"Dashboard error: {e}", exc_info=True)
            self.console.print(f"[bold red]Dashboard crashed: {e}[/bold red]")

    def _generate_layout(self) -> Layout:
        """Generates the Rich layout for the dashboard."""
        try:
            layout = Layout()
            layout.split_column(
                Layout(name="header", size=3),
                Layout(name="main", ratio=1),
                Layout(name="footer", size=3),
            )
            
            layout["header"].update(self._make_header())
            
            layout["main"].split_column(
                Layout(name="top_row", size=10), # Fixed height for health/status
                Layout(name="middle_row", size=12), # Adjusted height for Positions table (Header + Row + Borders)
                Layout(name="bottom_row", ratio=1), # Remaining for orders
            )
            
            layout["main"]["top_row"].split_row(
                Layout(name="account", ratio=1),
                Layout(name="grid", ratio=1),
                Layout(name="dynamic", ratio=1),
            )
            
            layout["main"]["middle_row"].update(Panel(self._make_positions_table(), title="💼 Net Positions"))
            layout["main"]["bottom_row"].update(Panel(self._make_orders_table(), title="📋 Active Orders"))
            
            layout["main"]["top_row"]["account"].update(Panel(self._make_account_table(), title="💰 Account Health"))
            layout["main"]["top_row"]["grid"].update(Panel(self._make_grid_table(), title="📊 Grid Status"))
            layout["main"]["top_row"]["dynamic"].update(Panel(self._make_dynamic_table(), title="🌪️ Dynamic Strategy"))
            
            layout["footer"].update(self._make_footer())
            
            return layout
        except Exception as e:
            self.logger.error(f"Layout generation error: {e}", exc_info=True)
            return Layout(Panel(Text(f"Layout Error: {e}", style="red")))

    async def _run_notification_loop(self):
        """Async loop to send scheduled health reports."""
        while self.is_running:
            try:
                # Wait for interval
                await asyncio.sleep(self.notification_interval_minutes * 60)
                
                if not self.is_running:
                    break
                    
                report = self.generate_health_report()
                
                await self.notification_handler.async_send_notification(
                    GlobalNotificationType.HEALTH_CHECK_ALERT,
                    alert_details=report
                )
                
            except Exception as e:
                self.logger.error(f"Notification loop error: {e}", exc_info=True)

    def _make_header(self) -> Panel:
        title = Text("🤖 Antigravity Grid Bot - Live Monitor", style="bold green", justify="center")
        return Panel(title)

    def _make_footer(self) -> Panel:
        text = Text(f"Last Update: {datetime.now().strftime('%H:%M:%S')} | Press Ctrl+C to Stop", style="dim", justify="center")
        return Panel(text)

    def _make_account_table(self) -> Table:
        table = Table.grid(padding=1)
        table.add_column(style="green")
        table.add_column(style="white")
        
        current_price = self.grid_manager.current_price or 0
        initial_balance = self.config_manager.get_initial_balance()
        current_balance = self.balance_tracker.get_total_balance_value(current_price)
        
        pnl = current_balance - initial_balance
        pnl_percent = (pnl / initial_balance) * 100 if initial_balance > 0 else 0
        pnl_color = "green" if pnl >= 0 else "red"
        
        table.add_row("Total Balance:", f"${current_balance:,.2f}")
        table.add_row("Initial Balance:", f"${initial_balance:,.2f}")
        table.add_row("P&L:", Text(f"${pnl:+.2f} ({pnl_percent:+.2f}%)", style=pnl_color))
        
        kv_balance = self.balance_tracker.get_balance_breakdown()
        table.add_row("Fiat:", f"${kv_balance.get('fiat',0):,.2f}")
        table.add_row("Crypto:", f"{kv_balance.get('crypto',0):.4f}")
        
        return table

    def _make_positions_table(self) -> Table:
        """Creates a table summarizing the net position (inventory)."""
        table = Table(show_header=True, header_style="bold cyan", expand=True)
        table.add_column("Symbol")
        table.add_column("Side", justify="center")
        table.add_column("Size", justify="right")
        table.add_column("Avg Entry", justify="right")
        table.add_column("Mark Price", justify="right")
        table.add_column("Margin (Value)", justify="right")
        table.add_column("P&L", justify="right")
        
        try:
            current_price = self.grid_manager.current_price or 0
            crypto_balance = self.balance_tracker.crypto_balance
            base_currency = self.balance_tracker.base_currency
            
            # If insignificant balance, show empty
            if abs(crypto_balance) < 0.00001:
                table.add_row("-", "-", "-", "-", "-", "-", "-")
                return table

            # Calculate Weighted Average Entry Price for LONG positions
            # In Grid, Longs are held as Open Sell Orders
            weighted_sum = 0
            total_amount = 0
            
            sell_orders = self.order_manager.order_book.get_open_sell_orders()
            # Also consider just the crypto held that MIGHT not have an order yet? 
            # For accurate P&L, we prefer using the Grid Levels paired buy price strategy
            
            for order in sell_orders:
                grid_level = self.order_manager.order_book.get_grid_level_for_order(order)
                amount = order.amount
                
                entry_price = 0
                if grid_level and grid_level.paired_buy_level:
                    entry_price = grid_level.paired_buy_level.price
                elif order.price:
                    # Fallback for orders without paired level (e.g. initial sell)
                    # If it's a sell, we presumably bought it ??? 
                    # Actually if it's an initial SELL to rebalance, entry is unknown or it's short.
                    # Let's use current order price as proxy or 0? 
                    entry_price = order.price 
                
                if entry_price > 0:
                    weighted_sum += entry_price * amount
                    total_amount += amount
            
            # If we hold crypto but no sell orders (rare in grid but possible), 
            # we can't easily guess entry without history.
            avg_entry = weighted_sum / total_amount if total_amount > 0 else 0
            
            # Calculate P&L
            # Value = Size * Price
            # Cost = Size * AvgEntry
            # P&L = Value - Cost
            
            # Handle Short (Negative Balance) visualization if needed
            side_str = "LONG" if crypto_balance > 0 else "SHORT"
            side_style = "green" if crypto_balance > 0 else "red"
            
            # Override Avg Entry if 0 (fallback to market if we can't trace)
            entry_display = f"{avg_entry:,.2f}" if avg_entry > 0 else "N/A"
            
            market_val = crypto_balance * current_price
            
            pnl = 0
            cost_basis = 0
            if avg_entry > 0:
                cost_basis = crypto_balance * avg_entry
                pnl = market_val - cost_basis
                
            pnl_color = "green" if pnl >= 0 else "red"
            
            pct_pnl = 0
            if avg_entry > 0 and abs(cost_basis) > 0:
                 pct_pnl = (pnl / abs(cost_basis)) * 100
            
            pnl_str = f"${pnl:+.2f} ({pct_pnl:.2f}%)"
            
            table.add_row(
                f"{base_currency}/USD",
                Text(side_str, style=side_style),
                f"{abs(crypto_balance):.4f}",
                entry_display,
                f"{current_price:,.2f}",
                f"${abs(market_val):,.2f}",
                Text(pnl_str, style=pnl_color)
            )

        except Exception as e:
            self.logger.error(f"Error building positions table: {e}", exc_info=True)
            table.add_row("ERR", "ERR", "ERR", "ERR", "ERR", "ERR", "ERR")
            
        return table

    def _make_orders_table(self) -> Table:
        """Creates a table listing active working orders."""
        table = Table(show_header=True, header_style="bold magenta", title_justify="left", expand=True)
        table.add_column("Side", style="dim", width=4)
        table.add_column("Price", justify="right")
        table.add_column("Amount", justify="right")
        table.add_column("Status", justify="center")
        table.add_column("Age", justify="right", style="dim")
        
        try:
            # Get orders
            buy_orders = self.order_manager.order_book.get_open_buy_orders()
            sell_orders = self.order_manager.order_book.get_open_sell_orders()
            
            # Helper to get sort key
            def get_sort_key(order):
                # Priortize Market orders (None price) or High price
                price = order.price if order.price is not None else float('inf')
                return price

            # Sort: Active working orders. 
            all_orders = sorted(
                buy_orders + sell_orders, 
                key=get_sort_key, 
                reverse=True
            )
            
            display_orders = all_orders[:8] 
            
            now_ts = datetime.now().timestamp() * 1000 # ms
            
            for order in display_orders:
                side_val = order.side.value if hasattr(order.side, "value") else str(order.side)
                side_style = "green" if str(side_val).lower() == "buy" else "red"
                side_text = Text(str(side_val).upper(), style=side_style)
                
                price_display = f"{order.price:,.2f}" if order.price is not None and order.price > 0 else "Market"
                
                # Calculate Age
                if order.timestamp:
                    age_ms = now_ts - order.timestamp
                    age_sec = age_ms / 1000
                    if age_sec < 60:
                        age_str = f"{int(age_sec)}s"
                    elif age_sec < 3600:
                        age_str = f"{int(age_sec/60)}m"
                    else:
                        age_str = f"{int(age_sec/3600)}h"
                else:
                    age_str = "-"

                # Enhanced Status
                filled_amt = order.filled
                amount = order.amount
                if filled_amt > 0 and amount > 0:
                    pct = (filled_amt / amount) * 100
                    status_display = f"PARTIAL {pct:.0f}%"
                    status_style = "yellow"
                else:
                    status_display = "OPEN"
                    status_style = "white"

                table.add_row(
                    side_text,
                    price_display,
                    f"{order.amount:.4f}",
                    Text(status_display, style=status_style),
                    age_str
                )
                
            if not display_orders:
                table.add_row("-", "-", "-", "-", "-")
                
        except Exception as e:
            self.logger.error(f"Error building orders table: {e}", exc_info=True)
            table.add_row("ERR", "ERR", "ERR", "ERR", "Error")
            
        return table

    def _make_grid_table(self) -> Table:
        table = Table.grid(padding=1)
        table.add_column(style="magenta")
        table.add_column(style="white")
        
        current_price = self.grid_manager.current_price or 0
        grid_range = self.config_manager.config.get("grid_strategy", {}).get("range", {})
        top = grid_range.get("top", 0)
        bottom = grid_range.get("bottom", 0)
        
        # Calculate relative position
        if top > bottom and top > 0:
            pos_percent = ((current_price - bottom) / (top - bottom)) * 100
            pos_str = f"{pos_percent:.1f}%"
        else:
            pos_str = "N/A"

        active_buy = len(self.order_manager.order_book.get_open_buy_orders())
        active_sell = len(self.order_manager.order_book.get_open_sell_orders())

        table.add_row("Current Price:", f"{current_price:,.2f}")
        table.add_row("Range:", f"{bottom:,.0f} - {top:,.0f}")
        table.add_row("Position:", pos_str)
        table.add_row("Active Orders:", f"Buy: {active_buy} | Sell: {active_sell}")
        
        return table

    def _make_dynamic_table(self) -> Table:
        table = Table.grid(padding=1)
        table.add_column(style="yellow")
        table.add_column(style="white")
        
        scalar = getattr(self.order_manager, "latest_volatility_scalar", 1.0)
        
        # Determine status
        if scalar < 0.8:
            status = "🌪️ HIGH VOLATILITY"
            style = "red"
        elif scalar > 1.2:
            status = "🌊 LOW VOLATILITY"
            style = "green"
        else:
            status = "⚖️ NORMAL"
            style = "blue"

        # Calculate next order size estimate
        base_size = self.config_manager.config.get("grid_strategy", {}).get("position_sizing", {}).get("base_lot", 0.06) # Fallback
        # But wait, config structure is "position_sizing": { "type":..., "multiplier":... }
        # And GridManager logic: base = total / grids / price
        # So "base_lot" in my walkthrough was conceptual, implementation uses calc.
        # Let's show the scalar primarily.
        
        table.add_row("Volatility Scalar:", f"{scalar:.2f}x")
        table.add_row("Market Status:", Text(status, style=style))
        
        ref_atr = self.config_manager.config.get("grid_strategy", {}).get("position_sizing", {}).get("volatility_settings", {}).get("reference_value", "N/A")
        table.add_row("Ref ATR:", str(ref_atr))
        
        return table

    def generate_health_report(self) -> str:
        """Generates a text report for notifications."""
        current_price = self.grid_manager.current_price or 0
        initial_balance = self.config_manager.get_initial_balance()
        current_balance = self.balance_tracker.get_total_balance_value(current_price)
        pnl = current_balance - initial_balance
        pnl_percent = (pnl / initial_balance) * 100 if initial_balance > 0 else 0
        
        scalar = getattr(self.order_manager, "latest_volatility_scalar", 1.0)
        
        report = (
            f"💰 Balance: ${current_balance:,.2f} ({pnl_percent:+.2f}%)\n"
            f"📍 Price: {current_price:,.2f}\n"
            f"🌪️ Market Scalar: {scalar:.2f}x\n"
            f"📊 Active Orders: Buy {len(self.order_manager.order_book.get_open_buy_orders())} | "
            f"Sell {len(self.order_manager.order_book.get_open_sell_orders())}"
        )
        return report
