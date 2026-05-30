"""
Hex Truchet Tile Viewer
Left pane:  text console — type rows of digits 1-6, one digit per hex tile
Right pane: hex grid — each tile is the loaded image rotated by (N-1)*60°

Tile loading:
  CLI arg      python hex_truchet.py mytile.png
  L            open file dialog
  Drag & drop  drop a PNG onto the window
  F1-F4        cycle built-in tile styles
"""

import math
import random
import os
import sys
import json
import threading
import subprocess
import pygame

CONSOLE_W  = 260
GRID_W     = 860
WIN_H      = 820
WIN_W      = CONSOLE_W + GRID_W
HEX_SIZE   = 48

BG         = (90, 90, 90)
CONSOLE_BG = (25, 25, 25)
CURSOR_COL = (80, 200, 120)
TEXT_COL   = (200, 220, 200)
DIM_COL    = (100, 120, 100)
HIGHLIGHT  = (160, 200, 160)


# ── Hex geometry (flat-top, col-offset) ──────────────────────────────────────
def hex_center(col, row, size):
    x = col * size * 1.5
    y = row * size * math.sqrt(3) + (col % 2) * size * math.sqrt(3) / 2
    return x, y

def hex_cols_rows(grid_w, grid_h, size):
    cols = int(grid_w / (size * 1.5)) + 2
    rows = int(grid_h / (size * math.sqrt(3))) + 2
    return cols, rows

def pixel_to_hex(px, py, size, margin_x, margin_y):
    """Return (col, row) of the hex nearest to pixel (px, py), or None."""
    # Invert hex_center: px = col*size*1.5 + margin_x,  py = row*size*sqrt3 + col%2*size*sqrt3/2 + margin_y
    # Estimate col from x first, then refine by checking neighbours.
    x = px - margin_x
    y = py - margin_y
    col_f = x / (size * 1.5)
    col0  = int(round(col_f))
    best_col, best_row, best_d = None, None, float("inf")
    for col in range(col0 - 1, col0 + 2):
        cx, cy = hex_center(col, 0, size)
        row_f = (y - (col % 2) * size * math.sqrt(3) / 2) / (size * math.sqrt(3))
        for row in range(int(row_f) - 1, int(row_f) + 2):
            hx, hy = hex_center(col, row, size)
            d = math.hypot(x - hx, y - hy)
            if d < best_d:
                best_d, best_col, best_row = d, col, row
    return best_col, best_row


# ── Picker subprocess helpers ─────────────────────────────────────────────────
# The picker runs as a separate process (hex_picker.py) so both windows are
# live simultaneously. It emits one JSON line per Enter/Space press.
# A reader thread stuffs those lines into a list; the main loop drains it.

class PickerProcess:
    """Manages one hex_picker.py subprocess and collects its output."""

    def __init__(self, image_path, hex_radius, script_dir):
        picker = os.path.join(script_dir, "hex_picker.py")
        self._proc = subprocess.Popen(
            [sys.executable, picker, image_path, str(hex_radius)],
            stdout=subprocess.PIPE,
            text=True,
        )
        self._lines = []
        self._lock  = threading.Lock()
        t = threading.Thread(target=self._reader, daemon=True)
        t.start()

    def _reader(self):
        for line in self._proc.stdout:
            line = line.strip()
            if line:
                with self._lock:
                    self._lines.append(line)

    def poll(self):
        """Return list of new placement dicts since last call, oldest first."""
        with self._lock:
            lines, self._lines = self._lines, []
        results = []
        for ln in lines:
            try:
                d = json.loads(ln)
                results.append((d["cx"], d["cy"], d["rot"], d["r"]))
            except Exception:
                pass
        return results

    def alive(self):
        return self._proc.poll() is None

    def kill(self):
        if self.alive():
            self._proc.terminate()


