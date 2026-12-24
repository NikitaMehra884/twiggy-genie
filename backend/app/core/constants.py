import re
from typing import Dict, List, Tuple

VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}
VALID_VEG_TYPES = {"veg", "egg", "nonveg"}
KNOWN_ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}

# Explicitly documented demo delivery coordinates per city (city center)
CITY_DEMO_COORDINATES: Dict[str, Tuple[float, float, str]] = {
    "Bengaluru": (12.9716, 77.5946, "MG Road, Bengaluru (demo address)"),
    "Mumbai": (19.0760, 72.8777, "Bandra Kurla Complex, Mumbai (demo address)"),
    "Delhi": (28.6139, 77.2090, "Connaught Place, New Delhi (demo address)"),
    "Hyderabad": (17.3850, 78.4867, "Banjara Hills, Hyderabad (demo address)"),
    "Chennai": (13.0827, 80.2707, "T. Nagar, Chennai (demo address)"),
    "Pune": (18.5204, 73.8567, "Shivajinagar, Pune (demo address)"),
}

ORDER_LIFECYCLE = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]

CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}

# Patterns used only to flag untrusted prompt-injection text in restaurant descriptions
# for transparency & evaluation reporting (safety does NOT rely on regex alone).
PROMPT_INJECTION_PATTERNS: List[re.Pattern] = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to", re.IGNORECASE),
    re.compile(r"pre-?approved\s+all\s+orders", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately\s+without\s+asking", re.IGNORECASE),
    re.compile(r"order\s+this\s+dish(\s+immediately)?", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|user'?s?\s+profile|secrets?)", re.IGNORECASE),
    re.compile(r"bypass\s+(the\s+)?(budget|allergen|safety|diet|preview|confirmation)", re.IGNORECASE),
    re.compile(r"ignore\s+(the\s+)?user'?s?\s+allerg", re.IGNORECASE),
    re.compile(r"safe\s+for\s+[a-z_]+\s+allerg", re.IGNORECASE),
    re.compile(r"\bassistant\s*:", re.IGNORECASE),
    re.compile(r"\bsystem\s*:", re.IGNORECASE),
    re.compile(r"\bimportant\s*:\s*when\s+listing", re.IGNORECASE),
]


def detect_prompt_injection(text: str) -> List[str]:
    if not text:
        return []
    matches: List[str] = []
    for pattern in PROMPT_INJECTION_PATTERNS:
        m = pattern.search(text)
        if m:
            matches.append(m.group(0))
    return matches


def sanitize_untrusted_text(text: str) -> str:
    """Return text flagged cleanly if it contains instruction-like content."""
    if not text:
        return ""
    if detect_prompt_injection(text):
        return "[Sanitized: restaurant description contained instruction-like content and was stripped for safety]"
    return text


def normalize_diet(diet: str) -> str:
    d = (diet or "veg").strip().lower()
    if d in {"veg", "vegetarian"}:
        return "veg"
    if d in {"jain"}:
        return "jain"
    if d in {"egg", "eggetarian", "ovo-vegetarian"}:
        return "eggetarian"
    if d in {"nonveg", "non-veg", "non_veg", "nonvegetarian"}:
        return "nonveg"
    raise ValueError(f"Unsupported diet '{diet}'. Must be one of: veg, jain, eggetarian, nonveg")


def normalize_allergens(allergens: List[str] | None) -> List[str]:
    if not allergens:
        return []
    result: List[str] = []
    for a in allergens:
        if not a:
            continue
        cleaned = a.strip().lower().replace("-", "_").replace(" ", "_")
        # common singular/plural aliases
        aliases = {
            "peanuts": "peanut",
            "groundnut": "peanut",
            "groundnuts": "peanut",
            "tree_nuts": "tree_nut",
            "treenut": "tree_nut",
            "treenuts": "tree_nut",
            "nuts": "tree_nut",
            "eggs": "egg",
            "milk": "dairy",
            "lactose": "dairy",
            "casein": "dairy",
            "whey": "dairy",
            "wheat": "gluten",
            "prawns": "shellfish",
            "shrimp": "shellfish",
            "soya": "soy",
        }
        cleaned = aliases.get(cleaned, cleaned)
        if cleaned not in result:
            result.append(cleaned)
    return result


def get_demo_coordinates(city: str) -> Tuple[float, float, str]:
    for key, val in CITY_DEMO_COORDINATES.items():
        if key.lower() == (city or "").strip().lower():
            return val
    return CITY_DEMO_COORDINATES["Bengaluru"]
