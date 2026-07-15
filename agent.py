# agent.py
# Trip Concierge Agent — əsas agent loop.
# Gemini modeli tool-ları özü seçir, biz sadəcə nəticələri ona qaytarırıq.
# Agent öz addımlarını özü planlaşdırır (hardcoded script deyil).

import json
import os
import sys
import time

from google import genai
from google.genai import types

from tools import TOOL_MAP, TOOL_SCHEMAS


# --- Konfiqurasiya ---
MAX_STEPS = 10  # Maksimum addım sayı — sonsuz loop-dan qoruyur
MODEL_NAME = "gemini-2.5-flash"  # İstifadə ediləcək model (Gemini 2.5 Flash)
MAX_RETRIES = 3  # API xətası olsa neçə dəfə yenidən cəhd etsin
RETRY_BASE_DELAY = 2  # İlk retry gözləmə müddəti (saniyə)


def _sanitize_value(value, depth: int = 0):
    """
    Dəyəri rekursiv şəkildə sanitize edir.
    Nested dict/list-ləri də yoxlayır — yalnız top-level deyil.
    Depth limiti ilə çox dərin strukturları da qoruyur.
    """
    # Çox dərin strukturları qoru (infinite recursion-dan)
    if depth > 10:
        return "[çox dərin struktur — kəsildi]"

    if isinstance(value, str) and len(value) > 2000:
        return value[:2000] + "... [kəsildi]"
    elif isinstance(value, dict):
        return {k: _sanitize_value(v, depth + 1) for k, v in value.items()}
    elif isinstance(value, list):
        return [_sanitize_value(item, depth + 1) for item in value]
    else:
        return value


def validate_tool_result(result: dict) -> dict:
    """
    Safety mitigation: tool nəticəsini untrusted data kimi yoxlayır.
    Gözlənilməyən tip və ya quruluş varsa, xəta qaytarır.
    Nested dict/list-ləri də rekursiv sanitize edir.
    """
    # Nəticə dict olmalıdır
    if not isinstance(result, dict):
        return {
            "status": "error",
            "message": f"Tool gözlənilməz tip qaytardı: {type(result).__name__}. Dict gözlənilirdi."
        }

    # Status sahəsi olmalıdır
    if "status" not in result:
        return {
            "status": "error",
            "message": "Tool nəticəsində 'status' sahəsi yoxdur."
        }

    # Bütün dəyərləri rekursiv sanitize et (nested dict/list daxil)
    return _sanitize_value(result)


def validate_tool_args(tool_name: str, args: dict) -> str | None:
    """
    Safety mitigation: tool çağırılmadan əvvəl arqumentləri yoxlayır.
    Əgər problem varsa, xəta mesajı qaytarır; yoxdursa None qaytarır.
    """
    if tool_name == "search_flights":
        # Tarix formatı yoxlaması
        date = args.get("date", "")
        if date and (len(date) != 10 or date.count("-") != 2):
            return f"Yanlış tarix formatı: '{date}'. YYYY-MM-DD formatı gözlənilir."

    if tool_name == "search_hotels":
        nights = args.get("nights", 0)
        if not isinstance(nights, (int, float)) or nights <= 0:
            return f"Gecə sayı müsbət ədəd olmalıdır, verilən: {nights}"

        max_price = args.get("max_price_per_night", 0)
        if not isinstance(max_price, (int, float)) or max_price < 0:
            return f"Qiymət mənfi ola bilməz, verilən: {max_price}"

    if tool_name == "calculate":
        expr = args.get("expression", "")
        # Təhlükəli sözlər yoxlaması — code injection-dan qorunma
        dangerous_keywords = ["import", "exec", "eval", "open", "__", "os.", "sys."]
        for keyword in dangerous_keywords:
            if keyword in expr.lower():
                return f"Təhlükəli ifadə aşkarlandı: '{keyword}' icazə verilmir."

    return None  # Problem yoxdur


