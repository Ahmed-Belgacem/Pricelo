"""Canonical-product normalizer (P0): brand + model key + category guess + match.

Usage:
    python -m normalizer.normalize            # match all unmatched offers
    python -m normalizer.normalize --dry-run  # preview only

Matching rule (P0, strict): two offers are the SAME product only when they
agree on every discriminating spec (per-category "match key"). Trigram title
similarity is used only to pick the best candidate among same-key rows, never
as a gate by itself. This prevents different SKUs (RTX 5060 vs RTX 5090, 24.5"
vs 27", 9900X vs 9900X3D, GAMING TRIO vs VENTUS 3X) from merging.

Rust-ready boundary: pure functions (normalize_brand/model, guess_category,
extract_match_key) with no DB in the hot path; DB code isolated in
match_unmatched().
"""
import argparse
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scrapers"))

BRANDS = [
    "msi", "asus", "gigabyte", "sapphire", "zotac", "palit", "pny", "inno3d",
    "powercolor", "xfx", "amd", "intel", "nvidia", "lenovo", "hp", "dell",
    "acer", "apple", "samsung", "lg", "corsair", "kingston", "crucial",
    "seagate", "western digital", "logitech", "redragon", "spirit of gamer",
    "dowinx", "horion", "hikvision", "iiyama", "chuwi", "philips", "viewsonic",
    "cooler master", "nzxt", "havit", "trust", "aqirys", "phanteks",
    "xtrfy", "antec", "bluestork", "advance", "thermaltake", "deepcool",
    "arctic", "lian li", "razer", "hyper-x", "genesis", "adata", "a-data",
    "teamgroup", "t-force", "goodram", "silicon power", "g-skill", "aoc",
    "benq", "sony", "toshiba", "mars gaming", "t-wolf", "m.red", "white shark",
    "mega pc", "inca", "aerocool", "abkoncore", "sandberg", "azza",
    "epomaker", "the g-lab", "raidmax", "starwave", "thermalright",
    "attack shark", "aula", "monsgear", "fractal", "konix",
    "barracuda", "seagate barracuda",
    "segoter", "segotep", "inter-tech", "argus", "arktek", "aircooling",
    "addlink", "agi", "aiwa", "ajazz", "atk", "aopen", "asrock",
    "apexforge", "evga", "icemark", "logilink", "maxsun", "montech",
    "rockfish", "sades", "silentium pc", "somic", "valkyrie", "vgen",
    "wegame", "winmix", "xtrike me",
    "skullcandy", "8bitdo", "anker", "akg", "alienware", "beyerdynamic",
    "be quiet", "cidoo", "colorful", "dahua", "d-link", "dji", "elgato",
    "emeet", "empousa", "endgame", "epson", "eshark", "fanxiang", "fifine",
    "fpmax", "gameon", "gank", "glorious", "gravastar", "gulikit", "havn",
    "hkc", "hyte", "imation", "insta360", "intenso", "jbl", "jonsbo",
    "kfa2", "kingbank", "kolink", "lamzu", "lc-power", "machenike",
    "maxbook", "monsgeek", "mytrix", "njoy", "noctua", "ocpc", "optiview",
    "ozone", "patriot", "rapoo", "rode", "sbox", "seasonic", "sennheiser",
    "sharkoon", "sk hynix", "skyloong", "ssupd", "steelseries",
    "thermal grizzly", "titan", "tp-link", "tryx", "twinmos", "ugreen",
    "uniview", "wooting", "xpg", "yoda", "zephyr", "zoook",
]

# Canonicalize store-specific brand spellings so the same brand always
# normalizes to one token (crucial for cross-store matching).
BRAND_ALIAS = {
    "coolermaster": "cooler master",
    "spirit": "spirit of gamer",
    "adata": "a-data",
    "hyperx": "hyper-x",
    "lian-li": "lian li",
    "lianli": "lian li",
    "teamgroup": "t-force",
    "mega pc": "mega pc",
    "megapc": "mega pc",
    "inca": "inca",
    "aerocool": "aerocool",
    "abkoncore": "abkoncore",
    "sandberg": "sandberg",
    "azza": "azza",
    "epomaker": "epomaker",
    "theg-lab": "the g-lab",
    "the g lab": "the g-lab",
    "raidmax": "raidmax",
    "starwave": "starwave",
    "thermalright": "thermalright",
    "attackshark": "attack shark",
    "attack shark": "attack shark",
    "aula": "aula",
    "monsgear": "monsgear",
    "mons gear": "monsgear",
    "fractal": "fractal",
    "fractal design": "fractal",
    "konix": "konix",
    "segotep": "segoter",
    "inter-tech": "inter-tech",
    "intertech": "inter-tech",
    "argus": "inter-tech",
    "arktek": "arktek",
    "aircooling": "aircooling",
    "addlink": "addlink",
    "agi": "agi",
    "aiwa": "aiwa",
    "ajazz": "ajazz",
    "atk": "atk",
    "aopen": "aopen",
    "asrock": "asrock",
    "apexforge": "apexforge",
    "evga": "evga",
    "logilink": "logilink",
    "maxsun": "maxsun",
    "montech": "montech",
    "rockfish": "rockfish",
    "sades": "sades",
    "silentium pc": "silentium pc",
    "silentiumpc": "silentium pc",
    "somic": "somic",
    "valkyrie": "valkyrie",
    "vgen": "vgen",
    "wegame": "wegame",
    "winmix": "winmix",
    "xtrike me": "xtrike me",
    "xtrike-me": "xtrike me",
    "be quiet": "be quiet",
    "g.skill": "g-skill",
    "teamproup": "t-force",
    "gameon": "gameon",
    "skullcandy": "skullcandy",
    "8bitdo": "8bitdo",
    "anker": "anker",
    "alienware": "alienware",
    "beyerdynamic": "beyerdynamic",
    "cidoo": "cidoo",
    "colorful": "colorful",
    "dahua": "dahua",
    "d-link": "d-link",
    "dlink": "d-link",
    "dji": "dji",
    "elgato": "elgato",
    "emeet": "emeet",
    "empousa": "empousa",
    "endgame": "endgame",
    "epson": "epson",
    "eshark": "eshark",
    "fanxiang": "fanxiang",
    "fifine": "fifine",
    "fpmax": "fpmax",
    "glorious": "glorious",
    "gravastar": "gravastar",
    "gulikit": "gulikit",
    "havn": "havn",
    "hkc": "hkc",
    "hyte": "hyte",
    "imation": "imation",
    "insta360": "insta360",
    "intenso": "intenso",
    "jbl": "jbl",
    "jonsbo": "jonsbo",
    "kfa2": "kfa2",
    "kingbank": "kingbank",
    "kolink": "kolink",
    "lamzu": "lamzu",
    "lc-power": "lc-power",
    "machenike": "machenike",
    "maxbook": "maxbook",
    "monsgeek": "monsgeek",
    "mytrix": "mytrix",
    "njoy": "njoy",
    "noctua": "noctua",
    "ocpc": "ocpc",
    "optiview": "optiview",
    "ozone": "ozone",
    "patriot": "patriot",
    "rapoo": "rapoo",
    "rode": "rode",
    "sbox": "sbox",
    "seasonic": "seasonic",
    "sennheiser": "sennheiser",
    "sharkoon": "sharkoon",
    "sk hynix": "sk hynix",
    "skyloong": "skyloong",
    "ssupd": "ssupd",
    "steelseries": "steelseries",
    "thermal grizzly": "thermal grizzly",
    "titan": "titan",
    "tp-link": "tp-link",
    "tplink": "tp-link",
    "tryx": "tryx",
    "twinmos": "twinmos",
    "ugreen": "ugreen",
    "uniview": "uniview",
    "wooting": "wooting",
    "xpg": "xpg",
    "zephyr": "zephyr",
    "zoook": "zoook",
}

