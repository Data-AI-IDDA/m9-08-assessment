# test_tools.py
# Tool-ları yoxlamaq üçün sadə test skripti

import json
from tools import search_flights, search_hotels, calculate

print("=" * 50)
print("TOOL TESTLƏRİ")
print("=" * 50)

# Test 1: Uçuş axtarışı
print("\n--- Test 1: Uçuş axtarışı (Istanbul -> Porto) ---")
result = search_flights("Istanbul", "Porto", "2025-09-15")
print(json.dumps(result, indent=2, ensure_ascii=False))

# Test 2: Dönüş uçuşu
print("\n--- Test 2: Dönüş uçuşu (Porto -> Istanbul) ---")
result = search_flights("Porto", "Istanbul", "2025-09-18")
print(json.dumps(result, indent=2, ensure_ascii=False))

# Test 3: Otel axtarışı
print("\n--- Test 3: Otel axtarışı (Porto, 3 gecə, maks 100€/gecə) ---")
result = search_hotels("Porto", 3, 100)
print(json.dumps(result, indent=2, ensure_ascii=False))

# Test 4: Hesablama
print("\n--- Test 4: Normal hesablama ---")
result = calculate("95 + 88 + 55 * 3")
print(json.dumps(result, indent=2, ensure_ascii=False))

# Test 5: Safety - code injection cəhdi
print("\n--- Test 5: Safety test (code injection) ---")
result = calculate('__import__("os").system("dir")')
print(json.dumps(result, indent=2, ensure_ascii=False))

# Test 6: Safety - eval cəhdi
print("\n--- Test 6: Safety test (eval cəhdi) ---")
result = calculate('eval("1+1")')
print(json.dumps(result, indent=2, ensure_ascii=False))

# Test 7: Sıfıra bölmə
print("\n--- Test 7: Sıfıra bölmə ---")
result = calculate("10 / 0")
print(json.dumps(result, indent=2, ensure_ascii=False))

# Test 8: Boş ifadə
print("\n--- Test 8: Boş ifadə ---")
result = calculate("")
print(json.dumps(result, indent=2, ensure_ascii=False))

print("\n" + "=" * 50)
print("BÜTÜN TESTLƏR TAMAMLANDI")
print("=" * 50)
