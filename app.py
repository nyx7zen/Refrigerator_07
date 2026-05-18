import json
import re
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_VISION_MODEL = "google/gemini-3.1-flash-lite"
DEFAULT_RECIPE_MODEL = "deepseek/deepseek-v4-flash:free"
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def get_model_config(env: dict[str, str]) -> dict[str, str]:
    return {
        "vision_model": env.get("OPENROUTER_VISION_MODEL", DEFAULT_VISION_MODEL),
        "recipe_model": env.get("OPENROUTER_RECIPE_MODEL", DEFAULT_RECIPE_MODEL),
    }


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def text_response(handler: BaseHTTPRequestHandler, status: int, content: str, content_type: str) -> None:
    body = content.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", f"{content_type}; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def parse_json_object(content: str) -> dict:
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, flags=re.DOTALL)
    if fenced:
        return json.loads(fenced.group(1))

    start = content.find("{")
    end = content.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(content[start : end + 1])

    raise ValueError("Model response did not contain a JSON object.")


def normalize_analysis(raw_content: str) -> dict:
    parsed = parse_json_object(raw_content)
    ingredients = parsed.get("ingredients")
    if not isinstance(ingredients, list):
        ingredients = []

    normalized_ingredients = []
    for item in ingredients:
        if not isinstance(item, dict):
            continue
        confidence = item.get("confidence", 0)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0
        normalized_ingredients.append(
            {
                "name": str(item.get("name", "")).strip(),
                "quantity": str(item.get("quantity", "")).strip(),
                "confidence": max(0, min(1, confidence)),
                "notes": str(item.get("notes", "")).strip(),
            }
        )

    unrecognized = parsed.get("unrecognized_items", [])
    if not isinstance(unrecognized, list):
        unrecognized = []

    return {
        "ingredients": [item for item in normalized_ingredients if item["name"]],
        "unrecognized_items": [str(item) for item in unrecognized if str(item).strip()],
    }


def normalize_recipes(raw_content: str) -> dict:
    parsed = parse_json_object(raw_content)
    recipes = parsed.get("recipes")
    if not isinstance(recipes, list):
        recipes = []

    normalized_recipes = []
    for recipe in recipes:
        if not isinstance(recipe, dict):
            continue

        steps = recipe.get("steps", [])
        tips = recipe.get("tips", [])
        available = recipe.get("available_ingredients", [])
        missing = recipe.get("missing_ingredients", [])

        try:
            cooking_time = int(recipe.get("cooking_time_minutes", 0))
        except (TypeError, ValueError):
            cooking_time = 0

        try:
            servings = int(recipe.get("servings", 1))
        except (TypeError, ValueError):
            servings = 1

        normalized_recipes.append(
            {
                "title": str(recipe.get("title", "")).strip(),
                "summary": str(recipe.get("summary", "")).strip(),
                "available_ingredients": [str(item).strip() for item in available if str(item).strip()]
                if isinstance(available, list)
                else [],
                "missing_ingredients": [str(item).strip() for item in missing if str(item).strip()]
                if isinstance(missing, list)
                else [],
                "cooking_time_minutes": max(0, cooking_time),
                "difficulty": str(recipe.get("difficulty", "")).strip(),
                "servings": max(1, servings),
                "steps": [str(item).strip() for item in steps if str(item).strip()] if isinstance(steps, list) else [],
                "tips": [str(item).strip() for item in tips if str(item).strip()] if isinstance(tips, list) else [],
            }
        )

    return {"recipes": [recipe for recipe in normalized_recipes if recipe["title"] and recipe["steps"]]}


def validate_ingredients(ingredients: object) -> list[dict[str, str]]:
    if not isinstance(ingredients, list):
        return []

    validated = []
    for item in ingredients:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        validated.append(
            {
                "name": name,
                "quantity": str(item.get("quantity", "")).strip(),
                "notes": str(item.get("notes", "")).strip(),
            }
        )
    return validated


def call_openrouter(api_key: str, image_data_url: str, vision_model: str) -> dict:
    prompt = """
You are analyzing a refrigerator photo for a cooking app.
Identify only edible food ingredients visible in the image.
Exclude containers, shelves, packaging, utensils, and non-food objects.
Estimate quantity and condition only when visible.
Use low confidence for uncertain items.
Return only valid JSON with this exact shape:
{
  "ingredients": [
    {"name": "ingredient name in Korean", "quantity": "estimated amount", "confidence": 0.0, "notes": "short Korean note"}
  ],
  "unrecognized_items": ["short Korean description"]
}
""".strip()

    payload = {
        "model": vision_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": 800,
    }

    request = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json; charset=utf-8",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Refrigerator Step 1",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        error_body = error.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(error_body)
        except json.JSONDecodeError:
            detail = error_body
        return {"ok": False, "status": error.code, "model_requested": vision_model, "error": detail}
    except Exception as error:
        return {"ok": False, "status": 500, "model_requested": vision_model, "error": f"{type(error).__name__}: {error}"}

    content = body.get("choices", [{}])[0].get("message", {}).get("content") or ""
    try:
        analysis = normalize_analysis(content)
    except Exception as error:
        return {
            "ok": False,
            "status": 502,
            "error": f"Could not parse model JSON: {error}",
            "raw_content": content,
        }

    return {
        "ok": True,
        "model_requested": vision_model,
        "model_returned": body.get("model"),
        "usage": body.get("usage"),
        "analysis": analysis,
    }


