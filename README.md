# Trip Concierge Agent

Istanbuldan Porto-ya 3 gunluk seyahet planlayan multi-tool agent. Agent ozu qarar verir hansi tool-u ne vaxt cagiracagini — hardcoded script deyil.

## Ssenari ve Tool-lar

**Ssenari:** Istifadeciye budce icinde seyahet planlasdirmaq.  
**Meqsed:** "Istanbuldan Porto-ya 3 gunluk seyahet planla, budce 600€-dan az olsun."

| Tool | Ne Edir | Niye Secildi |
|------|---------|-------------|
| `search_flights` | Ucus axtarisi — cixis seheri, hedef seher ve tarixe gore | Seyahetin esas hissesi ucus — agent evvelce gidis, sonra donus ucusunu axtarir |
| `search_hotels` | Otel axtarisi — seher, gece sayi ve maks qiymete gore | Otel ikinci boyuk xerc — agent ucuslardan sonra qalan budceye gore otel axtarir |
| `calculate` | Riyazi hesablama — umumi xerc, budce yoxlamasi | Agent muxtelif variant xerclerini toplama ucun bunu istifade edir |

Bu 3 tool birlikde tam bir seyahet planlasdirma workflow-unu ehate edir: nece gedeceksen, harada qalacaqsan, nece basina gelecek.

## Qurulma

```bash
# 1. Dependency-leri qur
pip install -r requirements.txt

# 2. API key-i ayarla
cp .env.example .env
# .env faylini acib GEMINI_API_KEY-i yaz

# 3. Agenti isle sal
python agent.py
```

## Etibarliliq (Reliability)

### Step Limit
Agent **maksimum 10 addim** icra ede biler. Eger 10 addimda meqsedini tamamlaya bilmese, aydin xeta mesaji ile dayanir. Bu bezi hallarda bash vere biler:

- Model dongu-ye (loop) duserse
- Tool-lar davamedici xeta vererse  
- Meqsed coxlu muraciyet teleb ederse

Step limit olmadan agent sonsuz isleye biler — bu hem API xercini artirardi, hem de sistemi yukleyerdi.

### Retry Mexanizmi (Exponential Backoff)
API cagirisi ugursuz olsa, agent **3 defe yeniden cehd edir** artan gozleme muddeti ile (2s, 4s, 8s). Bu, muveqqeti sebekexetalari ve rate-limit problemlerini hell edir:

```python
for attempt in range(1, MAX_RETRIES + 1):
    try:
        response = client.models.generate_content(...)
        break  # Ugurlu
    except Exception as e:
        delay = RETRY_BASE_DELAY ** attempt  # 2s, 4s, 8s
        time.sleep(delay)
```

3 cehdden sonra da ugursuz olsa, agent xeta mesaji ile dayanir.

### Output Retry
Eger model JSON formatinda cavab vermese ve ya JSON sxemasi yanlis olsa, agent **modele yeniden cehd etmesini isteyir** — step limit icinde. Bu, modelin "lazy" cavab vermesinin qarsisini alir.

### Tool Failure Handling
Her tool cagirisi `try/except` icindedir. Tool xeta verse, agent xetani gorup basqa yol tapa biler. Tool-un ozleri de `{"status": "error", "message": "..."}` formatinda xeta qaytarir — belelikle agent hardcoded xeta mesajlari ile deyil, structured xeta melumati ile isleyir.

## Tehlukesizlik (Safety)

### Mitigation: Safe Expression Parser + Input Validation

**Problem:** `calculate` tool-u riyazi ifade hesablamalidir. Eger `eval()` istifade olunsa, model "1+1" evezine `__import__("os").system("rm -rf /")` kimi tehlukeli ifade gondere biler — bu **code injection** hucumudur.

**Hell:** `eval()` evezine **AST (Abstract Syntax Tree) parser** istifade edirik:

```python
# Tehlukeli - eval istifade etme!
result = eval(expression)  # ❌ 

# Tehlukesiz - AST parser
tree = ast.parse(expression, mode="eval")
result = _safe_eval(tree.body)  # ✅
```

AST parser yalniz reqemlere ve 4 operatora (+, -, *, /) icaze verir. Her hansi basqa ifade (funksiya cagirisi, import, deisken) reject edilir.

**Elave qoruma qatlari:**
1. **Argument validation:** Tool cagrilmadan evvel arqumentler yoxlanir (tarix formati, menfi ededler, tehlukeli sozler)
2. **Output sanitization:** Tool neticesi untrusted data kimi yoxlanir — tip yoxlamasi, uzun string-lerin kesilmesi
3. **Expression uzunlugu limiti:** 200 simvoldan uzun ifadeler reject edilir (DoS-dan qorunma)
4. **API key qorunmasi:** `.gitignore` ile `.env` repo-ya push edilmir

**Neyi qoruyur:**
- Code injection hucumu (zererli kod icrasi)
- DoS hucumu (cox uzun ifade ile sistemi yukleme)
- Prompt injection (model tool-a tehlukeli input gondermesi)

## Captured Run

### Real Tool Testleri

Asagida tool-larin real test neticeleri gosterilir (`python test_tools.py` ile):

