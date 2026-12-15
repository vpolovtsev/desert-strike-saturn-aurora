"""Solstice approach shots. Run python tools/solstice_objects.py to rebuild.

Original 3D models in chart units. The chart's palette, materials and fixes
define identity, but no chart pixels are upscaled. Each 128-pixel shot uses
orthographic rays through a moving camera, a depth buffer, a fixed key and
moving fittings. One RGB555 CLUT is shared across all sixteen poses.
"""
from math import cos, sin, sqrt, tau
from pathlib import Path
from struct import pack_into

import numpy as np
from PIL import Image, ImageDraw

from solstice_atlas import (ARC, BONE, BRASS, DAWN, FIX, GOLD, GRAPHITE, ICE,
                             LAMP, OXIDE, PEARL, PETAL, PLUM, REEF, SAPPHIRE,
                             STEEL, sat, tone, lerp, turbulence)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/qa/solstice/objects'
NATIVE, SCALE, AA, POSES = 128, 3.1, 2, 16
HEAD, STRIDE = 8192, 132 * 2048
SIZE = NATIVE * AA
CENTER, GRID = SIZE / 2, AA * SCALE
Y, X = (np.mgrid[:SIZE, :SIZE] + .5 - CENTER) / GRID
SKY = -200.
L = np.array([-.61, -.68, .41])
L /= np.linalg.norm(L)


def spin(a):
    c, s = cos(a), sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def yaw(a):
    c, s = cos(a), sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def pitch(a):
    c, s = cos(a), sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rotate(m, p):
    x, y, z = p
    return tuple(a*x + b*y + c*z for a, b, c in m)


def unit(x, y, z):
    n = np.maximum(.0001, np.sqrt(x*x + y*y + z*z))
    return x / n, y / n, z / n


def dot(v, n):
    return v[0]*n[0] + v[1]*n[1] + v[2]*n[2]


def ribbon(x, period=1., width=.09):
    return sat(1.5 - np.abs(x / period - np.rint(x / period)) / width)


def paint(mat, n):
    dark, bright, rim, gloss = mat
    x, y, z = n
    day = sat(dot(L, n))
    spec = sat(-.37*x - .40*y + .84*z)
    bounce = sat(.81*x + .63*y + .2*z) * (1 - sat(z)) ** 1.28
    light = lerp(np.array(dark), np.array(bright), day ** .69)
    light += tone(bounce, rim)
    light += tone(gloss * spec ** 43, (185, 193, 166))
    light += tone((1 - sat(z)) ** 4 * day, (93, 131, 151))
    return light


def planet(seed, uv, n, t):
    """Two independently drifting layers on a rotating globe. Sample continuous
    3D positions rather than crossing a seam at the back of a longitude map."""
    a, b, c = uv
    # Triplanar projection prevents the coast stretching across the terminator.
    x, y, z = a*22, b*22, c*22
    land = (turbulence(x, y, 9, seed, 6) * c*c
            + turbulence(z, y, 9, seed+11, 6) * a*a
            + turbulence(x, z, 9, seed+23, 6) * b*b)
    coast = np.exp(-np.abs(land + .07) * 17)
    gas = (turbulence(x - t*5, y*1.9 + land*2, 8, seed + 93, 5)*c*c
           + turbulence(z + t*5, y*1.8 + land*2, 8, seed + 94, 5)*a*a
           + turbulence(x - t*5, z*1.7 + land*2, 8, seed + 95, 5)*b*b)
    # Sea, high ground, night and atmospheric tint.
    water, high, shadow, air = {
        153: ((59, 127, 145), (251, 151, 71), (16, 24, 44), (239, 166, 89)),
        73: ((30, 89, 167), (123, 203, 226), (11, 19, 56), (118, 217, 253)),
        84: ((73, 52, 125), (204, 145, 185), (26, 15, 64), (245, 158, 150)),
        14: ((67, 142, 193), (176, 226, 255), (10, 34, 65), (78, 213, 248)),
        17: ((115, 39, 95), (244, 110, 127), (36, 16, 57), (226, 108, 143))
    }[seed]
    dry = sat(land * 8 + (2.8 if seed == 153 else .93))
    rgb = lerp(np.array(water), np.array(high), dry)
    rgb *= (.74 + .15*land + .29*gas)[..., None]
    rgb += tone(coast, (84, 69, 48))
    cover = sat(gas * 1.65 - .43)
    rgb = lerp(rgb, np.array((252, 238, 217)), cover * .8)
    key = dot(L, n)
    day = sat(key + .13)
    rgb = lerp(np.array(shadow), rgb, day ** .67)
    rgb += tone(sat(1 - 3*np.abs(key)) * .29, air)
    rgb += tone((1 - sat(n[2])) ** 2 * (.32 + day), air)
    rgb += tone((1 - sat(n[2])) ** 5 * day, (165, 194, 236))
    if seed == 14:
        # A propagating crack fixed to the turning sphere, not the viewport.
        px, py = 14*a + .61*land, 14*b + .54*gas
        fracture = np.full_like(px, 100)
        points = ((-10, 9), (-6, 1), (-3, 2), (0, -3), (4, -1), (8, -10))
        for (u, v), (s, q) in zip(points, points[1:]):
            du, dv = s-u, q-v
            k = sat(((px-u)*du + (py-v)*dv) / (du*du + dv*dv))
            fracture = np.minimum(fracture, np.hypot(px-u-k*du, py-v-k*dv))
        gap = sat(1.53 - .1*np.hypot(px, py) + .51*sin(t*tau*.7))
        d = fracture - .51*land - .26*gas - gap
        for x1, y1, dx, dy in ((-6, 1, -3, -6), (3, -1, -1, -8), (-2, 1, 4, 5)):
            u = sat(((px-x1)*dx + (py-y1)*dy) / (dx*dx + dy*dy))
            ray = np.hypot(px-x1-u*dx, py-y1-u*dy)
            d = np.minimum(d, ray - .75*(1-u) + .41)
        rgb = lerp(rgb, np.array((34, 11, 64)), sat(1-d)*sat(4*c))
        rgb += tone(np.exp(-np.abs(d)*2.1) * sat(4*c), (19, 172, 153))
        rgb += tone(np.exp(-fracture*1.5)*sat(4*c), (114, 45, 126))
    if seed == 153:
        # Settlement lights spread along the dark side of the coast.
        villages = sat(turbulence(x*2, y*2, 3, 101, 3)*1.6 - .89) * sat(c*2)
        rgb += tone(villages * sat(1 - np.abs(land + .04)) * sat(.48 - key), (255, 176, 52))
    return rgb


