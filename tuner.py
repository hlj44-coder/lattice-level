"""Live slider panel for tuning the physics constants in main.py.

Sliders write straight into the game module's globals, so changes take effect
on the next physics step. Save writes the values to tuning.json, which the
game loads on startup.
"""

import json
import math
import os

import pygame

PANEL_W = 330
SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tuning.json")

# (name, min, max, log scale?, needs lattice rebuild?)
SLIDERS = [
    ("SPACING",        30,    100,    False, True),
    ("ION_SPRING",     1,     300,    True,  False),
    ("ION_DAMPING",    0.1,   30,     True,  False),
    ("ION_MASS",       0.1,   200,    True,  False),
    ("E_ION_STRENGTH", 1e5,   2e7,    True,  False),
    ("E_ION_SOFTEN",   15,    120,    False, False),
    ("E_ION_RANGE",    80,    350,    False, True),
    ("E_E_STRENGTH",   1e4,   1e7,    True,  False),
    ("E_E_SCREEN",     20,    300,    False, False),
    ("E_E_CORE_R",     10,    150,    False, False),
    ("E_E_CORE_K",     10,    2000,   True,  False),
    ("E_MASS",         0.02,  2,      True,  False),
    ("E_THRUST",       5,     500,    True,  False),
    ("E_DRAG",         0.01,  5,      True,  False),
    ("E_MAX_SPEED",    50,    500,    False, False),
    ("SELF_WAKE",      0,     1,      False, False),
]

ROW_H = 34
TOP = 34
TRACK_X0, TRACK_X1 = 16, PANEL_W - 16


def fmt(v):
    if abs(v) >= 1e5:
        return f"{v:.3g}"
    if abs(v) >= 100:
        return f"{v:.0f}"
    if abs(v) >= 1:
        return f"{v:.2f}"
    return f"{v:.3f}"


def load_saved(ns):
    """Apply values from tuning.json (if it exists) to the game namespace."""
    if not os.path.exists(SAVE_FILE):
        return
    with open(SAVE_FILE) as f:
        data = json.load(f)
    names = {s[0] for s in SLIDERS}
    for k, v in data.items():
        if k in names:
            ns[k] = v


