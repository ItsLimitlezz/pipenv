"""fixed: the search with the fix. single: without it, one process at a time. bare: only the two files, no pipenv."""
import os
import statistics
import subprocess
import sys
import threading
import time

MODE = os.environ["MODE"]
T0 = time.time()
os.makedirs("stacks", exist_ok=True)
SEARCH = r"""
import subprocess, sys, time
log = open(sys.argv[1], "w", buffering=1, encoding="utf-8"); T = time.time()
real = subprocess.Popen.__init__
def init(self, args, *a, **k):
    log.write("%.2f start %s\n" % (time.time() - T, args if isinstance(args, str) else args[0]))
    real(self, args, *a, **k)
    log.write("%.2f   started\n" % (time.time() - T))
subprocess.Popen.__init__ = init
from pipenv.vendor import pythonfinder
from pipenv.vendor.pythonfinder.utils import version_utils
if sys.argv[2] == "old":
    version_utils.is_store_placeholder = lambda path: False
found = pythonfinder.Finder(system=False, global_search=True).find_all_python_versions()
print("%.2f s, found %s" % (time.time() - T, [str(p.version) for p in found]), flush=True)
"""
BARE = r"""
import os, subprocess, sys
log = open(sys.argv[1], "w", buffering=1)
apps = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WindowsApps")
for name in ("python.exe", "python3.exe"):
    log.write("start %s\n" % name)
    p = subprocess.Popen([os.path.join(apps, name), "-c", ""], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p.communicate()
    log.write("  ended\n")
"""


def say(*a):
    print("%6.1f" % (time.time() - T0), *a, flush=True)


def answer(cmd, limit=15):
    r = []

    def work():
        t = time.time()
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        r.append("%.2f s, code %s, %s" % (time.time() - t, p.returncode, p.stdout.decode("utf-8", "replace").strip()[:70]))

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(limit)
    return r[0] if r else "NO ANSWER"


def rounds(code, args, side_by_side, seconds):
    """Starts the code again and again; returns the round and the last lines of each process that never ends."""
    n, times, end = 0, [], time.time() + seconds
    while time.time() < end:
        n += 1
        logs = [f"stacks/{n}-{i}.txt" for i in range(side_by_side)]
        t = time.time()
        ps = [subprocess.Popen([sys.executable, "-c", code, l, *args], stdout=subprocess.PIPE, text=True) for l in logs]
        while time.time() - t < 45 and any(p.poll() is None for p in ps):
            time.sleep(0.05)
        times.append(time.time() - t)
        left = [open(l, encoding="utf-8").read().strip().splitlines()[-1] for l, p in zip(logs, ps) if p.poll() is None]
        if n <= 2 or left:
            say("round", n, "%.1f s" % times[-1], [p.stdout.read().strip() for p in ps if p.poll() is not None][:1])
        if left:
            return n, times, left
    return n, times, []


apps = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WindowsApps")
for folder, _, files in os.walk(apps):
    say("files", folder.replace(apps, "WindowsApps"), sorted(files))
if MODE == "fixed":
    from pipenv.vendor.pythonfinder.utils.path_utils import is_store_placeholder

    for f in ("python.exe", "python3.exe", "winget.exe", r"Microsoft.DesktopAppInstaller_8wekyb3d8bbwe\python.exe", "missing.exe"):
        say("is_store_placeholder", f, is_store_placeholder(os.path.join(apps, f)))
    say("is_store_placeholder", sys.executable, is_store_placeholder(sys.executable))
    n, times, left = rounds(SEARCH, ["new"], 4, 540)
elif MODE == "single":
    n, times, left = rounds(SEARCH, ["old"], 1, 480)
else:
    n, times, left = rounds(BARE, [], 4, 300)
say("RESULT", MODE, "rounds", n, "median %.2f s" % statistics.median(times), "HANGS at " + repr(left) if left else "no hang")
if MODE == "fixed":
    new, old = [], []
    for i in range(15):
        for which, to in (("new", new), ("old", old)):
            p = subprocess.Popen([sys.executable, "-c", SEARCH, "stacks/x.txt", which], stdout=subprocess.PIPE, text=True)
            try:
                to.append(float(p.communicate(timeout=60)[0].split(" s,")[0]))
            except subprocess.TimeoutExpired:
                say("a single search hangs", which, open("stacks/x.txt", encoding="utf-8").read().splitlines()[-1])
                os._exit(1)
    say("RESULT one search: with the fix %.2f s, without %.2f s (medians of %d)" % (statistics.median(new), statistics.median(old), len(new)))
for f in ("python.exe", "python3.exe", "winget.exe"):
    say("start", f, "->", answer([os.path.join(apps, f), "--version"]))
sys.stdout.flush()
os._exit(1 if left else 0)