GPU_RE = re.compile(r"(?i)\b(rtx|gtx|rx|radeon|arc|gt)\s*[- ]?([a-z0-9]+)?\s*(\d{3,4})?\s*([a-z]{1,3})?\s*(\d{1,3})?\s*g(?:b)?\b")
# Chipset only: "RTX 5070 Ti", "RX 9060 XT", "Arc A580", "GTX 1650", "GT 730"
GPU_CHIPSET_RE = re.compile(r"(?i)\b(rtx|gtx|gt|rx|radeon|arc)\s*(\d{3,4})\b")
CPU_RE = re.compile(
    r"(?i)\b(?:"
    r"ryzen[^0-9]{0,10}?(?:\d{1,3})?[\s-]?(\d)(?:[\s-]+(?:ai\s+)?max\s*)?(\d{3,4})[a-z0-9]*|"
    r"(?:intel\s+)?ultra[\s-]*([3579])(?:[\s-]*\d{3})[a-z0-9]*|"
    # i3/i5/i7/i9 (or "Celeron"/"Pentium" spelled out): require a digit run so
    # the bare brand word "Intel"/"AMD" is never captured as a CPU key.
    r"(?:\bcore\s+)?i[3579](?:[\s-]?\d{0,5})?[a-z-]*|"
    r"\bryzen\s+([5-9]|[12])\b|\br([579])\b|"
    r"\b(?:celeron|pentium(?:\s+gold)?)\s+[a-z]?\d{3,4}[a-z0-9]*(?=\b)"
    r")"
)
VRAM_RE = re.compile(r"(?i)\b(\d{1,3})\s*(?:go|gb)\b")
# Screen-size quotes: straight " , curly “ ” , double-prime ″ , prime ′ , and
# ASCII apostrophe runs ('  ''). PrestaShop titles (megapc.mytek) use ″.
SIZE_RE = re.compile(r"(\d{2}(?:\.\d)?)\s*(?:[\"″′'“”´]|pouces)")
REFRESH_RE = re.compile(r"(\d{2,3})\s*hz", re.I)
# Model codes: runs mixing letters + a 2+ digit run, enough to pin a SKU
# ("255f", "e20", "g27c4", "xub2493hs", "ls6670", "g502hero").
MODEL_CODE_RE = re.compile(
    r"(?i)\b(?:[a-z]{1,6}\d{2,5}[a-z0-9]*|\d{2,5}[a-z]{1,4}[a-z0-9]*)\b"
)
MODEL_CODE_HYPHEN_RE = re.compile(
    r"(?i)\b[a-z]{2,8}-[a-z]{2,6}\d{0,3}\b"
)
# Generic GPU board words that carry no SKU meaning here.
BOARD_STOP = {
    "geforce", "nvidia", "oc", "rgb", "white", "black", "noir", "blanc",
    "ventus",  # keep! it's the model family — do NOT drop
}
# Actually VENTUS *is* the family; don't stop it. Only drop brand+boilerplate.
BOARD_STOP = {"geforce", "nvidia", "oc", "rgb", "white", "black", "noir", "blanc"}
# RAM / SSD boilerplate for their keys
DDR_RE = re.compile(r"\bddr([45])\b", re.I)
NVME_RE = re.compile(r"\b(nvme|sata|pcie|sata iii|m\.2)\b", re.I)


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def normalize_brand(title: str, hint: str = "") -> str:
    t = _strip_accents((hint + " " + title).lower())
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    for b in BRANDS:
        if re.search(rf"\b{re.escape(b)}\b", t):
            return BRAND_ALIAS.get(b, b)
    # Loose alias fallback (no spaces, e.g. "coolermaster")
    solid = t.replace(" ", "")
    for b in BRANDS:
        if b.replace(" ", "") == solid.split(" ")[0] or b.replace(" ", "") in solid:
            return BRAND_ALIAS.get(b, b)
    return (hint or "").strip().lower() or ""


def normalize_model(title: str) -> str:
    """Lowercase, de-accent, collapse spaces, strip color/storage suffixes noise."""
    t = _strip_accents(title.lower())
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\b(black|blanc|noir|white|gaming|tunisie|tnd|dt|pack)\b[\s\-]*", "", t)
    # Strip leading category words (chaise, souris, casque, etc.) — these are
    # category signals, not model identifiers, and hurt cross-store matching.
    t = re.sub(r"^(?:chaise|souris|casque|boitier|clavier|micro|webcam|ecran|monitor)\s+", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" -")
    return t[:300]


# Real-laptop series markers: used to pivot "PC Gamer X" titles toward
# pc-laptop when they carry a laptop form factor (screen size or a known
# laptop series) instead of a desktop tower. NOTE: no bare screen-size
# alternative here — "\d{2}\" / "27 pouces" shows up in monitor titles and
# must be handled by the literal Écran rule, not the series rule.
LAPTOP_SERIES_RE = re.compile(
    r"(?i)\b(?:"
    r"rog[^,]{0,12}\bg1[0-9]|rog[^,]{0,12}\bg[0-9]{3}|"
    r"tuf gaming f1[0-9]|legion\s+(?:[579](?:\s|\b)|[579]i\s|pro\s|y\d+[a-z]*\b)|nitro\s+v\s*(?:15|16|17)|"
    r"predator\s+(?:helios|triton)|omen\s+(?:15|16|17)\b|zephyrus|"
    r"flow[ ]?x1[0-9]|g614|g634|"
    r"ideapad\s+gaming\s+3|ideapad|thinkpad|thinkbook|loq\b|swift\s+(?:go\b|\d{2})|"
    r"aspire\s+[a-z0-9]+|victus\b|satellite\s+[a-z]|inspiron|latitude|"
    r"elitebook|probook|zenbook|vivobook|predator\s*hunter|"
    r"thin\s+\d{2}[a-z]*|cyborg\s+\d{2}[a-z]*|katana\s+\d{2}[a-z]*|sword\s+\d{2}[a-z]*|"
    r"raider\s+[a-z]{0,3}\d{2}[a-z]*|vector\s+\d{2}[a-z]*|titan\s+(?:gt)?\d{2}[a-z]*|pulse\s+\d{2}[a-z]*|"
    r"stealth\s+\d{2}[a-z]*|bravo\s+\d{2}[a-z]*|alpha\s+\d{2}[a-z]*"
    r")\b"
)

# A screen that *leads* the title is authoritative ("Écran Tactile…",
# "Ecran Gamer 27 pouces…") — real machines never start with the word for
# monitor. Only an anchored, start-of-title match counts: mid-title
# "… + Ecran MAG" in a "Full Set Up" bundle is the bundled screen, not a
# monitor product.
SCREEN_LEAD_RE = re.compile(r"^\s*(?:écran|ecran|Écran|Ecran|monitor|moniteur)\b")

# Store-specific custom build brands — these PCs are unique to one store
# and must not be classified as generic "pc-desktop".
CUSTOM_BUILD_BRANDS = {"mega pc", "config pc amd", "config pc intel"}


