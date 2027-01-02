def eval_ausdruck(s: str) -> int:
    s = s.replace(" ", "")
    if not s:
        raise ValueError("leer")
    pos = 0

    def peek():
        return s[pos] if pos < len(s) else ""

    def trunc_div(a, b):
        if b == 0:
            raise ZeroDivisionError()
        q = abs(a) // abs(b)
        return q if (a < 0) == (b < 0) else -q

    def number():
        nonlocal pos
        start = pos
        while pos < len(s) and s[pos].isdigit():
            pos += 1
        if start == pos:
            raise ValueError("keine Zahl")
        return int(s[start:pos])

    def factor():
        nonlocal pos
        if peek() == "(":
            pos += 1
            v = expr()
            if peek() != ")":
                raise ValueError("Klammer offen")
            pos += 1
            return v
        return number()

    def term():
        nonlocal pos
        v = factor()
        while peek() in ("*", "/"):
            op = s[pos]; pos += 1
            r = factor()
            v = v * r if op == "*" else trunc_div(v, r)
        return v

    def expr():
        nonlocal pos
        v = term()
        while peek() in ("+", "-"):
            op = s[pos]; pos += 1
            r = term()
            v = v + r if op == "+" else v - r
        return v

    result = expr()
    if pos != len(s):
        raise ValueError("Rest")
    return result
