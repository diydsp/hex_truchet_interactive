"""
Generate built-in placeholder hex Truchet tile PNGs.
Each style is a 256x256 RGBA image of a flat-top hex tile.
"""
import math
from PIL import Image, ImageDraw

SIZE = 256

def _base(size=SIZE):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = cy = size / 2
    R = size / 2 - 2
    hex_pts = [(cx + R * math.cos(math.radians(i * 60)),
                cy + R * math.sin(math.radians(i * 60))) for i in range(6)]
    draw.polygon(hex_pts, fill=(120, 120, 120, 255))
    return img, draw, cx, cy, R

def _edge_mid(cx, cy, R, idx):
    a = math.radians(30 + 60 * idx)
    r = R * math.sqrt(3) / 2
    return cx + r * math.cos(a), cy + r * math.sin(a)

def _arc(draw, cx, cy, R, e1, e2, half_band, outline_w):
    p1 = _edge_mid(cx, cy, R, e1)
    p2 = _edge_mid(cx, cy, R, e2)
    v_ang = math.radians(e2 * 60)
    vx = cx + R * math.cos(v_ang)
    vy = cy + R * math.sin(v_ang)
    arc_r = math.dist((vx, vy), p1)
    a1 = math.degrees(math.atan2(p1[1] - vy, p1[0] - vx))
    a2 = math.degrees(math.atan2(p2[1] - vy, p2[0] - vx))
    delta = (a2 - a1) % 360
    if delta > 180:
        a1, a2 = a2, a1
        delta = 360 - delta
    start, end = a1, a1 + delta
    for dr, col, w in [
        (half_band + outline_w, (20, 20, 20, 255),   int(outline_w * 2 + 1)),
        (half_band,             (255, 255, 255, 255), int(half_band * 2 + 1)),
        (-half_band - outline_w,(20, 20, 20, 255),   int(outline_w * 2 + 1)),
    ]:
        r2 = arc_r + dr
        if r2 <= 0:
            continue
        bbox = [vx - r2, vy - r2, vx + r2, vy + r2]
        draw.arc(bbox, start=start, end=end, fill=col, width=max(1, w))


def make_arcs(path="tile_arcs.png", size=SIZE):
    """Three short arcs connecting adjacent edge pairs (0-1, 2-3, 4-5)."""
    img, draw, cx, cy, R = _base(size)
    half_band = R * 0.20
    outline_w = R * 0.06
    for e1, e2 in [(0, 1), (2, 3), (4, 5)]:
        _arc(draw, cx, cy, R, e1, e2, half_band, outline_w)
    _apply_mask_and_save(img, cx, cy, R, path)


def make_long_arcs(path="tile_long.png", size=SIZE):
    """Three long arcs connecting skip-one edge pairs (0-2, 2-4, 4-0) — bigger curves."""
    img, draw, cx, cy, R = _base(size)
    half_band = R * 0.18
    outline_w = R * 0.055

    # Long arc: connect edges 2 apart, curving around the centre
    # For e1, e2 two apart, the arc centre is the hex centre itself
    # arc radius = distance from centre to edge midpoint = apothem
    apothem = R * math.sqrt(3) / 2
    for (e1, e2) in [(0, 2), (2, 4), (4, 0)]:
        p1 = _edge_mid(cx, cy, R, e1)
        p2 = _edge_mid(cx, cy, R, e2)
        # arc centre = vertex between them (vertex e1+1)
        v_ang = math.radians(((e1 + 1) % 6) * 60)
        vx = cx + R * math.cos(v_ang)
        vy = cy + R * math.sin(v_ang)
        arc_r = math.dist((vx, vy), p1)
        a1 = math.degrees(math.atan2(p1[1] - vy, p1[0] - vx))
        a2 = math.degrees(math.atan2(p2[1] - vy, p2[0] - vx))
        delta = (a2 - a1) % 360
        if delta > 180:
            a1, a2 = a2, a1
            delta = 360 - delta
        start, end = a1, a1 + delta
        for dr, col, w in [
            (half_band + outline_w, (20, 20, 20, 255),   int(outline_w * 2 + 1)),
            (half_band,             (255, 255, 255, 255), int(half_band * 2 + 1)),
            (-half_band - outline_w,(20, 20, 20, 255),   int(outline_w * 2 + 1)),
        ]:
            r2 = arc_r + dr
            if r2 <= 0:
                continue
            bbox = [vx - r2, vy - r2, vx + r2, vy + r2]
            draw.arc(bbox, start=start, end=end, fill=col, width=max(1, w))
    _apply_mask_and_save(img, cx, cy, R, path)


def make_spokes(path="tile_spokes.png", size=SIZE):
    """Three straight lines from edge midpoints to centre — spoke / Y shape."""
    img, draw, cx, cy, R = _base(size)
    half_band = int(R * 0.18)
    outline_w = int(R * 0.055)
    for idx in [0, 2, 4]:
        p = _edge_mid(cx, cy, R, idx)
        for dw, col in [
            (half_band + outline_w, (20, 20, 20, 255)),
            (half_band,             (255, 255, 255, 255)),
        ]:
            draw.line([p, (cx, cy)], fill=col, width=max(1, dw * 2))
    # re-draw inner outline on top
    for idx in [0, 2, 4]:
        p = _edge_mid(cx, cy, R, idx)
        draw.line([p, (cx, cy)], fill=(20, 20, 20, 255), width=max(1, outline_w * 2))
    _apply_mask_and_save(img, cx, cy, R, path)


def make_zigzag(path="tile_zigzag.png", size=SIZE):
    """S-curve: arc from edge 0 to edge 3 (opposite) via two quarter-turns."""
    img, draw, cx, cy, R = _base(size)
    half_band = R * 0.18
    outline_w = R * 0.055
    # Two arcs making an S: (5,0) and (3,2) — crossing pairs
    for e1, e2 in [(5, 0), (2, 3)]:
        _arc(draw, cx, cy, R, e1, e2, half_band, outline_w)
    # Centre connecting arc (4,1) closes it
    _arc(draw, cx, cy, R, 4, 1, half_band, outline_w)
    _apply_mask_and_save(img, cx, cy, R, path)


def _apply_mask_and_save(img, cx, cy, R, path):
    mask = Image.new("L", img.size, 0)
    mdraw = ImageDraw.Draw(mask)
    pts = [(cx + (R - 1) * math.cos(math.radians(i * 60)),
            cy + (R - 1) * math.sin(math.radians(i * 60))) for i in range(6)]
    mdraw.polygon(pts, fill=255)
    img.putalpha(mask)
    img.save(path)
    print(f"Saved {path}")


BUILTINS = [
    ("Arcs (adjacent)",  "tile_arcs.png",    make_arcs),
    ("Arcs (long)",      "tile_long.png",     make_long_arcs),
    ("Spokes / Y",       "tile_spokes.png",   make_spokes),
    ("Zigzag / S",       "tile_zigzag.png",   make_zigzag),
]

def ensure_builtins(script_dir):
    import os
    for name, fname, fn in BUILTINS:
        p = os.path.join(script_dir, fname)
        if not os.path.exists(p):
            fn(p)
    return [(name, os.path.join(script_dir, fname)) for name, fname, _ in BUILTINS]


if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    for name, fname, fn in BUILTINS:
        fn(os.path.join(here, fname))