class Approach:
    def __init__(self, fleet, port, frame):
        self.fleet, self.port = fleet, port
        self.t = frame / (POSES - 1)
        self.a = self.t * tau
        self.rgb = np.zeros((SIZE, SIZE, 3))
        self.z = np.full((SIZE, SIZE), SKY)
        side = (-1, 1, -1)[fleet] * (-1 if port in (2, 4, 6) else 1)
        self.eye = spin(side*.07*sin(self.a*.5)) @ yaw(side*.51*self.t) @ pitch(-.19*self.t)
        self.lights = []

    def window(self, center, w, h=None):
        x, y, _ = center
        h = w if h is None else h
        def interval(p, r):
            a, b = CENTER + (p-r)*GRID, CENTER + (p+r)*GRID
            return slice(max(0, int(a)-1), max(0, int(b)+2))
        return interval(y, h), interval(x, w)

    def plot(self, box, z, mask, color):
        d = self.z[box]
        take = mask & (z > d)
        d[take] = z[take]
        self.rgb[box][take] = color[take]

    def lamp(self, pos, color=ARC, r=.45, wave=0, bloom=1.4):
        self.lights.append((self.eye @ pos, np.array(color), r, wave, bloom))

    def orb(self, pos, r, mat, h=None, depth=None, turn=None, seed=None, shadow=None):
        """Solve the front intersection of each orthographic ray with an
        ellipsoid. The inverse transpose of the axes gives its true normal."""
        center = self.eye @ pos
        h, depth = h or r, depth or r
        axes = self.eye if turn is None else self.eye @ turn
        box = self.window(center, max(r, h, depth))
        x, y = X[box] - center[0], Y[box] - center[1]
        inv = (axes / (r, h, depth)).T
        a = inv[:, 2]
        off = tuple(q*x + w*y for q, w, _ in inv)
        k = dot(a, off)
        aa = a @ a
        discr = k*k + aa*(1 - dot(off, off))
        t = (np.sqrt(np.maximum(0, discr)) - k) / aa
        loc = tuple(p + t*b for p, b in zip(off, a))
        n = unit(*rotate(inv.T, loc))
        z = center[2] + t
        if seed:
            col = planet(seed, loc, n, self.t)
        else:
            col = paint(mat, n)
            if r >= 2.1:
                lon = np.arctan2(loc[0], loc[2])
                lat = np.arcsin(np.clip(loc[1], -1, 1))
                self.surface(col, mat, lat*r, lon, r)
        if shadow is not None:
            # Intersect the light ray with the ring plane in object space.
            u, v, radius, width = shadow
            normal = self.eye @ np.cross(u, v)
            distance = -dot(normal, (x, y, t)) / (normal @ L)
            ray = tuple(a + distance*b for a, b in zip((x, y, t), L))
            gap = np.abs(np.sqrt(dot(ray, ray)) - radius)
            shade = sat((width + .48 - gap) / .74) * sat(distance)
            col *= (1 - shade[..., None]*.62)
        self.plot(box, z, discr > 0, col)

    def hoop(self, pos, u, v, r, thickness, mat, phase=0., gap=0, lamps=0):
        """Radial ribs on an inclined metal race. Find the nearest point on
        the projected ellipse, then shade its cylindrical cross section."""
        center = self.eye @ pos
        ux, vx = self.eye @ u, self.eye @ v
        box = self.window(center, r + thickness)
        x, y = X[box] - center[0], Y[box] - center[1]
        det = ux[0]*vx[1] - ux[1]*vx[0]
        sign = 1 if det >= 0 else -1
        theta = np.arctan2((y*ux[0] - x*ux[1])*sign, (x*vx[1] - y*vx[0])*sign)
        for _ in range(2):
            c, s = np.cos(theta)*r, np.sin(theta)*r
            tx, ty = c*vx[0] - s*ux[0], c*vx[1] - s*ux[1]
            dx, dy = x - ux[0]*c - vx[0]*s, y - ux[1]*c - vx[1]*s
            theta += np.clip((tx*dx + ty*dy) / np.maximum(.001, tx*tx + ty*ty), -.32, .32)
        c, s = np.cos(theta)*r, np.sin(theta)*r
        dx, dy = x - ux[0]*c - vx[0]*s, y - ux[1]*c - vx[1]*s
        phi = theta - phase
        rail = ribbon(phi, tau / 24, .073)
        tread = thickness * (1 - rail*.18)
        nz = np.sqrt(np.maximum(0, tread*tread - dx*dx - dy*dy))
        z = center[2] + ux[2]*c + vx[2]*s + nz
        col = paint(mat, unit(dx, dy, nz))
        col *= (1 - .58*rail[..., None])
        mask = nz > 0
        if gap:
            mask &= np.cos(phi*gap) > -.75
        self.plot(box, z, mask, col)
        for j in range(lamps):
            a = j * tau / lamps + phase
            if gap and cos(gap*(a-phase)) < -.75:
                continue
            point = np.array(pos) + (u*cos(a) + v*sin(a))*(r + thickness*.2)
            self.lamp(point, ARC if self.fleet != 1 else LAMP, .32, j*.7)

    def surface(self, col, mat, along, angle, r):
        """Coordinates live on the body, so vents, ribs, and glowing cells
        move with the material while specular highlights stay under the key."""
        if mat in (STEEL, GRAPHITE, OXIDE, BRASS):
            panels = ribbon(along + .34, 3.7, .083)
            fine = ribbon(angle, .785, .083) * sat(.5 + along)
            col *= (1 - .43 * np.maximum(panels, fine))[..., None]
            col += tone(ribbon(along + .07, 3.7, .052), (32, 38, 41))
            slots = sat(1.6 - np.abs(along + .53) * 3.1)
            slots *= ribbon(angle, tau / max(8, round(r*6)), .25)
            col += tone(slots, (47, 144, 158))
        elif mat in (GOLD, PEARL, SAPPHIRE, PLUM):
            diamonds = np.abs(np.cos(angle*6)) + np.abs(along*.45)
            col *= (.69 + .31 * sat(np.abs(diamonds - 1)*4))[..., None]
            shimmer = np.sin(angle*4 + self.a + along*.57)**8
            col += tone(shimmer * sat(1.4 - np.abs(diamonds - 1)*5), (92, 121, 165))
            col += tone(ribbon(angle + along*.06, tau/8, .034), (41, 31, 12))
        elif mat in (PETAL, REEF, ICE, BONE):
            if mat == BONE:
                col *= (.68 + .32*sat(1 - ribbon(along + .2*np.sin(angle*4), 1.53, .19)))[..., None]
            else:
                fold = along + .47*np.sin(angle*5 + along*.42) + .17*np.sin(angle*4 - along*.8)
                vein = ribbon(fold + .16*np.sin(angle*9), 2.45, .1)
                sparks = sat(np.cos(angle*8 + fold + self.a)*3 - 2)
                hue = (53, 197, 159) if mat != PETAL else (207, 88, 122)
                col += tone(vein * (.32 + .61 * sparks), hue)

    def pipe(self, start, end, r, mat, tip=None):
        """Intersect the ray with a truncated cone. The default is a
        cylinder with hemispherical ends. An explicit tip uses flat caps."""
        a, b = self.eye @ start, self.eye @ end
        d = b - a
        length = np.linalg.norm(d)
        if length < .001:
            return
        radius = max(r, tip or 0)
        box = self.window((a + b)*.5, abs(d[0])*.5+radius, abs(d[1])*.5+radius)
        x, y = X[box] - a[0], Y[box] - a[1]
        length2 = np.hypot(d[0], d[1])
        ex, ey = (d[0]/length2, d[1]/length2) if length2 > .0001 else (1., 0.)
        c, s = length2/length, d[2]/length
        # In this frame u follows the projected axis and v is transverse.
        u, v = ex*x + ey*y, ex*y - ey*x
        k = 0 if tip is None else (tip-r)/length
        rr = r + k*c*u
        qa = c*c - (k*s)**2
        qb = -(s*c*u + rr*k*s)
        qc = v*v + (s*u)**2 - rr*rr
        disc = qb*qb - qa*qc
        z = (np.sqrt(np.maximum(0, disc)) - qb) / (qa if abs(qa) > 1e-6 else 1e-6)
        along, out = c*u + z*s, c*z - u*s
        skin = (disc >= 0) & (along >= 0) & (along <= length)
        dz = np.where(skin, z, SKY)
        slope = -k*(r + k*along)
        outward = c*slope - s*out
        nx, ny, nz = ex*outward - ey*v, ey*outward + ex*v, s*slope + c*out
        for t in (0., length):
            if tip is None or mat in (REEF, PETAL, BONE):
                cap_r = r if not t or tip is None else tip
                b2 = cap_r*cap_r - v*v - (u-t*c)**2
                cap = np.sqrt(np.maximum(0, b2))
                front = cap + t*s
                take = (b2 >= 0) & (front > dz)
                nx[take] = x[take] - t*c*ex
                ny[take] = y[take] - t*c*ey
                nz[take] = cap[take]
            elif abs(s) > .0001:
                front = (t - c*u)/s
                take = ((front > dz) & (v*v + (front*c - u*s)**2 <= (r+t*k)**2))
                nx[take], ny[take], nz[take] = d / (length if s > 0 else -length)
            else:
                continue
            along[take], dz[take] = t, front[take]
        n = unit(nx, ny, nz)
        col = paint(mat, n)
        if radius >= 1.15 and length > 2.4:
            # The angle under the seam is measured about the actual
            # cylinder, independent of how the camera traverses it.
            axis = (np.array(end) - start)/length
            side = np.cross(axis, (0, 0, 1) if abs(axis[2]) < .95 else (0, 1, 0))
            side /= np.linalg.norm(side)
            front = np.cross(side, axis)
            phi = np.arctan2(dot(self.eye @ side, n), dot(self.eye @ front, n))
            self.surface(col, mat, along - length*.5, phi, radius)
        self.plot(box, dz + a[2], dz > SKY, col)

    def face(self, pts, mat, style='panel', tint=None):
        """Intersect a polygon's plane, then clip to the projected outline."""
        if style == 'silk' and len(pts) == 4:
            a, b, c, d = pts
            self.face([a, b, c], mat, style, tint)
            self.face([a, c, d], mat, style, tint)
            return
        points = np.asarray(pts) @ self.eye.T
        a, b, c = points[:3]
        n = np.cross(b - a, c - a)
        if abs(n[2]) < .02:
            return
        n /= np.linalg.norm(n) * np.sign(n[2])
        low, high = points.min(axis=0), points.max(axis=0)
        box = self.window((low + high)*.5, (high[0] - low[0])*.5, (high[1] - low[1])*.5)
        x, y = X[box], Y[box]
        if not x.size:
            return
        mask = Image.new('1', x.T.shape)
        verts = [(round(u*GRID + CENTER-.5)-box[1].start,
                  round(v*GRID + CENTER-.5)-box[0].start) for u, v, z in points]
        ImageDraw.Draw(mask).polygon(verts, 1)
        z = a[2] - ((x - a[0])*n[0] + (y - a[1])*n[1])/n[2]
        horiz = (b - a) / np.linalg.norm(b - a)
        rel = (x-a[0], y-a[1], z-a[2])
        u, v = dot(horiz, rel), dot(np.cross(n, horiz), rel)
        lit = paint(mat, n)
        if tint is not None:
            lit = .5*lit + .62*np.array(tint)
        color = np.broadcast_to(lit, x.shape+(3,)).copy()
        if style == 'panel':
            edge = np.maximum(ribbon(u, 2.17, .061), ribbon(v, 3.8, .061))
            color *= (.73 - edge*.48 + .21*np.sin(v*.41))[..., None]
            color += tone(ribbon(v + .26, 3.8, .039), (74, 92, 105))
        elif style == 'glass':
            color *= (.75 + .33*np.sin(u*.31 + v*.42))[..., None]
            flare = np.exp(-np.abs(v - u*.42 + 8 - self.t*13))
            color += tone(flare, (67, 100, 131))
            color += tone(ribbon(v + u*.7, 7, .022), (24, 31, 39))
        elif style == 'silk':
            color *= (.92 + .16*np.sin(v*2.6 + self.a*.88))[..., None]
            color += tone(sat(1 - np.abs(v*.3)), (22, 19, 24))
            color += tone(ribbon(u - v*.41, 3.3, .069), (37, 33, 26))
        self.plot(box, z, np.asarray(mask), color)

    def dish(self, pos, basis, r, depth):
        """A fluted parabolic receiver on a swivelling pedestal."""
        center = self.eye @ pos
        rot = self.eye @ basis
        box = self.window(center, r + depth)
        x, y = X[box]-center[0], Y[box]-center[1]
        a, b, c = rotate(rot.T, (x, y, 0.))
        u, v, w = rot[2, :]
        k = depth/(r*r)
        qa = k*(u*u + v*v)
        qb = k*(a*u + b*v) - .5*w
        qc = k*(a*a + b*b) - c - depth
        disc = qb*qb - qa*qc
        t = -(qb + np.sqrt(np.maximum(0, disc))) / qa
        q, s = a + t*u, b + t*v
        radial, phase = np.hypot(q, s), np.arctan2(s, q)
        n = rotate(rot, unit(-2*k*q, -2*k*s, np.ones_like(q)))
        col = paint(STEEL, n)
        col *= (.62 + .12*np.sin(phase*24))[..., None]
        joints = np.maximum(ribbon(phase, tau/24, .057), ribbon(radial, 3.5, .049))
        col *= (1 - .61*joints[..., None])
        col += tone(ribbon(phase-.021, tau/8, .032), (56, 88, 91))
        col += tone(sat(1 - radial*.2), (32, 141, 159))
        self.plot(box, t+center[2], (disc >= 0) & (radial <= r), col)

    def throat(self, outer, inner, z, tint, spin_rate):
        """Lens of the Iris and the shifting annulus visible at its edge."""
        box = self.window((0, 0, 0), outer + abs(z))
        x, y = X[box], Y[box]
        axis = self.eye[:, 2]
        depth = (z - x*axis[0] - y*axis[1]) / axis[2]
        u, v, _ = rotate(self.eye.T, (x, y, depth))
        r, phi = np.hypot(u, v), np.arctan2(v, u) + self.t*spin_rate
        d = r - inner - .22*sin(self.a)
        corona = np.exp(-np.abs(d - .5)*1.33) * (1 + .44*np.sin(phi*9 + r*2))
        arcs = sat(np.sin(phi*21 - r*4)) * sat(d)*.4
        disk = (4, 6, 21) + tone(corona + arcs, tint)
        disk += tone(np.exp(-np.abs(d)*4) * 1.35, (225, 202, 151))
        disk += tone(np.exp(-np.abs(d + .84)*2) * .29, tint)
        self.plot(box, depth, r < outer, disk)

    def dome(self, center, r, turn):
        """A clear sapphire cover. Only the front shell is reflective."""
        origin = self.eye @ center
        box = self.window(origin, r)
        x, y = (X[box] - origin[0])/r, (Y[box] - origin[1])/r
        nz = np.sqrt(sat(1 - x*x - y*y))
        u, v, w = rotate((self.eye @ turn).T, (x, y, nz))
        visible = (nz > 0) & (origin[2] + nz*r > self.z[box])
        edge = (1 - nz)**2
        opacity = visible * (.28 + .31*edge)
        self.rgb[box] = lerp(self.rgb[box], np.array((42, 156, 245)), opacity)
        gleam = np.exp(-np.abs(u + v*.83 + .56 + w*.25)*31) * sat(-v - .08)
        glint = sat(-.4*x - .4*y + .83*nz)**64
        self.rgb[box] += tone(visible*(edge*.39 + gleam*.38 + glint*.37), (166, 212, 233))

    def finish(self):
        z = self.z
        fill = z > SKY
        # Short contact shadows beneath spars, trim and raised hull plates.
        shade = np.zeros_like(z)
        for i in (2, 4, 7, 11, 17, 24):
            occluder = np.roll(z, (i, int(i*.9)), axis=(0, 1))
            occluder[:i] = SKY
            occluder[:, :int(i*.9)] = SKY
            shade = np.maximum(shade, sat(occluder - z - i*.13) * (1 - i/31))
        self.rgb *= 1 - .55*shade[..., None]
        for (u, v, w), color, r, phase, glow in self.lights:
            box = self.window((u, v, w), glow*3 + r)
            x, y = X[box] - u, Y[box] - v
            d = np.hypot(x, y)
            bright = .52 + .48 * (.5 + .5*cos(phase + self.a*1.15)) ** 2
            mask = w + .65 + r >= z[box]
            core = (d < r) & mask
            self.rgb[box][core] = color*bright
            fill[box] |= core
            self.rgb[box] += tone(np.exp(-d / glow)*bright*mask, color)
        rgb = self.rgb * fill[..., None]
        def resolve(a):
            return a.reshape(NATIVE, AA, NATIVE, AA, -1).mean((1, 3))
        alpha = resolve(fill)[..., 0]
        rgb = resolve(rgb) / np.maximum(alpha, .66)[..., None]
        # A soft shoulder keeps specular light and nearby lamps distinct.
        rgb = np.minimum(rgb, 187) + 72*(1 - np.exp(-np.maximum(0, rgb-187)/77))
        solid = alpha >= .5
        return np.uint8(np.clip(rgb + .5, 0, 255)), solid


