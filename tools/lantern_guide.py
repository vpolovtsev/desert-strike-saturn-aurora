"""Build the portable Lantern player guide from the actual game banks and QA captures.

Requires the release runs and measurements documented in handoff.md. The optional
Aurora comparison is read from build/qa/aurora/captures/tour-final, or --before.
"""
import argparse
import base64
import json
from pathlib import Path
import re
import struct

import numpy as np

from cel_codec import decode
from field_proof import records
from lantern_layout import turn_bank
from lantern_proof import archive, run
from neutral_proof import source as neutral_machines
from sortie_proof import field_bank, unpack4

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
OUT = ROOT / "build"
QA = OUT / "qa" / "lantern"
THEATERS = ("mesa", "vault", "fen")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def binary(data):
    return base64.b64encode(data).decode("ascii")


def picture(path):
    return "data:image/" + path.suffix[1:] + ";base64," + binary(path.read_bytes())


def packed(planes):
    planes = np.asarray(planes, dtype=np.uint8)
    return binary(((planes[..., ::2] << 4) | planes[..., 1::2]).tobytes())


def fleet():
    code = (ROOT / "battle.c").read_text(encoding="utf-8")
    roster = re.findall(r'\{"([^"]+)",\s*"([^"]+)",\s*([\d, ]+)\}', code)
    def table(symbol):
        return code.split(symbol, 1)[1].split("=", 1)[1].split(";", 1)[0]
    kits = re.findall(r'"([^"]+)"', table("kitName["))
    notes = re.findall(r'"([^"]+)"', table("kitInfo["))
    delta = np.array([int(v) for v in re.findall(r"-?\d+", table("kitStats["))]).reshape(15, 6)
    if not len(roster) == len(kits) == len(notes) == 15:
        raise ValueError("Unexpected roster or kit definition")
    bodies = field_bank((ASSETS / "wing-frames.bin").read_bytes(), 15)
    turns = turn_bank(bodies)
    ink = np.frombuffer((ASSETS / "specialist-cluts.bin").read_bytes(), ">u2").reshape(15, 16)
    models = (ASSETS / "studio-views.bin").read_bytes()
    addresses = [*struct.unpack_from(">60I", models), len(models)]
    views = [binary(decode(models[a:b], 3840))
             for a, b in zip(addresses, addresses[1:])]
    data = []
    for i, (unit, text, stats) in enumerate(roster):
        stock = np.array([int(v) for v in stats.split(",")])
        pal, walk = bodies[i]
        data.append(dict(name=[unit, kits[i]], note=[text, notes[i]],
                         stats=[stock.tolist(), (stock + delta[i]).tolist()],
                         ink=[pal.tolist(), ink[i].tolist()],
                         studio=views[4*i:4*i+4],
                         frames=[packed(walk)] + [packed(reel) for _, reel in turns[4*i:4*i+4]]))
    return data


def add_ace_patterns(units, flight):
    """Use the earned palette actually observed in each campaign armory."""
    campaign = (ROOT / "campaign.c").read_text(encoding="utf-8")
    names = re.findall(r'"([^"]+)"', campaign.split("aceName[3]",1)[1].split(";",1)[0])
    report = read(flight / "flight-proof.json")
    if len(names) != 3 or report["pilot_journal"]["sorties"] != [3, 3, 3]:
        raise ValueError("Missing earned expedition ranks")
    armories = report["final_armories"]
    if [a["race"] for a in armories] != [0, 1, 2]:
        raise ValueError("Incomplete return to the campaign armories")
    for race, armory in enumerate(armories):
        unit = units[5*race]
        if armory["stock_clut_words"] != unit["ink"][0]:
            raise ValueError("Expedition capture and current chassis palette differ")
        unit["name"].append(names[race])
        unit["note"].append("Campaign reward · +2 hull and +1 shot")
        cost, hull, shot, reach, cycle, pace = unit["stats"][0]
        unit["stats"].append([cost, hull+2, shot+1, reach, cycle, pace])
        unit["ink"].append(armory["elite_clut_words"])


def buildings():
    motion = (ASSETS / "fort-motion.bin").read_bytes()
    result = []
    for i, rec in enumerate(records(ASSETS / "field-forts.lz", [4064]*9)):
        offset, x, y, w, h = struct.unpack_from(">IBBBB", motion, 8*i)
        still = unpack4(rec[32:1376], 56, 48)
        poses = np.repeat(still[None], 32, axis=0)
        poses[:, y:y+h, x:x+w] = unpack4(motion[offset:offset+16*w*h], w, 32*h).reshape(32, h, w)
        if not np.array_equal(still, poses[0]) or len({p.tobytes() for p in poses}) != 32:
            raise ValueError(f"Invalid fort clip {i}")
        result.append(dict(w=56, h=48, ink=[list(struct.unpack_from(">16H", rec))],
                           frames=packed(poses), ruin=binary(rec[-1344:])))
    for palette, poses in neutral_machines():
        result.append(dict(w=poses.shape[2], h=poses.shape[1], ink=palette.tolist(), frames=packed(poses)))
    return result