def build_system_prompt() -> str:
    """Agent üçün system prompt — agentə vəzifəsini izah edir."""
    return """Sən bir Trip Concierge agentsən. Sənin vəzifən istifadəçiyə səyahət planlaşdırmaqda kömək etməkdir.

Sənin 3 tool-un var:
1. search_flights — uçuş axtarışı
2. search_hotels — otel axtarışı  
3. calculate — riyazi hesablama

Bu tool-lardan istifadə edərək istifadəçinin məqsədini həll et.
Hansı tool-u, nə vaxt və hansı ardıcıllıqla çağıracağına özün qərar ver.
Büdcəyə uyğun ən yaxşı variantı seç.

Ən sonda cavabını YALNIZ aşağıdakı JSON formatında ver, əlavə mətn yazma:

```json
{
  "trip_plan": {
    "destination": "...",
    "dates": "...",
    "outbound_flight": {
      "flight_id": "...",
      "airline": "...",
      "route": "...",
      "departure": "...",
      "arrival": "...",
      "price_eur": ...
    },
    "return_flight": {
      "flight_id": "...",
      "airline": "...",
      "route": "...",
      "departure": "...",
      "arrival": "...",
      "price_eur": ...
    },
    "hotel": {
      "hotel_id": "...",
      "name": "...",
      "stars": ...,
      "rating": ...,
      "price_per_night_eur": ...,
      "nights": ...,
      "total_hotel_eur": ...
    },
    "cost_breakdown": {
      "outbound_flight_eur": ...,
      "return_flight_eur": ...,
      "hotel_total_eur": ...,
      "grand_total_eur": ...
    },
    "under_budget": true/false,
    "budget_eur": 600
  }
}
```"""



def select_working_model(client) -> str:
    """
    Köməkçi funksiya: Mövcud API key ilə işləyən ilk modeli seçir.
    404 (Tapılmadı) və ya 429 (Quota limit) olan modelləri keçir.
    """
    models_to_try = [
        MODEL_NAME,  # İstifadəçinin üstünlük verdiyi model (gemini-2.5-flash)
        "gemini-2.0-flash",
        "gemini-flash-latest",
        "gemini-2.0-flash-lite"
    ]
    
    print("Mövcud API key üçün model yoxlanılır...")
    for model in models_to_try:
        try:
            # Sadə və ucuz test çağırışı
            client.models.generate_content(
                model=model,
                contents="test",
            )
            print(f"  -> Uğurlu model seçildi: {model}")
            return model
        except Exception:
            continue
            
    # Heç biri işləməsə, default olaraq ilkini seç
    print(f"  -> Xəbərdarılıq: Heç bir model cavab vermədi. Default olaraq {MODEL_NAME} seçilir.")
    return MODEL_NAME


