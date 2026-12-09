"""Reads a stylesheet's custom properties per theme (light, dark, Red) for the accessibility checks.

The source tree is the repository unless ZIMI_A11Y_SRC names another checkout (a directory holding zimi/), which is how the checks are
shown to fail on older sources. Colour maths is in a11ykit.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import a11ykit as K  # noqa: E402

ROOT = os.environ.get("ZIMI_A11Y_SRC") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(ROOT, "zimi", "builtin", "games")
STATIC = os.path.join(ROOT, "zimi", "static")
THEMES = ("light", "dark", "red")
COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)")
ROOT_SEL = re.compile(r"(:root|html)(\.[\w-]+|\[[^\]]+\]|:not\([^)]*\)|:root)*")


def rules(css):
    """(at-rule stack, selector, declaration body) for every rule, however deep the @media nesting."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    i, n, buf, stack = 0, len(css), "", []
    while i < n:
        ch = css[i]
        if ch == "{":
            head, buf = buf.strip(), ""
            if head.startswith("@"):
                stack.append(head)
                i += 1
                continue
            j = css.index("}", i)
            yield list(stack), head, css[i + 1:j]
            i = j + 1
            continue
        if ch == ";":  # an @import (or other statement at-rule) has no body: it ends here
            buf = ""
            i += 1
            continue
        if ch == "}":
            if stack:
                stack.pop()
            buf = ""
            i += 1
            continue
        buf += ch
        i += 1


def theme_of(stack, sel):
    s = " ".join(stack) + " " + sel
    dark_media = "prefers-color-scheme: dark" in s or "prefers-color-scheme:dark" in s
    if "night-red" in s:
        return "red"
    if 'data-theme="light"' in s and not dark_media:
        return "light"
    if 'data-theme="dark"' in s or dark_media:
        return "dark"
    if "prefers-color-scheme: light" in s or "prefers-color-scheme:light" in s:
        return "light"
    if any(w in s for w in ("prefers-reduced-motion", "print", "prefers-reduced-transparency", "@supports")):
        return None
    return "base"


def decls(body):
    out = {}
    for d in body.split(";"):
        if ":" in d:
            k, v = d.split(":", 1)
            out[k.strip().lower()] = v.replace("!important", "").strip()
    return out


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def own_tokens(path):
    """{layer: {--name: value}} for the :root declarations of one stylesheet, layers base/light/dark/red as written."""
    t = {"base": {}, "light": {}, "dark": {}, "red": {}}
    for stack, sel, body in rules(read(path)):
        th = theme_of(stack, sel)
        if th is None or not any(ROOT_SEL.fullmatch(p.strip()) for p in sel.split(",")):
            continue
        for k, v in decls(body).items():
            if k.startswith("--"):
                t[th][k] = v
    return t


def stack_layers(t):
    out = {}
    for th in THEMES:
        d = dict(t["base"])
        if th in ("dark", "red"):
            d.update(t["dark"])
        if th == "light":
            d.update(t["light"])
        if th == "red":
            d.update(t["red"])
        out[th] = d
    return out


def tokens(paths):
    """{theme: {--name: value}} with the layers stacked: base, then dark under dark and Red, light over base, Red over dark."""
    t = {"base": {}, "light": {}, "dark": {}, "red": {}}
    for p in paths:
        for layer, d in own_tokens(p).items():
            t[layer].update(d)
    return stack_layers(t)


def resolve(v, tok, depth=0):
    if v is None or depth > 8:
        return v

    def sub(m):
        val = tok.get(m.group(1))
        if val is None:
            val = m.group(2).strip() if m.group(2) else ""
        return resolve(val, tok, depth + 1)
    return re.sub(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)", sub, v)


def first_colour(v):
    if not v:
        return None
    m = COLOR_RE.search(v)
    if m:
        return K.parse(m.group(0))
    for w in re.findall(r"[a-z]+", v.lower()):
        if w in K.NAMED:
            return K.parse(w)
    return None


def colour(tok, name, ground=None):
    """A token resolved to a colour (a translucent one is laid over ground), or None."""
    c = first_colour(resolve(tok.get(name), tok))
    if c is not None and c[3] < 1 and ground is not None:
        c = K.over(c, ground)
    return c


def hexof(c):
    return "#%02x%02x%02x" % tuple(int(round(x)) for x in c[:3])
