import json
from pathlib import Path
from datetime import datetime

DATA_FILE = Path(__file__).parent / "orders.json"


def load_orders():
    with open(DATA_FILE, "r") as file:
        return json.load(file)


def lookup_order(order_id: str):
    """
    Find an order by its ID.
    """
    orders = load_orders()

    for order in orders:
        if order["order_id"] == order_id:
            return order

    return {"error": "Order not found."}


def check_warranty(order_id: str):
    """
    Check whether an order is still under warranty.
    """
    order = lookup_order(order_id)

    if "error" in order:
        return order

    purchase_date = datetime.strptime(order["purchase_date"], "%Y-%m-%d")

    expiry = purchase_date.replace(
        year=purchase_date.year + order["warranty_years"]
    )

    return {
        "under_warranty": datetime.now() <= expiry,
        "warranty_expires": expiry.strftime("%Y-%m-%d"),
    }


def calculate(price: float, quantity: int):
    """
    Calculate the total price.
    """
    return {
        "unit_price": price,
        "quantity": quantity,
        "total_price": price * quantity,
    }