def meridian(p, port):
    if port == 0:
        # The pier turns independently of the exposed surface and weather.
        basis = spin(-.48) @ pitch(1.25)
        u, v = basis[:, 0], basis[:, 1]
        p.orb((0, 0, 0), 13, BRASS, turn=spin(.3) @ yaw(-.54*p.t), seed=153,
              shadow=(u, v, 16, .76))
        p.hoop((0, 0, 0), u, v, 16, .85, STEEL, phase=-.34*p.t, lamps=18)
        pier = -15*u + 5*v
        p.orb(pier, 1.55, BRASS)
        p.pipe(pier + (1, 2, .5), pier - (1.4, 2.4, .8), .84, GRAPHITE)
        p.pipe(pier + (1, 2, .5), pier + (3, 1, .5), .58, STEEL)
        p.lamp(pier + (1, 2, 1), ARC, .38)
        for j in range(3):
            a = 1.15 + .22*j + p.t*.9
            ship = (u*cos(a) + v*sin(a))*17.4
            p.pipe(ship, ship + (-.58, .3, -.42), .32, BRASS)
            p.lamp(ship, LAMP, .22, j, .69)
        # The same eleven homesteads that light up on the survey chart.
        for i, (x, y) in enumerate(((-6, 8), (-3, 9), (0, 9), (2, 7), (4, 8), (7, 6),
                                    (9, 4), (9, 1), (5, 4), (2, 5), (-2, 7))):
            pt = spin(.3) @ yaw(-.54*p.t) @ spin(-.3) @ (x, y, sqrt(169 - x*x - y*y))
            p.lamp(pt, ARC, .4, i, .76)
    elif port == 1:  # Vacuum Lease. A three-tank oxygen pier uncouples.
        p.pipe((-12, 2, -2), (12, -8, -2), 2, GRAPHITE)
        for j, (x, y) in enumerate(((4, -10), (-4, -7), (-11, -4))):
            drop = 1.22*(1 - cos(p.a*.66)) if j == 1 else 0
            start = np.array((x-.4*drop, y-drop, 0))
            end = start + (4, 10, 0)
            p.pipe(start, end, 3.45, STEEL)
            p.pipe(start + (1.4, 3.5, 0), start + (2.4, 6, 0), 3.54, OXIDE, 3.54)
            p.pipe(start + (3, 7.5, 0), start + (3.22, 8.05, 0), 3.53, GRAPHITE, 3.53)
            p.pipe(end, end + (1.4, 3.5, 0), 1.37, GRAPHITE)
            p.pipe(start + (2, -1, 2.3), end + (2, -1, 2.3), .44, GRAPHITE)
            p.lamp(start + (.25, .5, 3.38), ARC, .43, j*2, .76)
        p.pipe((-6, 10, 2.8), (12, 2, 2.8), 1.8, STEEL)
        p.pipe((-4, 13, 1), (13, 5, 1), 1.22, BRASS)
        for i in range(5):
            x = -5 + i*4
            y = 9.55 - i*1.78
            p.pipe((x, y, 2.8), (x+1.1, y+4, 1.1), .44, GRAPHITE)
            p.lamp((x, y, 4.55), LAMP, .37, i*.77)
        p.orb((-7, 9, 3.3), 3.32, GRAPHITE)
        p.lamp((-7, 9, 6.62), ARC, .94)
    elif port == 2:  # The Open Band. Dish, articulated truss and feed horn.
        p.pipe((-6, 11, -3), (11, 6, -3), 3.1, GRAPHITE)
        p.pipe((4, 7, -3), (8, 13, -2), 1.5, STEEL)
        p.pipe((-6, 14, -1), (9, 10, -1), 1.5, BRASS)
        p.pipe((0, 7, -3), (0, 0, -2), 3.4, STEEL)
        p.lamp((4, 9, 0), ARC)
        pivot = np.array((-2., -4., 0.))
        basis = spin(-.4 + .29*p.t) @ pitch(1.1 - .36*p.t)
        u, v, n = basis.T
        p.orb(pivot - n*4, 8, GRAPHITE, depth=2.6, turn=basis)
        p.dish(pivot, basis, 13.7, 5.4)
        p.hoop(pivot, u, v, 13.75, .69, STEEL, lamps=12)
        top = pivot + n*9.5
        p.pipe(pivot - n*5.4, top, .81, BRASS)
        for i in range(3):
            a = tau*i/3 + .34
            p.pipe(pivot + 12.7*(u*cos(a) + v*sin(a)), top, .33, GRAPHITE)
        p.orb(top, 1.88, OXIDE)
        p.lamp(top + n*1.87, LAMP, .82)
    elif port == 3:  # Dead Reckoning. A broken sail drifts away from the probe.
        p.pipe((-7, 11, -2), (6, -11, -2), 1, STEEL)
        a = spin(-.4*p.t) @ pitch(p.t*.5)
        def sail(x, y):
            return np.array((2, -6, -2)) + a @ (x-2, y+6, 0)
        p.face([sail(1, -7), sail(5, -14), sail(12, -8), sail(9, -7),
                sail(8, -4), sail(4, -6)], BRASS, tint=(226, 93, 31))
        p.pipe(sail(5, -14), sail(11, -9), .74, STEEL)
        p.pipe(sail(1, -7), sail(5, -14), .51, GRAPHITE)
        p.pipe(sail(7, -11), sail(5, -6), .51, BRASS)
        p.pipe((-12, 2, -2), (-5, 13, -2), 2.25, GRAPHITE, 2.25)
        p.pipe((-12, 2, -.59), (-5, 13, -.59), 1.44, BRASS, 1.44)
        p.pipe((4, 0, 0), (11, 4, 0), 2.6, GRAPHITE)
        p.pipe((-6, -4, 0), (1, -1, 0), 6.3, STEEL)
        p.orb((4, 1, 4.3), 5.4, OXIDE, 4.1, 2.5, spin(-1.13))
        p.orb((5, 1, 5.6), 3.8, GRAPHITE, 2.5, 2.1, spin(-1.13))
        p.orb((-6, -5, 5.15), 3.1, GRAPHITE, 2.6, 2.1, spin(.4))
        p.lamp((-7, -5, 7.1), ARC, .9)
        p.lamp((11, 4, 2.7), LAMP, .64)
        for i, loc in enumerate(((9, 9, -2), (-6, -12, 0), (13, -2, 3))):
            center = spin(p.t*.38) @ loc
            basis = spin(p.a*.42 + i) @ yaw(.7*p.t)
            p.face([center + basis @ a for a in ((-2, 1, 0), (2, -1, 0), (.4, 2, 0))],
                   BRASS if not i else STEEL)
    elif port == 4:  # Night Freight. Insulated canisters and a swivelling crane.
        p.pipe((-11, -7, -2), (10, 7, -2), 4.4, GRAPHITE)
        p.pipe((-7, -9, -1), (8, 0, -1), 2.7, STEEL)
        tip = np.array((7, -1, 0)) + spin(-.85*p.t) @ (5, -4, 0)
        p.pipe((7, -1, 0), tip, 1.5, BRASS)
        p.pipe(tip, tip + (1, 4, 0), .71, STEEL)
        p.lamp(tip + (0, 0, 1.5), LAMP)
        for k, (x, y, mat) in enumerate(((-10, -6, BRASS), (-5, -3, OXIDE), (0, 0, BRASS), (5, 3, STEEL))):
            p.pipe((x+2, y-3, 2), (x-3, y+5, 2), 2.65, mat, 2.65)
            p.pipe((x-3, y+5, 2), (x-4, y+7, 2), 2.65, GRAPHITE, 2.65)
            p.pipe((x+1, y-2, 4.47), (x-2.3, y+3, 4.47), .28, GRAPHITE)
            p.lamp((x-3, y+5.62, 4.55), ARC, .37, k)
        p.orb((8, 6, 1.87), 5.6, GRAPHITE, 4.1, 4.45, spin(-1))
        p.pipe((6, 10, 5.6), (11, 2, 5.6), 1, STEEL)
        p.lamp((10, 7, 6.21), ARC, .7)
        p.lamp((8, 9, 6.21), ARC, .7)
    elif port == 5:  # Weather Eye. Two buoys trace one polar orbit.
        center = np.array((-1, -1, 0))
        basis = spin(.64) @ pitch(.83)
        u, v = basis[:, 0], basis[:, 1]
        p.orb(center, 11.7, ICE, turn=spin(-.41) @ yaw(-.57*p.t), seed=73,
              shadow=(u, v, 12.7, .61))
        p.hoop(center, u, v, 12.7, .61, STEEL, lamps=12)
        for j, loc in enumerate(((-9, 7, 6), (9, -6, 8))):
            pt = spin(.63*p.t) @ loc
            pole = spin(.51*p.t) @ np.array((3, 4, 0))
            p.pipe(pt - pole, pt + pole, .8, STEEL)
            p.orb(pt, 4, BRASS)
            p.orb(pt + (0, 0, 3), 2.23, GRAPHITE)
            p.lamp(pt + (0, 0, 5.21), ARC, .86, j*2)
            p.lamp(pt + pole, LAMP, .38, j)
    elif port == 6:  # Needle Exchange. Copper vanes turn on the axial dock.
        for s in (-1, 1):
            axis = spin(-.76) @ pitch(s*(.16 + p.t*.84)) @ spin(.76)
            def vane(x, y):
                return axis @ (s*x, s*y, 0)
            p.face([vane(-10, 4), vane(-11, -6), vane(2, -12), vane(6, -8)],
                   GRAPHITE, tint=(63, 137, 172))
            for a in range(3):
                p.pipe(vane(-10+a*5, -6-a*2), vane(-9+a*5, 3-a*4), .64, BRASS, .61)
            p.pipe(vane(-11, -6), vane(2, -12), .81, STEEL)
            p.pipe(vane(-10, 4), vane(6, -8), .54, BRASS)
            p.lamp(vane(-11, -6), LAMP)
        p.pipe((-11, 10, 0), (12, -11, 0), 2.53, STEEL, .39)
        p.pipe((-7, 6, 0), (-1, 1, 0), 3.33, BRASS, 3.33)
        p.lamp((12, -11, .47), ARC, .66)
        p.lamp((-11, 10, 2), LAMP, .91)
    else:  # Black Iris. Two turbine rims counter-rotate around a burning lens.
        u, v = np.eye(3)[:2]
        p.hoop((0, 0, -.9), u, v, 15.4, 2.43, GRAPHITE, phase=.63*p.t, gap=12)
        p.hoop((0, 0, 0), u, v, 13.63, 1.37, BRASS, phase=-.57*p.t, gap=12)
        p.hoop((0, 0, -.2), u, v, 14.75, .71, STEEL, lamps=24)
        p.throat(13.75, 10.4, .56, (334, 134, 38), -.83)
        for j in range(12):
            a = tau*j/12 + .63*p.t
            x, y = cos(a), sin(a)
            p.pipe((13.8*x, 13.8*y, 1.37), (16.6*x, 16.6*y, 1.), .46, BRASS)
            p.lamp((15.6*x, 15.6*y, 1.64), LAMP, .42, j*.5)
        basis = spin(-.28 + p.t*.22) @ pitch(1.44)
        p.hoop((0, 0, 0), *basis.T[:2], 18.3, .83, BRASS, phase=.93*p.t)
        for j in range(2):
            a = 1.84 + j*2 - p.t*.72
            p.lamp(basis @ (18.3*cos(a), 18.3*sin(a), 0), LAMP, .83, j)