# ── Tile cache ────────────────────────────────────────────────────────────────
def build_tile_cache(tile_path, size, placement=None):
    """
    Load PNG, crop + rotate to the picked hex region, hex-mask it, and
    pre-render 6 grid-rotation steps as pygame Surfaces.

    placement = (cx, cy, rot_deg, src_radius) in image-pixel coords, or None
                for a default centred crop.
    """
    from PIL import Image, ImageDraw

    src = Image.open(tile_path).convert("RGBA")
    iw, ih = src.size

    tile_px = int(size * 2)   # output canvas: circumdiameter
    R       = size - 1        # output hex circumradius

    if placement is None:
        cx_img   = iw / 2
        cy_img   = ih / 2
        rot_deg  = 0.0
        src_r    = min(iw, ih) / 2
    else:
        cx_img, cy_img, rot_deg, src_r = placement

    # ── Step 1: crop a square of side 2*src_r around (cx_img, cy_img) ──
    half = src_r
    left   = cx_img - half
    top    = cy_img - half
    right  = cx_img + half
    bottom = cy_img + half

    # Pad with transparent pixels if crop goes outside image bounds
    pad_l = max(0, -left)
    pad_t = max(0, -top)
    crop_l = max(0, int(left))
    crop_t = max(0, int(top))
    crop_r = min(iw, int(right))
    crop_b = min(ih, int(bottom))

    side = int(half * 2)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    region = src.crop((crop_l, crop_t, crop_r, crop_b))
    canvas.paste(region, (int(pad_l), int(pad_t)))

    # ── Step 2: apply the user's extra rotation to align the hex ──
    canvas = canvas.rotate(-rot_deg, resample=Image.BICUBIC, expand=False)

    # ── Step 3: resize to output tile_px × tile_px ──
    img = canvas.resize((tile_px, tile_px), Image.LANCZOS)

    # ── Step 4: hex mask (flat-top, centred) ──
    mask  = Image.new("L", (tile_px, tile_px), 0)
    mdraw = ImageDraw.Draw(mask)
    tcx = tcy = tile_px / 2
    pts = [(tcx + R * math.cos(math.radians(i * 60)),
            tcy + R * math.sin(math.radians(i * 60))) for i in range(6)]
    mdraw.polygon(pts, fill=255)
    img.putalpha(mask)

    # ── Step 5: pre-render 6 grid-rotation steps ──
    cache = []
    for n in range(6):
        rotated = img.rotate(n * 60, resample=Image.BICUBIC, expand=False)
        pg_surf = pygame.image.fromstring(
            rotated.tobytes(), rotated.size, rotated.mode
        ).convert_alpha()
        cache.append(pg_surf)

    return cache, tile_px


# ── Grid state ────────────────────────────────────────────────────────────────
class HexGrid:
    def __init__(self, cols, rows):
        self.cols = cols
        self.rows = rows
        self.rotations = [
            [random.randint(1, 6) for _ in range(cols)]
            for _ in range(rows)
        ]

    def set(self, row, col, val):
        if 0 <= row < self.rows and 0 <= col < self.cols:
            self.rotations[row][col] = val

    def get(self, row, col):
        if 0 <= row < self.rows and 0 <= col < self.cols:
            return self.rotations[row][col]
        return 1