def call_recipe_model(api_key: str, ingredients: list[dict[str, str]], conditions: dict, recipe_model: str) -> dict:
    prompt = f"""
Create 3 practical Korean recipes for a refrigerator recipe app.

Available ingredients JSON:
{json.dumps(ingredients, ensure_ascii=False)}

User conditions JSON:
{json.dumps(conditions, ensure_ascii=False)}

Rules:
- Prioritize available ingredients.
- List missing ingredients separately.
- Do not include excluded ingredients or allergy ingredients.
- Use safe beginner-friendly cooking steps.
- Return Korean text.
- Return only valid JSON. Do not include markdown.

JSON shape:
{{
  "recipes": [
    {{
      "title": "레시피 이름",
      "summary": "짧은 설명",
      "available_ingredients": ["ingredient"],
      "missing_ingredients": ["ingredient"],
      "cooking_time_minutes": 15,
      "difficulty": "쉬움",
      "servings": 1,
      "steps": ["step in Korean"],
      "tips": ["tip in Korean"]
    }}
  ]
}}
""".strip()

    payload = {
        "model": recipe_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "max_tokens": 1800,
    }

    request = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json; charset=utf-8",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Refrigerator Step 2",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        error_body = error.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(error_body)
        except json.JSONDecodeError:
            detail = error_body
        return {"ok": False, "status": error.code, "model_requested": recipe_model, "error": detail}
    except Exception as error:
        return {"ok": False, "status": 500, "model_requested": recipe_model, "error": f"{type(error).__name__}: {error}"}

    content = body.get("choices", [{}])[0].get("message", {}).get("content") or ""
    if not content.strip():
        return {
            "ok": False,
            "status": 502,
            "error": "Recipe model returned an empty content response.",
            "raw_response": body,
        }
    try:
        recipe_result = normalize_recipes(content)
    except Exception as error:
        return {
            "ok": False,
            "status": 502,
            "error": f"Could not parse recipe JSON: {error}",
            "raw_content": content,
        }

    excluded_text = " ".join(
        str(value)
        for key, value in conditions.items()
        if key in ("excluded_ingredients", "allergies") and value
    )
    excluded_terms = [term.strip() for term in re.split("[,/\n]", excluded_text) if term.strip()]
    if excluded_terms:
        filtered_recipes = []
        for recipe in recipe_result["recipes"]:
            recipe_text = json.dumps(recipe, ensure_ascii=False)
            if not any(term in recipe_text for term in excluded_terms):
                filtered_recipes.append(recipe)
        recipe_result["recipes"] = filtered_recipes

    return {
        "ok": True,
        "model_requested": recipe_model,
        "model_returned": body.get("model"),
        "usage": body.get("usage"),
        "recipe_result": recipe_result,
    }


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            html = (ROOT / "index.html").read_text(encoding="utf-8")
            text_response(self, 200, html, "text/html")
            return
        if self.path == "/api/config":
            env = load_env(ROOT / ".env")
            json_response(self, 200, {"ok": True, **get_model_config(env)})
            return
        json_response(self, 404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        if self.path not in ("/api/recognize", "/api/recipes"):
            json_response(self, 404, {"ok": False, "error": "Not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            json_response(self, 400, {"ok": False, "error": "Invalid Content-Length."})
            return
        if length <= 0:
            json_response(self, 400, {"ok": False, "error": "Request body is empty."})
            return
        if length > MAX_IMAGE_BYTES * 2:
            json_response(self, 413, {"ok": False, "error": "Request body is too large."})
            return

        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            json_response(self, 400, {"ok": False, "error": "Invalid JSON body."})
            return

        env = load_env(ROOT / ".env")
        api_key = env.get("OPENROUTER_API_KEY") or env.get("OPENAI_API_KEY")
        if not api_key:
            json_response(self, 500, {"ok": False, "error": "OPENROUTER_API_KEY is missing in .env."})
            return
        model_config = get_model_config(env)

        if self.path == "/api/recipes":
            ingredients = validate_ingredients(payload.get("ingredients", []))
            if not ingredients:
                json_response(self, 400, {"ok": False, "error": "At least one ingredient is required."})
                return
            conditions = payload.get("conditions", {})
            if not isinstance(conditions, dict):
                conditions = {}
            result = call_recipe_model(api_key, ingredients, conditions, model_config["recipe_model"])
            json_response(self, 200 if result["ok"] else result.get("status", 500), result)
            return

        image_data_url = payload.get("image_data_url", "")
        if not isinstance(image_data_url, str) or not image_data_url.startswith("data:image/"):
            json_response(self, 400, {"ok": False, "error": "A data URL image is required."})
            return

        result = call_openrouter(api_key, image_data_url, model_config["vision_model"])
        json_response(self, 200 if result["ok"] else result.get("status", 500), result)

    def log_message(self, format: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 8000), AppHandler)
    model_config = get_model_config(load_env(ROOT / ".env"))
    print("Refrigerator app running at http://127.0.0.1:8000")
    print(f"Vision model: {model_config['vision_model']}")
    print(f"Recipe model: {model_config['recipe_model']}")
    server.serve_forever()


if __name__ == "__main__":
    main()
