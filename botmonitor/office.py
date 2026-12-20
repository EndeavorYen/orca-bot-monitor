"""Pixel-art office sprites as inline SVG.

One cubicle per bot on a 64 x 56 pixel grid (viewBox starts at y = -8 so
there is room above the head for the status light, "Zz" and speech bubbles). Colors come from CSS classes
so light and dark themes can restyle them; the shirt color is per bot.
Animations are CSS classes and are switched off under
prefers-reduced-motion, leaving the static pose.
"""

SHIRTS = ["#e4572e", "#2e86ab", "#7b9e2f", "#a23b72", "#f18f01", "#3d5a80", "#6a4c93", "#1b998b"]


def shirt_for(name):
    h = 0
    for ch in name:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return SHIRTS[h % len(SHIRTS)]


def _r(x, y, w, h, cls, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" class="{cls}"{extra}/>'


def _desk():
    return "".join([
        _r(4, 28, 56, 8, "px-desk"),
        _r(4, 36, 56, 5, "px-desk-edge"),
        _r(7, 41, 2, 6, "px-desk-edge"),
        _r(55, 41, 2, 6, "px-desk-edge"),
        _r(38, 30, 11, 3, "px-key"),
        _r(39, 31, 9, 1, "px-key-row"),
    ])


def _monitor(screen):
    parts = [
        _r(8, 10, 22, 16, "px-frame"),
        _r(17, 26, 4, 2, "px-frame"),
        _r(14, 28, 10, 2, "px-frame"),
        _r(10, 12, 18, 12, f"px-screen px-screen-{screen}"),
    ]
    if screen == "code":
        parts += [
            _r(12, 14, 9, 1, "px-code a-code a-code1"),
            _r(12, 16, 12, 1, "px-code a-code a-code2"),
            _r(14, 18, 7, 1, "px-code a-code a-code3"),
            _r(12, 20, 10, 1, "px-code a-code a-code4"),
            _r(23, 20, 1, 2, "px-cursor a-blink"),
        ]
    elif screen == "static":
        parts += [_r(12, 14, 9, 1, "px-code"), _r(12, 16, 12, 1, "px-code"), _r(14, 18, 7, 1, "px-code")]
    elif screen == "spinner":
        parts.append('<g class="a-spin" style="transform-origin:19px 18px">'
                     '<circle cx="19" cy="18" r="3.5" class="px-spinner" fill="none" stroke-width="1.5" '
                     'stroke-dasharray="14 8"/></g>')
    elif screen == "alert":
        parts += [_r(18, 14, 2, 5, "px-alert"), _r(18, 20, 2, 2, "px-alert")]
    elif screen == "off":
        parts.append(_r(26, 22, 1, 1, "px-led"))
    return "".join(parts)


def _chair(empty):
    parts = [_r(36, 14, 14, 16, "px-chair")]
    if empty:
        parts += [_r(37, 15, 12, 13, "px-chair-hi"), _r(34, 24, 18, 4, "px-chair")]
    return "".join(parts)


def _head(x, y, eyes="open"):
    parts = [
        _r(x, y, 9, 7, "px-skin"),
        _r(x, y - 2, 9, 3, "px-hair"),
        _r(x - 1, y - 1, 1, 4, "px-hair"),
        _r(x + 9, y - 1, 1, 4, "px-hair"),
    ]
    if eyes == "open":
        parts += [_r(x + 2, y + 3, 1, 1, "px-eye"), _r(x + 6, y + 3, 1, 1, "px-eye")]
    elif eyes == "down":
        parts += [_r(x + 2, y + 4, 1, 1, "px-eye"), _r(x + 6, y + 4, 1, 1, "px-eye")]
    elif eyes == "wide":
        parts += [_r(x + 1, y + 2, 2, 2, "px-eye"), _r(x + 6, y + 2, 2, 2, "px-eye"),
                  _r(x + 4, y + 5, 1, 1, "px-eye")]
    elif eyes == "closed":
        parts += [_r(x + 1, y + 4, 2, 1, "px-eye"), _r(x + 6, y + 4, 2, 1, "px-eye")]
    elif eyes == "happy":
        parts += [_r(x + 2, y + 3, 1, 1, "px-eye"), _r(x + 6, y + 3, 1, 1, "px-eye"),
                  _r(x + 3, y + 5, 3, 1, "px-mouth")]
    return "".join(parts)


def _body(shirt):
    return f'<rect x="37" y="17" width="13" height="12" fill="{shirt}"/>'


def _arm(x, y, w, h, shirt, cls=""):
    c = f' class="{cls}"' if cls else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{shirt}"{c}/>'


def _light(level):
    """Status light above the head: green on track, yellow watch, red act."""
    cls = f"px-light px-light-{level}" + (" a-glow" if level == "act" else "")
    return (f'<g class="{cls}">' + _r(42, 0, 4, 5, "") + _r(41, 1, 6, 3, "") + "</g>"
            + _r(43, 1, 1, 1, "px-light-hi"))


def cubicle_svg(pose, shirt, level="ok"):
    """Return the inline SVG for one desk in the given pose."""
    screen = {"typing": "code", "thinking": "static", "stuck": "spinner", "hand_raised": "alert",
              "waiting": "dim", "sleeping": "off", "away": "off"}[pose]
    p = [_chair(pose == "away"), _monitor(screen)]
    if pose == "typing":
        p += [_body(shirt), _head(39, 10, "down"),
              _arm(35, 19, 3, 9, shirt), _arm(49, 19, 3, 9, shirt)]
        p.append(_desk())
        p += [_r(37, 28, 3, 2, "px-skin a-tap1"), _r(47, 28, 3, 2, "px-skin a-tap2")]
    elif pose == "thinking":
        p += [_body(shirt), _head(39, 10, "open"),
              _arm(35, 19, 3, 9, shirt), _arm(49, 19, 3, 9, shirt)]
        p.append(_desk())
        p += [_r(37, 28, 3, 2, "px-skin"), _r(47, 28, 3, 2, "px-skin")]
    elif pose == "stuck":
        p += [_body(shirt), _head(39, 10, "wide"),
              _arm(35, 19, 3, 9, shirt), _arm(49, 19, 3, 9, shirt)]
        p.append(_desk())
        p += [_r(37, 28, 3, 2, "px-skin"), _r(47, 28, 3, 2, "px-skin")]
        p.append('<g class="a-drip">' + _r(50, 7, 2, 3, "px-sweat") + _r(50, 6, 1, 1, "px-sweat") + "</g>")
        p.append('<g class="a-drip a-drip2">' + _r(36, 9, 2, 2, "px-sweat") + "</g>")
    elif pose == "hand_raised":
        p += [_body(shirt), _head(39, 10, "open"),
              _arm(35, 19, 3, 9, shirt), _arm(50, 4, 3, 15, shirt, "a-wave")]
        p.append(_r(50, 1, 3, 3, "px-skin a-wave"))
        p.append(_desk())
        p.append(_r(37, 28, 3, 2, "px-skin"))
    elif pose == "waiting":
        # Sitting back, phone in hand, a "..." bubble: waiting for a reply.
        p += [_body(shirt), _head(39, 10, "down"), _arm(35, 19, 3, 9, shirt), _arm(47, 18, 3, 5, shirt)]
        p += [_r(44, 17, 4, 6, "px-phone"), _r(45, 18, 2, 4, "px-phone-screen")]
        p.append('<g class="a-dots">' + _r(26, 1, 12, 7, "px-bubble") + _r(36, 8, 2, 2, "px-bubble")
                 + _r(28, 4, 2, 1, "px-dot") + _r(31, 4, 2, 1, "px-dot a-dot2") + _r(34, 4, 2, 1, "px-dot a-dot3")
                 + "</g>")
        p.append(_desk())
        p.append(_r(37, 28, 3, 2, "px-skin"))
    elif pose == "sleeping":
        p += [f'<rect x="37" y="20" width="13" height="9" fill="{shirt}"/>']
        p.append(_desk())
        p += [_arm(34, 26, 19, 4, shirt), _head(39, 22, "closed")]
        p.append('<g class="a-zzz"><text x="50" y="12" class="px-z">z</text>'
                 '<text x="54" y="6" class="px-z px-z2">Z</text></g>')
    else:  # away: empty chair, nobody at the desk
        p.append(_desk())
    if pose != "away":
        p.append(_light(level))
    return ('<svg class="sprite" viewBox="0 -8 64 56" shape-rendering="crispEdges" aria-hidden="true">'
            + "".join(p) + "</svg>")


def lounge_figure_svg(shirt):
    """A small seated figure for the lounge sofa, holding a mug."""
    p = [
        _r(3, 2, 9, 3, "px-hair"), _r(3, 4, 9, 7, "px-skin"),
        _r(5, 7, 1, 1, "px-eye"), _r(9, 7, 1, 1, "px-eye"), _r(6, 9, 3, 1, "px-mouth"),
        f'<rect x="1" y="11" width="13" height="10" fill="{shirt}"/>',
        _r(10, 13, 5, 5, "px-mug"), _r(11, 14, 3, 1, "px-coffee"),
        '<g class="a-steam">' + _r(12, 9, 1, 2, "px-steam") + _r(13, 7, 1, 2, "px-steam") + "</g>",
    ]
    return ('<svg class="lounger" viewBox="0 0 16 22" shape-rendering="crispEdges" aria-hidden="true">'
            + "".join(p) + "</svg>")
