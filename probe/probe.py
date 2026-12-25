"""Runs pipenv's search for Python in several processes and says where it is if it hangs."""
import os
import shutil
import subprocess
import sys
import time

os.makedirs("stacks", exist_ok=True)
CODE = r"""
import faulthandler, sys, time
f = open(sys.argv[1], "w"); faulthandler.dump_traceback_later(40, file=f)
t = time.time()
from pipenv.vendor import pythonfinder
a = time.time()
finder = pythonfinder.Finder(system=False, global_search=True)
b = time.time()
found = finder.find_all_python_versions()
c = time.time()
print("import %.1f  Finder %.1f  search %.1f  found %d" % (a - t, b - a, c - b, len(found)), flush=True)
"""
PS = ["powershell", "-NoProfile", "-Command"]


def sh(cmd, limit=60):
    t = time.time()
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=limit)
        out = (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        out = "NO ANSWER"
    except OSError as e:
        out = repr(e)
    print("$ %s   (%.1f s)" % (" ".join(cmd)[:120], time.time() - t))
    print(out[:6000], flush=True)


sh(["where.exe", "py"])
sh(["where.exe", "python"])
sh(["py", "--list-paths"], 30)
bad = 0
for lap in range(6):
    t0 = time.time()
    names = [f"stacks/{lap}-{i}.txt" for i in range(4)]
    ps = [subprocess.Popen([sys.executable, "-c", CODE, n]) for n in names]
    while time.time() - t0 < 50 and any(p.poll() is None for p in ps):
        time.sleep(0.3)
    hung = [i for i, p in enumerate(ps) if p.poll() is None]
    print("lap %d: %d of 4 hang, %.0f s" % (lap, len(hung), time.time() - t0), flush=True)
    if hung:
        bad = 1
        for i in hung:
            print("---- stack", i, "pid", ps[i].pid)
            print(open(names[i]).read(), flush=True)
        sh(PS + ["Get-CimInstance Win32_Process | Sort-Object CreationDate | ForEach-Object { '{0} {1} {2} {3} {4}' -f $_.ProcessId, $_.ParentProcessId, $_.CreationDate, $_.Name, $_.CommandLine }"], 90)
        sh(["py", "--list-paths"], 30)
        for d in os.environ["PATH"].split(os.pathsep):
            for n in ("python.exe", "python3.exe", "pypy3.exe"):
                f = os.path.join(d, n)
                if os.path.exists(f):
                    sh([f, "-c", "import sys; print(sys.version)"], 20)
        for p in ps:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        break
sys.exit(bad)