# ── Console pane ──────────────────────────────────────────────────────────────
class Console:
    def __init__(self, rect, font, mono_font, grid):
        self.rect    = rect
        self.font    = font
        self.mono    = mono_font
        self.grid    = grid
        self.cur_row = 0
        self.cur_col = 0
        self.tile_name = ""
        self.status    = ""
        self.buf = [
            "".join(str(grid.rotations[row][c]) for c in range(grid.cols))
            for row in range(grid.rows)
        ]

    def handle_key(self, event):
        """Returns True if the grid tile data changed."""
        k = event.key
        if k == pygame.K_BACKSPACE:
            if self.cur_col > 0:
                self.cur_col -= 1
            elif self.cur_row > 0:
                self.cur_row -= 1
                self.cur_col = self.grid.cols - 1
            return False
        if k == pygame.K_RETURN:
            self.cur_col = 0
            self.cur_row = min(self.cur_row + 1, self.grid.rows - 1)
            return False
        if k == pygame.K_UP:
            self.cur_row = max(0, self.cur_row - 1)
            self.cur_col = min(self.cur_col, self.grid.cols - 1)
            return False
        if k == pygame.K_DOWN:
            self.cur_row = min(self.grid.rows - 1, self.cur_row + 1)
            self.cur_col = min(self.cur_col, self.grid.cols - 1)
            return False
        if k == pygame.K_LEFT:
            if self.cur_col > 0:
                self.cur_col -= 1
            return False
        if k == pygame.K_RIGHT:
            if self.cur_col < self.grid.cols - 1:
                self.cur_col += 1
            return False

        ch = event.unicode
        if len(ch) == 1 and ch in "123456":
            val = int(ch)
            self.grid.set(self.cur_row, self.cur_col, val)
            row_str = list(self.buf[self.cur_row])
            if self.cur_col < len(row_str):
                row_str[self.cur_col] = ch
            self.buf[self.cur_row] = "".join(row_str)
            self.cur_col += 1
            if self.cur_col >= self.grid.cols:
                self.cur_col = 0
                self.cur_row = min(self.cur_row + 1, self.grid.rows - 1)
            return True
        return False

    def draw(self, surf):
        pygame.draw.rect(surf, CONSOLE_BG, self.rect)
        x0 = self.rect.left + 8
        y  = self.rect.top + 8

        def line(text, col=TEXT_COL, font=None):
            nonlocal y
            f = font or self.font
            t = f.render(text, True, col)
            surf.blit(t, (x0, y))
            y += t.get_height() + 2

        line("Hex Truchet", HIGHLIGHT)
        y += 4
        line(f"Tile: {self.tile_name or '—'}", DIM_COL)
        if self.status:
            line(self.status, (220, 180, 80))
        y += 6

        line("── controls ──────────────", DIM_COL)
        line("1-6   set tile rotation",   DIM_COL)
        line("arrows  move cursor",        DIM_COL)
        line("L       load PNG file",      DIM_COL)
        line("F1-F4   built-in styles",    DIM_COL)
        line("Q/Esc   quit",               DIM_COL)
        y += 6
        line("── layout ────────────────", DIM_COL)

        lh = self.mono.get_linesize()
        avail = self.rect.bottom - 50 - y
        visible_rows = max(1, avail // lh)
        start_row = max(0, self.cur_row - visible_rows // 2)
        end_row   = min(self.grid.rows, start_row + visible_rows)

        for row in range(start_row, end_row):
            row_str = self.buf[row]
            rx = x0
            for col, ch in enumerate(row_str):
                is_cur = (row == self.cur_row and col == self.cur_col)
                fg = (230, 255, 230) if row == self.cur_row else TEXT_COL
                bg = CURSOR_COL if is_cur else CONSOLE_BG
                fg = (0, 0, 0) if is_cur else fg
                glyph = self.mono.render(ch, True, fg, bg)
                surf.blit(glyph, (rx, y))
                rx += glyph.get_width()
            y += lh


# ── Grid renderer ─────────────────────────────────────────────────────────────
def draw_grid(surf, grid, tile_cache, tile_px, size):
    surf.fill(BG)
    half = tile_px // 2
    mx = size
    my = size
    for row in range(grid.rows):
        for col in range(grid.cols):
            cx, cy = hex_center(col, row, size)
            n = grid.get(row, col) - 1
            surf.blit(tile_cache[n], (int(cx + mx) - half, int(cy + my) - half))


# ── File dialog (runs in a throwaway Tk window) ───────────────────────────────
def open_file_dialog():
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(
            title="Select tile image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif *.tiff"), ("All", "*.*")]
        )
        root.destroy()
        return path or None
    except Exception as e:
        print(f"File dialog error: {e}")
        return None


# ── Autosave ──────────────────────────────────────────────────────────────────
AUTOSAVE_FILE = "autosave.txt"

def save_layout(path, grid, tile_path):
    with open(path, "w") as f:
        f.write(f"# tile: {tile_path}\n")
        for row in range(grid.rows):
            f.write("".join(str(grid.rotations[row][c]) for c in range(grid.cols)) + "\n")

