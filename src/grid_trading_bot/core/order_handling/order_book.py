from itertools import chain

from ..grid_management.grid_level import GridLevel
from .order import Order, OrderSide, OrderStatus


class OrderBook:
    def __init__(self):
        self.buy_orders: list[Order] = []
        self.sell_orders: list[Order] = []
        self.non_grid_orders: list[Order] = []  # Orders that are not linked to any grid level
        self.order_to_grid_map: dict[Order, GridLevel] = {}  # Mapping of Order -> GridLevel
        self._open_orders: set[Order] = set()
        self._order_map: dict[str, Order] = {}  # Fast lookup by order ID

    def add_order(
        self,
        order: Order,
        grid_level: GridLevel | None = None,
    ) -> None:
        if order.side == OrderSide.BUY:
            self.buy_orders.append(order)
        else:
            self.sell_orders.append(order)

        if order.is_open():
            self._open_orders.add(order)

        if grid_level:
            self.order_to_grid_map[order] = grid_level  # Store the grid level associated with this order
        else:
            self.non_grid_orders.append(order)  # This is a non-grid order like take profit or stop loss
        order_id = getattr(order, "identifier", getattr(order, "id", None))
        if order_id is not None:
            self._order_map[str(order_id)] = order

    def get_buy_orders_with_grid(self) -> list[tuple[Order, GridLevel | None]]:
        return [(order, self.order_to_grid_map.get(order, None)) for order in self.buy_orders]

    def get_sell_orders_with_grid(self) -> list[tuple[Order, GridLevel | None]]:
        return [(order, self.order_to_grid_map.get(order, None)) for order in self.sell_orders]

    def get_all_buy_orders(self) -> list[Order]:
        return self.buy_orders

    def get_all_sell_orders(self) -> list[Order]:
        return self.sell_orders

    def get_open_orders(self) -> list[Order]:
        return list(self._open_orders)

    def remove_open_order(self, order: Order) -> None:
        self._open_orders.discard(order)

    def get_completed_orders(self) -> list[Order]:
        return [order for order in chain(self.buy_orders, self.sell_orders) if order.is_filled()]

    def get_grid_level_for_order(self, order: Order) -> GridLevel | None:
        return self.order_to_grid_map.get(order)

    def update_order_status(
        self,
        order_id: str,
        new_status: OrderStatus,
    ) -> None:
        """
        Updates the status of an order efficiently using the internal map.
        
        Args:
            order_id: The unique identifier of the order.
            new_status: The new status to apply.
        """
        if order := self._order_map.get(order_id):
            order.status = new_status
            if not order.is_open():
                self._open_orders.discard(order)

    def get_open_buy_orders(self) -> list[Order]:
        """Returns a list of all open buy orders."""
        return [order for order in self.buy_orders if order.is_open()]

    def get_open_sell_orders(self) -> list[Order]:
        """Returns a list of all open sell orders."""
        return [order for order in self.sell_orders if order.is_open()]

    def get_order(self, order_id: str) -> Order | None:
        """Returns the order with the specified identifier, or None."""
        return self._order_map.get(order_id)

    def remove_order(self, order_id: str) -> None:
        """Removes an order completely from the order book."""
        if order := self._order_map.pop(order_id, None):
            self._open_orders.discard(order)
            if order in self.buy_orders:
                self.buy_orders.remove(order)
            if order in self.sell_orders:
                self.sell_orders.remove(order)
            self.order_to_grid_map.pop(order, None)
