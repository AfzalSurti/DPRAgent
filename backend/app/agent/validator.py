"""The validator: sends back any text whose numbers are not in the facts.

Rules:
1. Every number in the model's text (12, 12.5, 62%, 12+500, 08/05/2023) must come from the
   facts it was given (or from the section number / IRC code names in its own rule list).
2. No word from an old project (the BANNED list) may appear: this stops text from GDRPL's
   previous reports leaking into a new one.
3. The text must not be empty.
"""
import re

BANNED = ["Nagaland", "Mokokchung", "Mokakchung", "Zunheboto", "Chozuba", "Phek", "Losami", "Meluri",
          "Chakabama", "Kohima", "Guwahati", "702A", "Kezotown", "NHIDCL", "Haryana", "Neelambur",
          "Madukkarai", "Bible Hill", "Tuensang",
          # names from the LA, alignment and design reports in GDRPL's reference folder
          "Palanpur", "Banaskantha", "Banaskatha", "Chadotar", "Khemana", "Namtola", "Sonari", "Sapekheti", "Pedana", "Laxmipuram"]

NUM = re.compile(r"(?<![A-Za-z])(\d+(?:[.,]\d+)*(?:\+\d{1,3})?)")
# IRC / standard names carry numbers that are allowed anywhere
SAFE_PATTERNS = [r"IRC\s*[:\-]?\s*(?:SP\s*[:\-]?\s*)?\d+(?:\s*[-:]\s*\d{4})?", r"NH\s*-?\s*\d+[A-Z]?", r"SH\s*-?\s*\d+",
                 r"\b[Cc]hapter\s+\d+", r"\b[Tt]able\s+\d+(?:[.\-]\d+)*", r"\b[Ff]igure\s+\d+(?:[.\-]\d+)*",
                 r"\b[Ss]ections?\s*\d+[A-Za-z]?(?:\.\d+)*(?:\s*\(\s*[A-Za-z0-9]+\s*\))*", r"MoRT&H", r"\b\d(?:-| )?[Ll]ane", r"\b[Ss]tage[\s-]+[IVX\d]+",
                 # land acquisition notations (3a, 3A, 3D, 3G, 3E, 3(a)) and dated acts / notifications
                 r"\b3\(?[a-hjA-HJ]\)?(?![A-Za-z])", r"\b(?:Act|Notification|Rules|Regulations?|Sanhita)\s*,?\s*(?:of\s*)?(?:18|19|20)\d\d",
                 r"\b[Ss]ection\s*\d+\s*\(?[A-Za-z0-9]*\)?", r"\bLOS\s*[A-F]\b", r"\bEIRR|FIRR\b"]


def _flatten(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(k, out)
            _flatten(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _flatten(v, out)
    elif obj is not None:
        out.append(obj)
    return out


def _variants(x: float):
    vs = {x, round(x), round(x, 1), round(x, 2), round(x, 3)}
    if x != 0:
        vs |= {round(x * 1000), round(x / 1000, 3)}   # km <-> m
    return {float(v) for v in vs}


def allowed_numbers(facts: dict, extra_text: str = "") -> set[float]:
    allowed = set()
    for v in _flatten(facts, []):
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            allowed |= _variants(float(v))
        else:
            for m in NUM.findall(str(v)):
                allowed |= _num_values(m)
    for m in NUM.findall(extra_text):
        allowed |= _num_values(m)
    return allowed


def _num_values(token: str) -> set[float]:
    """'12+500' -> {12.5, 12, 500}; '1,14,014' -> {114014}; '08/05/2023' parts handled by caller."""
    vals = set()
    if "+" in token:
        km, m = token.split("+", 1)
        try:
            vals.add(float(km) + float(m) / 1000.0)
            vals |= {float(km), float(m)}
        except ValueError:
            pass
        return {v for x in vals for v in _variants(x)}
    t = token.replace(",", "")
    try:
        x = float(t)
        return _variants(x)
    except ValueError:
        return vals


def numbers_in(text: str) -> list[str]:
    clean = text
    for pat in SAFE_PATTERNS:
        clean = re.sub(pat, " ", clean)
    # dates: split into parts (each part must be allowed)
    toks = []
    for m in NUM.findall(clean):
        toks.append(m.rstrip(".,"))
    return [t for t in toks if t]


def validate(text: str, facts: dict, extra_allowed_text: str = "") -> dict:
    problems = []
    if not text or not text.strip():
        problems.append("The text is empty.")
    allowed = allowed_numbers(facts, extra_allowed_text)
    bad = []
    for tok in numbers_in(text):
        vals = _num_values(tok)
        if not vals:
            continue
        if not (vals & allowed):
            bad.append(tok)
    if bad:
        problems.append("Numbers not found in the facts: " + ", ".join(sorted(set(bad))[:20]))
    banned = [w for w in BANNED if re.search(r"\b" + re.escape(w) + r"\b", text, re.I)]
    if banned:
        problems.append("Mentions another project: " + ", ".join(banned))
    return {"ok": not problems, "problems": problems, "bad_numbers": sorted(set(bad)), "banned": banned}