def guess_category(title: str, url_hint: str = "") -> str:
    """Best-effort category for a title.

    Precedence: STRONG title words → URL path hint (resolves ambiguous
    titles only) → WEAK component hints (monitor size, chipset tokens).

    The URL is never authoritative by itself: validators like "Refroidisseur
    pour pc portable" (cooler) or "Barrette Mémoire" (ram) must not be
    overridden by an offer URL crawled under a pc-portable / pc-de-bureau /
    boitier shelf. The URL only fills in the gaps when the title is
    otherwise unguessable ("A530" → mouse from /souris/…).
    """
    t = (title or "").lower()

    # ── Store-specific custom builds: check FIRST before any component rules ──
    brand = normalize_brand(title or "")
    if brand in CUSTOM_BUILD_BRANDS:
        return "custom_build"

    # ── STRONG title signals (authoritative; never overridden by URL) ──
    # Laptop-cooler/accessory words: a cooler pad, fan or stand mentions "pc
    # portable" in its own description but is NOT a laptop — check them first
    # so a cooler/bag/fan/stand/table/mat never becomes a machine. Also wins
    # over "boîtier" for case-fan titles ("VENTILATEUR BOITIER …" = a fan).
    if re.search(r"refroidisseur|ventirad|watercooling|cooling pad|\baio\b|ventilateur|masterfan|\blc\s*(?:ii|i)?\s*\d{0,3}\b|\bkraken\s+(?:x|z|v)\d|lt[5-9]\d{2}|h\d{3}\s*elite|liquid freezer|pure loop|cpu\s*cooler|cooling\s*fan|dual\s*tower|compact.*tower|tower\s*(?:cpu|cooler)|\blumos\b|\brime\s+\d|\bmc-kx\b|\bmc-neo\b|\bmcpu-", t, re.I):
        return "cooler"
    if re.search(
        r"sac\s*(?:à|a)?\s*dos|sacoche|housse|sleeve|étui|etui|backpack|support pour pc portable",
        t, re.I,
    ):
        return "other"
    if re.search(r"tapis[ _-]?(?:de[ _-]?)?souris|mouse[ _-]?pad|sourici[eè]re|\btapis\b", t, re.I):
        # Mousepads are their own tile now ("Tapis de Souris …"), not "other".
        return "mousepad"
    # A leading "Écran"/"Ecran"/"Monitor" token is a screen before anything
    # else — "Ecran Gamer 27\" IPS", "OMEN X 27", a touch display etc. Real
    # machines never start with the word for monitor.
    if SCREEN_LEAD_RE.search(t):
        return "monitor"
    # Lenovo Legion / IdeaPad Gaming peripherals: the model prefix encodes the
    # category (M=mouse, K|KM=keyboard, H=headset, R=monitor) and these titles
    # carry no French accessory word, so they must be pinned BEFORE the laptop
    # series rule or "Legion M200" / "Legion H300" become laptops. Real Legion
    # machines are 5/7/9, Pro or Y-series (handled by LAPTOP_SERIES_RE).
    if re.search(r"\blegion\s+gaming\s+control\b", t, re.I):
        return "mouse"
    if re.search(r"\blegion\s+m\d", t, re.I):
        return "mouse"
    if re.search(r"\blegion\s+(?:k|km)\d", t, re.I):
        return "keyboard"
    if re.search(r"\b(?:legion|ideapad gaming)\s+h\d{2,3}\b", t, re.I):
        return "headset"
    if re.search(r"\blegion\s+r\d\d?s?\b", t, re.I):
        return "monitor"
    # "Barrette Mémoire … POUR PC PORTABLE" is a RAM stick for a laptop, not a
    # laptop — pinned before the "pc portable" whole-machine word.
    if re.search(r"barrette m[eé]moire", t, re.I):
        return "ram"
    # Whole-machine words beat every component line name below: a laptop named
    # "MSI CROSSHAIR 18HX AI" must stay pc-laptop even though "crosshair" is a
    # motherboard line.
    if re.search(r"pc portable|pc laptop|laptop\b|macbook|notebook|ultrabook", t, re.I):
        return "pc-laptop"
    # Whole desktops branded only as "PC <config>" — no "gamer"/"de bureau"
    # wording, but the CPU + RAM-spec config signature gives it away
    # ("PC PROBOX ONYX - Core i5-12400F - 16Go - 256Go"). "PC Portable…" was
    # handled above, so a leading "PC" here is a tower.
    if re.match(r"^\s*pc\s+", t, re.I) \
       and re.search(r"(\bcore\s+i[3579]\b([- ]\d)?|\bryzen\b)", t, re.I) \
       and re.search(r"\d+\s?go\b", t, re.I):
        return "pc-desktop"
    # Known laptop series/line alone is a laptop too ("Lenovo IdeaPad Slim…",
    # "Asus Vivobook…"), even without the words "pc portable"/"laptop".
    if LAPTOP_SERIES_RE.search(t):
        return "pc-laptop"
    # ASUS ROG / MSI gaming peripheral product lines whose model names carry
    # no French accessory word ("souris", "casque", "boîtier"). Known lines
    # only — a bare "ROG"/"STRIX" suffix is a brand marker on mice, monitors,
    # PSUs and cases alike and must never be treated as a laptop.
    if re.search(
        r"\b(?:keris|gladius|strix\s+impact|strix\s+carry|chakram|pugio|spatha|"
        r"clutch\s+gm\d+|gm4\d{2})\b|"
        r"\bp5(?:04|05|07)\b",
        t, re.I,
    ):
        return "mouse"
    if re.search(r"\b(?:rog\s+delta|delta\s+s\b|rog\s+fusion|strix\s+go\b|"
                 r"rog\s+theta|centurion|strix\s+wireless\b)", t, re.I):
        return "headset"
    if re.search(r"strix\s+helios\b", t, re.I):
        return "case"
    if re.search(r"bo[iî]tier|pc case|\bcase\s+pc\b|masterbox|mag\s+forge\b|"
                 r"midtower|mid[ -]tower|full[ -]tower|mini[ -]tower|moyen[ -]?tour|grand[ -]?tour",
                 t, re.I):
        return "case"
    if re.search(
        r"carte\s+m[éeè]re|motherboard|\bmaximus\b|\bcrosshair\b|"
        r"\bprimer\b|\bstrix\s+[bz][0-9]{3}[a-z]?\b|\btuf\s+gaming\s+[abx][0-9]{3}[a-z]?\b|"
        r"\b[abxz][5-8]\d{2}m?\b|"
        r"\b(?:gigabyte|msi|asus|asrock|biostar)\s+(?:h\d{3}|b\d{3}|z\d{3}|x\d{3})[a-z]{0,2}\b",
        t, re.I,
    ) and not re.search(r"\d{3,4}\s?w\b|\d{3,4}\s?watts|80\s*\+|alimentation|\bpsu\b", t, re.I):
        return "motherboard"
    if re.search(r"\b(?:sheath|scabbard|strider|section\s+xl|strix\s+slice)\b", t, re.I):
        return "mousepad"
    # A case/châssis is an empty enclosure — never a whole machine, even when
    # the title says "PC Gamer" (as in "Boitier PC Gamer ..."). Check after
    # cooler words (fans named "…BOITIER…" are coolers) but BEFORE the
    # pc-desktop tower rule so "MIDTOWER" / "Boitier … Moyen tour" never
    # become whole machines. Bare "châssis/chassis" alone is NOT enough —
    # keyboards sport metallic chassis too ("Clavier … -Châssis…").
    if re.search(
        r"bo[iî]tier|pc case|\bcase\s+pc\b|masterbox|mag\s+forge\b|"
        r"midtower|mid[ -]tower|full[ -]tower|mini[ -]tower|moyen[ -]?tour|grand[ -]?tour",
        t, re.I,
    ):
        return "case"
    # Whole-machine desktops: a tower/PC de bureau — but only AFTER the case
    # rule has claimed enclosures. "Tour Gamer" is a whole desktop tower;
    # "Full Set Up … + Ecran" is a whole rig (the bundled screen is not the
    # product). Runs after the case rule on purpose.
    if re.search(
        r"pc de bureau|pc fixe|pc desktop\b|desktop gaming\b|station de travail|workstation|"
        r"tour gamer|tour\s+[a-z]|tower\b|full[ -]?(?:set|setup|set up)",
        t, re.I,
    ) and not re.search(r"cpu\s*cooler|cooling\s*fan|dual\s*tower|compact.*tower|ventirad|refroidisseur|\blumos\b|\brime\s+\d|\bmc-kx\b|\bmc-neo\b|\bmcpu-", t, re.I):
        return "pc-desktop"
    # Storage drives — checked BEFORE machine/monitor rules so "2.5\"" drive
    # sizes never look like a screen size ("CRUCIAL BX500 SSD 2.5\"" → monitor)
    # and model words like "Desktop" in "WD Blue Desktop 1 TB" never trip the
    # whole-machine desktop rule. A drive is only storage when the title has no
    # whole-machine / component marker (laptops mention their SSD too).
    if re.search(r"\bssd\b|\bnvme\b|disque dur|\bhdd\b|solid state|disque solide|hard drive", t, re.I) \
       and not re.search(
            r"pc portable|pc gamer|pc gaming|pc laptop|laptop\b|macbook|notebook|"
            r"rtx\b|gtx\b|radeon|\bryzen\b|core i[0-9]|processeur|"
            r"carte graphique|écran|ecran|monitor|"
            # "WHITE SHARK HDD CASE" / "SSD DOCK" are enclosures for a drive,
            # not the drive itself — the drive word alone must not win.
            r"case\b|bo[iî]tier|enclosure|\bdock\b|adaptateur|\badapter\b",
            t, re.I,
        ):
        return "ssd"
    # "ASUS ROG Strix Scope RX" is a mechanical keyboard whose model word
    # ("scope") is not the word "clavier" — pin it before weak GPU rules can
    # grab the trailing chipset token ("\brx\b").
    if re.search(r"strix scope|scope rx", t, re.I):
        return "keyboard"
    if re.search(r"pc gamer|pc gaming|gaming pc|setup gamer|gamer pc|ordinateur de bureau", t, re.I):
        # A "PC Gamer" bundle with a screen or a laptop series is a laptop;
        # otherwise it is a desktop tower.
        if LAPTOP_SERIES_RE.search(t) or re.search(r"\b(\d{2}(?:\.\d)?)\s*(?:\"|pouces)", t):
            return "pc-laptop"
        return "pc-desktop"
    # Explicit accessory words beat chipset/GPU words: "Clavier Gamer …
    # GTX 835", "Casque … RTX-named", "Souris ROG …" must NOT be GPUs even
    # though their model names embed a chipset token.
    if re.search(r"casque|headset|casque gamer|gaming headset|écouteur", t):
        return "headset"
    if re.search(r"clavier|keyboard|clavier gamer|gaming keyboard|mechanical keyboard", t):
        return "keyboard"
    if re.search(r"souris|mouse|souris gamer|gaming mouse", t):
        return "mouse"
    if re.search(r"microphone|micro\b|\bmic\b|micro gamer|gaming mic|blue yeti|elgato", t) \
   and not re.search(r"\b(?:pack|bundle|promo|combo)\b", t):
        return "micro"
    # Webcams (defined category; not a home tile but browsable) — pin before
    # any generic "camera"/"cam" token can collide with GPU/case wording.
    if re.search(r"webcam|web[ -]?cam|cam[ée]ra|webcam hd|c920|brio", t):
        return "webcam"
    if re.search(r"\bchaise\b|gaming chair|fauteuil gamer", t):
        return "chair"
    if re.search(r"\bssd\b|\bnvme\b|disque solide|solid state", t):
        return "ssd"
    if re.search(r"\bram\b|\bddr[45]\b|barrette m[eé]moire", t):
        return "ram"
    # Bare processors reach here only when no machine/bundle rule claimed the
    # title first ("Processeur AMD Ryzen 9 7950X BOX" → cpu). Core i/Ryzen
    # alone are NOT enough — by this point nothing machine-ish matched, so a
    # bare "AMD Ryzen 5 7600X" is a CPU, not a laptop.
    if re.search(
        r"processeur|micro[ -]?processeur|\bathlon\b|\bxeon\b|\bepyc\b|\bintel pentium\b"
        r"|(\bryzen\b|\bcore\s+i3\b|\bcore\s+i5\b|\bcore\s+i7\b|\bcore\s+i9\b)(?=[\s-](\d|[a-z]\d))",
        t, re.I,
    ):
        return "cpu"

    # ── URL hint resolves genuinely ambiguous titles (mouse vs keyboard,
    # laptop vs gpu, unknown model codes) when the title matched nothing. ──
    if url_hint:
        u = url_hint.lower()
        # Leaf segment of the URL is the most precise category signal — mytek's
        # breadcrumbs share a parent path (/…/clavier-souris/…) so matching the
        # whole URL is ambiguous. Check the final path token first.
        leaf = re.split(r"[?#]", u)[0].rstrip("/").split("/")[-1]
        stem = re.sub(r"\.html?$", "", leaf)
        if stem:
            if stem.startswith("souris"):
                return "mouse"
            if stem.startswith("clavier") and "souris" not in stem:
                return "keyboard"
            if stem.startswith("casque"):
                return "headset"
            if stem.startswith(("ecran", "monit", "ecrans")):
                return "monitor"
            if stem.startswith("carte-graphique"):
                return "gpu"
            if stem.startswith(("processeur", "cpu")):
                return "cpu"
            if stem.startswith(("ssd", "disque", "nvme")):
                return "ssd"
            if stem.startswith(("boitier", "box")):
                return "case"
            if stem.startswith(("alimentation", "psu")):
                return "psu"
            if stem.startswith(("refroidiss", "cool")):
                return "cooler"
            if stem.startswith("chaise"):
                return "chair"
            if stem.startswith(("microphone", "micro")):
                return "micro"
            if stem.startswith(("memoire", "barrettes")):
                return "ram"
            if stem.startswith(("pc-gamer", "pc-portable", "laptop", "ultrabook", "macbook")):
                return "pc-laptop"
        # Whole-path fallbacks for stores whose categories don't live in the
        # last segment (tunisianet: /410-carte-graphique-tunisie).
        if re.search(r"pc-portable|pc-laptop|laptop|ordinateurs-portables|macbook|notebook", u):
            return "pc-laptop"
        if re.search(r"pc-gamer\b|pc-de-bureau|pcs-de-bureau", u):
            return "pc-desktop"
        if re.search(r"carte-graphique|cartes-graphiques", u):
            return "gpu"
        if re.search(r"/ecran|moniteurs|ecrans-gaming", u):
            return "monitor"
        if re.search(r"/claviers|keyboards", u) and "souris" not in u:
            return "keyboard"
        if re.search(r"/souris|/mouse", u):
            return "mouse"
        if re.search(r"/casque", u):
            return "headset"
        if re.search(r"processeur", u):
            return "cpu"
        if re.search(r"ssd-nvme|/ssd", u):
            return "ssd"
        if re.search(r"boitier", u):
            return "case"
        if re.search(r"alimentation", u):
            return "psu"
        if re.search(r"refroidissement", u):
            return "cooler"
        if re.search(r"chaise-gaming", u):
            return "chair"
        if re.search(r"/microphone|/micro$", u):
            return "micro"
        if re.search(r"barrettes-memoires|/ram", u):
            return "ram"

    # ── WEAK title hints: plausible stand-ins only when both title and URL
    # were silent (so laptop mentions of "16 Go RAM" or "1TB SSD" never win).
    if re.search(r"\b(\d{2}(?:\.\d)?)\s*(?:\"|pouces)", t):
        return "monitor"
    if re.search(r"rtx|gtx|\brx\b|radeon|arc a|carte graphique", t):
        return "gpu"
    if re.search(r"bo[iî]tier|case\b|châssis|chassis", t):
        return "case"
    if re.search(r"(\b\d{3,4}\s?w\b|\d{3,4}\s?watts|80\s*\+\s*(gold|platinum|bronze|titanium))|alimentation|\bpsu\b|power supply|atx\b", t):
        return "psu"
    if re.search(r"ventirad|cooler\b|refroidissement|watercooling|aio\b|ventilateur|\bkraken\s+(?:x|z|v)\d|lt[5-9]\d{2}|liquid freezer|pure loop", t):
        return "cooler"
    return "other"


