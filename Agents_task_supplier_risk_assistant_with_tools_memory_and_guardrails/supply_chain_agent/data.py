
SUPPLIERS = {
    "SUP001": {
        "name": "Supplier Alpha",
        "tier": 1,
        "country": "India",
        "parts": ["Nanocore", "MCU X91"]
    },
    "SUP002": {
        "name": "Supplier Beta",
        "tier": 2,
        "country": "Germany",
        "parts": ["MCU X91"]
    }
}

INVENTORY = {
    "MCU X91": {
        "units_on_hand": 142000,
        "daily_usage": 18500,
        "incoming_units": 80000,
        "incoming_days": 9,
        "supplier_id": "SUP001"
    },
    "Nanocore": {
        "units_on_hand": 90000,
        "daily_usage": 12000,
        "incoming_units": 40000,
        "incoming_days": 5,
        "supplier_id": "SUP002"
    }
}

AFFECTED_PLANTS = {
    "MCU X91": ["Bangalore", "Pune", "Munich"],
    "Nanocore": ["Bangalore", "Pune"]
}