class Tuner:
    def __init__(self, ns, x0):
        self.ns = ns                  # the game module's globals()
        self.x0 = x0                  # left edge of the panel on screen
        self.defaults = {s[0]: ns[s[0]] for s in SLIDERS}
        self.dragging = None
        self.needs_rebuild = False
        self.message = ""
        self.message_timer = 0
        bw = (PANEL_W - 40) // 3
        by = TOP + len(SLIDERS) * ROW_H + 8
        self.buttons = {
            "Save": pygame.Rect(x0 + 16, by, bw, 28),
            "Load": pygame.Rect(x0 + 24 + bw, by, bw, 28),
            "Defaults": pygame.Rect(x0 + 32 + 2 * bw, by, bw, 28),
        }

    # -- value <-> slider position ------------------------------------------
    def frac(self, i):
        name, lo, hi, log, _ = SLIDERS[i]
        v = min(max(self.ns[name], lo), hi)
        if log:
            return (math.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo))
        return (v - lo) / (hi - lo)

    def set_frac(self, i, t):
        name, lo, hi, log, rebuild = SLIDERS[i]
        t = min(max(t, 0.0), 1.0)
        v = math.exp(math.log(lo) + t * (math.log(hi) - math.log(lo))) if log else lo + t * (hi - lo)
        if name == "SPACING":
            v = int(round(v))
        if v != self.ns[name]:
            self.ns[name] = v
            if rebuild:
                self.needs_rebuild = True

    def row_y(self, i):
        return TOP + i * ROW_H

    # -- events ---------------------------------------------------------------
    def handle(self, event):
        """Returns True if the panel used the event."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            if mx < self.x0:
                return False
            for label, rect in self.buttons.items():
                if rect.collidepoint(mx, my):
                    self.press(label)
                    return True
            for i in range(len(SLIDERS)):
                y = self.row_y(i)
                if y + 14 <= my <= y + 34:
                    self.dragging = i
                    self.drag_to(mx)
                    return True
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = None
        if event.type == pygame.MOUSEMOTION and self.dragging is not None:
            self.drag_to(event.pos[0])
            return True
        return False

    def drag_to(self, mx):
        t = (mx - self.x0 - TRACK_X0) / (TRACK_X1 - TRACK_X0)
        self.set_frac(self.dragging, t)

    def press(self, label):
        if label == "Save":
            data = {s[0]: self.ns[s[0]] for s in SLIDERS}
            with open(SAVE_FILE, "w") as f:
                json.dump(data, f, indent=2)
            print("Saved tuning:", json.dumps(data))
            self.flash("Saved to tuning.json")
        elif label == "Load":
            if os.path.exists(SAVE_FILE):
                old = self.ns["SPACING"]
                load_saved(self.ns)
                self.needs_rebuild |= self.ns["SPACING"] != old
                self.flash("Loaded tuning.json")
            else:
                self.flash("No tuning.json yet")
        elif label == "Defaults":
            old = self.ns["SPACING"]
            self.ns.update(self.defaults)
            self.needs_rebuild |= self.ns["SPACING"] != old
            self.flash("Back to starting values")

    def flash(self, text):
        self.message, self.message_timer = text, 150

    # -- drawing --------------------------------------------------------------
    def draw(self, screen, font, small, extra_lines=()):
        x0 = self.x0
        pygame.draw.rect(screen, (24, 26, 38), (x0, 0, PANEL_W, screen.get_height()))
        pygame.draw.line(screen, (60, 64, 90), (x0, 0), (x0, screen.get_height()), 2)
        screen.blit(font.render("Physics tuning (drag sliders)", True, (230, 230, 240)), (x0 + 16, 8))

        for i, (name, lo, hi, log, rebuild) in enumerate(SLIDERS):
            y = self.row_y(i)
            changed = self.ns[name] != self.defaults[name]
            colour = (255, 210, 120) if changed else (200, 200, 215)
            screen.blit(small.render(name + (" (rebuilds)" if rebuild else ""), True, colour), (x0 + 16, y))
            val = small.render(fmt(self.ns[name]), True, colour)
            screen.blit(val, (x0 + PANEL_W - 16 - val.get_width(), y))
            ty = y + 24
            pygame.draw.line(screen, (70, 74, 100), (x0 + TRACK_X0, ty), (x0 + TRACK_X1, ty), 4)
            # mark the starting value
            t0 = self.frac_of(i, self.defaults[name])
            dx = x0 + TRACK_X0 + t0 * (TRACK_X1 - TRACK_X0)
            pygame.draw.line(screen, (120, 120, 150), (dx, ty - 6), (dx, ty + 6), 1)
            hx = x0 + TRACK_X0 + self.frac(i) * (TRACK_X1 - TRACK_X0)
            pygame.draw.circle(screen, (110, 180, 255) if self.dragging != i else (255, 255, 255), (int(hx), ty), 7)

        for label, rect in self.buttons.items():
            pygame.draw.rect(screen, (55, 60, 90), rect, border_radius=5)
            text = small.render(label, True, (235, 235, 245))
            screen.blit(text, text.get_rect(center=rect.center))

        y = self.buttons["Save"].bottom + 10
        for line in extra_lines:
            screen.blit(small.render(line, True, (200, 200, 215)), (x0 + 16, y))
            y += 18
        if self.message_timer > 0:
            self.message_timer -= 1
            screen.blit(small.render(self.message, True, (140, 255, 170)), (x0 + 16, y))

    def frac_of(self, i, v):
        name, lo, hi, log, _ = SLIDERS[i]
        v = min(max(v, lo), hi)
        if log:
            return (math.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo))
        return (v - lo) / (hi - lo)