def run_agent(user_goal: str) -> dict | None:
    """
    Əsas agent loop. Gemini modeli ilə danışır, tool çağırışlarını idarə edir.
    Model özü qərar verir hansı tool-u çağırsın — biz hardcoded ardıcıllıq vermirik.
    """
    # API key yoxla
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("XƏTA: GEMINI_API_KEY mühit dəyişəni tapılmadı.")
        print("Zəhmət olmasa .env faylında API key-i təyin edin.")
        sys.exit(1)

    # Gemini client yarat
    client = genai.Client(api_key=api_key)

    # Dynamic model fallback
    active_model = select_working_model(client)

    # Tool-ları Gemini formatına çevir
    function_declarations = []
    for schema in TOOL_SCHEMAS:
        function_declarations.append(
            types.FunctionDeclaration(
                name=schema["name"],
                description=schema["description"],
                parameters=schema["parameters"],
            )
        )

    gemini_tools = [types.Tool(function_declarations=function_declarations)]

    # Söhbət tarixçəsi — modelin kontekstini saxlayır
    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_goal)]
        )
    ]

    system_instruction = build_system_prompt()

    print("=" * 60)
    print("TRIP CONCIERGE AGENT")
    print("=" * 60)
    print(f"\nİstifadəçi məqsədi: {user_goal}")
    print(f"Maksimum addım sayı: {MAX_STEPS}")
    print("-" * 60)

    # --- Agent Loop ---
    for step in range(1, MAX_STEPS + 1):
        print(f"\n--- Addım {step}/{MAX_STEPS} ---")

        # Retry mexanizmi — API xətası olsa yenidən cəhd edir
        response = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = client.models.generate_content(
                    model=active_model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        tools=gemini_tools,
                        system_instruction=system_instruction,
                        temperature=0.1,
                    ),
                )
                break  # Uğurlu oldu, loop-dan çıx
            except Exception as e:
                delay = RETRY_BASE_DELAY ** attempt  # Exponential backoff: 2s, 4s, 8s
                if attempt < MAX_RETRIES:
                    print(f"  ⚠ API xətası (cəhd {attempt}/{MAX_RETRIES}): {e}")
                    print(f"  {delay} saniyə gözləyib yenidən cəhd ediləcək...")
                    time.sleep(delay)
                else:
                    print(f"  ❌ API xətası (cəhd {attempt}/{MAX_RETRIES}): {e}")
                    print(f"  Bütün cəhdlər uğursuz oldu.")
                    return None

        if response is None:
            print("XƏTA: Cavab alınmadı.")
            return None

        # Cavab boşdursa, xəta
        if not response.candidates or not response.candidates[0].content.parts:
            print("XƏTA: Modeldən boş cavab gəldi.")
            return None

        # Cavab hissələrini yoxla
        parts = response.candidates[0].content.parts

        # Tool çağırışı varmı yoxla
        function_calls = [p for p in parts if p.function_call]

        if not function_calls:
            # Tool çağırışı yoxdur — model son cavabını verib
            final_text = ""
            for p in parts:
                if p.text:
                    final_text += p.text

            print(f"\nModel son cavabını verdi.")

            # JSON-u parse etməyə çalış
            structured_result = extract_json(final_text)
            if structured_result:
                # Çıxış sxemasını yoxla — modelin qaytardığı JSON düzgün formatlıdırmı?
                validation_error = validate_output_schema(structured_result)
                if validation_error:
                    print(f"\n⚠ Çıxış sxeması xətası: {validation_error}")
                    # Modelə yenidən cəhd etməsi üçün xəta mesajı göndər
                    # Bu step-i sərf etmir, sadecə modeldən düzgün format istəyir
                    print("  Modelə düzgün format istəyirik...")
                    contents.append(
                        types.Content(
                            role="model",
                            parts=[types.Part.from_text(text=final_text)]
                        )
                    )
                    contents.append(
                        types.Content(
                            role="user",
                            parts=[types.Part.from_text(
                                text=f"Cavabın JSON sxeması yanlışdır: {validation_error}. "
                                     "Zəhmət olmasa cavabını düzgün JSON formatında yenidən ver."
                            )]
                        )
                    )
                    continue  # Növbəti step-də yenidən cəhd et

                print("\n" + "=" * 60)
                print("STRUKTURLAŞDIRILMIŞ NƏTİCƏ:")
                print("=" * 60)
                print(json.dumps(structured_result, indent=2, ensure_ascii=False))
                return structured_result
            else:
                # Model JSON verməyibdi — yenidən cəhd etməsi üçün mesaj göndər
                print("\n⚠ Model JSON formatında cavab vermədi.")
                print("  Modelə JSON formatı istəyirik...")
                contents.append(
                    types.Content(
                        role="model",
                        parts=[types.Part.from_text(text=final_text)]
                    )
                )
                contents.append(
                    types.Content(
                        role="user",
                        parts=[types.Part.from_text(
                            text="Cavabın JSON formatında olmalıdır. "
                                 "Zəhmət olmasa nəticəni yalnız JSON olaraq ver."
                        )]
                    )
                )
                continue  # Növbəti step-də yenidən cəhd et

        # Tool çağırışlarını icra et
        # Modelin cavabını tarixçəyə əlavə et
        contents.append(response.candidates[0].content)

        tool_response_parts = []

        for fc_part in function_calls:
            fc = fc_part.function_call
            tool_name = fc.name
            tool_args = dict(fc.args) if fc.args else {}

            print(f"  Tool çağırışı: {tool_name}({json.dumps(tool_args, ensure_ascii=False)})")

            # Safety: arqumentləri yoxla
            validation_error = validate_tool_args(tool_name, tool_args)
            if validation_error:
                print(f"  ⚠ Arqument xətası: {validation_error}")
                result = {"status": "error", "message": validation_error}
            elif tool_name not in TOOL_MAP:
                print(f"  ⚠ Naməlum tool: {tool_name}")
                result = {"status": "error", "message": f"'{tool_name}' adlı tool mövcud deyil."}
            else:
                # Tool-u çağır
                try:
                    result = TOOL_MAP[tool_name](**tool_args)
                except Exception as e:
                    print(f"  ⚠ Tool xətası: {e}")
                    result = {"status": "error", "message": f"Tool icra xətası: {e}"}

            # Safety: nəticəni yoxla
            result = validate_tool_result(result)

            print(f"  Nəticə: {json.dumps(result, ensure_ascii=False, default=str)[:200]}...")

            tool_response_parts.append(
                types.Part.from_function_response(
                    name=tool_name,
                    response=result,
                )
            )

        # Tool nəticələrini tarixçəyə əlavə et
        contents.append(
            types.Content(
                role="user",
                parts=tool_response_parts
            )
        )

    # Step limit-ə çatdıq
    print(f"\n⚠ XƏBƏRDARLIQ: Maksimum addım sayına ({MAX_STEPS}) çatıldı.")
    print("Agent məqsədini tamamlaya bilmədi.")
    return {
        "status": "error",
        "message": f"Agent {MAX_STEPS} addımda məqsədi tamamlaya bilmədi.",
        "reason": "step_limit_reached"
    }


