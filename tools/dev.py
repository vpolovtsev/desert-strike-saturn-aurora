"""Manifest-driven Windows Saturn QA; full logs stay outside model context."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import wave


class GateError(RuntimeError):
    pass


def number(value):
    return int(value, 0) if isinstance(value, str) else int(value)


def require(condition, message):
    if not condition:
        raise GateError(message)


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class Project:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        self.config = json.loads((self.root / "saturn-dev.json").read_text(encoding="utf-8"))
        self.kit = (self.root / self.config["kit"]).resolve()
        self.qa = self.root / "build" / "qa"
        self.qa.mkdir(parents=True, exist_ok=True)
        self.logs = []

    def path(self, value):
        return (self.root / value).resolve()

    def run(self, args, label, cwd=None):
        log = self.qa / (datetime.now().strftime("%Y%m%d-%H%M%S-%f-") + label + ".log")
        self.logs.append(str(log))
        with log.open("w", encoding="utf-8") as output:
            output.write(subprocess.list2cmdline([str(arg) for arg in args]) + "\n")
            output.flush()
            result = subprocess.run(args, cwd=cwd or self.root, stdout=output,
                                    stderr=subprocess.STDOUT, timeout=300, check=False)
        require(result.returncode == 0,
                f"{label} exit {result.returncode}; log: {log}\n" +
                "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-18:]))
        return log

    def vcvars(self):
        vswhere = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft Visual Studio/Installer/vswhere.exe"
        require(vswhere.is_file(), f"Missing Visual Studio discovery: {vswhere}")
        result = subprocess.run([str(vswhere), "-latest", "-products", "*", "-requires",
                                 "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                                capture_output=True, text=True, timeout=20, check=False)
        require(result.returncode == 0 and result.stdout.strip(), "Missing MSVC x64/x86 build tools")
        path = Path(result.stdout.strip()) / "VC/Auxiliary/Build/vcvars64.bat"
        require(path.is_file(), f"Missing MSVC environment script: {path}")
        return path

    def doctor(self):
        paths = [self.kit / "SH_COFF/sh-coff/bin/sh-coff-gcc.exe",
                 self.kit / "SH_COFF/sh-coff/bin/sh-coff-objcopy.exe",
                 self.kit / "TOOLS/mkisofs.exe", self.kit / "SGL_302j/INC/SGL.H",
                 self.kit / "COMMON/nosgl.linker"]
        paths += [self.kit / "SGL_302j/LIB_COFF" / name for name in
                  ("SEGA_SYS.A", "LIBCD.A", "LIBSGL.A", "LIBSND.A", "LIBMEM.A")]
        paths += [self.path(name) for name in self.config["native_sources"]]
        missing = [str(path) for path in paths if not path.is_file()]
        require(not missing, "Missing dependencies:\n" + "\n".join(missing))
        require(shutil.which("powershell.exe"), "Missing Windows PowerShell on PATH")
        return {"kit": str(self.kit), "vcvars": str(self.vcvars()), "dependencies": len(paths)}

    def test(self):
        setup = self.vcvars()
        sources = [str(self.path(source)) for source in self.config["native_sources"]]
        for source in sources:
            require(Path(source).is_file(), f"Missing native test source: {source}")
        executable = self.qa / "match-test.exe"
        batch = self.qa / "native-test.cmd"
        compile_args = ["cl", "/nologo", "/O2", "/std:c11", "/UNDEBUG", *sources, "/Fe:match-test.exe"]
        typography = self.qa / "type-test.exe"
        stream = self.qa / "stream-test.exe"
        stream_args = ["cl", "/nologo", "/O2", "/std:c11", "/UNDEBUG",
                       str(self.root / "tests" / "stream.c"), str(self.root / "campaign.c"),
                       "/Fe:stream-test.exe"]
        type_args = ["cl", "/nologo", "/O2", "/std:c11", "/UNDEBUG",
                     "/I" + str(self.root / "tests"), str(self.root / "tests" / "typography.c"),
                     "/Fe:type-test.exe"]
        batch.write_text("@echo off\ncall \"" + str(setup) + "\" >nul\nif not %errorlevel%==0 exit /b 1\n" +
                         subprocess.list2cmdline(compile_args) + "\nif not %errorlevel%==0 exit /b 1\n" +
                         '"' + str(executable) + '"\nif not %errorlevel%==0 exit /b 1\n' +
                         subprocess.list2cmdline(stream_args) + "\nif not %errorlevel%==0 exit /b 1\n" +
                         '"' + str(stream) + '"\nif not %errorlevel%==0 exit /b 1\n' +
                         subprocess.list2cmdline(type_args) + "\nif not %errorlevel%==0 exit /b 1\n" +
                         '"' + str(typography) + '"\nexit /b %errorlevel%\n', encoding="utf-8")
        log = self.run(["cmd.exe", "/d", "/c", str(batch)], "native-test", cwd=self.qa)
        return {"executable": str(executable), "stream": str(stream), "typography": str(typography), "asserts_enabled": True,
                "result": log.read_text(encoding="utf-8", errors="replace").splitlines()[-6:]}

    def check(self):
        from lantern_layout import SLOTS, check_layout
        from solstice_layout import check_solstice

        cfg = self.config
        artifacts = {name: self.path(value) for name, value in cfg["artifacts"].items()}
        for name, path in artifacts.items():
            require(path.is_file() and path.stat().st_size > 0, f"Missing/empty {name}: {path}; run build")
        for name, size in cfg["assets"].items():
            path = self.path(name)
            require(path.is_file() and path.stat().st_size == size,
                    f"Packed size mismatch: {path}; expected {size} bytes")
        ranges = sorted((number(item["start"]), number(item["start"]) + number(item["size"]), item["name"])
                        for item in cfg["vdp1_ranges"])
        previous_end = 0
        for start, end, name in ranges:
            require(0 <= start < end <= number(cfg["vdp1_limit"]), f"VDP1 out of bounds: {name}")
            require(start >= previous_end, f"VDP1 overlap: {name}")
            require(start % 8 == 0, f"VDP1 texture start must be 8-byte aligned: {name}")
            previous_end = end
        text = artifacts["map"].read_text(encoding="utf-8", errors="replace")
        ends = {int(value, 16) for value in re.findall(r"(0x[0-9a-fA-F]+)\s+__bend\b", text)}
        require(len(ends) == 1, "Cannot identify unique __bend in actual linker map")
        end = ends.pop()
        limit = number(cfg["work_area_limit"])
        require(end < limit, f"Linked program overlaps SGL work RAM: __bend={end:#x}, WORK_AREA={limit:#x}")
        # The linker does not allocate SGL's working buffers. Read the
        # actual big-endian pointer constants at their linked addresses.
        program = artifacts["program"].read_bytes()
        def address(symbol):
            found = re.findall(rf"^\s*(0x[0-9a-fA-F]+)\s+{symbol}\b", text, re.M)
            require(len(found) == 1, f"Cannot locate unique {symbol} in map")
            return int(found[0], 16)
        start = address("___Start")
        def constant(symbol, size=4):
            offset = address(symbol) - start
            require(0 <= offset <= len(program)-size, f"{symbol} outside 0.bin")
            return int.from_bytes(program[offset:offset+size], "big")
        commands = constant("MaxPolygons", 2)
        command_base, dma = constant("CommandBuf"), constant("TransList")
        command_end = command_base + commands*32
        require(limit == constant("SortList") < command_base < command_end <= dma < 0x06100000,
                f"Invalid SGL layout: commands [{command_base:#x},{command_end:#x}), DMA={dma:#x}")
        require((commands + 6) * 32 <= 0x10000, "SGL table would exceed reserved VDP1 space")
        require(set(SLOTS) <= {(lo, hi) for lo, hi, _ in ranges},
                "Chassis VDP1 slots differ from the manifest")
        cuts = self.path("assets/field-cuts.bin").read_bytes()
        offset = address("fieldCuts") - start
        require(offset >= 0 and program[offset:offset+len(cuts)] == cuts,
                "Linked fieldCuts differs from the current directory; rebuild the Saturn program")
        for symbol, filename in (("solsticeDecks", "solstice-decks.bin"),
                                 ("solsticePilots", "solstice-pilots.bin"),
                                 ("solsticeType", "solstice-type.bin"),
                                 ("sortieMaps", "solstice-routes.bin"),
                                 ("solsticeSpace", "solstice-space.bin")):
            offset = address(symbol) - start
            source = self.path("assets/" + filename).read_bytes()
            require(offset >= 0 and offset % 4 == 0 and program[offset:offset+len(source)] == source,
                    f"Misaligned or stale {symbol} in linked 0.bin")
        banks = check_layout(cuts, self.path("assets/bearings.bin").read_bytes())
        image = artifacts["iso"].read_bytes()
        require(program in image, "ISO does not contain linked 0.bin")
        for name in ("fort-motion.bin", "neutral-motion.bin", "bearings.bin"):
            require((self.root / "assets" / name).read_bytes() in image, f"ISO missing motion bank: {name}")
        cue = artifacts["cue"]
        cue_text = cue.read_text(encoding="ascii")
        entries = re.findall(r'^\s*FILE\s+"([^"]+)"\s+(BINARY|WAVE)\s*$', cue_text, re.MULTILINE)
        expected = [(artifacts["iso"].name, "BINARY")] + [(track + ".wav", "WAVE") for track in cfg["tracks"]]
        require(entries == expected, "CUE file order/types differ from manifest (ISO followed by numbered WAVs)")
        tracks = re.findall(r"^\s*TRACK\s+(\d+)\s+(\S+)\s*$", cue_text, re.MULTILINE)
        require([(int(n), mode) for n, mode in tracks] == [(1, "MODE1/2048")] +
                [(n, "AUDIO") for n in range(2, 2 + len(cfg["tracks"]))], "CUE track numbers/modes invalid")
        require(len(re.findall(r"^\s*INDEX\s+01\s+00:00:00\s*$", cue_text, re.MULTILINE)) == len(entries),
                "CUE requires one start index for each file")
        with artifacts["iso"].open("rb") as stream:
            require(stream.read(16) == b"SEGA SEGASATURN ", "ISO lacks Saturn boot signature")
        require(artifacts["iso"].stat().st_size % 2048 == 0, "ISO size is not a whole data sector")
        for name, kind in entries:
            path = cue.parent / name
            require(path.is_file(), f"Missing deployed CUE file: {path}")
            if kind == "WAVE":
                source = self.path("assets/music/" + name)
                require(source.is_file() and file_hash(source) == file_hash(path), f"Stale/missing deployed audio: {name}")
                with wave.open(str(path), "rb") as wav:
                    require(wav.getnchannels() == 2 and wav.getsampwidth() == 2 and wav.getframerate() == 44100
                            and wav.getcomptype() == "NONE" and wav.getnframes() > 0 and wav.getnframes() % 588 == 0,
                            f"Invalid Red Book WAV: {name}")
                    frames = wav.getnframes()
                    require(len(wav.readframes(frames)) == frames * 4, f"Truncated WAV: {name}")
        return {"packed_assets": len(cfg["assets"]), "audio_tracks": len(cfg["tracks"]),
                "chassis_banks": banks, "solstice": check_solstice(self.root, image),
                "sgl_commands": commands, "command_end": hex(command_end),
                "dma_base": hex(dma), "dma_headroom_bytes": dma-command_end,
                "vdp1_ranges": len(ranges), "program_end": hex(end), "work_area": hex(limit),
                "ram_headroom_bytes": limit - end, "cue": str(cue)}

    def build(self):
        self.run(self.config["build_command"], "saturn-build")
        return self.check()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("doctor", "test", "build", "check"))
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    start = time.monotonic()
    project = None
    report = {"command": args.command, "status": "failed", "hardware_verified": False,
              "timestamp": datetime.now(timezone.utc).isoformat()}
    try:
        project = Project(args.project)
        report["details"] = getattr(project, args.command)()
        report["status"] = "passed"
    except (OSError, ValueError, KeyError, GateError, subprocess.SubprocessError, wave.Error) as exc:
        report["error"] = str(exc)
    report["elapsed_seconds"] = round(time.monotonic() - start, 3)
    if project:
        report["logs"] = project.logs
        destination = project.qa / (args.command + ".json")
        report["report"] = str(destination)
        destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{args.command}: {report['status']} ({report['elapsed_seconds']}s)")
        print(json.dumps(report.get("details", {}), ensure_ascii=True))
        if report.get("error"):
            print(report["error"])
        if report.get("report"):
            print("report: " + report["report"])
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
