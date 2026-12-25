"""What are the python.exe files in WindowsApps, how long do they take to start, and what does Windows do when they hang?"""
import ctypes
import glob
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes

APPS = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WindowsApps")
FILES = [os.path.join(APPS, n) for n in ("python.exe", "python3.exe")]
T0 = time.time()


def say(*a):
    print("%6.1f" % (time.time() - T0), *a, flush=True)


def run(cmd, limit=40):
    """Starts a program in a thread, because the start itself can hang."""
    r = {"t": None, "out": "NO ANSWER"}

    def work():
        t = time.time()
        try:
            p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=limit)
            r["out"], r["code"] = p.stdout.decode("utf-8", "replace").strip(), p.returncode
        except Exception as e:
            r["out"] = repr(e)[:300]
        r["t"] = time.time() - t

    r["thread"] = threading.Thread(target=work, daemon=True)
    r["thread"].start()
    r["thread"].join(limit + 3)
    return r


def alias(path):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.CreateFileW(path, 0, 7, None, 3, 0x02200000, None)
    if h == wintypes.HANDLE(-1).value:
        return "cannot open: %d" % ctypes.get_last_error()
    buf, n = ctypes.create_string_buffer(16384), wintypes.DWORD()
    ok = k.DeviceIoControl(h, 0x900A8, None, 0, buf, len(buf), ctypes.byref(n), None)
    k.CloseHandle(h)
    if not ok:
        return "no reparse data: %d" % ctypes.get_last_error()
    return hex(int.from_bytes(buf.raw[:4], "little")), int.from_bytes(buf.raw[8:12], "little"), buf.raw[12 : n.value].decode("utf-16-le", "replace").split("\0")


def ps(code, limit=60):
    r = run(["powershell", "-NoProfile", "-Command", code], limit)
    print(r["out"][:7000], flush=True)


STATE = (
    "Get-Service AppXSvc,ClipSVC,InstallService,StateRepository,AppReadiness,wuauserv,UsoSvc,BITS,Appinfo,TokenBroker,WaaSMedicSvc,DoSvc -ErrorAction SilentlyContinue | Format-Table Name,Status,StartType -AutoSize | Out-String -Width 120;"
    "Get-Process | Where-Object { $_.StartTime -gt (Get-Date).AddMinutes(-12) } -ErrorAction SilentlyContinue | Sort-Object StartTime | ForEach-Object { '{0:HH:mm:ss} {1} {2}' -f $_.StartTime, $_.Id, $_.ProcessName };"
)
EVENTS = (
    "'Microsoft-Windows-AppXDeploymentServer/Operational','Microsoft-Windows-AppModel-Runtime/Admin','Microsoft-Windows-AppXDeployment/Operational','Microsoft-Windows-Store/Operational','Application','System' | ForEach-Object {"
    " '== ' + $_; Get-WinEvent -FilterHashtable @{LogName=$_; StartTime=(Get-Date).AddMinutes(-9)} -MaxEvents 40 -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { '{0:HH:mm:ss} {1} {2} {3}' -f $_.TimeCreated, $_.Id, $_.LevelDisplayName, (($_.Message -replace '\\s+',' ')[0..230] -join '') } }"
)

say("aliases:", sorted(os.path.basename(p) for p in glob.glob(APPS + "/*.exe")))
say("folders:", sorted(os.path.basename(p) for p in glob.glob(APPS + "/*") if os.path.isdir(p)))
for f in FILES:
    st = os.lstat(f)
    say(f, "size", st.st_size, "tag", hex(st.st_reparse_tag), "attributes", hex(st.st_file_attributes), "realpath", os.path.realpath(f), "\n       data", alias(f))
r = run(["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths", "/s"])
print(r["out"][:1500], flush=True)
ps("Get-AppxPackage *AppInstaller* | Format-List Name,Version,Status,InstallLocation; (Get-CimInstance Win32_OperatingSystem).LastBootUpTime")

ENV = dict(os.environ, HOLD="1")
CMD = "import sys; print('.'.join([str(i) for i in sys.version_info[:3]]))"
end, lap, times, hung = time.time() + float(os.environ.get("SECONDS", "420")), 0, [], None
while time.time() < end and not hung:
    lap += 1
    rs = [None] * 8
    ths = [threading.Thread(target=lambda i=i: rs.__setitem__(i, run([FILES[i % 2], "-c", CMD], 30)), daemon=True) for i in range(8)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    ts = [r["t"] for r in rs]
    hung = [r for r in rs if r["t"] is None]
    times += [t for t in ts if t is not None]
    if lap <= 3 or hung or lap % 20 == 0:
        say("lap", lap, "seconds", ["%.2f" % t if t is not None else "HANGS" for t in ts], "answer", rs[0].get("code"), rs[0]["out"][:160])
    time.sleep(2)
times.sort()
if times:
    say("starts that ended", len(times), "middle %.3f s, slowest %.2f s" % (times[len(times) // 2], times[-1]))
if hung:
    say("######## it hangs")
    ps(STATE)
    ps(EVENTS, 90)
    ps("Get-AppxPackage *AppInstaller* | Format-List Name,Version,Status")
    w = run([os.path.join(APPS, "winget.exe"), "--version"], 20)
    say("winget --version:", w["t"], w["out"][:200])
    t = time.time()
    while time.time() < t + 150:
        alive = sum(r["thread"].is_alive() for r in hung)
        if not alive:
            break
        time.sleep(5)
    say("starts that still hang after another %d s: %d of %d" % (time.time() - t, sum(r["thread"].is_alive() for r in hung), len(hung)))
sys.stdout.flush()
os._exit(1 if hung else 0)
