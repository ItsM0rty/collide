"""Drop any fact whose quote is not on the page it cites."""
import re


def squash(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def numbers(text):
    return [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]


def problem(fact, well):
    """Return why a fact cannot be trusted, or None."""
    doc = next((d for d in well["docs"] if d["id"] == fact.get("doc")), None)
    if not doc:
        return "cites a document that does not exist"
    lines = doc["pages"].get(str(fact.get("page")))
    if lines is None:
        return "cites a page that does not exist"
    quote = squash(fact.get("quote", ""))
    if not quote or not any(quote in squash(line) for line in lines):
        return "quote is not on the cited page"
    try:
        value = float(fact["value"])
    except (KeyError, TypeError, ValueError):
        return "value is not a number"
    if value not in numbers(quote):
        return "value is not in the quote"
    return None


def verify(facts, well):
    kept, rejected = {}, []
    for fact in facts:
        why = problem(fact, well) if isinstance(fact, dict) else "not an object"
        if why is None and fact.get("field") in kept:
            why = "duplicate field"
        if why:
            rejected.append({"fact": fact, "why": why})
        else:
            kept[fact["field"]] = {**fact, "value": float(fact["value"])}
    return kept, rejected