def jewel(p, center, w, h, tilt, angle, mat):
    """A high crown and a closed pavilion, with seven asymmetrical cuts."""
    center = np.asarray(center)
    basis = spin(tilt) @ yaw(angle)
    top = center + basis @ (0, -h, 0)
    bottom = center + basis @ (0, h, 0)
    def side(j, radius, y, offset=0):
        a = j*tau/7 + offset
        return center + basis @ (cos(a)*w*radius, y*h, sin(a)*w*radius)
    for i in range(7):
        a, b = side(i, 1, -.16), side(i+1, 1, -.16)
        c, d = side(i, .74, .32, .24), side(i+1, .74, .32, .24)
        p.face([top, a, b], mat, 'glass', mat[1] if i % 2 else mat[0])
        p.face([a, b, c], mat, 'glass', mat[2])
        p.face([c, b, d], mat, 'glass', mat[1])
        p.face([c, d, bottom], mat, 'glass', mat[0] if i % 3 else mat[2])
        if w > 4:
            p.pipe(top, a, .124, PEARL)
            p.pipe(a, b, .136, PEARL)
            p.lamp(a, ARC if mat == SAPPHIRE else DAWN, .27, i*1.32, .8)


def arc_axes(tilt, incline):
    return (spin(tilt) @ pitch(incline)).T[:2]