def results(folder):
    rows = read(QA / "tournaments" / folder / "results.json")["runs"]
    out = {}
    for mode in ("paired", "storm-paired", "as-played", "storm"):
        sets = [rows[mode], rows[mode+"-alternate"]]
        key = "first_fleet_wins" if mode.endswith("paired") else "scripted_wins"
        out[mode] = dict(games=sum(r["matches"] for r in sets),
                         longest=max(r["waves"][1] for r in sets),
                         wins=[sum(col) for col in zip(*(r[key] for r in sets))],
                         close=sum(r["contact"]["overlaps"] for r in sets),
                         bodies=sum(r["contact"]["bodies"] for r in sets))
    return out


def clip(label):
    """Reel from a controlled qa_acting --effects encounter, slowed for readability."""
    from io import BytesIO
    import cv2
    from PIL import Image
    from acting_proof import native, rgb555

    path = run("played-" + label)
    video = cv2.VideoCapture(str(path / "display.mov"))
    if not video.isOpened():
        raise ValueError(f"Missing controlled effects take for {label}")
    start = int(20 * video.get(cv2.CAP_PROP_FPS))
    video.set(cv2.CAP_PROP_POS_FRAMES, start)
    arcs = np.frombuffer((ASSETS / "charge.bin").read_bytes(), ">u2", count=16) & 0x7fff
    inks = np.frombuffer((ASSETS / "ordnance.bin").read_bytes(), ">u2",
                         count=48).reshape(3,16) & 0x7fff
    tape, center = [], None
    while True:
        ok, raw = video.read()
        if not ok:
            break
        shot = native(raw).copy()
        tape.append(shot)
        if center is None:
            histogram = np.bincount(rgb555(shot[33:156,118:268]).ravel(), minlength=32768)
            a, _, c = histogram[inks]
            mark = {"meridian": a[11]+a[12]+a[13] > 130,
                    "court": histogram[arcs[9]] > 40 and histogram[arcs[3]] > 40,
                    "choir": c[13]+c[9]+c[10]+c[15] > 90}
            if mark[label]:
                center = len(tape)-1
        if center is not None and len(tape) > center + 35:
            break
    video.release()
    if center is None or center < 16:
        raise ValueError(f"No complete {label} take")
    images = [Image.fromarray(bgr[:, :, ::-1]) for bgr in tape[center-16:center+34]]
    if len(images) != 50:
        raise ValueError("Truncated take")
    buf = BytesIO()
    images[0].save(buf, "WEBP", save_all=True, append_images=images[1:],
                   duration=67, loop=0, lossless=True)
    film = "data:image/webp;base64," + binary(buf.getvalue())
    buf = BytesIO()
    images[17].save(buf, "PNG")
    return dict(movie=film, still="data:image/png;base64,"+binary(buf.getvalue()),
                frame=start+center+1, source=path.name)


def interface():
    """Read the emblem halves and VDP1 plot symbols directly from the game."""
    def table(file, symbol):
        text = (ROOT / file).read_text(encoding="utf-8")
        return text.split(symbol, 1)[1].split("=", 1)[1].split(";", 1)[0]

    seals = [int(v) for v in re.findall(r"\d+", table("console.c", "badge[3][17]"))]
    masks = [format(int(v, 16), "08x") for v in re.findall(
        r"0x[0-9a-fA-F]+|0", table("tactical_map.inc", "masks[KINDS][8]"))]
    if len(seals) != 51 or len(masks) != 40 or set("".join(masks)) - set("0123"):
        raise ValueError("Unexpected map symbols or emblems")
    return dict(seals=[seals[i:i+17] for i in range(0,51,17)],
                glyphs=[masks[i:i+8] for i in range(0,40,8)])


def main(before):
    tour = run("release-tour")
    shots = {key: picture(tour / (key+".png")) for key in
             (stage+"-"+point for stage in THEATERS for point in ("home","mid","enemy"))}
    old = {key: picture(before / (key+".png")) for key in shots} if before.is_dir() else {}
    for label, names in [("map", ["map", "post"]), ("crowd", ["02-dense-engagement", "03-burst"]),
                         ("win", ["settings", "wing", "result"]), ("story", ["chart", "map"]),
                         ("menu", ["armory", "works", "command", "expedition"])]:
        path = run("release-" + label)
        for name in names:
            shots[label+"-"+name] = picture(path / (name+".png"))
    units = fleet()
    flight = run("release-flight")
    add_ace_patterns(units, flight)
    for i in range(3):
        shots[f"ace-{i}"] = picture(flight / f"r{i}-ace.png")
    data = dict(fleet=units, buildings=buildings(), shots=shots, old=old,
                balance=[results("9488f67"), results("lantern")],
                clips=[clip(name) for name in ("meridian", "court", "choir")],
                hash=archive()["sha256"], **interface())
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    doc = template.replace("__LANTERN__", json.dumps(data, separators=(",", ":")))
    target = OUT / "Lantern-Field-Guide.html"
    target.write_text(doc, encoding="utf-8")
    print(target, target.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, default=OUT / "qa/aurora/captures/tour-final")
    main(parser.parse_args().before)
