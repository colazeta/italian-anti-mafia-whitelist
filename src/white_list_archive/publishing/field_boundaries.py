import re
from . import companies
from .source_positions import edition_form


def display_name(key, raw):
    if key.startswith("modena-"):
        return raw.removeprefix("(cid:9)").strip()
    if key == "pescara-listed":
        return re.split(r"\s*[-–]?\s*(?:LEGALE\s+)?(?:RAPPRESENTANTE|AMMINISTRATORE)\b",
                        raw, maxsplit=1, flags=re.I)[0].strip()
    return raw


def trade_form(name, parser=companies):
    if not name or name.startswith(("+","-","=","@")) or not name.isprintable():
        return None
    direct = edition_form(name, parser)
    if direct is not None:
        return direct
    probe = re.sub(r"[+!*°:]", " ", name)
    return edition_form(probe, parser)
