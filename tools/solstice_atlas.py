"""Solstice • three navigational paintings for NBG1.

Run python tools/solstice_atlas.py from the project. Images, materials and
miniature models are original to this generator. No source pictures or fonts.
The art has no cursor or fixed routes. Its big-endian fixes also drive the
VDP1 overlay, with room for moving vessels, open/locked bars and victory marks.
"""
from math import cos, sin, tau
from pathlib import Path
from struct import pack

import numpy as np
from PIL import Image, ImageDraw

from plate_codec import pack as pack_plate

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/qa/solstice/atlas'
# Saved IDs 0..7 plus the ship's initial anchorage. Each radius protects a
# miniature from ink along the incoming course and any neighbouring tracks.
FIX = (
    ((57, 74, 17), (112, 56, 16), (172, 84, 17), (70, 124, 15),
     (125, 116, 17), (226, 60, 16), (226, 121, 16), (286, 91, 19), (14, 118, 5)),
    ((262, 108, 16), (211, 74, 16), (157, 102, 18), (263, 54, 14),
     (207, 124, 15), (99, 72, 16), (48, 57, 15), (53, 119, 19), (304, 66, 5)),
    ((65, 112, 16), (120, 80, 17), (179, 57, 16), (64, 57, 15),
     (146, 124, 16), (220, 106, 17), (274, 123, 15), (277, 61, 19), (16, 81, 5)),
)
FROM = (8, 0, 1, 0, 1, 2, 5, 5)
Y, X = np.mgrid[:224, :320].astype(float)


def sat(v):
    return np.clip(v, 0, 1)


def tone(ramp, rgb):
    return ramp[..., None] * rgb


def lerp(a, b, amount):
    t = amount[..., None]
    return a * (1 - t) + b * t


def image(a):
    return Image.fromarray(np.clip(a + .5, 0, 255).astype('u1'))


def turbulence(x, y, scale, seed, octaves=5):
    """Warped vapour, bathymetry and the vein patterns on the moons."""
    table = np.random.default_rng(seed).uniform(-1, 1, (256, 256))
    v = 0
    for k in range(octaves):
        u, w = x / scale + 41 * k, y / scale + 19 * k
        ix, iy = np.floor(u).astype(int), np.floor(w).astype(int)
        fx, fy = u - ix, w - iy
        fx *= fx * (3 - 2 * fx)
        fy *= fy * (3 - 2 * fy)
        def row(j):
            return (1 - fx) * table[j & 255, ix & 255] + fx * table[j & 255, (ix + 1) & 255]
        v += ((1 - fy) * row(iy) + fy * row(iy + 1)) * .55 ** k
        scale *= .48
    return v


def fire(x, y, r, col):
    """A small star diffracting into a horizontal and a vertical spike."""
    a, b = (X - x) / r, (Y - y) / r
    return tone(np.exp(-np.hypot(a, b) * 1.4)
                + .5 * np.exp(-np.abs(a) * .8 - np.abs(b) * 6)
                + .4 * np.exp(-np.abs(b) * 1.6 - np.abs(a) * 6), col)


def shelf():
    """The thermocline. Copper cloud banks over the terminator of a tidal world."""
    x, y = X, Y
    n = turbulence(x, y, 47, 43)
    dust = turbulence(x + n * 19, y + n * 10, 29, 101, 6)
    band = y - 64 - .31 * (x - 138) + 16 * n
    cloud = np.exp(-np.abs(band) / 19)
    shell = .52 + .48 * np.tanh(dust * 1.8)
    art = (6, 14, 28) + tone(.8 + n, (7, 15, 19))
    art += tone(cloud * shell, (171, 69, 21))
    art += tone(cloud * np.exp(-np.abs(dust + .38) * 10), (32, 20, 12))
    # Curvature increases towards the two poles of the horizon.
    dx, dy = x - 82, 417 - y
    rho = np.hypot(dx, dy)
    alt, lon = rho - 317, np.arctan2(dx, dy) * 317
    lat = np.sqrt(np.maximum(0, -alt) * 635)
    day = np.exp(-((x - 64) / 116) ** 2)
    land = turbulence(lon, lat, 47, 86, 6)
    layer = turbulence(lon + 18 * land, lat * 1.8, 68, 77, 6)
    shelves = (tone(.54 + .28 * layer, (13, 65, 92))
               + tone(sat(land * 9) * (.87 + .25 * layer), (105, 47, 10))
               + tone(np.exp(-np.abs(land) * 11), (37, 88, 79))
               + tone(sat(layer - .28), (54, 64, 61)))
    art = lerp(art, shelves * (.56 + .61 * day[..., None]), sat(1 - alt))
    art += tone(np.exp(-np.abs(alt) / 5), (15, 47, 63))
    art += tone(np.exp(-np.abs(alt) / .96), (78, 132, 133))
    art += tone(day * np.exp(-np.abs(alt) / 11), (86, 38, 8))
    # A distant debris belt, beyond the active survey network. The rock
    # silhouettes flatten out towards the top right as they recede.
    rng = np.random.default_rng(205)
    for i in range(57):
        a = rng.random()
        px, py = 358 - 143 * a, 73 - 63 * a + rng.normal(0, 6)
        size = .64 + 5.5 * rng.random() ** 3 * (1 - a)
        dx = (x - px) / size
        dy = (y - py) / (size * .83)
        rim = np.hypot(dx, dy) - 1 + .12 * np.sin(np.arctan2(dx, dy) * 4 + i)
        lit = sat((dy - dx - .41) * 1.4)
        rock = (12, 20, 31) + tone(lit * sat(1 + rim), (133, 78, 44))
        art = lerp(art, rock, sat(-rim * size + .5))
    return art + fire(92, 100, 10, (162, 105, 40))