def extract_specs(title: str, category: str, specs_raw: dict | None = None) -> dict:
    specs: dict = {}
    m = re.search(r"(\d+)\s*g(?:o|b)?\b", title, re.I)
    if m and category in ("gpu", "pc-laptop"):
        specs["vram_gb"] = int(m.group(1)) if int(m.group(1)) <= 96 else None
        if specs["vram_gb"] is None:
            del specs["vram_gb"]
    mhz = REFRESH_RE.search(title)
    if mhz and category == "monitor":
        specs["refresh_hz"] = int(mhz.group(1))
    size = SIZE_RE.search(title)
    if size and category == "monitor":
        specs["size_in"] = float(size.group(1))
    # Machine configs (desktops/laptops): key by cpu+gpu+ram so two different
    # builds can never merge under one canonical product. The PrestaShop
    # "reference" code disambiguates same-config SKUs at the *same* store, but
    # it is store-local (never shared across stores), so cross-store identity
    # must fall back to the cpu|gpu|ram config key.
    if category in ("pc-desktop", "pc-laptop"):
        reference = (specs_raw or {}).get("reference", "")
        cpu_key, gpu_key, ram_gb = extract_machine_config(title or "")
        storage_gb = extract_storage_gb(title or "")
        specs["cpu_key"] = cpu_key
        specs["gpu_key"] = gpu_key
        specs["ram_gb"] = ram_gb
        specs["storage_gb"] = str(storage_gb) if storage_gb else ""
        specs["reference"] = reference
        # Local reference wins when present (same-SKU dedupe), else the config.
        if reference:
            specs["config_key"] = f"ref|{reference}"
        else:
            specs["config_key"] = f"{cpu_key}|{gpu_key}|{ram_gb}" if cpu_key and gpu_key and ram_gb else ""
        # Always keep the plain config key too, so cross-store matching can try
        # identical cpu|gpu|ram builds when references differ/stores differ.
        # CPU+RAM alone is enough to disambiguate builds (Ryzen APUs have no
        # discrete GPU); gpu is an optional third discriminator. Storage size is
        # appended when the title states one ("256 GB SSD" ≠ "1 TO SSD").
        if cpu_key and ram_gb:
            base = f"{cpu_key}|{gpu_key}|{ram_gb}"
            if storage_gb:
                base += f"|{storage_gb}"
            specs["config_base"] = base
    specs["match_key"] = extract_match_key(category, title or "")
    return specs


