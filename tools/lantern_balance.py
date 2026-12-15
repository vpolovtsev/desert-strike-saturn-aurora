"""Build and run full-match measurements with the project's native compiler.

python tools/lantern_balance.py
python tools/lantern_balance.py --aurora    # also measure the fork point

This exercises equal purchases and scripted players against real procurement.
No manual orders are issued. There is no random seed or human win-rate estimate.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess

from dev import Project, require


ROOT = Path(__file__).resolve().parents[1]
PROJECT = Project(ROOT)
OUTPUT = PROJECT.qa / "lantern" / "tournaments"
AURORA = "9488f67"
MODES = {"paired": 162, "as-played": 18, "storm-paired": 162, "storm": 81}
PAIRS = ((0, 1), (0, 2), (1, 2))


def compile_study(dest, prior):
    dest.mkdir(parents=True, exist_ok=True)
    # The fork uses the same Match ABI and tactics. Only compile the
    # known local fork point for the optional side-by-side benchmark.
    if prior:
        for name in ("tactics.c", "tactics.h", "garrison_pads.inc"):
            require((ROOT / name).read_bytes().replace(b"\r\n", b"\n") ==
                    subprocess.check_output(["git", "show", AURORA + ":" + name], cwd=ROOT).replace(b"\r\n", b"\n"),
                    f"Old {name} differs; use the historical source tree for this comparison")
        (dest / "aurora.c").write_bytes(subprocess.check_output(
            ["git", "show", AURORA + ":battle.c"], cwd=ROOT))
    source = dest / "aurora.c" if prior else ROOT / "battle.c"
    cmd = ["cl", "/nologo", "/O2", "/DQA_SPACING", "/I" + str(ROOT),
           str(ROOT / "tools/qa_balance.c"), str(source), str(ROOT / "tactics.c"), "/Fe:study.exe"]
    (dest / "compile.cmd").write_text('@echo off\ncall "' + str(PROJECT.vcvars()) +
        '" >nul || exit /b 1\n' + subprocess.list2cmdline(cmd) + '\nexit /b %errorlevel%\n')
    PROJECT.run(["cmd.exe", "/d", "/c", "compile.cmd"], "balance", cwd=dest)
    return hashlib.sha256(source.read_bytes()).hexdigest()


def study(dest, mode, alternate):
    samples = 18 if alternate else 7
    path = dest / (mode + ("-alternate" if alternate else "") + ".csv")
    with path.open("wb") as stream:
        result = subprocess.run([str(dest / "study.exe"), mode, "--alternate" if alternate else "7"],
                                stdout=stream, stderr=subprocess.PIPE, check=True, timeout=180)
    approach, stacked, engaged, overlap = map(int, result.stderr.split())
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    require(len(rows) == MODES[mode] * samples, f"{path}: incomplete matrix")
    keys, waves, wins, pairs = set(), [], [0, 0, 0], [0, 0, 0]
    for row in rows:
        key = tuple(row[k] for k in ("race0", "race1", "terrain", "doctrine0", "doctrine1", "sample"))
        require(key not in keys, f"{path}: duplicate {key}")
        keys.add(key)
        require(row["result"] in ("side0_win", "side1_win"), f"{path}: {row['result']} {key}")
        ticks = list(map(int, row["wave_ticks"].split("|")))
        require(len(ticks) == int(row["waves"]) and sum(ticks) == int(row["total_ticks"]),
                f"{path}: bad duration {key}")
        waves.append(len(ticks))
        races = int(row["race0"]), int(row["race1"])
        winner = int(row["result"] == "side1_win")
        if not winner:
            wins[races[0]] += 1
        if mode.endswith("paired"):
            pair = tuple(sorted(races))
            pairs[PAIRS.index(pair)] += races[winner] == pair[0]
    report = {"matches": len(rows), "waves": [min(waves), max(waves)],
              "march": {"bodies": approach, "overlaps": stacked},
              "contact": {"bodies": engaged, "overlaps": overlap},
              "scripted_wins": wins, "csv": path.name}
    if mode.endswith("paired"):
        report["first_fleet_wins"] = pairs
    print(dest.name, path.stem, len(rows), pairs if mode.endswith("paired") else wins,
          f"contact {100 * overlap / engaged:.2f}%", flush=True)
    return report


def measure(prior):
    dest = OUTPUT / (AURORA if prior else "lantern")
    digest = compile_study(dest, prior)
    report = {"battle_sha256": digest, "pair_order": PAIRS, "runs": {}}
    for alternate in (False, True):
        for mode in MODES:
            name = mode + ("-alternate" if alternate else "")
            report["runs"][name] = study(dest, mode, alternate)
    report["matches"] = sum(run["matches"] for run in report["runs"].values())
    (dest / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(dest, report["matches"], "completed matches")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--aurora", action="store_true", help="also compile the known earlier battle.c")
    options = args.parse_args()
    measure(False)
    if options.aurora:
        measure(True)