def horologe():
    """A shattered blue-gold orrery around a buried white dwarf."""
    x, y = X - 149, Y - 29
    r = np.hypot(x, y)
    theta = np.arctan2(y, x)
    n = turbulence(x, y, 63, 7)
    lace = turbulence(x + 34 * n, y - 15 * n, 19, 21, 4)
    mist = np.exp(-np.abs(Y + .30 * x - 89 + 26 * n) / 23)
    art = (13, 9, 36) + tone(.96 + n, (13, 10, 24))
    art += tone(mist * sat(.58 + .49 * lace), (58, 34, 124))
    art += tone(mist * np.exp(-np.abs(lace + .1) * 7), (25, 11, 36))
    # Wide concentric bronze rails with gaps, inscriptions and backlit keystones.
    bright = .56 + .43 * np.sin(theta * 5 + .4)
    brass = np.array((131, 96, 53))
    for radius, count, start in ((53, 12, .1), (116, 24, .25), (155, 32, .03)):
        phase = (theta + start) * count / tau
        edge = np.abs(phase - np.floor(phase) - .5)
        thickness = 1.3 + .5 * np.cos(phase * tau)
        delta = r - radius
        rail = (edge < .47) & ((phase + 2) % 7 < 5.75)
        body = sat(thickness + .6 - np.abs(delta)) * rail
        art = lerp(art, (30, 19, 47) + tone(bright, brass * .42), body)
        art += tone(rail * bright * sat(1 - np.abs(delta + thickness)), brass)
        art += tone(bright * sat(1 - np.abs(delta - 5)), brass * .73)
        ticks = (np.abs(phase * 13 % 1 - .5) < .13) & (delta > 2) & (delta < 4)
        art += tone(ticks * bright, brass * .69)
        stud = np.hypot((edge - .47) * radius * tau / count, delta)
        art += tone(sat(2 - stud) * bright, brass * .98)
        # Raised keystones cut across both rails, catching the same sidelight.
        latch = (phase * 2) % 1 - .5
        profile = np.abs(latch * tau * radius / count) + .58 * np.abs(delta + .9)
        plate = sat((6.5 - profile) * 1.2) * rail
        art = lerp(art, (28, 23, 48) + tone(bright * sat(-latch * 9), brass * .88), plate)
        art += tone(plate * sat((2.5 - profile) * .75), (45, 56, 112))
    light = (1 + .46 * np.cos(theta * 11 + r * .03) ** 12) * np.exp(-r / 33)
    art += tone(light, (202, 112, 46))
    return art + fire(149, 39, 14, (153, 124, 83))


def grotto():
    """A nursery of starlight seen from between two fronds of the great reef."""
    n = turbulence(X, Y, 54, 35)
    filament = turbulence(X - 25 * n, Y + 19 * n, 24, 19)
    ridge = Y - 110 + .22 * (X - 190) + n * 17
    green = np.exp(-np.abs(ridge) / 25)
    pool = sat(.6 + .34 * filament)
    art = (5, 11, 30) + tone(1 + n, (4, 20, 20))
    art += tone(green * pool, (12, 125, 91))
    art += tone(np.exp(-np.abs(ridge + 40) / 19) * (1 - pool), (158, 33, 80))
    art += tone(green * np.exp(-np.abs(filament - .45) * 11), (8, 33, 25))
    shafts = turbulence(X + .35 * Y, Y * .022, 21, 151, 3)
    art += tone(sat(shafts * .8) * sat((170 - Y) / 152), (16, 48, 46))
    # Curving bioluminescent blades, hanging in from either end of the channel.
    rng = np.random.default_rng(97)
    for side in range(2):
        x, y = (X, 166 - Y) if side == 0 else (320 - X, Y - 15)
        for i in range(19):
            t = (x + i * 3) / rng.uniform(60, 151)
            arc = (20 + 14 * rng.random()) * np.sin(3.8 * t)
            d = y - arc * (1 - t) - 4 * np.sin(t * 12 + i) - (128 - i * 6) * (1 - t) ** 2
            width = np.maximum(0, rng.uniform(1, 7) * np.sin(t * np.pi))
            lit = (36, 91, 89) if i % 5 else (172, 58, 114)
            shape = sat(width - np.abs(d)) * (t < 1)
            art = lerp(art, (4, 14, 27) + tone(sat(d / (width + .2)), lit), shape * .8)
            art += tone((t < 1) * sat(1 - np.abs(d - width)) * (1 - .7 * t), lit)
    # Float bladders catch bright sky on one side of the membrane.
    for i in range(55):
        tx = rng.uniform(-20, 125)
        ty = 104 + tx * .61 + rng.normal(0, 23)
        if i % 2:
            tx, ty = 313 - tx, 193 - ty
        rad = 1.1 + rng.random() ** 3 * 5.6
        px, py = (X - tx) / rad, (Y - ty) / rad
        r = np.hypot(px, py)
        c = (16, 108, 106) if i % 3 else (171, 56, 117)
        art = lerp(art, np.array((13, 26, 50)), sat(rad * (1 - r)) * .88)
        art += tone(sat(1 - np.abs(r - 1) * rad) * (.29 + .67 * sat(-px - py)), c)
        art += tone(sat(1 - np.hypot(px + .46, py + .56) * 4), (108, 121, 110))
    return art + fire(185, 133, 12, (37, 115, 99))


def background(fleet):
    art = (shelf, horologe, grotto)[fleet]()
    # Soften the distant light sources under the active routes and reserve
    # high-value pixels for silhouettes. The instrument panel obscures both ends.
    rng = np.random.default_rng(202603 + fleet)
    for i in range(289):
        x, y = rng.integers([1, 30], [319, 153])
        col = np.array(((158, 159, 149), (162, 145, 185), (117, 165, 144))[fleet])
        weight = .15 + .7 * rng.random() ** 4
        art[y, x] += col * weight
        if weight > .73:
            art[y, x - 1:x + 2:2] += col * weight * .29
            art[y - 1:y + 2:2, x] += col * weight * .24
    quiet = np.zeros_like(X)
    for i, (x, y, radius) in enumerate(FIX[fleet]):
        dist = np.hypot(X - x, Y - y)
        quiet = np.maximum(quiet, sat(1.6 - dist / (radius + 11)) * .75)
        if i < 8:
            a, b, _ = FIX[fleet][FROM[i]]
            dx, dy = x - a, y - b
            t = sat(((X - a) * dx + (Y - b) * dy) / (dx * dx + dy * dy))
            off = np.hypot(X - a - t * dx, Y - b - t * dy)
            quiet = np.maximum(quiet, np.exp(-off / 11) * .57)
    art = lerp(art, np.array((5, 8, 21)), quiet)
    return lerp(np.array((5, 7, 17)), art, sat((Y - 16) / 17) * sat((167 - Y) / 18))