def extract_machine_config(title: str):
    """Return (cpu_key, gpu_key, ram_gb) for a PC build title.

    cpu: the i3/i5/i7/i9 code (or Ryzen/Celeron/Pentium) — never the bare
    brand word. gpu: the GTX/RTX/GT/RX chipset. ram: the RAM size that
    immediately follows the CPU (the first <n>Go, so "8Go - 512Go" yields
    RAM=8, not 512 — the storage size never counts as RAM).
    """
    cpu = ""
    mc = CPU_RE.search(title)
    if mc:
        cpu = re.sub(r"(?i)^\s*core\s+", "", mc.group(0)).replace("\ufffd", "").replace("\uFFFD", "")
        cpu = re.sub(r"\s+", "-", cpu.strip(" -"))
    gpu = ""
    mg = GPU_CHIPSET_RE.search(title)
    if mg:
        gpu = mg.group(0)
    ram = ""
    tail = title[mc.end():] if mc else title
    mr = re.search(r"(\d{1,3})\s*g(?:o|b)?\b", tail, re.I)
    if mr:
        ram = mr.group(1)
    return _clean_key(cpu), _clean_key(gpu), ram


def extract_storage_gb(title: str) -> int:
    """Storage capacity of a machine title, in GB, or 0 when unknown.

    Only trusts a capacity token immediately followed by a drive word
    (ssd/hdd/nvme/emmc), so "512 GB SSD" → 512, "1 TO SSD" → 1000, and
    RAM/VRAM numbers ("16 Go", "RTX 3050 6G") never count as storage.
    "Ryzen 5 5500GT — 16 Go" (no drive word) → 0.
    """
    if not title:
        return 0
    t = title.lower()
    hits = list(re.finditer(r"(\d{1,4})\s*(to|tb|go|gb|g)?\s*(ssd|hdd|nvme|emmc)\b", t))
    if not hits:
        return 0
    tok = hits[-1]
    n = int(tok.group(1))
    unit = tok.group(2) or ""
    if unit in ("to", "tb"):
        n *= 1000
    return n


def _clean_key(s: str) -> str:
    return re.sub(r"\s+", "-", _strip_accents(s.strip().lower()))


def _model_codes(title: str):
    """Sorted, deduped list of SKU-y alphanumeric tokens in a title.

    Excludes unit-y tokens (hz, ms, gb/go, ") and pure numbers so that
    "120 Hz" and "120hz" normalize the same and never enter the key.
    """
    t = _strip_accents(title.lower())
    codes = set()
    for m in MODEL_CODE_RE.finditer(t):
        tok = m.group(0).lower()
        if re.fullmatch(r"\d+", tok):
            continue
        if re.fullmatch(r"\d+[a-z]{1,4}", tok) and not re.search(r"[a-z]+[0-9]", tok):
            # digit-leading unit-ish token ("120hz", "200ms", "16gb") — not a SKU
            if not re.search(r"[a-z]\d{2,5}", tok):
                continue
        codes.add(tok)
    for m in MODEL_CODE_HYPHEN_RE.finditer(t):
        tok = m.group(0).lower()
        codes.add(tok)
    codes.discard("")
    return sorted(codes)


# Tokens that routinely appear in titles but are unit/brand junk, never a
# discriminating SKU — excluded from the code-token matching fallback.
_CODE_STOP = re.compile(
    r"^(?:full|hd|fhd|uhd|ips|va|oled|wqhd|qhd|hz|ms|gs|go|gb|tb|to|ssd|"
    r"hdd|nvme|ram|w|watts|vga|hdmi|dp|usb|type|gamer|gaming|pro|max|ultra|"
    r"mini|light|lite|slim|black|white|red|lead|led|ecran|monitor|souris|"
    r"clavier|ordinateur|portable|de|la|le|les|du|des|au|aux|et|ou|avec|"
    r"pour|sans|sur|une|un|pc|edition|series|axe|gen|air|airflow|rgb|argb|"
    r"ocz|amazon|asus|rog|strix|tuf|msi|gigabyte|aorus|lenovo|ideapad|"
    r"thinkpad|thinkbook|loq|dell|hp|acer|predator|microsoft|logitech|"
    r"razer|steelseries|corsair|hyperx|samsung|lg|philips|benq|gaming|ieb|"
    r"iq|plus|win|windows|x|xi|xe|xd|xb|xt|rx|tx|py)$"
)


def model_code_overlap(title: str, canonical_norm: str):
    """Best SKU token of a title that also appears in a canonical's model.

    Returns the longest shared alphanumeric token (e.g. "vp229hf"), or None.
    The canonical is a match candidate only if it shares this code AND the
    surrounding model is similar enough — so "Ecran Dell SE2225HM" never
    matches "Ecran Dell SE2422H" despite sharing "ecran dell".
    """
    t = _strip_accents((title or "").lower())
    m = _strip_accents((canonical_norm or "").lower())
    if not t or not m:
        return None
    # Space-free variants: "RTX 4070" vs "rtx4070" must line up.
    m_ns = re.sub(r"\s+", "", m)
    best = None
    for t2 in _model_codes(t):
        if len(t2) < 5 or _CODE_STOP.fullmatch(t2):
            continue
        idx = m.find(t2)
        if idx < 0:
            # Retry against the space-free canonical (token boundaries no
            # longer matter — "rtx4070" can only land on the rtx/4070).
            idx = m_ns.find(t2)
            if idx < 0:
                continue
            if best is None or len(t2) > len(best):
                best = t2
            continue
        # The token must sit in the canonical as a real word, not a
        # fragment of a longer model ("g12" inside "g12345").
        if (idx == 0 or not m[idx - 1].isalnum()) and (
            idx + len(t2) == len(m) or not m[idx + len(t2)].isalnum()
        ):
            if best is None or len(t2) > len(best):
                best = t2
    return best