def load_layout(path, grid):
    """Load saved digits into grid. Returns tile_path from header, or None."""
    tile_path = None
    try:
        with open(path) as f:
            lines = f.readlines()
        row = 0
        for line in lines:
            line = line.rstrip("\n")
            if line.startswith("# tile:"):
                tile_path = line[len("# tile:"):].strip()
                continue
            for col, ch in enumerate(line):
                if col >= grid.cols:
                    break
                if ch in "123456":
                    grid.rotations[row][col] = int(ch)
            row += 1
            if row >= grid.rows:
                break
    except FileNotFoundError:
        pass
    return tile_path


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    script_dir    = os.path.dirname(os.path.abspath(__file__))
    autosave_path = os.path.join(script_dir, AUTOSAVE_FILE)

    # Generate built-in tiles if needed, get list of (name, path)
    from make_tile import ensure_builtins, BUILTINS
    builtin_tiles = ensure_builtins(script_dir)
    builtin_idx   = 0   # which built-in is active

    # CLI arg overrides default tile
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        current_path = sys.argv[1]
        current_name = os.path.basename(current_path)
    else:
        current_name, current_path = builtin_tiles[builtin_idx]

    pygame.init()
    pygame.event.set_allowed(None)
    pygame.event.set_allowed([
        pygame.QUIT, pygame.KEYDOWN,
        pygame.MOUSEBUTTONDOWN,
        pygame.DROPFILE,
    ])

    screen = pygame.display.set_mode((WIN_W, WIN_H))
    pygame.display.set_caption("Hex Truchet")
    clock = pygame.time.Clock()

    font = pygame.font.SysFont("Segoe UI", 14)
    mono = pygame.font.SysFont("Consolas", 13)

    grid_surf = pygame.Surface((GRID_W, WIN_H))
    cols, rows = hex_cols_rows(GRID_W - HEX_SIZE, WIN_H - HEX_SIZE, HEX_SIZE)
    grid = HexGrid(cols, rows)

    # ── Restore autosave if present ───────────────────────────────────
    saved_tile = load_layout(autosave_path, grid)
    if saved_tile and os.path.isfile(saved_tile):
        current_path = saved_tile
        current_name = os.path.basename(saved_tile)

    tile_cache, tile_px = build_tile_cache(current_path, HEX_SIZE)

    console = Console(pygame.Rect(0, 0, CONSOLE_W, WIN_H), font, mono, grid)
    console.tile_name = current_name
    if saved_tile:
        console.status = "Restored autosave"

    dirty        = True
    grid_changed = False          # tracks unsaved changes
    last_change_t = 0.0           # time.monotonic() of last change
    SAVE_DELAY    = 2.0           # write autosave 2 s after last change

    picker    = None
    pick_path = None

    def mark_changed():
        nonlocal grid_changed, last_change_t
        grid_changed  = True
        last_change_t = __import__("time").monotonic()

    def do_autosave():
        nonlocal grid_changed
        try:
            save_layout(autosave_path, grid, current_path)
            console.status = "Autosaved"
        except Exception as e:
            console.status = f"Save error: {e}"
        grid_changed = False

    def start_picker(path):
        nonlocal picker, pick_path
        if picker and picker.alive():
            picker.kill()
        pick_path = path
        picker = PickerProcess(path, HEX_SIZE, script_dir)
        console.status = "Picker open — move/zoom/rotate to update grid"

    def apply_placement(placement):
        nonlocal tile_cache, tile_px, current_path, current_name
        try:
            tile_cache, tile_px = build_tile_cache(pick_path, HEX_SIZE, placement)
            current_path = pick_path
            current_name = os.path.basename(pick_path)
            console.tile_name = current_name
            console.status = "Updated from picker"
            return True
        except Exception as e:
            console.status = f"Error: {e}"
            return False

    def load_builtin(path, name):
        nonlocal tile_cache, tile_px, current_path, current_name
        try:
            tile_cache, tile_px = build_tile_cache(path, HEX_SIZE)
            current_path = path
            current_name = name
            console.tile_name = name
            console.status = f"Loaded: {name}"
            return True
        except Exception as e:
            console.status = f"Error: {e}"
            return False

    import time
    running = True
    while running:
        # ── autosave: write 2 s after last change ─────────────────────
        if grid_changed and (time.monotonic() - last_change_t) >= SAVE_DELAY:
            do_autosave()

        # ── drain picker output ───────────────────────────────────────
        if picker:
            for placement in picker.poll():
                if apply_placement(placement):
                    dirty = True
            if not picker.alive():
                picker = None
                console.status = "Picker closed."

        # ── events ───────────────────────────────────────────────────
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.DROPFILE:
                start_picker(event.file)

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_l:
                    path = open_file_dialog()
                    if path:
                        start_picker(path)

                elif pygame.K_F1 <= event.key <= pygame.K_F4:
                    idx = event.key - pygame.K_F1
                    if idx < len(builtin_tiles):
                        name, path = builtin_tiles[idx]
                        if load_builtin(path, name):
                            dirty = True
                            mark_changed()

                else:
                    if console.handle_key(event):
                        dirty = True
                        mark_changed()

            elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
                mx, my = event.pos
                if mx > CONSOLE_W:
                    col, row = pixel_to_hex(mx - CONSOLE_W, my, HEX_SIZE,
                                            margin_x=HEX_SIZE, margin_y=HEX_SIZE)
                    if 0 <= row < grid.rows and 0 <= col < grid.cols:
                        delta = -1 if event.button == 1 else 1
                        old = grid.get(row, col)
                        new = (old - 1 + delta) % 6 + 1
                        grid.set(row, col, new)
                        row_str = list(console.buf[row])
                        row_str[col] = str(new)
                        console.buf[row] = "".join(row_str)
                        dirty = True
                        mark_changed()

        if dirty:
            draw_grid(grid_surf, grid, tile_cache, tile_px, HEX_SIZE)
            dirty = False

        screen.blit(grid_surf, (CONSOLE_W, 0))
        console.draw(screen)
        pygame.draw.line(screen, (50, 50, 50), (CONSOLE_W, 0), (CONSOLE_W, WIN_H), 2)
        pygame.display.flip()
        clock.tick(60)

    # Final save on clean exit too
    save_layout(autosave_path, grid, current_path)
    if picker:
        picker.kill()
    pygame.quit()


if __name__ == "__main__":
    main()
