# tools.py
# Agentin istifadə edəcəyi 3 tool burada təyin olunub.
# Hər tool mock data ilə işləyir, real API çağırmır.

import ast
import operator
from mock_data import FLIGHTS, HOTELS


# --- Tool 1: Uçuş axtarışı ---
def search_flights(origin: str, destination: str, date: str) -> dict:
    """
    Verilən çıxış şəhəri, hədəf şəhər və tarixə görə uçuşları axtarır.
    Mock datadan uyğun uçuşları qaytarır.
    """
    # Girişləri kiçik hərfə çevirib müqayisə edirik
    origin_lower = origin.strip().lower()
    destination_lower = destination.strip().lower()
    date_stripped = date.strip()

    results = []
    for flight in FLIGHTS:
        if (flight["origin"].lower() == origin_lower
                and flight["destination"].lower() == destination_lower
                and flight["date"] == date_stripped):
            results.append(flight)

    if not results:
        return {
            "status": "no_results",
            "message": f"{origin} -> {destination} ({date}) üçün uçuş tapılmadı.",
            "flights": []
        }

    return {
        "status": "ok",
        "count": len(results),
        "flights": results
    }


# --- Tool 2: Otel axtarışı ---
def search_hotels(city: str, nights: int, max_price_per_night: float) -> dict:
    """
    Verilən şəhər, gecə sayı və maksimum gecəlik qiymətə görə otelləri axtarır.
    Büdcəyə uyğun otelləri qaytarır.
    """
    # Girişləri yoxlayırıq
    city_lower = city.strip().lower()

    # Gecə sayı mənfi və ya sıfır ola bilməz
    if nights <= 0:
        return {
            "status": "error",
            "message": "Gecə sayı müsbət ədəd olmalıdır."
        }

    # Qiymət mənfi ola bilməz
    if max_price_per_night < 0:
        return {
            "status": "error",
            "message": "Maksimum qiymət mənfi ola bilməz."
        }

    results = []
    for hotel in HOTELS:
        if (hotel["city"].lower() == city_lower
                and hotel["price_per_night_eur"] <= max_price_per_night):
            # Ümumi qiyməti hesablayıb əlavə edirik
            hotel_with_total = dict(hotel)
            hotel_with_total["nights"] = nights
            hotel_with_total["total_price_eur"] = hotel["price_per_night_eur"] * nights
            results.append(hotel_with_total)

    if not results:
        return {
            "status": "no_results",
            "message": f"{city} şəhərində gecəliyi {max_price_per_night}€-dan ucuz otel tapılmadı.",
            "hotels": []
        }

    return {
        "status": "ok",
        "count": len(results),
        "hotels": results
    }


# --- Tool 3: Təhlükəsiz hesablama ---

# Yalnız bu operatorlara icazə verilir — code injection-dan qorunmaq üçün
_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}


def _safe_eval(node):
    """
    AST ağacını təhlükəsiz şəkildə hesablayır.
    Yalnız rəqəmlər və əsas riyazi əməliyyatlara (+, -, *, /) icazə verilir.
    Bu, eval() funksiyasının təhlükələrindən qoruyur.
    """
    # Rəqəm node-u: sadəcə dəyərini qaytar
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value

    # İkili əməliyyat: 2 + 3, 10 * 5 kimi
    if isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in _ALLOWED_OPERATORS:
            raise ValueError(f"İcazə verilməyən operator: {op_type.__name__}")
        left = _safe_eval(node.left)
        right = _safe_eval(node.right)
        # Sıfıra bölmənin qarşısını alırıq
        if op_type == ast.Div and right == 0:
            raise ValueError("Sıfıra bölmək olmaz.")
        return _ALLOWED_OPERATORS[op_type](left, right)

    # Mənfi ədəd: -5 kimi
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return _ALLOWED_OPERATORS[ast.USub](_safe_eval(node.operand))

    # Heç bir başqa node tipinə icazə verilmir
    raise ValueError(
        f"İcazə verilməyən ifadə: {ast.dump(node)}. "
        "Yalnız rəqəmlər və +, -, *, / operatorları qəbul edilir."
    )


def calculate(expression: str) -> dict:
    """
    Riyazi ifadəni təhlükəsiz şəkildə hesablayır.
    eval() əvəzinə AST parser istifadə edir — code injection hücumundan qoruyur.

    Nümunə: "120 + 95 + 55 * 3" -> 380.0
    """
    expression = expression.strip()

    # Boş ifadə yoxlaması
    if not expression:
        return {
            "status": "error",
            "message": "Hesablama ifadəsi boş ola bilməz."
        }

    # Uzunluq limiti — çox uzun ifadələr qəbul edilmir (DoS-dan qorunma)
    if len(expression) > 200:
        return {
            "status": "error",
            "message": "İfadə çox uzundur (maks 200 simvol)."
        }

    try:
        tree = ast.parse(expression, mode="eval")
        result = _safe_eval(tree.body)
        return {
            "status": "ok",
            "expression": expression,
            "result": round(result, 2)
        }
    except (ValueError, SyntaxError, TypeError) as e:
        return {
            "status": "error",
            "expression": expression,
            "message": f"Hesablama xətası: {e}"
        }


# Tool-ların siyahısı — agent bu siyahıdan istifadə edir
TOOL_MAP = {
    "search_flights": search_flights,
    "search_hotels": search_hotels,
    "calculate": calculate,
}

# Hər tool-un JSON schema-sı — Gemini modelinə göndərilir ki, tool-ları tanısın
TOOL_SCHEMAS = [
    {
        "name": "search_flights",
        "description": "Uçuş axtarışı. Çıxış şəhəri, hədəf şəhər və tarixə görə mövcud uçuşları qaytarır.",
        "parameters": {
            "type": "object",
            "properties": {
                "origin": {
                    "type": "string",
                    "description": "Çıxış şəhəri, məsələn 'Istanbul'"
                },
                "destination": {
                    "type": "string",
                    "description": "Hədəf şəhər, məsələn 'Porto'"
                },
                "date": {
                    "type": "string",
                    "description": "Uçuş tarixi, YYYY-MM-DD formatında, məsələn '2025-09-15'"
                }
            },
            "required": ["origin", "destination", "date"]
        }
    },
    {
        "name": "search_hotels",
        "description": "Otel axtarışı. Şəhər, gecə sayı və maksimum gecəlik qiymətə görə uyğun otelləri qaytarır.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "Otel axtarılacaq şəhər, məsələn 'Porto'"
                },
                "nights": {
                    "type": "integer",
                    "description": "Neçə gecə qalınacaq"
                },
                "max_price_per_night": {
                    "type": "number",
                    "description": "Gecəlik maksimum qiymət (avro ilə)"
                }
            },
            "required": ["city", "nights", "max_price_per_night"]
        }
    },
    {
        "name": "calculate",
        "description": "Riyazi hesablama. Verilən riyazi ifadəni hesablayıb nəticə qaytarır. Yalnız rəqəmlər və +, -, *, / operatorları qəbul edir.",
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Hesablanacaq riyazi ifadə, məsələn '120 + 55 * 3'"
                }
            },
            "required": ["expression"]
        }
    }
]