def court(p, port):
    if port == 0:  # The First Shard. Lens turning in two independently moving cages.
        outer = arc_axes(.65 + .18*p.t, .48)
        p.orb((0, 0, -4), 10.72, PLUM, turn=yaw(.83*p.t))
        p.hoop((0, 0, 0), *outer, 13.72, 1.28, GOLD, phase=-p.t, gap=5, lamps=10)
        jewel(p, (0, 0, 3), 9.56, 15.2, .3, .16+.77*p.t, SAPPHIRE)
        inner = arc_axes(-.31 + .37*p.t, 1.05)
        p.hoop((0, 0, 0), *inner, 14.67, 1.06, GOLD, phase=p.t*.92)
        for i in range(6):
            a = .92*p.t + i*tau/6
            v = inner[0]*cos(a) + inner[1]*sin(a)
            p.orb(v*14.67, 1.44, GOLD)
            p.lamp(v*15.27, LAMP, .55, i*.58)
    elif port == 1:  # Glass Witness. A violet exile moon under a travelling lens.
        moon = np.array((-2, -2, -4))
        p.orb(moon, 12.5, PLUM, turn=spin(-.4) @ yaw(p.t*.73), seed=84)
        p.hoop(moon, *arc_axes(.42, .21), 13, 1.15, GOLD, phase=.41*p.t, gap=9, lamps=9)
        center = np.array((1 - sin(p.a*.56)*1.27, 1 + cos(p.a*.6)*.84, 9.6))
        ring = spin(-.19) @ pitch(.25*p.t)
        p.pipe(center + (5.9, 4.3, -3), center + (10.5, 10.5, -2), 2.16, GOLD, .98)
        p.lamp(center + (10.5, 10.5, -1), LAMP, .87)
        p.orb(center, 8.68, SAPPHIRE, depth=2.66, turn=ring @ spin(-p.t))
        p.hoop(center, *ring.T[:2], 8.58, .88, PEARL, phase=.86*p.t)
        p.hoop(center + (0, 0, 1.5), *ring.T[:2], 7.51, .27, GOLD, phase=-.85*p.t)
        p.dome(center, 8.6, spin(-.36) @ yaw(.43*p.t))
    elif port == 2:  # Crownless. Alabaster steps lead to the empty seat.
        p.hoop((0, -2, -5), *arc_axes(0, .2), 12.4, 1.08, GOLD, phase=.4*p.t, gap=12, lamps=12)
        arch = [(-7, 4, -3), (-8, -4, -3), (0, -14, -3), (8, -4, -3), (7, 4, -3)]
        p.face(arch, PLUM, 'glass', (43, 24, 76))
        for i in range(4):
            p.pipe(arch[i], arch[i+1], .76, PEARL)
        p.orb((0, -7, -1), 2.26, GOLD)
        p.lamp((0, -7, 1.22), LAMP)
        p.face([(-12, 4, 0), (0, 10, 0), (12, 4, 0), (9, 11, 0),
                (0, 15, 0), (-9, 11, 0)], PLUM, 'glass', (94, 61, 132))
        for s in (-1, 1):
            p.pipe((0, 15, 0), (s*9, 11, 0), .53, GOLD)
            p.pipe((s*9, 11, 0), (s*12, 4, 0), .58, PEARL)
            p.pipe((s*6, 3, -1), (s*5, -4, -1), .61, GOLD)
            for i in range(3):
                a, b = (s*(10 - i*2), 7 - i*3, 6 - i*2), (0, 11 - i*3, 6 - i*2)
                p.pipe(a, b, 1.33, GOLD if not i else PEARL)
                p.lamp(a, ARC, .44, i)
            p.pipe((8*s, 5, 2), (11*s, -7, 2), 3, GOLD, .53)
            jewel(p, (12*s, -4, 4), 3.02, 7.36, .26*s, s*(.19+p.t*.72), SAPPHIRE)
            p.lamp((14*s, -11, 4), LAMP, .72)
    elif port == 3:  # Votive Watch. Three arks lift sail in formation.
        for j, (x, y, size, depth) in enumerate(((-9.5, 1, .92, -2), (9.5, 3, .83, -1), (0, -1, 1.23, 3))):
            wind = sin(p.a*.73 + j)
            center = np.array((x, y + wind*.91, depth + .68*cos(p.a*.8+j)))
            bank = spin(.12*wind)
            def pt(a, b, c):
                return center + bank @ (a*size, b*size, c*size)
            p.pipe(pt(3, -10, 0), pt(0, 9, 0), .88*size, GOLD)
            # Billowing sheets are ruled between five curved ribs.
            for s in (-1, 1):
                def yard(t):
                    bow = sin(t*tau*.5) * (2.75 + wind)
                    left = pt(3 - t*3, -10 + 14*t, .21)
                    right = pt(3 + (s*5 - 3)*t, -10 + 12*t, bow)
                    return left, right
                for k in range(5):
                    a, b = yard(k/5)
                    c, d = yard((k+1)/5)
                    p.face([a, b, d, c], PEARL if s == -1 else PLUM, 'silk',
                           (218, 229, 253) if s == -1 else (140, 109, 195))
                    p.pipe(b, d, .29*size, GOLD)
            p.orb(pt(0, 6, 0), 5.4*size, GOLD, 2.35*size, 2.47*size, bank @ spin(-.22))
            for i in range(-1, 2):
                p.lamp(pt(i*2.4, 6-i*.4, 2.23), ARC, .41, i + j, .78)
            p.lamp(pt(3, -10, 0), LAMP, .44, j, .86)
    elif port == 4:  # The Ninth Bell. Bronze casting and free-hanging clapper.
        p.hoop((0, -2, -3), *arc_axes(-.12, .31), 12.47, 1.5, PEARL,
               phase=.28*p.t, gap=6, lamps=12)
        a = .18 + .26*sin(p.a*.8)
        casting = spin(-a) @ pitch(-.14)
        def pt(x, y, z):
            return np.array((-2, -10, 0)) + casting @ (x, y+10, z)
        p.orb(pt(0, -10, 0), 3.54, GOLD)
        p.orb(pt(0, -3, 0), 7, GOLD, 6, 7, casting)
        p.pipe(pt(0, -3, 0), pt(0, 6, 0), 6.96, GOLD, 10.53)
        for y, r, material in ((-4, 7.2, GOLD), (1, 8.9, PLUM), (1.8, 9.18, GOLD), (5, 11, GOLD)):
            p.pipe(pt(0, y-.35, 0), pt(0, y+.35, 0), r, material, r)
        p.orb(pt(0, 6.21, 0), 10.2, PLUM, .43, 10.2, casting)
        p.hoop(pt(0, 6.12, 0), casting[:, 0], casting[:, 2], 10.58, .86, GOLD)
        bob = pt(4.6*sin(p.a*.81 - .67), 10, 0)
        p.pipe(pt(0, 3, 0), bob, .94, GOLD)
        p.orb(bob, 2.6, GOLD)
        p.lamp(bob + (0, 0, 2.6), LAMP)
    elif port == 5:  # Split Canticle. Counterturning prisms in a double yoke.
        for s in (-1, 1):
            jewel(p, ((6 + .79*sin(p.a))*s, s, 0), 5.84, 12.64, .15*s,
                  s*(.27 + 1.25*p.t), SAPPHIRE if s == 1 else PLUM)
            p.hoop((0, 0, 0), *arc_axes(s*(.25 + .14*sin(p.a)), 1.16),
                   14.65, .65, GOLD if s == 1 else PEARL, phase=s*p.t, lamps=8)
        p.orb((0, 1, 5), 2.85, GOLD)
        p.lamp((0, 1, 7.76), LAMP, 1.31, .3, 2.9)
    elif port == 6:  # Ransom Glass. A tiny illuminated skyline under the seal.
        p.orb((0, 0, -2), 11.3, SAPPHIRE, depth=4.25, turn=spin(-.25*p.t))
        p.rgb *= .72
        for i, (x, h, z) in enumerate(((-3, 7, 3), (3, 8, 3), (-6, 9, 4), (5, 9, 5), (0, 14, 5))):
            p.pipe((x, 5, z), (x, 5-h, z), 2.43, PEARL, .49)
            p.pipe((x, 6-h, z), (x, 4-h, z), .75, GOLD, .19)
            p.lamp((x, 4-h, z), LAMP, .58, i, .77)
            for y in range(8-h, 5, 2):
                p.lamp((x, y, z+1.8), LAMP, .22, i+y, .36)
        p.dome((0, 0, 0), 11.47, yaw(.57*p.t))
        p.hoop((0, 0, 0), *arc_axes(.1, .13), 11.55, .99, PEARL, phase=.56*p.t)
        p.hoop((0, 3, 0), *arc_axes(.1, 1.31), 11.95, 1.15, GOLD, phase=-.41*p.t, lamps=12)
        for s in (-1, 1):
            p.pipe((0, 13, 4), (10*s, 6, 3), 1.9, GOLD, .83)
            p.pipe((9*s, 5, 3), (13*s, -5, 2), 2.33, GOLD, .47)
        p.lamp((0, 12, 5), LAMP)
    else:  # Ash Coronation. An eclipsed star and a turning halo of gold.
        for i in range(24):
            a = i*tau/24 - p.t*.59
            r = 18.4 if i%2 else 15.7
            p.pipe((10*cos(a), 10*sin(a), 0), (r*cos(a), r*sin(a), -1),
                   1.49, GOLD if i%2 else PLUM, .13)
            if i%2:
                p.lamp((15*cos(a), 15*sin(a), 1), LAMP, .58, i)
        p.hoop((0, 0, 0), *arc_axes(0, 0), 13.71, 1.14, GOLD, phase=p.t*.85)
        p.throat(12.92, 10.59, 1.47, (264, 194, 86), .81)
        for s in (-1, 1):
            p.face([(0, -6, 6), (s*7, 3, 5.3), (s*10, 7, 5), (0, 12, 6)], PLUM,
                   'glass', (99, 29, 107))
            p.pipe((0, 12, 6), (s*10, 7, 5), 1.63, GOLD)
            p.pipe((s*10, 7, 5), (s*14, -3, 3), 2.57, GOLD, .36)
            p.pipe((s*7, 3, 5), (0, -6, 6), 1.53, GOLD, .55)
            p.pipe((s*14, -3, 3), (s*7, 3, 5), .91, GOLD)
            p.lamp((14*s, -3, 3), LAMP)
        jewel(p, (0, 4, 7.4), 4.21, 5.96, 0, .37 + .66*p.t, PLUM)
        p.lamp((-1, 2, 11.1), DAWN, .87)


