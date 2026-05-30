"""
Standalone hex placement picker.
Launched as a subprocess by hex_truchet.py.
Writes placement JSON to stdout on each confirm (Enter/Space).
Stays open until the window is closed.

Usage: python hex_picker.py <image_path> <hex_radius>
Output lines: JSON {"cx": ..., "cy": ..., "rot": ..., "r": ...}
"""

import sys
import math
import json
import pygame

def run(image_path, hex_radius):
    from PIL import Image as PILImage

    src = PILImage.open(image_path).convert("RGBA")
    iw, ih = src.size

    MAX_DIM = 900
    scale   = min(MAX_DIM / iw, MAX_DIM / ih, 1.0)
    disp_w  = int(iw * scale)
    disp_h  = int(ih * scale)

    pygame.init()
    win = pygame.display.set_mode((disp_w, disp_h))
    pygame.display.set_caption(
        "Hex Picker  |  Drag=move  Scroll=scale  R/Shift+R=±1°  [/]=±15°  (close to finish)"
    )

    pg_img = pygame.image.fromstring(src.tobytes(), src.size, src.mode).convert_alpha()
    if scale != 1.0:
        pg_img = pygame.transform.smoothscale(pg_img, (disp_w, disp_h))

    font = pygame.font.SysFont("Consolas", 13)

    cx     = disp_w / 2
    cy     = disp_h / 2
    disp_r = hex_radius * 3.5
    rot    = 0.0
    dragging = False
    last_emitted = None   # (cx, cy, rot, disp_r) — only emit when this changes

    def hex_pts(cx, cy, r, rot_deg):
        return [
            (cx + r * math.cos(math.radians(i * 60 + rot_deg)),
             cy + r * math.sin(math.radians(i * 60 + rot_deg)))
            for i in range(6)
        ]

    def draw_dashed_poly(surf, pts, col, width=2, dash=10):
        n = len(pts)
        for i in range(n):
            p1 = pts[i];  p2 = pts[(i+1) % n]
            dx, dy = p2[0]-p1[0], p2[1]-p1[1]
            length = math.hypot(dx, dy)
            steps  = max(1, int(length / dash))
            for s in range(steps):
                if s % 2 == 0:
                    t1 = s/steps;  t2 = (s+1)/steps
                    a = (p1[0]+dx*t1, p1[1]+dy*t1)
                    b = (p1[0]+dx*t2, p1[1]+dy*t2)
                    pygame.draw.line(surf, col, a, b, width)

    def emit_if_changed():
        nonlocal last_emitted
        state = (round(cx, 1), round(cy, 1), round(rot, 2), round(disp_r, 2))
        if state != last_emitted:
            last_emitted = state
            data = {"cx": cx/scale, "cy": cy/scale, "rot": rot, "r": disp_r/scale}
            print(json.dumps(data), flush=True)

    clock = pygame.time.Clock()
    running = True
    while running:
        changed = False
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    step = -1.0 if (pygame.key.get_mods() & pygame.KMOD_SHIFT) else 1.0
                    rot = (rot + step) % 360
                    changed = True
                elif event.key == pygame.K_LEFTBRACKET:
                    rot = (rot - 15) % 360
                    changed = True
                elif event.key == pygame.K_RIGHTBRACKET:
                    rot = (rot + 15) % 360
                    changed = True

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    dragging = True
                    cx, cy = event.pos
                    changed = True
                elif event.button == 4:
                    disp_r = min(disp_r * 1.06, min(disp_w, disp_h) * 0.9)
                    changed = True
                elif event.button == 5:
                    disp_r = max(disp_r / 1.06, 10)
                    changed = True

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    dragging = False

            elif event.type == pygame.MOUSEMOTION:
                if dragging:
                    cx, cy = event.pos
                    changed = True

        if changed:
            emit_if_changed()

        win.blit(pg_img, (0, 0))

        pts = hex_pts(cx, cy, disp_r, rot)

        # Edge midpoint ticks
        for i in range(6):
            a   = math.radians(i*60 + 30 + rot)
            em  = (cx + disp_r*math.sqrt(3)/2 * math.cos(a),
                   cy + disp_r*math.sqrt(3)/2 * math.sin(a))
            ta  = math.radians(i*60 + 30 + rot + 90)
            tl  = disp_r * 0.08
            pygame.draw.line(win, (255,200,0),
                             (em[0]+tl*math.cos(ta), em[1]+tl*math.sin(ta)),
                             (em[0]-tl*math.cos(ta), em[1]-tl*math.sin(ta)), 2)

        draw_dashed_poly(win, pts, (255, 230, 0), width=2, dash=10)

        # Crosshair
        pygame.draw.line(win, (255,230,0), (cx-14, cy), (cx+14, cy), 1)
        pygame.draw.line(win, (255,230,0), (cx, cy-14), (cx, cy+14), 1)
        pygame.draw.circle(win, (255,230,0), (int(cx), int(cy)), 3, 1)

        # HUD
        lines = [
            f"centre ({cx/scale:.0f}, {cy/scale:.0f})  "
            f"radius {disp_r/scale:.0f}px  rot {rot:.0f}°",
            "drag=move  scroll=scale  R/Shift+R=±1°  [/]=±15°  (close to finish)",
        ]
        for i, txt in enumerate(lines):
            surf = font.render(txt, True, (255, 255, 180))
            win.blit(surf, (8, 8 + i*18))

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: hex_picker.py <image_path> <hex_radius>", file=sys.stderr)
        sys.exit(1)
    run(sys.argv[1], float(sys.argv[2]))