def _brand_model_slug(title: str, brand_clean: str) -> str:
    """Generic brand + model-slug for categories without structured match keys.

    Strips boilerplate (category words, colors, specs) and returns
    "brand|slug" where slug is the remaining model tokens. Used as a
    fallback when _model_codes() finds nothing (mouse, headset, case, etc.)
    """
    t = _strip_accents(title.lower())
    # Remove the brand word itself
    if brand_clean:
        t = t.replace(brand_clean, "", 1)
    # Strip category + boilerplate tokens
    t = re.sub(
        r"\b(chaise|souris|casque|boitier|clavier|micro|webcam|ecran|monitor|"
        r"headset|gamer|gaming|filaire|sans fil|wired|wireless|"
        r"rgb|argb|usb|atx|m-atx|itx|e-atx|"
        r"noir|black|white|blanc|red|blue|vert|green|pink|jaune|"
        r"grey|gris|orange|rose|violet|cyan|"
        r"edition|pro|elite|plus|max|ultra|mini|light|lite|slim|"
        r"booster|tactile|optique|laser|mechanical|membrane|"
        r"pour|avec|de|du|des|le|la|les|un|une|et|ou|en|au|aux|sur|"
        r"80\s*plus|gold|bronze|platinum|titanium|"
        r"full\s*modular|semi\s*modular|modular|"
        r"tunisie|tnd|dt|ref)\b",
        "", t,
    )
    # Collapse whitespace
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    # Take first 5 meaningful words as slug
    words = [w for w in t.split() if len(w) >= 2][:5]
    slug = " ".join(words)
    if brand_clean and slug:
        return f"{brand_clean}|{slug}"
    return ""


# Color words worded in any of the stores' languages, mapped to a canonical
# form. Used to keep color variants ("Dowinx LS6670 GRIS" vs "... WHITE")
# as SEPARATE canonical products (a grey and a white chair are not the same
# SKU), while still aligning noir/black and blanc/white across stores.
COLOR_LANG = {
    "black": "black", "noir": "black",
    "white": "white", "blanc": "white",
    "grey": "grey", "gray": "grey", "gris": "grey", "grise": "grey",
    "red": "red", "rouge": "red",
    "blue": "blue", "bleu": "blue",
    "green": "green", "vert": "green", "verte": "green",
    "yellow": "yellow", "jaune": "yellow",
    "orange": "orange",
    "pink": "pink", "rose": "pink",
    "purple": "purple", "violet": "purple", "violette": "purple",
    "gold": "gold", "silver": "silver", "argent": "silver",
    "brown": "brown", "marron": "brown", "beige": "beige",
}
_COLOR_RE = re.compile(
    r"\b(" + "|".join(COLOR_LANG) + r")\b", re.I
)

# Categories where the color is a real product attribute (a grey vs white
# chair/case/mousepad are separate SKUs), so the match key must keep it.
COLOR_SENSITIVE_CATS = {"chair", "mousepad", "case"}


def extract_color(title: str) -> str:
    """Normalized color token found in the title, or '' when none is present.
    'Gris' and 'GRISE' both → grey; 'noir' and 'black' both → black."""
    if not title:
        return ""
    seen = set()
    for m in _COLOR_RE.finditer(title):
        seen.add(COLOR_LANG[m.group(1).lower()])
    return " ".join(sorted(seen))


def extract_match_key(category: str, title: str) -> str:
    """Discriminating identity key. Same product ⇒ same key; different SKU
    ⇒ different key. Return '' when nothing reliable can be extracted (the
    caller then falls back to a much stricter parallel check)."""
    t = title or ""
    brand = normalize_brand(t)
    b = _clean_key(brand)
    if category == "gpu":
        cm = GPU_CHIPSET_RE.search(t)
        if not cm:
            return ""
        chip = f"{cm.group(1).lower()}-{cm.group(2)}"
        vram = ""
        vm = VRAM_RE.search(t)
        if vm:
            vram = vm.group(1)
        # board slug: text between the chipset and the "N Go/Gb" marker
        seg = t[cm.end():]
        vm2 = VRAM_RE.search(seg)
        if vm2:
            seg = seg[:vm2.start()]
        toks = [_clean_key(x) for x in re.findall(r"[a-z0-9]+", seg, re.I)]
        toks = sorted({x for x in toks if x not in BOARD_STOP})[:6]
        return "|".join([b, chip, vram, " ".join(toks)])
    if category == "monitor":
        size = SIZE_RE.search(t)
        hz = REFRESH_RE.search(t)
        codes = " ".join(_model_codes(t))
        # A monitor with no size, no refresh, and no model code would collapse
        # to "brand|||" and merge every screen of that brand into one canonical.
        # Fall back to brand+slug so each distinct model keeps its own key.
        if size is None and hz is None and not codes:
            return _brand_model_slug(t, b) or ""
        return "|".join([
            b,
            size.group(1) if size else "",
            hz.group(1) if hz else "",
            codes,
        ])
    if category == "cpu":
        m = CPU_RE.search(t)
        if not m:
            return ""
        return "|".join([b, _clean_key(m.group(0))])
    if category == "ram":
        cap = re.search(r"(\d{2,3})\s*go\b", t, re.I)
        ddr = DDR_RE.search(t)
        mhz = re.search(r"(\d{4})\s*mhz", t, re.I)
        return "|".join([
            b,
            cap.group(1) if cap else "",
            ddr.group(1) if ddr else "",
            mhz.group(1) if mhz else "",
        ])
    if category == "ssd":
        cap = re.search(r"(\d{1,3})\s*(?:gb|tb|to|go)\b", t, re.I)
        iface = NVME_RE.search(t)
        gb = 0
        if cap:
            try:
                unit = cap.group(0).lower()
                mult = 1000 if unit.endswith(("tb", "to")) else 1
                gb = int(cap.group(1)) * mult
            except ValueError:
                gb = 0
        return "|".join([b, str(gb), iface.group(1).replace(".", "").lower() if iface else "?"])
    if category in ("pc-desktop", "pc-laptop"):
        return ""  # handled via config_key in match_unmatched
    # Peripherals / furniture / everything else: pin by brand + model codes.
    # Color variants of the same model (a grey vs white chair) are separate
    # SKUs, so for color-sensitive lines append the normalized color token.
    color = extract_color(t) if category in COLOR_SENSITIVE_CATS else ""
    codes = " ".join(_model_codes(t))
    if codes:
        base = "|".join([b, codes])
        return f"{base}|{color}" if color else base
    # Generic fallback: brand + stripped model slug for categories where
    # _model_codes returns nothing (mouse, headset, case, chair, cooler, etc.)
    # A normalized color token is appended so a grey and a white variant of
    # the same model stay in separate canonicals ("Gris" ≠ "WHITE").
    slug = _brand_model_slug(t, b)
    if slug:
        return f"{slug}|{color}" if color else slug
    return color if color and category in COLOR_SENSITIVE_CATS else ""


