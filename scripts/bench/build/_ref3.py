def glob_match(pattern: str, text: str) -> bool:
    # tokenize mit Escape
    toks = []
    i, n = 0, len(pattern)
    while i < n:
        c = pattern[i]
        if c == "\\":
            if i + 1 >= n:
                raise ValueError("dangling escape")
            toks.append(("lit", pattern[i + 1])); i += 2
        elif c == "*":
            toks.append(("star",)); i += 1
        elif c == "?":
            toks.append(("any",)); i += 1
        else:
            toks.append(("lit", c)); i += 1
    from functools import lru_cache
    T, S = len(toks), len(text)

    @lru_cache(None)
    def m(ti, si):
        if ti == T:
            return si == S
        t = toks[ti]
        if t[0] == "star":
            if m(ti + 1, si):
                return True
            return si < S and m(ti, si + 1)
        if si >= S:
            return False
        if t[0] == "any":
            return m(ti + 1, si + 1)
        return text[si] == t[1] and m(ti + 1, si + 1)

    return m(0, 0)
