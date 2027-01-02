import re

def parse_dauer(s: str) -> int:
    s = s.strip()
    if not s:
        raise ValueError("leer")
    if not re.fullmatch(r"(\d+[hms])+", s):
        raise ValueError("ungueltig")
    total = 0
    for num, unit in re.findall(r"(\d+)([hms])", s):
        total += int(num) * {"h": 3600, "m": 60, "s": 1}[unit]
    return total
