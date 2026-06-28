"""
Mock data for flights and hotels.
In production these would be real API calls.
"""

FLIGHTS = {
    "LHR-OPO": [
        {"flight_id": "TP1362", "airline": "TAP Air Portugal", "departure": "07:15", "arrival": "10:40", "price_eur": 89, "date": "2025-09-10"},
        {"flight_id": "FR8821", "airline": "Ryanair",          "departure": "11:30", "arrival": "14:55", "price_eur": 54, "date": "2025-09-10"},
        {"flight_id": "BA0496", "airline": "British Airways",  "departure": "15:00", "arrival": "18:25", "price_eur": 132,"date": "2025-09-10"},
    ],
    "OPO-LHR": [
        {"flight_id": "TP1363", "airline": "TAP Air Portugal", "departure": "11:55", "arrival": "13:25", "price_eur": 94, "date": "2025-09-13"},
        {"flight_id": "FR8822", "airline": "Ryanair",          "departure": "18:10", "arrival": "19:45", "price_eur": 61, "date": "2025-09-13"},
        {"flight_id": "BA0497", "airline": "British Airways",  "departure": "20:30", "arrival": "22:05", "price_eur": 141,"date": "2025-09-13"},
    ],
}

HOTELS = {
    "porto": [
        {"hotel_id": "H001", "name": "Maison Particulière",     "stars": 4, "price_per_night_eur": 95,  "breakfast": True,  "area": "Ribeira"},
        {"hotel_id": "H002", "name": "Porto Lounge Hostel",     "stars": 2, "price_per_night_eur": 38,  "breakfast": False, "area": "Bonfim"},
        {"hotel_id": "H003", "name": "Flores Village Hotel",    "stars": 4, "price_per_night_eur": 120, "breakfast": True,  "area": "Historic Centre"},
        {"hotel_id": "H004", "name": "1872 River House",        "stars": 3, "price_per_night_eur": 72,  "breakfast": True,  "area": "Ribeira"},
        {"hotel_id": "H005", "name": "Gallery Hostel Porto",    "stars": 2, "price_per_night_eur": 42,  "breakfast": False, "area": "Bonfim"},
    ]
}
