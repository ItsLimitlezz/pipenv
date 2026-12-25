"""The smallest recipe for the hang, on several versions of Windows, and what the hanging start waits for."""
import glob
import os
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

VARIANT = os.environ["VARIANT"]
T0 = time.time()
APPS = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WindowsApps")
SIDE, FILES = {
    "both": (4, ["python.exe", "python3.exe"]),
    "two": (2, ["python.exe", "python3.exe"]),
    "same": (4, ["python3.exe", "python3.exe"]),
    "winget": (4, ["winget.exe", "winget.exe"]),
}[VARIANT]
CODE = """import subprocess, sys
for f in sys.argv[1:]:
    subprocess.run([f, "--version"], capture_output=True)
"""


def say(*a):
    print("%6.1f" % (time.time() - T0), *a, flush=True)


def run(cmd, limit=60, show=6000):
    r = ["NO ANSWER"]

    def work():
        try:
            p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=limit)
            r[0] = p.stdout.decode("utf-8", "replace").strip()
        except Exception as e:
            r[0] = repr(e)[:300]

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(limit + 5)
    return r[0][-show:]


files = [os.path.join(APPS, f) for f in FILES]
say("files", [(f, os.path.lexists(p)) for f, p in zip(FILES, files)])
say("first start", run([files[0], "--version"], 30, 200))
n, end, stuck = 0, time.time() + 300, []
while time.time() < end and not stuck:
    n += 1
    t = time.time()
    ps = [subprocess.Popen([sys.executable, "-c", CODE, *files]) for _ in range(SIDE)]
    while time.time() - t < 45 and any(p.poll() is None for p in ps):
        time.sleep(0.02)
    stuck = [p.pid for p in ps if p.poll() is None]
say("RESULT", VARIANT, "rounds", n, ("HANGS %d of %d" % (len(stuck), SIDE)) if stuck else "no hang")
if stuck:
    os.environ["_NT_SYMBOL_PATH"] = r"srv*C:\symbols*https://msdl.microsoft.com/download/symbols"
    kits = r"C:\Program Files (x86)\Windows Kits\10\Debuggers\x64"
    say("debuggers", [os.path.basename(f) for f in glob.glob(kits + r"\*.exe")][:40])
    cdb, kd = os.path.join(kits, "cdb.exe"), os.path.join(kits, "kd.exe")
    if os.path.exists(cdb):
        say("== the waiting process", stuck[0])
        print(run([cdb, "-pv", "-p", str(stuck[0]), "-c", "~*kn 60; q"], 240, 9000), flush=True)
    try:
        urllib.request.urlretrieve("https://download.sysinternals.com/files/Procdump.zip", "procdump.zip")
        zipfile.ZipFile("procdump.zip").extractall("pd")
        say("procdump", run([r"pd\procdump64.exe", "-accepteula", "-mk", str(stuck[0]), "hang.dmp"], 90, 1500))
        dumps = glob.glob("*.dmp")
        say("dumps", [(d, os.path.getsize(d)) for d in dumps])
        for d in dumps:
            if "ernel" in d and os.path.exists(kd):
                say("== inside Windows", d)
                print(run([kd, "-z", d, "-c", "!process -1 1f; ~*k; q"], 300, 12000), flush=True)
    except Exception as e:
        say("no dump", repr(e)[:300])
sys.stdout.flush()
os._exit(0)
