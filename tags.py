"""Optional bridge drawing conventions. Use only for matching sheet layouts."""

import re


def expand_anchor_tag(tag):
    """展开锚头覆盖标签, 如 (AB12 3C) 展开为 AB1, AB2, AB3C"""
    t = tag.strip().strip("()_ ").replace("#", "")
    tokens = t.split()
    r_pref = False
    if tokens and tokens[0].upper() == "R":
        r_pref = True
        tokens = tokens[1:]
    base, out = None, []
    for tok in tokens:
        m = re.match(r"^([A-Za-z]+)(.*)$", tok)
        letters, rest = (m.group(1).upper(), m.group(2)) if m else ("", tok)
        if not rest:
            base = letters
            continue
        if letters:
            if base and base != letters and base.endswith(letters):
                letters = base  # 继承较长前缀
            base = letters
        use = letters if letters else (base or "")
        pre = "R" if r_pref else ""
        if rest.isdigit() and len(rest) > 1:
            out.extend(pre + use + d for d in rest)
        else:
            out.append(pre + use + rest)
    return [x.upper() for x in out]


def expand_hv_tag(tag):
    """展开线型标签, 如 '(H01-H12)' -> [H01..H12]; '(H13-16 21-23)' -> [H13..H16,H21..H23]"""
    t = tag.strip().strip("()_ ")
    out, letter = [], None
    for tok in t.split():
        m = re.match(r"^([HV])?(\d+)([A-Z])?(?:-([HV])?(\d+)([A-Z]?))?$", tok.upper())
        if not m:
            continue
        if m.group(1):
            letter = m.group(1)
        if letter is None:
            continue
        n1, s1 = int(m.group(2)), m.group(3) or ""
        if m.group(5):
            if (
                (m.group(4) and m.group(4) != letter)
                or int(m.group(5)) - n1 > 1000
                or int(m.group(5)) < n1
                or s1
                or m.group(6)
            ):
                raise ValueError("Ambiguous or excessive range: " + tok)
            for n in range(n1, int(m.group(5)) + 1):
                out.append(f"{letter}{n:02d}")
        else:
            out.append(f"{letter}{n1:02d}{s1}")
    return out


def parse_sheet3(text):
    def field(name):
        m = re.search(name + r"\n[^\n]+\n([^\n]+)\n", text, re.IGNORECASE)
        return m.group(1).strip() if m else None

    def has_x(name):
        m = re.search(name + r"\n[^\n]+\n(X)\n", text, re.IGNORECASE)
        return bool(m)

    return {
        "segment_type": field("SEGMENT TYPE"),
        "rebar_type": field("SEGMENT REINFORCEMENT TYPE"),
        "perm_top_x": has_x("PERMANENT TOP PT BLISTER"),
        "perm_bottom_x": has_x("PERMANENT BOTTOM PT BLISTER"),
        "temp_bottom_x": has_x("TEMPORARY BOTTOM PT BLISTER"),
    }


def parse_sheet2_temp_type(text):
    m = re.search(r"TEMPORARY BLISTER SHALL REFER TO TYPE\s*(\d+)", text, re.IGNORECASE)
    return int(m.group(1)) if m else None