def tentacle(p, origin, length, width, bend, phase, mat):
    """Travel a contraction down the limb, with a much smaller phase lag
    near the root. The path leaves the plane of the bell during the stroke."""
    origin = np.array(origin)
    joint = origin
    for k in range(1, 7):
        u = k/6
        wave = p.a*.89 - 4.6*u + phase
        tip = origin + (bend*u + 1.58*u*sin(wave), length*u, 1.9*u*cos(wave))
        p.pipe(joint, tip, width*(1 - u*.77), mat)
        joint = tip
    p.lamp(joint, DAWN if mat == PETAL else ARC, .39, phase, .64)


def choir(p, port):
    breath = sin(p.a*.89)
    if port == 0:  # A Thin Note. The bell contracts before the cilia respond.
        center = np.array((0, -4 + breath*.95, 0))
        width, height = 12 - breath*.89, 9.7 + breath*.64
        for i in (-2, -1, 0, 1, 2):
            root = center + (3.7*i, 5, 1.66*cos(i))
            tentacle(p, root, 13 - abs(i)*1.35, 1.29, -.32*i, i*.51, PETAL if i%2 else REEF)
        p.orb(center, width, REEF, height, 9.8, spin(.08) @ yaw(-.46*p.t))
        p.orb(center + (0, 3, 6.33), 8.72, GRAPHITE, 4, 4.71)
        p.orb(center + (1, 2, 10), 4.58+.39*breath, PETAL, 3.91, 3.64)
        p.hoop(center + (0, 2, 0), *arc_axes(.08, 1.14), width+.23, .86, REEF,
               phase=-.44*p.t, lamps=14)
        for s in (-1, 1):
            start = center + (-s, -height, .13)
            for i in range(1, 7):
                a = i*.29
                end = center + (s*.83*width*sin(a), -height*cos(a), 5.49*sin(a))
                p.pipe(start, end, .71, ICE)
                p.lamp(end, ARC, .35, i*.78, .82)
                start = end
        p.lamp(center + (-1, 1, 13.21), DAWN, .94, .4, 1.46)
    elif port == 1:  # Borrowed Breath. A thawing crack and chips of broken ice.
        spin_ice = yaw(-.29*p.t)
        p.orb((0, 0, 0), 14, ICE, turn=spin_ice, seed=14)
        heart = spin_ice @ (0, 2, 13.37)
        p.orb(heart, 1.96 + breath*.33, PETAL, turn=spin_ice)
        p.lamp(spin_ice @ (0, 2, 15.2), DAWN, .84, 0, 1.68)
        for i, pos in enumerate(((-14, -5, 1), (9, 12, 3), (-12, -10, 2), (13, -8, -2))):
            center = spin(p.t*.52) @ pos
            basis = spin(i + p.a*.53) @ yaw(i + p.t)
            a, b, c, d = [center + basis @ v for v in ((0, -1.9, 0), (-1.5, 0, 0),
                                                      (1.6, 0, 0), (0, 1, 1.4))]
            p.face([a, b, d], ICE, 'glass')
            p.face([a, d, c], ICE, 'glass')
            p.face([a, c, b], ICE, 'glass')
            p.face([b, c, d], ICE, 'glass')
    elif port == 2:  # Unison. The living ribs close over the metal resonator.
        p.orb((0, 0, -2), 11.7, GRAPHITE, turn=spin(.37*p.t))
        p.hoop((0, 0, 6), *arc_axes(.2, .11), 9, 1.41, STEEL, phase=p.t*.72, gap=8, lamps=8)
        p.hoop((0, 0, 8.37), *arc_axes(.2, -.07), 5.9, .81, REEF, phase=-p.t*.64, lamps=10)
        for s in (-1, 1):
            for i in range(4):
                x, y = s*(10 + 2*sin(i)), i*5.3 - 8
                h = sin(p.a*.93 - i*.52)
                joint = np.array((x, y+1, 6 - abs(y)*.38))
                tip = (x - (5+h*1.49)*s, y - 4.5 + h, 8.2)
                p.pipe(joint, tip, 2.56, BONE, .16)
                p.orb(joint, 2.66, PETAL if i == 2 else REEF)
                p.lamp(joint + (-.5, -.5, 2.48), ARC, .62, i)
            p.pipe((8*s, 10, 2), (1*s, 14, 1), 2.75, BONE, .18)
        p.orb((0, 0, 10), 3.62+.37*breath, PETAL)
        p.lamp((-.8, -.8, 13.51), DAWN, .82)
    elif port == 3:  # Nursery Tide. Five eggs with staggered soft contractions.
        p.orb((0, 0, -3), 12.3, REEF, 12.5, 9.24, spin(-.36) @ yaw(-.64*p.t))
        for i, (x, y, r) in enumerate(((-5, -5, 4.6), (4, -6, 4.1), (7, 2, 3.8),
                                     (-7, 3, 4.4), (0, 3, 5.3))):
            wave = sin(p.a + i*1.4)
            center = np.array((x, y + .32*wave, 5 if i != 4 else 7))
            axis = spin(x*.04) @ yaw(wave*.61)
            p.orb(center, r + .49*wave, PETAL, r*1.17 - .24*wave, r, axis)
            seed = center + axis @ (-.8, -1.42, r-.28)
            p.orb(seed, 1.34, BONE)
            p.lamp(seed + (0, 0, 1.15), DAWN, .63, i*1.4, .92)
        for s in (-1, 1):
            p.pipe((0, 12, 4), (9*s, 6, 7), 2.4, REEF, .53)
            p.pipe((9*s, 8, 5), ((14+breath)*s, -3, 6), 2.45, REEF, .36)
            p.lamp((12*s, 0, 6), ARC, .72)
            tip = ((5 + breath)*s, -11, 1.1)
            p.pipe((10*s, -3, 0), tip, 1.54, REEF, .38)
            p.lamp(tip, ARC, .41)
    elif port == 4:  # Molting Moon. The shell splits as its old seed emerges.
        p.orb((-2, 0, -3), 11.7, PETAL, 12.7, 10.6, spin(.35) @ yaw(.42*p.t), seed=17)
        p.orb((0, 0, 4), 8.52, GRAPHITE, 10.6, 4.11, spin(.33))
        lift = np.array((1, 2 - 4.6*p.t, 8.1 + .8*p.t))
        p.orb(lift, 5.28 + .46*breath, GOLD, 8.66, 4.56, spin(.21))
        p.orb(lift + (0, 0, 3.34), 2.45, REEF, 5.35, 2.8, spin(.3))
        p.lamp(lift + (.9, -2, 5.8), LAMP, 1.02)
        p.pipe((-9, 9, 4), (4, 12, 3), 3.85, REEF, 1.32)
        p.pipe((5, 11, 6), (11+3*p.t, -4, 4), 3.89, PETAL, .54)
        p.pipe((-10, 6, 4), (-7-2*p.t, -5, 6), 2.94, BONE, .23)
        p.pipe((-6, 10, 7), (-3-3*p.t, 1, 10), 1.72, PETAL, .3)
        p.lamp((-7, 8, 7.53), ARC, .71)
    elif port == 5:  # Twin Spores. One cord, two separately swimming bells.
        left = np.array((-6.1, -4 + breath, 2.4 + breath))
        right = np.array((7.1, 3 - breath, -1.7 - breath))
        joint = left
        for i in range(1, 11):
            u = i / 10
            tip = left*(1-u) + right*u + sin(u*tau*.5)*np.array((4, -9 + breath, 3.7))
            p.pipe(joint, tip, .74, BONE)
            joint = tip
        for j, (center, mat) in enumerate(((left, PETAL), (right, REEF))):
            for i in (-1, 0, 1):
                root = center + (i*2.6, 2, .72)
                tentacle(p, root, 7 - i*.66, 1.21, -3.4, j*2.6 + i*.82, mat)
            wave = sin(p.a*.91 + j*2.5)
            p.orb(center, 6.82 + .58*wave, mat, 6.89 - .56*wave, 7, yaw(-.43*p.t))
            for i in (-1, 0, 1):
                p.orb(center + (4.1*i, 4.44, 4.3), 2.32, mat)
            p.lamp(center + (-2, -2, 6.47), ARC if j else DAWN, .97, j*3)
    elif port == 6:  # Shell Crossing. Ridged plates turn over a spiral hinge.
        p.orb((-1, 0, -2), 12, BONE, turn=spin(.64*p.t))
        for i in range(14):
            a = tau*i/14 + .66*p.t
            b = a + tau/14 + .12*sin(p.a*.85 + i*.43)
            radius = 10.8 + .32*sin(i*.62 + p.a)
            p.pipe((-1+cos(a)*radius, sin(a)*radius, 3.3), (-1+cos(b)*4, sin(b)*4, 9.2),
                   2.36, BONE if i%3 else PETAL, .44)
        p.orb((-1, 0, 9.2), 5.43, PETAL, turn=spin(-p.t))
        p.orb((0, 1, 13), 3.16, GRAPHITE)
        p.hoop((-1, 0, 4), *arc_axes(.2, .04), 11.81, .84, REEF, phase=-p.t*.36, lamps=14)
        p.pipe((5, 9, 5), (14, -2, 6), 3.25, REEF, .51)
        p.pipe((4, 12, 5), (13, 4, 7), 2.3, BONE, .43)
        p.lamp((0, 0, 15.71), ARC, .81)
    else:  # Mouth of Night. Counter-rotating teeth and a glowing starless throat.
        p.hoop((0, 0, 0), *arc_axes(0, 0), 12.37, 2.73, REEF, phase=p.t*.74)
        for i in range(14):
            a = tau*i/14 + p.t*.68
            b = a + tau*1.4/14 + .09*breath
            c = b - .24
            r = 18.31 if i%2 else 16.92
            mat = PETAL if i%2 else REEF
            joint = np.array((cos(c)*15, sin(c)*15, 3.19))
            p.pipe((cos(a)*10, sin(a)*10, 1.2), joint, 3.33, mat, 2.31)
            p.pipe(joint, (cos(b)*r, sin(b)*r, 1.6), 2.34, mat, .12)
            p.lamp(joint + (0, 0, 2.32), DAWN if i%2 else ARC, .52, i*1.47)
        p.throat(10.92, 8.48 + .62*breath, 3.71, (188, 41, 129), .77)
        for i in range(9):
            a = tau*i/9 - .33*p.t
            r = 6.51 + breath*1.61
            p.pipe((cos(a)*10, sin(a)*10, 4.14), (cos(a-.41)*r, sin(a-.41)*r, 4.94),
                   1.84, BONE, .13)


