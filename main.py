"""Lattice Level - a two-player Cooper pair game.

Two electrons move through a lattice of positive ions. Each electron pulls
nearby ions towards it. The ions are slow and heavy, so the distortion lags
behind the electron as a "wake" of extra positive charge, and that wake
pulls on the other electron. One electron can lead the other through this
slipstream.

Controls:  Player 1 = WASD,  Player 2 = arrow keys
           Tab = show/hide physics info, drag sliders on the right to tune,
            R = reset,  Esc = quit
"""

import math
import pygame

import tuner

# ---------------------------------------------------------------------------
# Tunable physics. These are the numbers to go through together.
# ---------------------------------------------------------------------------
WIDTH, HEIGHT = 1100, 700
SPACING = 78               # distance between ions in the lattice (pixels)

# Ions: each sits on a spring at its lattice site (a damped harmonic oscillator)
ION_SPRING = 4.76          # k: spring pulling an ion back to its site
ION_DAMPING = 2.4         # gamma: friction on ions (lower = longer-lasting wake)
ION_MASS = 0.1            # heavier = slower response, so the wake lags further behind

# Electron <-> ion attraction (softened so nothing blows up at r = 0)
E_ION_STRENGTH = 1294000.0  # strength of the attraction
E_ION_SOFTEN = 45.0        # softening length (pixels)
E_ION_RANGE = 316.0        # ignore ions further away than this

# Electron <-> electron repulsion (screened Coulomb: strength * e^(-r/L) / r^2).
E_E_STRENGTH = 4443000.0
E_E_SCREEN = 60.0
E_E_CORE_R = 96.0          # "personal space": a stiff wall stops electrons getting closer than this
E_E_CORE_K = 2000.0         # stiffness of that wall (force per pixel of overlap)

# Electrons
E_MASS = 0.16
E_THRUST = 70.0            # force from the player's keys
E_DRAG = 0.275              # light friction: electrons coast, so the wake can tow them (tap the opposite key to brake)
E_MAX_SPEED = 400.0

SELF_WAKE = 0.0            # how much an electron feels its OWN wake (0 = none)
PHYSICS_DT = 1 / 120       # fixed physics time step (seconds)


def softened_pull(dx, dy, strength, soften):
    """Force towards (dx, dy) with size strength * r / (r^2 + s^2)^(3/2)."""
    r2 = dx * dx + dy * dy + soften * soften
    f = strength / (r2 * math.sqrt(r2))
    return dx * f, dy * f


class Electron:
    def __init__(self, x, y, colour, keys, name):
        self.start = (x, y)
        self.colour = colour
        self.keys = keys             # (up, down, left, right)
        self.name = name
        self.reset()

    def reset(self):
        self.x, self.y = self.start
        self.vx = self.vy = 0.0
        self.wake_force = (0.0, 0.0)   # last force felt from the lattice (for display)


