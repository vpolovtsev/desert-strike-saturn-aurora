"""Run emulator.ps1 on a private Windows desktop without switching displays.

    python tools/isolated_qa.py -Scenario tools/scenarios/smoke.json -NoAudioCapture

This is a silent run. Other arguments pass through to the existing harness. Its JSON and exit code are
forwarded on completion. Failure to create a separate desktop is fatal.
"""
import ctypes as ct
from ctypes import wintypes as wt
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid


class StartupInfo(ct.Structure):
    _fields_ = [
        ("cb", wt.DWORD), ("lpReserved", wt.LPWSTR), ("lpDesktop", wt.LPWSTR),
        ("lpTitle", wt.LPWSTR), ("dwX", wt.DWORD), ("dwY", wt.DWORD),
        ("dwXSize", wt.DWORD), ("dwYSize", wt.DWORD), ("dwXCountChars", wt.DWORD),
        ("dwYCountChars", wt.DWORD), ("dwFillAttribute", wt.DWORD),
        ("dwFlags", wt.DWORD), ("wShowWindow", wt.WORD), ("cbReserved2", wt.WORD),
        ("lpReserved2", wt.LPVOID), ("hStdInput", wt.HANDLE),
        ("hStdOutput", wt.HANDLE), ("hStdError", wt.HANDLE),
    ]


class ProcessInfo(ct.Structure):
    _fields_ = [
        ("hProcess", wt.HANDLE), ("hThread", wt.HANDLE),
        ("dwProcessId", wt.DWORD), ("dwThreadId", wt.DWORD),
    ]


user = ct.WinDLL("user32", use_last_error=True)
kernel = ct.WinDLL("kernel32", use_last_error=True)
user.CreateDesktopW.argtypes = [wt.LPCWSTR, wt.LPCWSTR, wt.LPVOID, wt.DWORD,
                                wt.DWORD, wt.LPVOID]
user.CreateDesktopW.restype = wt.HANDLE
user.CloseDesktop.argtypes = [wt.HANDLE]
kernel.CreateProcessW.argtypes = [
    wt.LPCWSTR, wt.LPWSTR, wt.LPVOID, wt.LPVOID, wt.BOOL, wt.DWORD,
    wt.LPVOID, wt.LPCWSTR, ct.POINTER(StartupInfo), ct.POINTER(ProcessInfo),
]
kernel.CloseHandle.argtypes = [wt.HANDLE]
kernel.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
kernel.WaitForSingleObject.restype = wt.DWORD
kernel.GetExitCodeProcess.argtypes = [wt.HANDLE, ct.POINTER(wt.DWORD)]


def run(args, stdin, stdout, stderr):
    script = Path(__file__).resolve().with_name("emulator.ps1")
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    if "-noaudiocapture" not in {a.lower() for a in args}:
        args = [*args, "-NoAudioCapture"]
    cmd = ct.create_unicode_buffer(subprocess.list2cmdline([
        str(ps), "-NoLogo", "-NonInteractive", "-NoProfile", "-ExecutionPolicy",
        "Bypass", "-File", str(script), *args,
    ]))
    env = dict(os.environ, SATURN_ISOLATED_QA="1", SDL_AUDIODRIVER="dummy")
    block = ct.create_unicode_buffer("".join(
        f"{key}={env[key]}\0" for key in sorted(env, key=str.upper)
    ))
    handles = [msvcrt.get_osfhandle(f.fileno()) for f in (stdin, stdout, stderr)]
    for handle in handles:
        os.set_handle_inheritable(handle, True)
    name = "SaturnQA-" + uuid.uuid4().hex
    info = StartupInfo(cb=ct.sizeof(StartupInfo), lpDesktop=name,
                       dwFlags=subprocess.STARTF_USESTDHANDLES,
                       hStdInput=handles[0], hStdOutput=handles[1], hStdError=handles[2])
    proc = ProcessInfo()
    # Windows assigns the new desktop to the current window station. Nothing
    # in this process attaches its own threads to it or makes it interactive.
    desktop = user.CreateDesktopW(name, None, None, 0, 0x10000000, None)  # GENERIC_ALL
    if not desktop:
        raise ct.WinError(ct.get_last_error())
    try:
        flags = subprocess.CREATE_NO_WINDOW | 0x400  # CREATE_UNICODE_ENVIRONMENT
        if not kernel.CreateProcessW(str(ps), cmd, None, None, True, flags, block,
                                     None, ct.byref(info), ct.byref(proc)):
            raise ct.WinError(ct.get_last_error())
        kernel.CloseHandle(proc.hThread)
        try:
            code = wt.DWORD()
            if kernel.WaitForSingleObject(proc.hProcess, 0xffffffff) != 0:
                raise ct.WinError(ct.get_last_error())
            if not kernel.GetExitCodeProcess(proc.hProcess, ct.byref(code)):
                raise ct.WinError(ct.get_last_error())
            return code.value
        finally:
            kernel.CloseHandle(proc.hProcess)
    finally:
        user.CloseDesktop(desktop)


def main():
    qa = Path(__file__).resolve().parents[1] / "build/qa"
    qa.mkdir(parents=True, exist_ok=True)
    # File handles also work when the parent is detached from any console.
    with open(os.devnull, "rb") as null, tempfile.TemporaryFile(dir=qa) as out, \
            tempfile.TemporaryFile(dir=qa) as err:
        code = run(sys.argv[1:], null, out, err)
        for src, dst in ((out, sys.stdout.buffer), (err, sys.stderr.buffer)):
            src.seek(0)
            shutil.copyfileobj(src, dst)
        return code


if __name__ == "__main__":
    sys.exit(main())
