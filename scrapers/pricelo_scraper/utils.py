"""Shared parsing helpers: TND prices + PrestaShop stock signals."""
import re

_PRICE_RE = re.compile(r"([\d\s\u00a0\u202f.,]+)")
_OUT = re.compile(r"rupture|hors stock|out of stock|épuisé|indisponible", re.I)
_PRE = re.compile(r"arrivage|précommande|precommande|dans \d+\s*jours|sur commande", re.I)
_IN = re.compile(r"en stock|disponible|add to cart|ajouter au panier", re.I)


def parse_price_tnd(text: str | None) -> float | None:
    """Parse '1 759 DT' | '10 999,000 TND' | '0 DT' -> float. Returns None if unparseable.

    Note: '0 DT' on some stores means hidden/unpriced — caller decides; we return 0.0
    so the pipeline can mark it out/unknown instead of dropping silently.
    """
    if not text:
        return None
    # Strip currency words first
    cleaned = re.sub(r"(DT|TND|د\.?ت\.?)", " ", text, flags=re.I)
    m = _PRICE_RE.search(cleaned)
    if not m:
        return None
    num = m.group(1)
    # Tunisian format: narrow nbsp/thin spaces as thousands sep, comma as decimal or thousands
    num = num.replace("\u00a0", "").replace("\u202f", "").replace(" ", "")
    # '10,999.000' or '10999,000' -> handle: if both . and , present, assume , = thousands? Actually
    # PrestaShop TN uses '10 999,000' meaning 10999.000. Normalize: remove dots used as thousands,
    # turn last comma into dot.
    if "," in num and "." in num:
        # e.g. 1,234.567 -> remove commas
        if num.rfind(",") < num.rfind("."):
            num = num.replace(",", "")
        else:
            num = num.replace(".", "").replace(",", ".")
    elif "," in num:
        # '10999,000' or '1 234,50' -> comma is decimal sep
        # but '1,234' (no decimals) could be thousands; treat trailing ,000 as decimal anyway (same value)
        num = num.replace(",", ".")
    try:
        return float(num)
    except ValueError:
        return None


def classify_stock(*texts: str | None) -> str:
    """Return in | out | preorder | unknown from button/availability snippets."""
    blob = " | ".join(t for t in texts if t)
    if not blob.strip():
        return "unknown"
    if _PRE.search(blob):
        return "preorder"
    if _OUT.search(blob):
        return "out"
    if _IN.search(blob):
        return "in"
    return "unknown"
