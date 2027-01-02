def eval2(s: str) -> int:
    s = "".join(s.split())            # alle Leerzeichen weg
    if not s:
        raise ValueError("leer")
    pos = 0

    def peek():
        return s[pos] if pos < len(s) else ""

    def trunc_div(a, b):
        if b == 0:
            raise ZeroDivisionError
        q = abs(a) // abs(b)
        return -q if (a < 0) != (b < 0) else q

    def parse_expr():
        nonlocal pos
        v = parse_term()
        while peek() in ("+", "-"):
            op = s[pos]; pos += 1
            r = parse_term()
            v = v + r if op == "+" else v - r
        return v

    def parse_term():
        nonlocal pos
        v = parse_factor()
        while peek() in ("*", "/"):
            op = s[pos]; pos += 1
            r = parse_factor()
            v = v * r if op == "*" else trunc_div(v, r)
        return v

    def parse_factor():
        nonlocal pos
        if peek() == "-":                 # unaeres Minus
            pos += 1
            return -parse_factor()
        return parse_primary()

    def parse_primary():
        nonlocal pos
        if peek() == "(":
            pos += 1
            v = parse_expr()
            if peek() != ")":
                raise ValueError("fehlende )")
            pos += 1
            return v
        start = pos
        while peek().isdigit():
            pos += 1
        if pos == start:
            raise ValueError("Zahl erwartet")
        return int(s[start:pos])

    v = parse_expr()
    if pos != len(s):
        raise ValueError("Rest")
    return v