def quantize(frames):
    """Fit one fixed 255-colour palette to opaque pixels in the entire shot.
    We cluster on the native lattice, retaining the infrequent bright inks."""
    rgb, masks = (np.stack(v) for v in zip(*frames))
    native = (rgb.astype('u2')*31 + 127)//255
    words = native[..., 0] | native[..., 1] << 5 | native[..., 2] << 10
    source, index, count = np.unique(words[masks], return_inverse=True, return_counts=True)
    colors = np.stack([(source >> i & 31) for i in (0, 5, 10)]).astype(np.float32)
    palette = np.zeros((255, 3), dtype=np.float32)
    mass = np.sqrt(count)
    distance = np.full(len(source), 1e5)
    def error(tint):
        x = colors[0] - tint[0]
        y = colors[1] - tint[1]
        z = colors[2] - tint[2]
        return x*x + 1.5*y*y + z*z
    for tint in palette:
        tint[:] = colors[:, np.argmax(distance*mass)]
        distance = np.minimum(distance, error(tint))
    for k in range(5):
        nearest = np.zeros(len(source), 'u1')
        distance[:] = 1e5
        for i, tint in enumerate(palette):
            err = error(tint)
            nearest[err < distance] = i
            distance = np.minimum(distance, err)
        if k == 4:
            break
        weight = np.bincount(nearest, weights=count, minlength=255)
        live = weight > 0
        for i in range(3):
            total = np.bincount(nearest, weights=count*colors[i], minlength=255)
            palette[live, i] = np.rint(total[live]/weight[live])
    x, y, z = palette.astype('u2').T
    clut = np.zeros(256, dtype='>u2')
    clut[1:] = 0x8000 | x | y << 5 | z << 10
    pixels = np.zeros(masks.shape, 'u1')
    pixels[masks] = 1 + nearest[index]
    return clut, pixels