class Lattice:
    """Ion lattice. Because ion response is linear, each ion's displacement is
    stored separately for each electron that caused it (superposition)."""

    def __init__(self, n_electrons=2):
        # Visible lattice, centred on the screen...
        cols = WIDTH // SPACING + 1
        rows = HEIGHT // SPACING + 1
        # ...plus hidden ions beyond each wall, as far as an electron can reach,
        # so an electron near the edge feels the same lattice as anywhere else.
        extra = math.ceil(E_ION_RANGE / SPACING) + 1
        self.cols = cols + 2 * extra
        self.rows = rows + 2 * extra
        self.off_x = (WIDTH - (cols - 1) * SPACING) / 2 - extra * SPACING
        self.off_y = (HEIGHT - (rows - 1) * SPACING) / 2 - extra * SPACING
        n = self.cols * self.rows
        self.hx = [self.off_x + (i % self.cols) * SPACING for i in range(n)]
        self.hy = [self.off_y + (i // self.cols) * SPACING for i in range(n)]
        self.n_e = n_electrons
        self.background = None
        self.reset()

    def reset(self):
        n = len(self.hx)
        # per-electron displacement (u) and velocity (v) of every ion
        self.ux = [[0.0] * n for _ in range(self.n_e)]
        self.uy = [[0.0] * n for _ in range(self.n_e)]
        self.vx = [[0.0] * n for _ in range(self.n_e)]
        self.vy = [[0.0] * n for _ in range(self.n_e)]
        self.active = [set() for _ in range(self.n_e)]   # ions still moving

    def near(self, x, y, radius):
        c0 = max(0, int((x - radius - self.off_x) // SPACING))
        c1 = min(self.cols - 1, int((x + radius - self.off_x) // SPACING) + 1)
        r0 = max(0, int((y - radius - self.off_y) // SPACING))
        r1 = min(self.rows - 1, int((y + radius - self.off_y) // SPACING) + 1)
        for r in range(r0, r1 + 1):
            base = r * self.cols
            for c in range(c0, c1 + 1):
                yield base + c

    def total_disp(self, i):
        return (sum(u[i] for u in self.ux), sum(u[i] for u in self.uy))


def step(lattice, electrons, keys_down, dt):
    L = lattice

    # 1. Each electron drives the ions near it (pull computed from the ion's home
    #    site, which keeps the response linear). Ions are damped springs.
    for k, e in enumerate(electrons):
        ux, uy, vx, vy, active = L.ux[k], L.uy[k], L.vx[k], L.vy[k], L.active[k]
        pulls = {}
        for i in L.near(e.x, e.y, E_ION_RANGE):
            pulls[i] = softened_pull(e.x - L.hx[i], e.y - L.hy[i], E_ION_STRENGTH, E_ION_SOFTEN)
            active.add(i)
        settled = []
        for i in active:
            px, py = pulls.get(i, (0.0, 0.0))
            vx[i] += (px - ION_SPRING * ux[i] - ION_DAMPING * vx[i]) / ION_MASS * dt
            vy[i] += (py - ION_SPRING * uy[i] - ION_DAMPING * vy[i]) / ION_MASS * dt
            ux[i] += vx[i] * dt
            uy[i] += vy[i] * dt
            if i not in pulls and abs(ux[i]) + abs(uy[i]) + abs(vx[i]) + abs(vy[i]) < 0.01:
                ux[i] = uy[i] = vx[i] = vy[i] = 0.0
                settled.append(i)
        active.difference_update(settled)

    # 2. Force on an electron from displaced ions. A displaced ion at h + u pulls
    #    the electron; subtracting the pull from h leaves only the distortion.
    #    Electron k feels the other electrons' wakes fully and SELF_WAKE of its own.
    for k, e in enumerate(electrons):
        wx = wy = 0.0
        for j in range(len(electrons)):
            weight = SELF_WAKE if j == k else 1.0
            if not weight:
                continue
            ux, uy = L.ux[j], L.uy[j]
            for i in L.active[j]:
                hx, hy = L.hx[i] - e.x, L.hy[i] - e.y
                if abs(hx) > E_ION_RANGE or abs(hy) > E_ION_RANGE:
                    continue
                ax_, ay_ = softened_pull(hx + ux[i], hy + uy[i], E_ION_STRENGTH, E_ION_SOFTEN)
                bx_, by_ = softened_pull(hx, hy, E_ION_STRENGTH, E_ION_SOFTEN)
                wx += weight * (ax_ - bx_)
                wy += weight * (ay_ - by_)
        e.wake_force = (wx, wy)

        fx, fy = wx, wy
        for j, other in enumerate(electrons):
            if j == k:
                continue
            dx, dy = e.x - other.x, e.y - other.y
            r = max(math.hypot(dx, dy), 8.0)
            f = E_E_STRENGTH * math.exp(-r / E_E_SCREEN) / (r * r)
            if r < E_E_CORE_R:
                f += E_E_CORE_K * (E_E_CORE_R - r)
            fx += f * dx / r
            fy += f * dy / r

        up, down, left, right = e.keys
        ix = keys_down[right] - keys_down[left]
        iy = keys_down[down] - keys_down[up]
        if ix and iy:
            ix *= 0.7071
            iy *= 0.7071
        fx += E_THRUST * ix
        fy += E_THRUST * iy
        fx -= E_DRAG * e.vx
        fy -= E_DRAG * e.vy
        e.vx += fx / E_MASS * dt
        e.vy += fy / E_MASS * dt
        speed = math.hypot(e.vx, e.vy)
        if speed > E_MAX_SPEED:
            e.vx *= E_MAX_SPEED / speed
            e.vy *= E_MAX_SPEED / speed

    for e in electrons:
        e.x += e.vx * dt
        e.y += e.vy * dt
        if e.x < 0 or e.x > WIDTH:
            e.x = min(max(e.x, 0), WIDTH)
            e.vx *= -0.5
        if e.y < 0 or e.y > HEIGHT:
            e.y = min(max(e.y, 0), HEIGHT)
            e.vy *= -0.5


ION_R = 7   # drawn radius of an ion


def draw_ion(surface, x, y, glow):
    """A positive ion: red disc with a + sign, brighter when displaced (glow 0-1)."""
    colour = (int(150 + 105 * glow), int(70 + 60 * glow), int(70 - 30 * glow))
    x, y = int(x), int(y)
    pygame.draw.circle(surface, colour, (x, y), ION_R)
    pygame.draw.line(surface, (255, 235, 235), (x - 3, y), (x + 3, y), 2)
    pygame.draw.line(surface, (255, 235, 235), (x, y - 3), (x, y + 3), 2)


def draw(screen, font, small, lattice, electrons, show_info, panel):
    L = lattice
    if L.background is None:                 # draw the resting lattice once
        L.background = pygame.Surface((WIDTH, HEIGHT))
        L.background.fill((12, 14, 24))
        for hx, hy in zip(L.hx, L.hy):
            if -ION_R <= hx <= WIDTH + ION_R and -ION_R <= hy <= HEIGHT + ION_R:
                draw_ion(L.background, hx, hy, 0.0)
    screen.blit(L.background, (0, 0))

    # redraw only the ions that are currently displaced
    max_disp = 0.0
    for i in set().union(*L.active):
        dx, dy = L.total_disp(i)
        max_disp = max(max_disp, math.hypot(dx, dy))
        hx, hy = int(L.hx[i]), int(L.hy[i])
        if not (-40 <= hx <= WIDTH + 40 and -40 <= hy <= HEIGHT + 40):
            continue                                            # hidden ion beyond the walls
        pygame.draw.circle(screen, (12, 14, 24), (hx, hy), ION_R + 1)   # erase resting ion
        draw_ion(screen, hx + dx, hy + dy, min(1.0, math.hypot(dx, dy) / 15.0))

    for e in electrons:
        for radius, alpha in ((22, 40), (15, 80)):
            halo = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(halo, (*e.colour, alpha), (radius, radius), radius)
            screen.blit(halo, (e.x - radius, e.y - radius))
        pygame.draw.circle(screen, e.colour, (int(e.x), int(e.y)), 8)
        pygame.draw.circle(screen, (255, 255, 255), (int(e.x), int(e.y)), 8, 1)
        pygame.draw.line(screen, (10, 20, 40), (int(e.x) - 4, int(e.y)), (int(e.x) + 4, int(e.y)), 2)

    a, b = electrons
    gap = math.hypot(a.x - b.x, a.y - b.y)
    lines = [f"Pair separation: {gap:5.0f} px"]
    if show_info:
        for e in electrons:
            wx, wy = e.wake_force
            lines.append(f"{e.name}: wake force {math.hypot(wx, wy):6.1f}   "
                         f"speed {math.hypot(e.vx, e.vy):5.1f}")
    lines.append("P1: WASD   P2: arrows   Tab: info   R: reset   Esc: quit")
    for i, text in enumerate(lines):
        screen.blit(font.render(text, True, (220, 220, 230)), (10, 8 + i * 20))

    panel.draw(screen, font, small, [
        f"Max ion displacement: {max_disp:4.1f} px",
        f"  ({100 * max_disp / SPACING:3.0f}% of ion spacing)",
        "Grey tick = starting value",
        "R resets positions after big changes",
    ])
    pygame.display.flip()


def main(max_frames=None):
    pygame.init()
    screen = pygame.display.set_mode((WIDTH + tuner.PANEL_W, HEIGHT))
    pygame.display.set_caption("Lattice Level - Cooper pair")
    font = pygame.font.SysFont("menlo", 15)
    small = pygame.font.SysFont("menlo", 13)
    panel = tuner.Tuner(globals(), WIDTH)   # remembers the values above as defaults
    tuner.load_saved(globals())             # then apply tuning.json, if saved earlier
    clock = pygame.time.Clock()

    lattice = Lattice()
    electrons = [
        Electron(WIDTH * 0.4, HEIGHT / 2, (80, 170, 255),
                 (pygame.K_w, pygame.K_s, pygame.K_a, pygame.K_d), "P1 (WASD)"),
        Electron(WIDTH * 0.6, HEIGHT / 2, (120, 255, 160),
                 (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT), "P2 (arrows)"),
    ]
    show_info = True
    accumulator = 0.0
    frames = 0

    running = True
    while running:
        for event in pygame.event.get():
            if panel.handle(event):
                continue
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_TAB:
                    show_info = not show_info
                elif event.key == pygame.K_r:
                    lattice.reset()
                    for e in electrons:
                        e.reset()

        if panel.needs_rebuild:             # lattice spacing changed
            panel.needs_rebuild = False
            lattice = Lattice()

        keys_down = pygame.key.get_pressed()
        accumulator += min(clock.tick(60) / 1000, 0.05)
        while accumulator >= PHYSICS_DT:
            step(lattice, electrons, keys_down, PHYSICS_DT)
            accumulator -= PHYSICS_DT

        draw(screen, font, small, lattice, electrons, show_info, panel)

        frames += 1
        if max_frames and frames >= max_frames:
            running = False

    pygame.quit()


if __name__ == "__main__":
    main()
