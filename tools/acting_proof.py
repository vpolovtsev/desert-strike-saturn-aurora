"""Measure exact native chassis pixels in the three qa_acting movies.

Usage: python tools/acting_proof.py MERIDIAN_RUN COURT_RUN CHOIR_RUN
The report is evidence of matches, not a substitute for inspecting the movies.
"""
from collections import Counter
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image

from formation_proof import FIELD_TOP, FIELD_BOTTOM, horizontal_light
from lantern_layout import PAIRS, RECORDS, turn_bank
from sortie_proof import field_bank

ROOT = Path(__file__).resolve().parents[1]
RACES = ("meridian", "court", "choir")
OUT = ROOT / "build" / "qa" / "lantern"
FIELD = slice(FIELD_TOP, FIELD_BOTTOM)


def native(raw):
    h, w = raw.shape[:2]
    if h < 240 or w < 330:
        raise ValueError(f"movie frame is too small for native sampling: {w}x{h}")
    return raw[::h // 240, ::w // 330][8:232, 5:325]


def rgb555(bgr):
    p = (bgr >> 3).astype(np.uint16)
    return p[:, :, 2] | (p[:, :, 1] << 5) | (p[:, :, 0] << 10)


def anchors(words, mask):
    """Three spatially separate sets of four distinct, locally rare colors."""
    colors, counts = np.unique(words[mask], return_counts=True)
    order = colors[np.argsort(counts)]
    sets = []
    for seed in range(3):
        chosen = []
        for color in np.roll(order, -seed * 3):
            points = np.column_stack(np.nonzero(mask & (words == color)))
            if not len(points):
                continue
            if not chosen:
                # Different first points make the backup sets useful under occlusion.
                targets = ((0, 0), (words.shape[0], words.shape[1]),
                           (0, words.shape[1]))
                target = np.array(targets[seed])
                point = points[np.argmin(((points - target) ** 2).sum(axis=1))]
            else:
                prior = np.array([(a[0], a[1]) for a in chosen])
                distance = ((points[:, None, :] - prior[None, :, :]) ** 2).sum(axis=2)
                point = points[np.argmax(distance.min(axis=1))]
            chosen.append((int(point[0]), int(point[1]), int(color)))
            if len(chosen) == 4:
                break
        if len(chosen) >= 3 and chosen not in sets:
            sets.append(chosen)
    return sets


def fixture_lights(locale):
    """Replicate the ambient and discharge entries in weather.inc:skyInstall.

    qa_acting.py stages free skirmishes with locale == player fleet. A
    single table entry must explain every matching pixel of a body.
    """
    tint = ((8, 5, 2), (3, 6, 8), (3, 8, 5))
    def endpoint(hue, neutral, light):
        return sum((neutral + light*channel//8) << (i*5)
                   for i, channel in enumerate(tint[hue]))
    tables = set()
    for n in range(8):
        tables.add((endpoint(locale, 14, n+2), endpoint(locale, 14, n)))
        if n:
            near, far = endpoint(0, 16, n + n//2), endpoint(0, 16, n//3)
            tables.update(((near, far), (far, near)))
    return sorted(tables)


def make_templates(race, primary, turns, specialists):
    result, probes = [], []
    lights = fixture_lights(race)
    cuts = (ROOT / "assets/field-cuts.bin").read_bytes()
    pair = next(i for i, p in enumerate(PAIRS) if race in p)
    for kind in range(5):
        index = race * 5 + kind
        banks = [("primary", index, primary[index])]
        banks += [(name, 15 + index * 4 + a, turns[index * 4 + a])
                  for a, name in enumerate(("rear", "down", "up", "side"))]
        for bearing, record, (base, poses) in banks:
            at = (pair * RECORDS + record) * 8
            cx, cy, cw, ch = cuts[at:at+4]
            palettes = [("base", base), ("specialist", specialists[index])]
            for label, source in palettes[:]:
                chosen = np.array(source, dtype=np.uint16, copy=True)
                chosen[1] = 9 | (31 << 5) | (26 << 10)
                palettes.append((label + "_pilot", chosen))
            for kit, palette in palettes:
                palette = np.asarray(palette, dtype=np.uint16) & 0x7fff
                for pose, indices in enumerate(poses):
                    crop = indices[cy:cy+ch, cx:cx+cw]
                    for flip in (False, True):
                        image = crop[:, ::-1] if flip else crop
                        yy, xx = np.nonzero(image)
                        if not len(yy):
                            continue
                        # Light spans the full VDP1 cut, including padding.
                        shaded = horizontal_light(palette[image], lights)
                        top, left = int(yy.min()), int(xx.min())
                        image = image[top:yy.max() + 1, left:xx.max() + 1]
                        mask = image != 0
                        words = palette[image]
                        sets = anchors(words, mask)
                        if not sets:
                            continue
                        y, x = np.nonzero(mask)
                        values = shaded[:, y+top, x+left]
                        for group in sets:
                            points = group + [group[-1]] * (4-len(group))
                            ay, ax = np.asarray(points, dtype=int).T[:2]
                            probes.append(np.column_stack((
                                np.full(len(lights), len(result)), np.arange(len(lights)),
                                shaded[:, ay+top, ax+left],
                                np.tile(ay, (len(lights), 1)), np.tile(ax, (len(lights), 1)))))
                        result.append(dict(kind=kind, pose=pose, bearing=bearing,
                                           kit=kit, flip=flip, y=y, x=x, w=image.shape[1],
                                           h=image.shape[0], top=cy+top,
                                           left=(48-cx-cw if flip else cx)+left,
                                           values=values))
    return result, np.vstack(probes).astype(np.int32), lights


def origins(field, probes):
    """Find exact four-anchor hits for a single fixture light per template.

    Reject probes with absent colors first, then join to the field by the
    first anchor's RGB555 value. Bound temporary memory on flat scenes.
    """
    height, width = field.shape
    counts = np.bincount(field.ravel(), minlength=32768)
    present = probes[np.all(counts[probes[:, 2:6]] > 0, axis=1)]
    if not len(present):
        return set()
    sorted_pixels = np.argsort(field.ravel())
    starts = counts.cumsum() - counts
    sizes = counts[present[:, 2]]
    ends = sizes.cumsum()
    found = set()
    first = 0
    while first < len(present):
        offset = ends[first] - sizes[first]
        stop = max(first+1, np.searchsorted(ends, offset + 250000, side='right'))
        rows = np.arange(first, stop)
        ids = np.repeat(rows, sizes[rows])
        positions = np.arange(len(ids)) + offset - ends[ids] + sizes[ids]
        flat = sorted_pixels[starts[present[ids, 2]] + positions]
        y, x = divmod(flat, width)
        y -= present[ids, 6]
        x -= present[ids, 10]
        for j in range(1, 4):
            py, px = y + present[ids, 6+j], x + present[ids, 10+j]
            valid = (y >= 0) & (x >= 0) & (py < height) & (px < width)
            ok = np.flatnonzero(valid)
            hits = ok[field[py[ok], px[ok]] == present[ids[ok], 2+j]]
            ids, y, x = ids[hits], y[hits], x[hits]
            if not len(ids):
                break
        found.update(zip(present[ids, 0], present[ids, 1], y, x))
        first = stop
    return found


def observe(field, templates):
    patterns, probes, lights = templates
    matches = []
    height, width = field.shape
    for candidate, light, iy, ix in sorted(origins(field, probes)):
        t = patterns[candidate]
        y, x = int(iy), int(ix)
        h, w = t["h"], t["w"]
        values = t["values"][light]
        support = len(values)
        if support < 32 or y+h > height or x+w > width:
            continue
        same = int(np.count_nonzero(field[y + t["y"], x + t["x"]] == values))
        fraction = same / support
        if fraction > (0.95 if support < 100 else 0.85) and same >= 32:
            matches.append((fraction, same, y, x, h, w, dict(t, light=lights[light])))

    # Competing templates for the same sprite must not award indistinguishable poses.
    matches.sort(key=lambda m: (m[0], m[1]), reverse=True)
    accepted = []
    while matches:
        best = matches.pop(0)
        _, _, y, x, h, w, t = best
        rivals, remaining = [], []
        for other in matches:
            _, _, oy, ox, _, _, ot = other
            # Compare poses at the same world foot. Overlapping bounding
            # rectangles alone are not evidence of an ambiguous pose.
            if (ot["kind"] == t["kind"] and abs((ox - ot["left"]) - (x - t["left"])) <= 2
                    and abs((oy - ot["top"]) - (y - t["top"])) <= 2):
                rivals.append(other)
            else:
                remaining.append(other)
        matches = remaining
        if any(r[0] == best[0] and (r[6]["pose"], r[6]["bearing"]) !=
               (t["pose"], t["bearing"]) for r in rivals):
            continue
        accepted.append(best)
    return accepted


def main(runs):
    primary = field_bank((ROOT / "assets/wing-frames.bin").read_bytes(), 15)
    turns = turn_bank(primary)
    specialists = np.frombuffer((ROOT / "assets/specialist-cluts.bin").read_bytes(),
                                dtype=">u2").reshape(15, 16)
    report = {"method": "native RGB555 exact matches under one horizontal fixture light per body",
              "sampling": "every second presentation from the restore input window",
              "races": {}}
    reels=[]
    for race, runarg in enumerate(runs):
        run = Path(runarg).resolve()
        movie = cv2.VideoCapture(str(run / "display.mov"))
        if not movie.isOpened():
            raise ValueError(f"cannot open {run / 'display.mov'}")
        total = int(movie.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = movie.get(cv2.CAP_PROP_FPS)
        if total <= 0 or fps <= 0:
            raise ValueError(f"{run}: movie has no usable frame count or frame rate")
        start = max(0, int(19.0*fps))
        movie.set(cv2.CAP_PROP_POS_FRAMES, start)
        templates = make_templates(race, primary, turns, specialists)
        counts = [Counter() for _ in range(5)]
        bearings = [Counter() for _ in range(5)]
        examples = [dict() for _ in range(5)]
        sampled, frames, action = 0, [], []
        previous = None
        for n in range(start, total):
            ok, raw = movie.read()
            if not ok:
                raise ValueError(f"{run}: movie ended at frame {n}, expected {total}")
            if (n - start) % 2:
                continue
            frame = native(raw)
            field = frame[FIELD]
            words = rgb555(field)
            if previous is None or not np.array_equal(previous, words):
                found = observe(words, templates)
                previous = words
            sampled += 1
            frames.append(np.ascontiguousarray(field[:,:,::-1]))
            action.append(sum((1 if 1 <= m[6]['pose'] <= 10 else
                               3 if m[6]['pose'] >= 11 else 0) for m in found))
            for fraction, same, y, x, h, w, t in found:
                kind, pose = t["kind"], t["pose"]
                counts[kind][pose] += 1
                bearings[kind][t["bearing"]] += 1
                examples[kind].setdefault(str(pose), {
                    "frame": n, "seconds": round(n / fps, 3),
                    "field_xy": [x, y], "bearing": t["bearing"], "kit": t["kit"],
                    "flip": t["flip"], "light_endpoints": t["light"], "matched_pixels": same,
                    "fraction": round(fraction, 4)})
        movie.release()
        # Choose a real rolling 1.6s take with the most visible acting;
        # consecutive sampled frames only, no interpolation or spliced poses.
        length=48
        if len(frames)<length or not any(action): raise ValueError(f'{run}: no usable take')
        take=int(np.argmax(np.convolve(action,np.ones(length),mode='valid')))
        reels.append(frames[take:take+length])
        chassis = []
        for kind in range(5):
            poses = sorted(counts[kind])
            chassis.append({"kind": kind, "poses": poses, "bearings": dict(bearings[kind]),
                            "counts": {str(p): counts[kind][p] for p in poses},
                            "examples": examples[kind]})
        visible_chassis = [kind for kind in range(5) if counts[kind]]
        all_poses=set().union(*counts)
        report["races"][RACES[race]] = {
            "run": str(run), "movie_frames": total, "fps": fps,
            "sample_start": start, "sampled_frames": sampled, "chassis": chassis,
            "visible_chassis": visible_chassis,
            "gait_observed": any(p in all_poses for p in range(1, 11)),
            "attack_observed": any(p in all_poses for p in (11, 12)) and any(p in all_poses for p in (13, 14, 15)),
            "reel_start_frame": start+take*2}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "acting-motion.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    strips=[Image.fromarray(np.concatenate(row,axis=1)) for row in zip(*reels)]
    strips[0].save(OUT/'lantern-combat.webp',save_all=True,append_images=strips[1:],
                   duration=round(2000/fps),loop=0,lossless=True)
    for name,r in report['races'].items():
        print(name, [c['poses'] for c in r['chassis']])
        if len(r['visible_chassis'])!=5 or not r['gait_observed'] or not r['attack_observed']:
            raise ValueError(name+': incomplete on-field model or action coverage')


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: python tools/acting_proof.py MERIDIAN_RUN COURT_RUN CHOIR_RUN")
    main(sys.argv[1:])