def deep_sky(fleet,port):
    """A separate, gently moving backdrop fits in the metadata sectors."""
    seed=37+fleet*17+port
    y,x=np.mgrid[:88,:160]
    a=x-82
    b=y-45
    n=turbulence(x,y,21,seed,6)
    mist=turbulence(x+8*n,y-11*n,11,seed+73,5)
    d=b+a*(.32 if fleet!=1 else -.37)+n*14+sin(port*2.2)*11
    haze=sat((n+.75)*.55+.41*mist)*np.exp(-(d/17)**2)
    bright=np.exp(-np.abs(d)*.18)*sat(mist+.36)*.68
    mix=.39*sat(n)+.9*haze+bright
    grain=np.random.default_rng(seed).uniform(-.25,.25,x.shape)
    density=np.minimum(15,np.maximum(1,1.7+mix*9.1+grain)).astype('u1')
    # Protect zero even at the silhouette of the dark rifts.
    edge=((176,110,69),(128,105,200),(61,152,153))[fleet]
    m=np.linspace(0,1,16)[:,None]**1.47
    colors=(1-m)*(4,7,21)+m*edge
    colors+=np.sqrt(m)*(1-m)*np.array(((14,45,59),(21,28,65),(4,52,30))[fleet])
    r,g,b=np.rint(colors/8).astype('u2').T
    lut=0x8000|r|(g<<5)|(b<<10)
    return lut.astype('>u2').tobytes()+((density[:,::2]<<4)|density[:,1::2]).tobytes()


def sequence(fleet, port):
    frames = []
    for pose in range(POSES):
        p = Approach(fleet, port, pose)
        (meridian, court, choir)[fleet](p, port)
        frames.append(p.finish())
    clut, pixels = quantize(frames)
    if len(set(f.tobytes() for f in pixels)) != POSES:
        raise ValueError(f'Fleet {fleet}, port {port} repeats a pose')
    if pixels[:, [0, -1], :].any() or pixels[:, :, [0, -1]].any():
        raise ValueError(f'Fleet {fleet}, port {port} reaches a frame edge')
    record = bytearray(HEAD)
    pack_into('>4sBBBB', record, 0, b'OBJ1', fleet, port, FIX[fleet][port][2], 0)
    record[32:544] = clut.tobytes()
    record[544:7616] = deep_sky(fleet,port)
    record.extend(pixels.tobytes())
    if len(record) != STRIDE:
        raise ValueError('Invalid sector count')
    # The animated proofs use each shot's actual fixed CLUT, including the
    # reserved transparent index displayed here over a neutral dark sky.
    proof = np.stack([clut >> i & 31 for i in (0, 5, 10)], axis=-1)
    proof = ((proof*255 + 15)//31).astype('u1')
    proof[0] = (8, 13, 29)
    movie = []
    for pose in pixels:
        pic = Image.fromarray(pose)
        pic.putpalette(proof.tobytes())
        movie.append(pic)
    movie[0].save(OUT / f'object-{fleet}-{port}.gif', save_all=True, append_images=movie[1:],
                  duration=[90]*(POSES-1)+[400], loop=0, optimize=False)
    return record, movie


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    sheet = Image.new('RGB', (NATIVE*9 + 8, NATIVE*8), (40, 52, 69))
    bank = bytearray()
    for fleet in range(3):
        animated = [Image.new('RGB', (NATIVE*4, NATIVE*2)) for _ in range(POSES)]
        for port in range(8):
            record, movie = sequence(fleet, port)
            bank.extend(record)
            for j, frame in enumerate((0, 8, 15)):
                sheet.paste(movie[frame], (fleet*(3*NATIVE+4)+j*NATIVE, port*NATIVE))
            for i, pic in enumerate(movie):
                animated[i].paste(pic, (port % 4*NATIVE, port // 4*NATIVE))
        animated[0].save(OUT / f'fleet-{fleet}.png', save_all=True, append_images=animated[1:],
                         duration=[90]*(POSES-1)+[400], loop=0)
        print(f'Fleet {fleet}: {8*POSES} views, {8*STRIDE} bytes', flush=True)
    sheet.save(OUT / 'native.png')
    (ROOT / 'assets/solstice-objects.bin').write_bytes(bank)
    print(f'Approach bank: {len(bank)} bytes')


if __name__ == '__main__':
    main()