def validate_output_schema(result: dict) -> str | None:
    """
    Modelin qaytardığı JSON-un gözlənilən sxemaya uyğun olduğunu yoxlayır.
    Əgər problem varsa, xəta mesajı qaytarır; yoxdursa None qaytarır.
    Bu, modelin gözlənilməz formatda cavab verməsini aşkarlayır.
    """
    # trip_plan key-i olmalıdır
    if "trip_plan" not in result:
        return "'trip_plan' sahəsi JSON cavabında tapılmadı."

    plan = result["trip_plan"]
    if not isinstance(plan, dict):
        return "'trip_plan' dict olmalıdır."

    # Əsas sahələr yoxlanır
    required_keys = ["destination", "outbound_flight", "return_flight", "hotel", "cost_breakdown"]
    missing = [k for k in required_keys if k not in plan]
    if missing:
        return f"trip_plan içində bu sahələr yoxdur: {', '.join(missing)}"

    # cost_breakdown içində grand_total olmalıdır
    if "cost_breakdown" in plan and isinstance(plan["cost_breakdown"], dict):
        if "grand_total_eur" not in plan["cost_breakdown"]:
            return "cost_breakdown içində 'grand_total_eur' sahəsi yoxdur."

    return None  # Sxema düzgündür


def extract_json(text: str) -> dict | None:
    """
    Mətn içindən JSON blokunu çıxarır.
    ```json ... ``` bloku və ya düz JSON-u tanıyır.
    """
    import re

    # Əvvəlcə ```json ... ``` blokunu axtar
    json_match = re.search(r"```json\s*(.*?)\s*```", text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(1))
        except json.JSONDecodeError:
            pass

    # Düz JSON-u axtar — ilk { və son } arasını götür
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass

    return None


# --- Əsas giriş nöqtəsi ---
if __name__ == "__main__":
    # .env faylından API key oxu (əgər varsa)
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ[key.strip()] = value.strip()

    # İstifadəçi məqsədi
    goal = (
        "İstanbuldan Porto şəhərinə 3 günlük bir səyahət planla. "
        "Gediş tarixi 2025-09-15, dönüş tarixi 2025-09-18. "
        "Ümumi büdcə 600 avrodan az olmalıdır. "
        "Ən sərfəli uçuş və oteli seç, ümumi xərci hesabla."
    )

    result = run_agent(goal)

    if result:
        # Nəticəni fayla da yaz
        output_path = os.path.join(os.path.dirname(__file__), "output.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"\nNəticə {output_path} faylına yazıldı.")
    else:
        print("\nAgent xəta ilə dayandı.")
        sys.exit(1)