```
==================================================
TOOL TESTLƏRİ
==================================================

--- Test 1: Uçuş axtarışı (Istanbul -> Porto) ---
{
  "status": "ok",
  "count": 3,
  "flights": [
    {"airline": "TAP Portugal", "price_eur": 120, "flight_id": "TP1923"},
    {"airline": "Pegasus", "price_eur": 95, "flight_id": "PC4401"},
    {"airline": "Turkish Airlines", "price_eur": 155, "flight_id": "TK1573"}
  ]
}

--- Test 2: Dönüş uçuşu (Porto -> Istanbul) ---
{
  "status": "ok",
  "count": 3,
  "flights": [
    {"airline": "TAP Portugal", "price_eur": 130, "flight_id": "TP1924"},
    {"airline": "Pegasus", "price_eur": 88, "flight_id": "PC4402"},
    {"airline": "Turkish Airlines", "price_eur": 160, "flight_id": "TK1574"}
  ]
}

--- Test 3: Otel axtarışı (Porto, 3 gecə, maks 100€/gecə) ---
{
  "status": "ok",
  "count": 4,
  "hotels": [
    {"name": "Porto River House", "price_per_night_eur": 55, "total_price_eur": 165},
    {"name": "Ribeira Boutique Hotel", "price_per_night_eur": 95, "total_price_eur": 285},
    {"name": "Downtown Porto Hostel", "price_per_night_eur": 30, "total_price_eur": 90},
    {"name": "Aliados Central Suites", "price_per_night_eur": 65, "total_price_eur": 195}
  ]
}

--- Test 4: Normal hesablama ---
{"status": "ok", "expression": "95 + 88 + 55 * 3", "result": 348}

--- Test 5: Safety test (code injection) ---
{"status": "error", "message": "Hesablama xətası: İcazə verilməyən ifadə: Call(...)"}

--- Test 6: Safety test (eval cəhdi) ---
{"status": "error", "message": "Hesablama xətası: İcazə verilməyən ifadə: Call(...)"}

--- Test 7: Sıfıra bölmə ---
{"status": "error", "message": "Hesablama xətası: Sıfıra bölmək olmaz."}

--- Test 8: Boş ifadə ---
{"status": "error", "message": "Hesablama ifadəsi boş ola bilməz."}

BÜTÜN TESTLƏR TAMAMLANDI
```

### Agent Run (Gozlenilen Cixis)

Agent islenende asagidaki kimi cixis gozlenilir. Agent hansi tool-u, hansi ardicilliqla cagiracagina **ozu** qarar verir — system prompt-da ardicilliq gosterilmir:

```
============================================================
TRIP CONCIERGE AGENT
============================================================

Istifadeci meqsedi: Istanbuldan Porto seherine 3 gunluk bir seyahet planla.
Gedis tarixi 2025-09-15, donus tarixi 2025-09-18.
Umumi budce 600 avrodan az olmalidir.
En serfeli ucus ve oteli sec, umumi xerci hesabla.
Maksimum addim sayi: 10
------------------------------------------------------------

--- Addim 1/10 ---
  Tool cagirisi: search_flights({"origin": "Istanbul", "destination": "Porto", "date": "2025-09-15"})
  Netice: {"status": "ok", "count": 3, "flights": [...]}...

--- Addim 2/10 ---
  Tool cagirisi: search_flights({"origin": "Porto", "destination": "Istanbul", "date": "2025-09-18"})
  Netice: {"status": "ok", "count": 3, "flights": [...]}...

--- Addim 3/10 ---
  Tool cagirisi: search_hotels({"city": "Porto", "nights": 3, "max_price_per_night": 100})
  Netice: {"status": "ok", "count": 4, "hotels": [...]}...

--- Addim 4/10 ---
  Tool cagirisi: calculate({"expression": "95 + 88 + 55 * 3"})
  Netice: {"status": "ok", "expression": "95 + 88 + 55 * 3", "result": 348}...

Model son cavabini verdi.

============================================================
STRUKTURLASDIRILMIS NETICE:
============================================================
{
  "trip_plan": {
    "destination": "Porto",
    "dates": "2025-09-15 - 2025-09-18",
    "outbound_flight": {
      "flight_id": "PC4401",
      "airline": "Pegasus",
      "route": "Istanbul -> Porto",
      "departure": "14:00",
      "arrival": "17:30",
      "price_eur": 95
    },
    "return_flight": {
      "flight_id": "PC4402",
      "airline": "Pegasus",
      "route": "Porto -> Istanbul",
      "departure": "16:00",
      "arrival": "22:15",
      "price_eur": 88
    },
    "hotel": {
      "hotel_id": "HTL001",
      "name": "Porto River House",
      "stars": 3,
      "rating": 8.2,
      "price_per_night_eur": 55,
      "nights": 3,
      "total_hotel_eur": 165
    },
    "cost_breakdown": {
      "outbound_flight_eur": 95,
      "return_flight_eur": 88,
      "hotel_total_eur": 165,
      "grand_total_eur": 348
    },
    "under_budget": true,
    "budget_eur": 600
  }
}
```

> **Qeyd:** Yuxaridaki agent cixisi gozlenilen neticedir. Real captured run almaq ucun:
> ```bash
> cp .env.example .env
> # .env faylina GEMINI_API_KEY yazin
> python agent.py
> ```
> Agent tool ardicilligini **ozu secir** — system prompt-da hansi tool-u evvel cagiracagi yazilmayib.

## Fayl Strukturu

```
assesment/
├── agent.py          # Esas agent loop — Gemini ile danisir, tool-lari idare edir
├── tools.py          # 3 tool: search_flights, search_hotels, calculate
├── mock_data.py      # Ucus ve otel mock datalari
├── test_tools.py     # Tool testleri
├── requirements.txt  # Python dependency-leri
├── .env.example      # API key numunesi
├── .gitignore        # .env ve cache fayllari ignore edir
└── README.md         # Bu fayl
```


