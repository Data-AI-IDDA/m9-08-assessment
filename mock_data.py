# mock_data.py
# Uçuş və otel üçün mock (saxta) data.
# Real API əvəzinə bu datadan istifadə edirik.

FLIGHTS = [
    {
        "airline": "TAP Portugal",
        "origin": "Istanbul",
        "destination": "Porto",
        "date": "2025-09-15",
        "departure_time": "08:30",
        "arrival_time": "11:45",
        "price_eur": 120,
        "flight_id": "TP1923"
    },
    {
        "airline": "Pegasus",
        "origin": "Istanbul",
        "destination": "Porto",
        "date": "2025-09-15",
        "departure_time": "14:00",
        "arrival_time": "17:30",
        "price_eur": 95,
        "flight_id": "PC4401"
    },
    {
        "airline": "Turkish Airlines",
        "origin": "Istanbul",
        "destination": "Porto",
        "date": "2025-09-15",
        "departure_time": "10:15",
        "arrival_time": "13:20",
        "price_eur": 155,
        "flight_id": "TK1573"
    },
    {
        "airline": "TAP Portugal",
        "origin": "Porto",
        "destination": "Istanbul",
        "date": "2025-09-18",
        "departure_time": "09:00",
        "arrival_time": "15:30",
        "price_eur": 130,
        "flight_id": "TP1924"
    },
    {
        "airline": "Pegasus",
        "origin": "Porto",
        "destination": "Istanbul",
        "date": "2025-09-18",
        "departure_time": "16:00",
        "arrival_time": "22:15",
        "price_eur": 88,
        "flight_id": "PC4402"
    },
    {
        "airline": "Turkish Airlines",
        "origin": "Porto",
        "destination": "Istanbul",
        "date": "2025-09-18",
        "departure_time": "12:45",
        "arrival_time": "19:00",
        "price_eur": 160,
        "flight_id": "TK1574"
    },
    {
        "airline": "Ryanair",
        "origin": "London",
        "destination": "Porto",
        "date": "2025-09-15",
        "departure_time": "07:00",
        "arrival_time": "09:30",
        "price_eur": 45,
        "flight_id": "FR2210"
    },
    {
        "airline": "Ryanair",
        "origin": "Porto",
        "destination": "London",
        "date": "2025-09-18",
        "departure_time": "20:00",
        "arrival_time": "22:30",
        "price_eur": 50,
        "flight_id": "FR2211"
    },
]

HOTELS = [
    {
        "name": "Porto River House",
        "city": "Porto",
        "stars": 3,
        "price_per_night_eur": 55,
        "rating": 8.2,
        "amenities": ["wifi", "breakfast", "city view"],
        "hotel_id": "HTL001"
    },
    {
        "name": "Ribeira Boutique Hotel",
        "city": "Porto",
        "stars": 4,
        "price_per_night_eur": 95,
        "rating": 9.0,
        "amenities": ["wifi", "breakfast", "pool", "spa"],
        "hotel_id": "HTL002"
    },
    {
        "name": "Downtown Porto Hostel",
        "city": "Porto",
        "stars": 2,
        "price_per_night_eur": 30,
        "rating": 7.5,
        "amenities": ["wifi", "shared kitchen"],
        "hotel_id": "HTL003"
    },
    {
        "name": "Porto Palace Hotel",
        "city": "Porto",
        "stars": 5,
        "price_per_night_eur": 180,
        "rating": 9.5,
        "amenities": ["wifi", "breakfast", "pool", "spa", "gym", "restaurant"],
        "hotel_id": "HTL004"
    },
    {
        "name": "Aliados Central Suites",
        "city": "Porto",
        "stars": 3,
        "price_per_night_eur": 65,
        "rating": 8.6,
        "amenities": ["wifi", "breakfast", "balcony"],
        "hotel_id": "HTL005"
    },
]
