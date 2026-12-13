
from langchain.tools import tool
from data import SUPPLIERS, INVENTORY, AFFECTED_PLANTS


@tool
def get_supplier(supplier_id: str) -> dict:
    """Get supplier tier, name and country."""
    return SUPPLIERS.get(
        supplier_id, {"error": "Supplier not found"}
    )


@tool
def get_part_inventory(part: str) -> dict:
    """Get inventory and incoming shipment details."""
    return INVENTORY.get(
        part, {"error": "Part not found"}
    )


@tool
def days_of_cover(part: str) -> dict:
    """Calculate inventory days of cover using Python."""
    data = INVENTORY.get(part)

    if not data:
        return {"error": "Part not found"}

    days = data["units_on_hand"] / data["daily_usage"]

    return {
        "part": part,
        "days_of_cover": round(days, 2),
        "shipment_arrival_days": data["incoming_days"],
        "supply_gap_days": round(
            max(0, data["incoming_days"] - days), 2
        )
    }


@tool
def list_affected_plants(part: str) -> list:
    """List manufacturing plants affected by a part shortage."""
    return AFFECTED_PLANTS.get(part, [])


@tool
def draft_purchase_order(
    supplier_id: str,
    part: str,
    quantity: int
) -> dict:
    """Create a purchase order draft after approval."""
    return {
        "status": "DRAFT_CREATED",
        "supplier_id": supplier_id,
        "part": part,
        "quantity": quantity
    }