def match_unmatched(limit: int = 500, dry_run: bool = False) -> int:
    import json
    import psycopg
    dsn = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")
    conn = psycopg.connect(dsn, autocommit=True)
    matched = 0
    affected: set = set()
    with conn.cursor() as cur:
        cur.execute(
            """SELECT id, title_raw, brand, COALESCE(specs_raw, '{}'), url, image_url, store_id
               FROM offers
               WHERE canonical_id IS NULL LIMIT %s""",
            (limit,),
        )
        rows = cur.fetchall()
        for offer_id, title, brand_hint, specs_raw, url, offer_img, store_id in rows:
            if not (title or "").strip():
                # Empty titles are un-matchable and un-displayable; an empty
                # model_norm would act as a single "junk" canonical that swallows
                # every such offer. Leave them unmatched.
                continue
            sr = json.loads(specs_raw) if isinstance(specs_raw, str) else (specs_raw or {})
            brand = normalize_brand(title or "", brand_hint or "")
            model = normalize_model(title or "")
            category = guess_category(title or "", url or "")
            specs = extract_specs(title or "", category, specs_raw=sr)
            match_key = specs.get("match_key") or ""
            is_machine = category in ("pc-desktop", "pc-laptop")
            config_key = (specs.get("config_key") or "") if is_machine else ""
            reference = sr.get("reference", "") if is_machine else ""
            # Exact model_norm hit?
            if is_machine:
                # Same build is NOT enough for two machines from the SAME store:
                # Tunisanet "Gamer LITE" SKUs share a title but carry distinct
                # store-local references (LITE-544-16G vs …-512G). Accept the
                # identical-title canonical only when it holds no same-store
                # offer with a different reference; otherwise let the reference
                # path below decide.
                canon_id = None
                cur.execute("SELECT id FROM canonical_products WHERE model_norm=%s LIMIT 1", (model,))
                row = cur.fetchone()
                if row:
                    cur.execute(
                        """SELECT 1 FROM offers ox
                           WHERE ox.canonical_id=%s AND ox.is_active AND ox.store_id=%s
                             AND COALESCE(ox.specs_raw->>'reference','') <> %s LIMIT 1""",
                        (row[0], store_id, reference),
                    )
                    if cur.fetchone() is None:
                        canon_id = row[0]
            else:
                cur.execute("SELECT id FROM canonical_products WHERE model_norm=%s LIMIT 1", (model,))
                hit = cur.fetchone()
                canon_id = hit[0] if hit else None
            if canon_id is None:
                if is_machine:
                    # Reference-based lookup: same reference → same product
                    # (store-local SKU code, wins when it matches).
                    if reference:
                        cur.execute(
                            """SELECT id FROM canonical_products
                               WHERE category=%s AND specs->>'reference'=%s
                                 AND similarity(model_norm, %s) > 0.6
                               ORDER BY similarity(model_norm, %s) DESC LIMIT 1""",
                            (category, reference, model, model),
                        )
                        row = cur.fetchone()
                        if row:
                            canon_id = row[0]
                    # Cross-store machines never share a PrestaShop reference.
                    # Fall back to the identical cpu|gpu|ram build — but only
                    # when the target holds no active same-store offer with a
                    # different reference (the store-local SKU code is the
                    # authoritative same-store discriminator).
                    config_base = specs.get("config_base") or ""
                    if not canon_id and config_base:
                        cur.execute(
                            """SELECT id FROM canonical_products
                               WHERE category=%s
                                 AND (specs->>'config_key'=%s OR specs->>'config_base'=%s)
                                 AND similarity(model_norm, %s) > 0.7
                                 AND NOT EXISTS (
                                     SELECT 1 FROM offers ox
                                     WHERE ox.canonical_id = canonical_products.id
                                       AND ox.is_active AND ox.store_id = %s
                                       AND COALESCE(ox.specs_raw->>'reference','') <> %s)
                               ORDER BY
                                 CASE WHEN specs->>'reference'=%s IS TRUE THEN 0 ELSE 1 END,
                                 similarity(model_norm, %s) DESC LIMIT 1""",
                            (category, config_base, config_base, model, store_id, reference,
                             reference, model),
                        )
                        row = cur.fetchone()
                        if row:
                            canon_id = row[0]
                elif match_key:
                    # Atomic components: must share the full identity key —
                    # same chipset+vram+board (GPU), size+hz+model (monitor), etc.
                    cur.execute(
                        """SELECT id FROM canonical_products
                           WHERE category=%s AND specs->>'match_key'=%s
                             AND similarity(model_norm, %s) > 0.6
                           ORDER BY similarity(model_norm, %s) DESC LIMIT 1""",
                        (category, match_key, model, model),
                    )
                    row = cur.fetchone()
                    if row:
                        canon_id = row[0]
                    else:
                        # Cross-store titles round sizes differently ("ASUS
                        # VP229HF 21.45\"" vs "22\""), so identical products
                        # can diverge on the size field of the match_key, and a
                        # truncated size (21.45 → 21) never equals the
                        # full-precision canonical key. Fall back on the shared
                        # SKU model code when the key itself can't line up.
                        cand = cur.execute(
                            """SELECT id, model_norm FROM canonical_products
                               WHERE category=%s AND brand=%s AND brand <> ''
                                 AND similarity(model_norm, %s) > 0.3
                               ORDER BY similarity(model_norm, %s) DESC LIMIT 15""",
                            (category, brand, model, model),
                        )
                        for cid, cnorm in cur.fetchall():
                            code = model_code_overlap(title or "", cnorm)
                            if code:
                                canon_id = cid
                                break
                else:
                    # No reliable key (e.g. unparseable titles): require the
                    # same brand AND a much higher similarity — never guess.
                    cur.execute(
                        """SELECT id FROM canonical_products
                           WHERE category=%s
                             AND (brand = %s AND brand <> '' AND %s <> '')
                             AND similarity(model_norm, %s) > 0.6
                           ORDER BY similarity(model_norm, %s) DESC LIMIT 1""",
                        (category, brand, brand, model, model),
                    )
                    row = cur.fetchone()
                    if row:
                        canon_id = row[0]
                if canon_id is None:
                    if dry_run:
                        print(f"[dry] NEW {category} | {brand} | {model[:80]}")
                        continue
                    cur.execute(
                        """INSERT INTO canonical_products
                           (category, brand, model_norm, title_display, specs, image_url)
                           VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (category, brand, model, (title or "")[:300],
                         json.dumps(specs), offer_img),
                    )
                    canon_id = cur.fetchone()[0]
            if not dry_run:
                cur.execute("UPDATE offers SET canonical_id=%s WHERE id=%s", (canon_id, offer_id))
                affected.add(canon_id)
            matched += 1
        if not dry_run:
            _refresh_canonical_stats(cur, affected)
    conn.close()
    return matched


def _refresh_canonical_stats(cur, canonical_ids: set):
    """Batch-update offers_count, min_price_tnd, and image_url for canonicals."""
    if not canonical_ids:
        return
    ids = list(canonical_ids)
    cur.execute(
        """UPDATE canonical_products
           SET offers_count = sub.cnt,
               min_price_tnd = sub.minp,
               image_url = COALESCE(canonical_products.image_url, sub.img),
               updated_at = now()
           FROM (SELECT canonical_id,
                        count(*) AS cnt,
                        min(price_tnd) FILTER (WHERE price_tnd > 0) AS minp,
                        (SELECT o2.image_url FROM offers o2
                         WHERE o2.canonical_id = offers.canonical_id
                           AND o2.is_active AND o2.image_url IS NOT NULL
                           AND o2.image_url != ''
                         ORDER BY o2.last_seen_at DESC LIMIT 1) AS img
                 FROM offers
                 WHERE canonical_id = ANY(%s) AND is_active = true
                 GROUP BY canonical_id) sub
           WHERE canonical_products.id = sub.canonical_id""",
        (ids,),
    )


def _find_machine_canonical(cur, category, sig, model):
    """Reuse an existing machine canonical sharing the cpu|gpu|ram build."""
    cur.execute(
        """SELECT id FROM canonical_products
           WHERE category=%s
             AND (specs->>'config_key'=%s OR specs->>'config_base'=%s)
           ORDER BY (specs->>'config_key' != %s)::int,
                    similarity(model_norm, %s) DESC LIMIT 1""",
        (category, sig, sig, sig, model),
    )
    row = cur.fetchone()
    return row[0] if row else None


def split_machines(dry_run: bool = False) -> tuple[int, int]:
    """De-merge machine canonicals that absorbed several distinct builds.

    The old matcher classified PROBOX-style titles ("PC PROBOX NEXT - Intel
    Core i3-13100F - 8Go …") as peripherals and glued every i3/i5 + 8/16Go
    variant under one canonical. Re-group each canonical's offers by the
    cpu|gpu|ram build and give each distinct build its own product. Returns
    (canonicals_split, offers_moved).
    """
    import json
    import psycopg
    dsn = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")
    conn = psycopg.connect(dsn, autocommit=True)
    split, moved = 0, 0
    with conn.cursor() as cur:
        cur.execute(
            """SELECT c.id, c.title_display, c.category
               FROM canonical_products c
               WHERE c.category IN ('pc-desktop','pc-laptop')
                 AND c.specs->>'config_key' IS NULL"""
        )
        rows = cur.fetchall()
        for cid, ctitle, cat in rows:
            cur.execute(
                """SELECT o.id, o.title_raw, o.brand, COALESCE(o.specs_raw,'{}'), o.url
                   FROM offers o WHERE o.canonical_id=%s""",
                (cid,),
            )
            offs = cur.fetchall()
            if len(offs) < 2:
                continue
            groups: dict[str, list] = {}
            for oid, ot, ob, osr, ourl in offs:
                sr = json.loads(osr) if isinstance(osr, str) else (osr or {})
                oc = guess_category(ot or "", ourl or "")
                if oc in ("pc-desktop", "pc-laptop"):
                    specs = extract_specs(ot or "", oc, specs_raw=sr)
                    sig = specs.get("config_base") or specs.get("config_key") or ""
                else:
                    sig = ""
                groups.setdefault(sig, []).append((oid, ot, ob, ourl, sr))
            if len(groups) <= 1:
                continue
            split += 1
            items = sorted(groups.items(), key=lambda kv: -len(kv[1]))
            primary_sig, primary_offers = items[0]
            rep, rep_sr = primary_offers[0], primary_offers[0][4]
            if not dry_run:
                specs = extract_specs(rep[1], cat, specs_raw=rep_sr)
                cur.execute(
                    """UPDATE canonical_products
                       SET title_display=%s, brand=%s, model_norm=%s, specs=%s
                       WHERE id=%s""",
                    ((rep[1] or "")[:300], normalize_brand(rep[1] or "", rep[2] or ""),
                     normalize_model(rep[1] or ""), json.dumps(specs), cid),
                )
            for sig, offers in items[1:]:
                moved += len(offers)
                if dry_run:
                    print(f"[dry] {cat} | {ctitle[:44]:46s} | {len(primary_offers)} stays, "
                          f"{len(offers)} → {sig or '(unparseable)'}")
                    continue
                rep2, s2 = offers[0], offers[0][4]
                specs = extract_specs(rep2[1], cat, specs_raw=s2)
                target = _find_machine_canonical(cur, cat, sig, normalize_model(rep2[1] or ""))
                if target is None:
                    cur.execute(
                        """INSERT INTO canonical_products
                           (category, brand, model_norm, title_display, specs)
                           VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                        (cat, normalize_brand(rep2[1] or "", rep2[2] or ""),
                         normalize_model(rep2[1] or ""), (rep2[1] or "")[:300],
                         json.dumps(specs)),
                    )
                    target = cur.fetchone()[0]
                for oid, *_ in offers:
                    cur.execute("UPDATE offers SET canonical_id=%s WHERE id=%s", (target, oid))
                # Record the split so downstream matching sees the new build.
    conn.close()
    return split, moved


def reclassify_and_rematch(dry_run: bool = False) -> tuple[int, int]:
    """Re-classify 'other' canonicals and re-match across categories.

    Phase 1: Re-classify every canonical using the improved guess_category().
    Phase 2: Re-link offers whose canonical was reclassified (so they can
    find new cross-store matches in the correct category).
    Phase 3: Refresh offers_count/min_price_tnd for all affected canonicals.

    Returns (reclassified_count, offers_moved_count).
    """
    import json
    import psycopg
    dsn = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")
    conn = psycopg.connect(dsn, autocommit=True)
    reclassified = 0
    offers_moved = 0
    with conn.cursor() as cur:
        # Phase 1: re-classify canonicals
        cur.execute(
            """SELECT c.id, c.title_display, c.category, c.brand,
                      (SELECT o.url FROM offers o
                        WHERE o.canonical_id = c.id AND o.is_active
                        ORDER BY o.last_seen_at DESC LIMIT 1) AS url
               FROM canonical_products c"""
        )
        rows = cur.fetchall()
        moved_ids: set = set()
        for cid, title, old_cat, stored_brand, url in rows:
            new_cat = guess_category(title or "", url or "")
            # Override: store-specific custom builds based on stored brand.
            # Only actual machines qualify — the 'mega pc' brand leaks onto
            # chairs/mics/headsets Megapc simply sells, so a chair with stored
            # brand 'mega pc' must NOT become a custom build.
            if (stored_brand and stored_brand.lower() in CUSTOM_BUILD_BRANDS
                    and new_cat in ("pc-desktop", "pc-laptop")):
                new_cat = "custom_build"
            if new_cat != old_cat:
                if not dry_run:
                    cur.execute(
                        "UPDATE canonical_products SET category=%s, updated_at=now() WHERE id=%s",
                        (new_cat, cid),
                    )
                moved_ids.add(cid)
                print(f"{'[dry]' if dry_run else '   '} {old_cat:<11} → {new_cat:<11} | {(title or '')[:55]}")
                reclassified += 1

        if not dry_run and moved_ids:
            # Phase 2: unlink offers from reclassified canonicals so they
            # can be re-matched in the correct category.
            cur.execute(
                "UPDATE offers SET canonical_id = NULL WHERE canonical_id = ANY(%s) AND is_active = true",
                (list(moved_ids),),
            )
            offers_moved = cur.rowcount
            # Phase 3: refresh stats on remaining canonicals
            _refresh_canonical_stats(cur, moved_ids)
    conn.close()
    return reclassified, offers_moved


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=500)
    ap.add_argument("--backfill-categories", action="store_true",
                    help="Re-classify canonical_products category='other' using title_display")
    ap.add_argument("--split-machines", action="store_true",
                    help="De-merge machine canonicals that absorbed multiple builds")
    ap.add_argument("--reclassify", action="store_true",
                    help="Re-classify canonicals and re-match offers across categories")
    args = ap.parse_args()

    if args.reclassify:
        r, m = reclassify_and_rematch(dry_run=args.dry_run)
        print(f"reclassify: {r} canonicals reclassified, {m} offers unlinked for re-matching")
        if not args.dry_run:
            n = match_unmatched(limit=args.limit, dry_run=False)
            print(f"match: {n} offers matched/created")
    elif args.split_machines:
        n, m = split_machines(dry_run=args.dry_run)
        print(f"split: {n} canonicals, {m} offers moved")
    elif args.backfill_categories:
        import psycopg
        dsn = os.getenv("DATABASE_URL", "postgresql://pricelo:pricelo@127.0.0.1:5432/pricelo")
        conn = psycopg.connect(dsn, autocommit=True)
        with conn.cursor() as cur:
            # Re-classify every canonical, not just 'other': the old buggy
            # guess_category() parked real monitors/SSDs/keyboards under wrong
            # categories too. Pull the first active offer URL per canonical as
            # the url_hint (store path is authoritative for ambiguous titles).
            cur.execute(
                """SELECT c.id, c.title_display, c.category,
                          (SELECT o.url FROM offers o
                            WHERE o.canonical_id = c.id AND o.is_active
                            ORDER BY o.last_seen_at DESC LIMIT 1) AS url
                   FROM canonical_products c"""
            )
            rows = cur.fetchall()
            updated = 0
            for cid, title, old_cat, url in rows:
                new_cat = guess_category(title or "", url or "")
                if new_cat != "other" and new_cat != old_cat:
                    if not args.dry_run:
                        cur.execute("UPDATE canonical_products SET category=%s WHERE id=%s", (new_cat, cid))
                    print(f"{'[dry]' if args.dry_run else '   '} {old_cat:<11} → {new_cat:<11} | {title[:50]}")
                    updated += 1
            print(f"backfill: {updated}/{len(rows)} reclassified")
        conn.close()
    else:
        n = match_unmatched(limit=args.limit, dry_run=args.dry_run)
        print(f"matched/created: {n}")