# Dark side, key light, bounce and specular strength. Coloured shadows keep
# very small forms distinct even on the five-bit display.
STEEL = ((24, 40, 59), (193, 224, 224), (32, 190, 205), .82)
BRASS = ((52, 23, 26), (251, 151, 57), (224, 86, 30), 1.15)
OXIDE = ((52, 16, 26), (237, 69, 32), (200, 96, 54), .55)
GRAPHITE = ((11, 19, 38), (70, 100, 135), (36, 159, 163), .5)
GOLD = ((61, 30, 52), (254, 183, 75), (238, 86, 64), 1.25)
PEARL = ((41, 30, 75), (218, 204, 247), (180, 87, 206), .96)
SAPPHIRE = ((24, 15, 75), (54, 119, 244), (45, 196, 238), 1.21)
PLUM = ((29, 19, 61), (136, 80, 179), (187, 69, 198), .78)
REEF = ((19, 32, 58), (30, 213, 167), (34, 205, 162), .77)
PETAL = ((60, 15, 56), (244, 92, 156), (227, 42, 106), .9)
BONE = ((52, 30, 67), (250, 207, 156), (215, 100, 114), .67)
ICE = ((16, 38, 74), (139, 220, 246), (32, 211, 225), .86)
LAMP = (255, 231, 137)
ARC = (116, 255, 246)
DAWN = (255, 157, 206)
INK = (8, 12, 29)

# Orthographic miniature viewport, with the middle sample of a pixel at its
# integer on-screen coordinate. Build in layers, then reduce once at the end.
SIDE, AA = 45, 3
SPAN = SIDE * AA
V, U = (np.mgrid[:SPAN, :SPAN] - SPAN // 2) / AA


def shade(material, nx, ny, nz):
    dark, light, rim, shine = material
    day = sat(-.58 * nx - .7 * ny + .43 * nz)
    spec = sat(-.39 * nx - .41 * ny + .83 * nz)
    edge = sat(.6 * nx + .79 * ny + .14 * nz) * (1 - nz) ** 1.7
    return (lerp(np.array(dark), np.array(light), day ** .65)
            + tone(edge, rim) + tone(shine * spec ** 26, (196, 197, 172)))


def axis(x, y, tilt):
    c, s = cos(tilt), sin(tilt)
    return c * x + s * y, c * y - s * x


class Port:
    def __init__(self):
        self.rgb = np.zeros((SPAN, SPAN, 3))
        self.fill = np.zeros((SPAN, SPAN), bool)

    def layer(self, mask, pixels, cast=False):
        """An upper-left key throws short contact shadows onto earlier layers."""
        if cast:
            shadow = np.roll(mask, (4, 3), axis=(0, 1))
            self.rgb[shadow] *= .48
        self.rgb[mask] = pixels[mask] if isinstance(pixels, np.ndarray) else pixels
        self.fill |= mask

    def lamp(self, x, y, color=LAMP, radius=.67, bloom=1.7):
        d = np.hypot(U - x, V - y)
        self.layer(d < radius, color)
        self.rgb += tone(np.exp(-d / bloom) * .7, color)

    def shard(self, pts, color, cast=False):
        raster = Image.new('1', (SPAN, SPAN))
        corners = [(round(x * AA) + SPAN // 2, round(y * AA) + SPAN // 2) for x, y in pts]
        ImageDraw.Draw(raster).polygon(corners, 1)
        self.layer(np.asarray(raster), color, cast)

    def tube(self, x, y, a, b, radius, mat, end=None, cast=True):
        """Tapered metalwork, horns and stems. Caps are rounded when end is omitted."""
        dx, dy = a - x, b - y
        t = ((U - x) * dx + (V - y) * dy) / (dx * dx + dy * dy)
        if end is None:
            t = sat(t)
            r = radius
        else:
            r = np.maximum(.05, radius + t * (end - radius))
        nx, ny = (U - x - dx * t) / r, (V - y - dy * t) / r
        nz = np.sqrt(sat(1 - nx * nx - ny * ny))
        self.layer((nz > 0) & (t >= 0) & (t <= 1), shade(mat, nx, ny, nz), cast)

    def hoop(self, x, y, w, h, tilt, radius, mat, side=0, gap=0):
        """Place back and front halves of a thin torus around its host body."""
        a, b = axis(U - x, V - y, tilt)
        phase = np.arctan2(b / h, a / w)
        s, c = np.sin(phase), np.cos(phase)
        gx, gy = h * c, w * s
        norm = np.hypot(gx, gy)
        d = ((a - w * c) * gx + (b - h * s) * gy) / (norm * radius)
        nz = np.sqrt(sat(1 - d * d))
        nx, ny = axis(gx * d / norm, gy * d / norm, -tilt)
        mask = (nz > 0) & (b * side >= 0)
        if gap:
            mask &= np.cos(gap * phase) > -.77
        self.layer(mask, shade(mat, nx, ny, nz), side > 0)

    def orb(self, x, y, w, mat, h=None, tilt=0, seed=0, cast=True):
        """A lit ellipsoid, optionally with a ridged ocean, cloud deck and limb."""
        h = h or w
        u, v = axis(U - x, V - y, tilt)
        a, b = u / w, v / h
        nz = np.sqrt(sat(1 - a * a - b * b))
        nx, ny = axis(a, b, -tilt)
        color = shade(mat, nx, ny, nz)
        if seed:
            lon = np.arctan2(a, nz) * w
            lat = np.arcsin(np.clip(b, -1, 1)) * w
            land = turbulence(lon, lat, 5.7, seed, 4)
            gas = turbulence(lon, lat * 2 + land, 8, seed + 1, 4)
            day = sat(-.64 * nx - .67 * ny + .36 * nz)
            color *= (.63 + .28 * sat(land * 4) + .31 * gas)[..., None]
            color += tone(np.exp(-np.abs(land) * 7) * day, (68, 83, 74))
            color += tone(np.maximum(0, gas - .26) * day, (119, 121, 117))
            color += tone((1 - nz) ** 2 * day, (123, 159, 183))
        self.layer(nz > 0, color, cast)

    def native(self, radius):
        # Reduce shape and colour together, leaving a one-pixel dark ink edge.
        def resolve(a):
            return a.reshape(SIDE, AA, SIDE, AA, -1).mean((1, 3))
        color = resolve(self.rgb)
        alpha = resolve(self.fill)
        extent = np.hypot(U, V)[self.fill].max()
        if extent > radius + 1:
            raise ValueError(f'Contour {extent:.1f} exceeds nominal clearance {radius}')
        cover = np.maximum.reduce([np.roll(alpha, o, axis=(0, 1))
                                   for o in ((0, 1), (0, -1), (1, 0), (-1, 0), (0, 0))])
        # Cluster the reduction into crisp pixel strokes, with no screened dither.
        mix = sat((alpha - .08) * 1.34)
        lit = color / np.maximum(.08, alpha)
        return mix * lit + (1 - mix) * INK, sat(cover * 1.8)


def meridian(port, p):
    if port == 0:  # Last Light. Eleven lit windows under a broken orbital pier.
        p.hoop(0, 0, 16, 5, -.48, .75, STEEL, -1)
        p.orb(0, 0, 13, BRASS, tilt=.3, seed=153)
        p.hoop(0, 0, 16, 5, -.48, .84, STEEL, 1)
        p.tube(-14, 5, -10, 11, 1.2, GRAPHITE)
        p.tube(-11, 8, -8, 7, .9, BRASS)
        for x, y in ((-6, 8), (-3, 9), (0, 9), (2, 7), (4, 8), (7, 6),
                     (9, 4), (9, 1), (5, 4), (2, 5), (-2, 7)):
            p.lamp(x, y, ARC, .49, .94)
    elif port == 1:  # Vacuum Lease. Cryogenic tanks on a suspended customs pier.
        p.tube(-12, 2, 12, -8, 2, GRAPHITE)
        for x, y in ((4, -10), (-4, -7), (-11, -4)):
            p.tube(x, y, x + 4, y + 10, 3.45, STEEL)
            p.tube(x + 1.4, y + 3.5, x + 2.4, y + 6, 3.54, OXIDE, 3.54, False)
            p.tube(x + 3.6, y + 9, x + 4.8, y + 12, 1.25, GRAPHITE)
        p.tube(-6, 10, 12, 2, 1.8, STEEL)
        p.tube(-4, 13, 13, 5, 1.1, BRASS)
        p.orb(-7, 9, 3.2, GRAPHITE)
        p.lamp(-7, 9, ARC, 1)
        p.lamp(12, 4, LAMP)
    elif port == 2:  # Open Band. Feed horn suspended above a fluted reflector.
        p.tube(-6, 11, 11, 6, 3.1, GRAPHITE)
        p.tube(4, 7, 8, 13, 1.5, STEEL)
        p.tube(-6, 14, 9, 10, 1.5, BRASS)
        p.orb(0, 0, 14, GRAPHITE, 8.5, -.4)
        p.orb(-2, -4, 13.7, STEEL, 6, -.4)
        p.orb(-2, -4, 11.9, GRAPHITE, 4.3, -.4)
        p.hoop(-2, -4, 13.4, 6, -.4, 1, STEEL, 1)
        p.tube(-12, 1, -6, -12, .66, STEEL)
        p.tube(5, -5, -6, -12, .61, STEEL)
        p.tube(-3, -3, -6, -12, 1, BRASS)
        p.orb(-6, -12, 2.3, OXIDE)
        p.lamp(-7, -13, LAMP)
        p.lamp(5, 9, ARC)
    elif port == 3:  # Dead Reckoning. Survey pod adrift, with one torn sail.
        p.tube(-7, 11, 6, -11, 1, STEEL)
        p.shard([(1, -7), (5, -14), (12, -8), (9, -7), (8, -4), (4, -6)], (121, 52, 41))
        p.shard([(5, -13), (9, -9), (7, -5), (2, -8)], (235, 134, 47))
        p.tube(5, -13, 11, -9, .86, STEEL)
        p.tube(7, -11, 5, -6, .59, BRASS)
        p.tube(-12, 2, -5, 13, 2.25, GRAPHITE, 2.25)
        p.tube(-12, 2, -5, 13, 1.44, BRASS, 1.44)
        p.tube(4, 0, 11, 4, 2.6, GRAPHITE)
        p.tube(-6, -4, 1, -1, 6.3, STEEL)
        p.orb(4, 1, 5.9, OXIDE, 4.1, -1.13)
        p.orb(5, 1, 3.8, GRAPHITE, 2.5, -1.13)
        p.orb(-6, -5, 3.1, GRAPHITE, 2.6, .4)
        p.lamp(-7, -5, ARC)
        p.lamp(11, 4, LAMP)
        p.shard([(7, 9), (12, 6), (10, 10)], (173, 118, 75))
        p.shard([(-8, -12), (-4, -13), (-5, -10)], (99, 153, 169))
    elif port == 4:  # Night Freight. Stacked insulated boxes, split aft crane.
        p.tube(-11, -7, 10, 7, 4.4, GRAPHITE)
        p.tube(-7, -9, 8, 0, 2.7, STEEL)
        p.tube(7, -1, 12, -5, 1.5, BRASS)
        p.tube(12, -5, 13, 0, .71, STEEL)
        for x, y, mat in ((-10, -6, BRASS), (-5, -3, OXIDE), (0, 0, BRASS), (5, 3, STEEL)):
            p.tube(x + 2, y - 3, x - 3, y + 5, 2.65, mat, 2.65)
            p.tube(x - 3, y + 5, x - 4, y + 7, 2.65, GRAPHITE, 2.65)
        p.orb(8, 6, 5.6, GRAPHITE, 4.1, -1)
        p.tube(6, 10, 11, 2, 1, STEEL)
        p.lamp(10, 7, ARC)
        p.lamp(8, 9, ARC)
    elif port == 5:  # Weather Eye. Two buoys silhouetted against a cobalt giant.
        p.orb(-1, -1, 11.7, ICE, tilt=-.41, seed=73)
        p.hoop(-1, -1, 11, 7, .64, .6, STEEL, 1)
        for x, y in ((-9, 7), (9, -6)):
            p.tube(x - 3, y - 4, x + 3, y + 4, .8, STEEL)
            p.orb(x, y, 4, BRASS)
            p.orb(x, y, 2.2, GRAPHITE)
            p.lamp(x, y, ARC)
        p.lamp(-4, 10, LAMP)
        p.lamp(7, -11, LAMP)
    elif port == 6:  # Needle Exchange. An axial dock between two copper sails.
        for s in (-1, 1):
            p.shard([(s * x, s * y) for x, y in ((-10, 4), (-11, -6), (2, -12), (6, -8))],
                    (49, 94, 122), True)
            for a in range(3):
                p.tube(s * (-10 + a * 5), s * (-6 - a * 2), s * (-9 + a * 5), s * (3 - a * 4),
                       .63, BRASS, .6)
            p.tube(s * -11, s * -6, s * 2, s * -12, .75, STEEL)
        p.tube(-11, 10, 11, -10, 2.3, STEEL, .34)
        p.tube(-7, 6, -1, 1, 3.1, BRASS, 3.1)
        p.lamp(10, -9, ARC)
        p.lamp(-10, 10, LAMP)
    else:  # Black Iris. A hot star goes black behind an angular turbine.
        p.orb(0, 0, 15.3, BRASS)
        p.hoop(0, 0, 15.4, 15.4, 0, 2.4, GRAPHITE, gap=12)
        p.hoop(0, 0, 13.6, 13.6, .1, 1.2, BRASS, gap=12)
        d = np.hypot(U, V)
        rim = np.exp(-np.abs(d - 11) * .55) * (1 + .46 * np.cos(np.arctan2(V, U) * 26))
        p.layer(d < 13.5, tone(rim * 1.8, (255, 135, 48)))
        p.layer(d < 10.3, (6, 7, 21))
        p.hoop(0, 0, 18.3, 2.5, -.28, .83, BRASS, 1)
        p.tube(-16, 5, 16, -4, .49, STEEL, .49, False)
        p.lamp(-10, 2, LAMP, 1.23, 3)
        p.lamp(11, -4, LAMP, .74, 2.1)


def crystal(p, x, y, w, h, tilt, tint):
    """Six cut planes around a broad refracting spine and one hard white edge."""
    c, s = cos(tilt), sin(tilt)
    def vertex(a, b):
        return x + c * w * a - s * h * b, y + s * w * a + c * h * b
    top, bottom = vertex(0, -1), vertex(0, 1)
    left, right = vertex(-1, -.16), vertex(.91, -.16)
    knee, foot, spine = vertex(-.71, .40), vertex(.66, .39), vertex(-.12, .13)
    dark, light, bounce, _ = tint
    p.shard([top, left, knee, bottom, foot, right], dark, True)
    p.shard([top, left, spine], light)
    p.shard([left, spine, knee], tuple(int(v * .64) for v in light))
    p.shard([top, spine, right], tuple((a + b) // 2 for a, b in zip(dark, light)))
    p.shard([right, foot, spine], bounce)
    p.shard([knee, bottom, spine], bounce)
    p.tube(*left, *top, .63, PEARL, .38, False)
    p.tube(*top, *spine, .55, PEARL, .46, False)


def court(port, p):
    if port == 0:  # The First Shard. Sapphire spark caught in a gilt setting.
        p.hoop(0, 0, 13.2, 11.8, .65, 1.26, GOLD, -1, 5)
        p.orb(0, 0, 11, PLUM)
        crystal(p, 0, 0, 9.4, 15, .3, SAPPHIRE)
        p.hoop(0, 0, 14, 6.6, -.31, 1.32, GOLD, 1)
        p.hoop(0, 0, 12.6, 11.8, .65, 1.24, GOLD, 1, 5)
        p.lamp(-4, -7, ARC, 1, 2.5)
        p.lamp(13, -4, LAMP)
    elif port == 1:  # Glass Witness. A cut mirror, its exile moon and a gnomon.
        p.orb(-2, -2, 12.5, PLUM, tilt=-.4, seed=84)
        p.hoop(-2, -2, 12.3, 12.3, .9, 1.03, GOLD, gap=9)
        p.tube(6, 5, 11, 11, 2.48, GOLD, .7)
        p.orb(1, 1, 8.6, SAPPHIRE)
        p.hoop(1, 1, 8.5, 8.5, 0, 1, PEARL)
        p.shard([(-6, -.5), (-2, -5), (5, -6), (-1, 2), (-4, 4)], (140, 184, 246))
        p.tube(-5, 1, 1, -5, .75, PEARL)
        p.lamp(11, 11, LAMP)
        p.lamp(-3, -2, ARC)
    elif port == 2:  # Crownless. An empty seat at the top of the alabaster steps.
        p.hoop(0, -2, 12, 13, 0, 1.15, GOLD, gap=12)
        p.shard([(-7, 3), (-8, -4), (0, -14), (8, -4), (7, 3)], (52, 31, 86))
        p.tube(-8, -3, 0, -14, .88, PEARL)
        p.tube(8, -3, 0, -14, .88, PEARL)
        p.orb(0, -7, 2.3, GOLD)
        p.shard([(-12, 4), (0, 10), (12, 4), (9, 11), (0, 15), (-9, 11)], (84, 61, 126))
        for i in range(3):
            x, y = 10 - 2 * i, 7 - 3 * i
            p.tube(-x, y, 0, y + 4, 1.22, GOLD if not i else PEARL)
            p.tube(x, y, 0, y + 4, 1.22, GOLD if not i else PEARL)
        for s in (-1, 1):
            p.tube(8 * s, 5, 11 * s, -7, 3, GOLD, .55)
            crystal(p, 12 * s, -4, 2.8, 7.5, .26 * s, SAPPHIRE)
            p.lamp(14 * s, -11, LAMP)
    elif port == 3:  # Votive Watch. Pilgrims in three high canvas arks.
        for x, y, scale in ((-8, 1, .86), (8, 2, .76), (0, -1, 1.23)):
            p.tube(x + 3 * scale, y - 10 * scale, x, y + 9 * scale, .94, GOLD)
            p.shard([(x + 3 * scale, y - 10 * scale), (x - 6 * scale, y + scale),
                     (x - 2 * scale, y + 4 * scale), (x + scale, y + 2 * scale)],
                    (187, 214, 250), True)
            p.shard([(x + 3 * scale, y - 10 * scale), (x + scale, y + 3 * scale),
                     (x + 5 * scale, y + 4 * scale)], (119, 99, 183))
            p.orb(x, y + 6 * scale, 5.2 * scale, GOLD, 2.4 * scale, -.2)
            p.lamp(x, y + 6 * scale, ARC, .66)
            p.tube(x + 2 * scale, y - 10 * scale, x - 5 * scale, y + .5 * scale, .67, GOLD)
    elif port == 4:  # The Ninth Bell. A heavy bronze casting in an ivory yoke.
        p.hoop(0, -2, 12.3, 11.3, -.12, 1.54, PEARL, gap=6)
        p.orb(-2, -10, 3.6, GOLD)
        p.tube(0, 3, 2, 10, 1.64, GOLD)
        p.orb(2, 10, 2.8, GOLD)
        p.orb(-1, -3, 7, GOLD, 6)
        p.tube(-1, -3, 1, 6, 6.93, GOLD, 10.5, False)
        p.hoop(0, 1, 8, 2.4, -.18, .79, PLUM, 1)
        p.orb(1, 6, 11, PLUM, 2.55, -.19)
        p.hoop(1, 6, 10.3, 2.6, -.19, 1, GOLD)
        p.lamp(-4, -4, LAMP, 1.2)
        p.lamp(2, 10, LAMP, .72)
    elif port == 5:  # Split Canticle. Opposing prisms held in a double yoke.
        p.hoop(0, 0, 14.7, 5, .25, 1, GOLD, -1)
        p.hoop(0, 0, 14.7, 5, -.25, .8, PEARL, -1)
        crystal(p, -6, -1, 5.9, 12.6, -.15, PLUM)
        crystal(p, 6, 1, 5.9, 12.6, .15, SAPPHIRE)
        p.hoop(0, 0, 14.7, 5, .25, .79, GOLD, 1)
        p.hoop(0, 0, 14.7, 5, -.25, .67, PEARL, 1)
        p.orb(0, 1, 2.9, GOLD)
        p.lamp(0, 1, LAMP, 1.23, 3.1)
    elif port == 6:  # Ransom Glass. The spires of the city under a sealed dome.
        p.orb(0, 0, 11.5, SAPPHIRE)
        for x, h in ((-6, 9), (5, 9), (0, 14)):
            p.tube(x, 5, x, 5 - h, 2.7, PEARL, .6)
            p.lamp(x, 5 - h, LAMP)
        p.hoop(0, 0, 11.5, 11.5, 0, 1, PEARL)
        p.hoop(0, 3, 12, 3, 0, 1.2, GOLD, 1)
        for s in (-1, 1):
            p.tube(0, 13, 10 * s, 6, 1.9, GOLD, .83)
            p.tube(9 * s, 5, 13 * s, -5, 2.33, GOLD, .47)
        p.lamp(0, 12, LAMP)
        p.lamp(-6, -7, ARC, 1)
    else:  # Ash Coronation. A star wreathed in burnt gold, a lost crown.
        for i in range(24):
            a = i * tau / 24
            r = 18.4 if i % 2 else 15.7
            p.tube(cos(a) * 10, sin(a) * 10, cos(a) * r, sin(a) * r,
                   1.48, GOLD if i % 2 else PLUM, .12)
        p.hoop(0, 0, 13.7, 13.7, 0, 1.17, GOLD)
        for i in range(1, 24, 2):
            a = i * tau / 24
            p.tube(cos(a) * 13, sin(a) * 13, cos(a) * 18, sin(a) * 18, 1.25, GOLD, .15)
            p.lamp(cos(a) * 15, sin(a) * 15, LAMP, .59, 1.65)
        d = np.hypot(U, V)
        p.layer(d < 12.8, (4, 6, 16) + tone(np.exp(-np.abs(d - 11)), (255, 215, 99)))
        p.shard([(-14, -3), (-7, 3), (0, -6), (7, 3), (14, -3), (10, 8),
                 (0, 13), (-10, 8)], (95, 36, 101), True)
        for s in (-1, 1):
            p.tube(0, 12, s * 10, 7, 1.57, GOLD)
            p.tube(s * 10, 7, s * 14, -3, 2.6, GOLD, .46)
            p.tube(s * 7, 3, 0, -6, 1.56, GOLD, .64)
            p.tube(s * 14, -3, s * 7, 3, .86, GOLD)
            p.lamp(14 * s, -3, LAMP)
        crystal(p, 0, 4, 4.3, 6, 0, PLUM)
        p.lamp(-1, 2, DAWN, 1)


def feeler(p, points, mat, radius):
    """Swept tendril with a narrowing section and a distinct luminous tip."""
    for i, (a, b) in enumerate(zip(points, points[1:])):
        p.tube(*a, *b, radius * (1 - i / len(points)), mat, cast=False)


def choir(port, p):
    if port == 0:  # A Thin Note. Light from a single young comb jelly.
        for i in (-2, -1, 0, 1, 2):
            x, end = 3.6 * i, 14 - abs(i) * 1.8
            feeler(p, [(x, 0), (x - 1, 5), (x + 1.3, end - 3), (x, end)],
                   REEF if i % 2 else PETAL, 1.4)
            p.lamp(x, end, ARC if i % 2 else DAWN, .56)
        p.orb(0, -4, 12, REEF, 9.7, .08, seed=91)
        p.orb(0, -1, 8.5, GRAPHITE, 4)
        p.orb(1, -2, 4.7, PETAL, 4.1)
        p.hoop(0, -2, 11.5, 4.8, .08, 1.05, REEF, 1)
        for s in (-1, 1):
            feeler(p, [(-s, -13), (s * 5, -10), (s * 8, -6), (s * 10, 0)], ICE, 1.16)
            p.lamp(s * 9, -1, ARC, .65)
        p.lamp(-1, -3, DAWN, 1)
    elif port == 1:  # Borrowed Breath. A fissure opening in a glacial satellite.
        p.orb(0, 0, 14, ICE, tilt=.76, seed=14)
        fissure = [(-10, 9), (-6, 1), (-3, 2), (0, -3), (4, -1), (8, -10),
                   (5, 2), (2, 1), (-1, 6), (-5, 5)]
        p.shard(fissure, (44, 20, 75), True)
        for a, b in zip(fissure, fissure[1:6]):
            p.tube(*a, *b, .83, REEF, cast=False)
        p.orb(0, 2, 2, PETAL)
        p.lamp(0, 2, DAWN)
        p.tube(-6, 1, -9, -4, .72, GRAPHITE, .15)
        p.tube(3, -1, 1, -9, .81, GRAPHITE, .12)
        for x, y, r in ((-14, -5, 1.4), (9, 12, .93), (-12, -10, .84)):
            p.orb(x, y, r, ICE)
    elif port == 2:  # Unison. Matched ribs reaching around a silent machine.
        p.orb(0, 0, 11.7, GRAPHITE)
        p.hoop(0, 0, 9, 9, .2, 1.35, STEEL, gap=8)
        p.hoop(0, 0, 5.9, 5.9, .2, .74, REEF)
        for s in (-1, 1):
            for i in range(4):
                x, y = s * (10 + 2 * np.sin(i)), i * 5.3 - 8
                p.tube(x, y + 2, x - 5 * s, y - 5, 2.65, BONE, .16)
                p.orb(x, y + 1, 2.4, PETAL if i == 2 else REEF)
                p.lamp(x - .5, y + .5, ARC, .41, 1.1)
            p.tube(8 * s, 10, 1 * s, 14, 2.7, BONE, .18)
        p.orb(0, 0, 3.77, PETAL)
        p.lamp(-1, -1, DAWN)
    elif port == 3:  # Nursery Tide. Five eggs in luminous green cups.
        p.orb(0, 0, 12.3, REEF, 12.5, -.36)
        for x, y, r in ((-5, -5, 4.6), (4, -6, 4.1), (7, 2, 3.8),
                        (-7, 3, 4.4), (0, 3, 5.3)):
            p.orb(x, y, r, PETAL, r * 1.17, x * .04)
            p.lamp(x - 1, y - 2, DAWN, .73, 1.29)
        for s in (-1, 1):
            p.tube(0, 12, 9 * s, 6, 2.4, REEF, .53)
            p.tube(9 * s, 8, 14 * s, -3, 2.45, REEF, .36)
            p.lamp(12 * s, 0, ARC, .72)
    elif port == 4:  # Molting Moon. A gold seed rising from its split carapace.
        p.orb(-2, 0, 11.7, PETAL, 12.7, .35, seed=17)
        p.shard([(-9, 9), (-8, -2), (-5, 0), (-4, -9), (2, -6), (5, -11),
                 (8, -4), (6, 6)], (36, 17, 54))
        p.orb(1, 0, 5.3, GOLD, 8.7, .21)
        p.orb(1, 0, 2.1, REEF, 5.3, .3)
        p.lamp(2, -3, LAMP, .88)
        p.tube(-9, 9, 4, 12, 3.85, REEF, 1.32)
        p.tube(5, 11, 13, -4, 3.89, PETAL, .54)
        p.tube(-10, 6, -8, -5, 2.94, BONE, .23)
        p.tube(-6, 10, -4, 1, 1.72, PETAL, .3)
        p.lamp(-7, 8, ARC, .51)
    elif port == 5:  # Twin Spores. Two separate lights sharing a drifting cord.
        feeler(p, [(-6, -5), (-2, -10), (4, -9), (9, -3)], BONE, 1.3)
        for x, y, mat in ((-6, -4, PETAL), (7, 3, REEF)):
            for i in (-1, 0, 1):
                feeler(p, [(x + i, y + 2), (x + i * 3 - 3, y + 9),
                           (x + i * 3 - 6, y + 10)], mat, 1.17)
            p.orb(x, y, 7, mat)
            for i in range(3):
                p.orb(x - 5 + i * 4, y + 3, 2.14, mat)
            p.lamp(x - 2, y - 2, ARC if x > 0 else DAWN, .98)
    elif port == 6:  # Shell Crossing. Ridged lanceolate whorls of a nautilus.
        p.orb(-1, 0, 12, BONE)
        for i in range(14):
            a, b = tau * i / 14, tau * (i + 1) / 14
            p.tube(-1 + cos(a) * 10.8, sin(a) * 10.8,
                   -1 + cos(b) * 4, sin(b) * 4, 2.34, BONE if i % 3 else PETAL, .3)
        p.orb(-1, 0, 5.4, PETAL)
        p.orb(0, 1, 3, GRAPHITE)
        p.hoop(-1, 0, 11.8, 11.8, .2, .83, REEF)
        p.tube(5, 9, 14, -2, 3.2, REEF, .51)
        p.tube(4, 12, 13, 4, 2.3, BONE, .43)
        p.lamp(0, 0, ARC)
    else:  # Mouth of Night. Opaque centre ringed by recurved, alternating jaws.
        p.orb(0, 0, 15, REEF)
        for i in range(14):
            a, b = tau * i / 14, tau * (i + 1.4) / 14
            c = b - .24
            radius = 18.4 if i % 2 else 16.7
            mat = PETAL if i % 2 else REEF
            x, y = cos(a) * 10, sin(a) * 10
            u, v = cos(c) * 15, sin(c) * 15
            p.tube(x, y, u, v, 3.33, mat, 2.31)
            p.tube(u, v, cos(b) * radius, sin(b) * radius, 2.34, mat, .12, False)
            p.lamp(u, v, DAWN if i % 2 else ARC, .57)
        d = np.hypot(U, V)
        p.layer(d < 10.5, (5, 8, 26) + tone(np.exp(-np.abs(d - 9)), (177, 37, 124)))
        for i in range(9):
            a = tau * i / 9
            p.tube(cos(a) * 10, sin(a) * 10, cos(a - .41) * 7, sin(a - .41) * 7,
                   1.84, BONE, .13)


def route_room(fixes):
    """Leave at least 16 pixels of course after clipping each endpoint.
    Unrelated paths may neither traverse a selector nor cross each other."""
    def winding(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    for i, j in enumerate(FROM):
        a, b = fixes[i], fixes[j]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length2 = dx * dx + dy * dy
        if length2 < (a[2] + b[2] + 18) ** 2:
            raise ValueError(f'Course {j} to {i} leaves too little ink')
        for k, (x, y, r) in enumerate(fixes):
            if k in (i, j):
                continue
            u, v = x - a[0], y - a[1]
            t = max(0, min(1, (dx * u + dy * v) / length2))
            if (u - t * dx) ** 2 + (v - t * dy) ** 2 < (r + 10) ** 2:
                raise ValueError(f'Course {j} to {i} intersects marker {k}')
        for k, l in enumerate(FROM[:i]):
            c, d = fixes[k], fixes[l]
            if (winding(a, b, c) * winding(a, b, d) < 0 and
                    winding(c, d, a) * winding(c, d, b) < 0):
                raise ValueError(f'Courses {j} to {i} and {l} to {k} intersect')


def render(fleet):
    route_room(FIX[fleet])
    art = background(fleet)
    lamp = ((53, 39, 22), (61, 50, 90), (24, 66, 69))[fleet]
    model = (meridian, court, choir)[fleet]
    for i, (x, y, r) in enumerate(FIX[fleet][:-1]):
        if x < r + 10 or x + r + 10 > 319 or y < r + 40 or y + r + 8 > 149:
            raise ValueError(f'Fleet {fleet} port {i} too close to an instrument edge')
        port = Port()
        model(i, port)
        color, alpha = port.native(r)
        # Reflected light from the system's primary, fading into the distant sky.
        art += tone(np.exp(-((X - x) ** 2 + (Y - y) ** 2) / (r * r)), lamp)
        a = SIDE // 2
        tile = art[y-a:y+a+1, x-a:x+a+1]
        tile[:] = lerp(tile, color, alpha[..., 0])
    return art


def indexed(art):
    """Fit the CLUT in *display* colour space. Seed with the highest-error
    pigments, then refine their weighted mean on the RGB555 lattice. This
    avoids spending several palette entries on indistinguishable sky tints."""
    rgb = np.rint(sat(art / 255) * 31).astype('u2')
    keys = rgb[..., 0] + 32 * rgb[..., 1] + 1024 * rgb[..., 2]
    used, mapping, n = np.unique(keys, return_inverse=True, return_counts=True)
    colors = np.column_stack([used >> i & 31 for i in (0, 5, 10)]).astype(float)
    lut = np.zeros((256, 3))
    distance = np.full(len(used), 1e5)
    metric = np.array([1., 1.5, 1.])
    for entry in lut:
        entry[:] = colors[np.argmax(distance * np.sqrt(n))]
        distance = np.minimum(distance, ((colors - entry) ** 2 @ metric))

    def assign():
        delta = colors[:, None, :] - lut[None, :, :]
        return np.argmin((delta ** 2) @ metric, axis=1)

    for _ in range(5):
        slots = assign()
        weight = np.bincount(slots, weights=n, minlength=256)
        live = weight > 0
        for i in range(3):
            sums = np.bincount(slots, weights=colors[:, i] * n, minlength=256)
            lut[live, i] = np.rint(sums[live] / weight[live])
    pixels = assign()[mapping.reshape(keys.shape)].astype('u1')
    table = lut.astype('u2')
    words = 0x8000 | table[:, 0] | table[:, 1] << 5 | table[:, 2] << 10
    packed = pack_plate(words.astype('>u2').tobytes(), pixels.tobytes())
    return packed, image(table[pixels] * (255 / 31))


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    atlas = bytearray(12)
    preview = Image.new('RGB', (320, 118 * 3))
    for fleet, fixes in enumerate(FIX):
        atlas[4*fleet:4*fleet+4] = pack('>I', len(atlas))
        record, native = indexed(render(fleet))
        atlas.extend(b''.join(pack('>HBB', *fix) for fix in fixes))
        atlas.extend(record)
        atlas.extend(bytes((-len(atlas)) % 4))
        native.save(OUT / f'plate-{fleet}.png')
        preview.paste(native.crop((0, 32, 320, 150)), (0, 118 * fleet))
        print(f'Fleet {fleet}: {len(record)} plate bytes, {len(native.getcolors())} RGB555 colours')
    preview.save(OUT / 'native.png')
    preview.resize((960, 1062), Image.Resampling.NEAREST).save(OUT / 'enlarged.png')
    if len(atlas) > 177000:
        raise ValueError(f'Atlas too large at {len(atlas)} bytes')
    (ROOT / 'assets/route-atlas.bin').write_bytes(atlas)
    print(f'Campaign atlas: {len(atlas)} bytes')


if __name__ == '__main__':
    main()
