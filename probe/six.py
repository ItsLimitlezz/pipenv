"""Do virtualenv and findpython hang at the files of the Microsoft Store, and how much time do these cost?"""
import os
import statistics
import subprocess
import sys
import threading
import time

TOOL = os.environ["VARIANT"]
T0 = time.time()
APPS = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WindowsApps")
WITHOUT = dict(os.environ, PATH=os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if "WindowsApps" not in p))
CMD = {
    "virtualenv": [sys.executable, "-m", "virtualenv", "-p", "3.7", "nothing"],
    "findpython": [sys.executable, "-m", "findpython", "--all"],
}[TOOL]
# the same, but writes down where it is after 40 s
WATCHED = [sys.executable, "-c", "import faulthandler, runpy, sys; faulthandler.dump_traceback_later(40, file=open(sys.argv[1], 'w')); sys.argv = sys.argv[2:]; runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)"]


def say(*a):
    print("%6.1f" % (time.time() - T0), *a, flush=True)


def once(env=None):
    t = time.time()
    p = subprocess.run(CMD, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return time.time() - t, p.returncode, p.stdout.decode("utf-8", "replace").strip()


say("PATH has WindowsApps:", APPS.lower() in os.environ["PATH"].lower())
r = once()
say("alone %.2f s, code %s" % r[:2], r[2][-700:])
withit, without = [], []
for _ in range(8):
    withit.append(once()[0])
    without.append(once(WITHOUT)[0])
say("RESULT %s alone: %.2f s, without WindowsApps on the PATH %.2f s (medians of 8)" % (TOOL, statistics.median(withit), statistics.median(without)))
n, end, stuck, times = 0, time.time() + 420, [], []
while time.time() < end and not stuck:
    n += 1
    t = time.time()
    logs = [f"w-{n}-{i}.txt" for i in range(4)]
    ps = [subprocess.Popen([*WATCHED, l, *CMD[2:]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for l in logs]
    while time.time() - t < 60 and any(p.poll() is None for p in ps):
        time.sleep(0.05)
    times.append(time.time() - t)
    stuck = [l for p, l in zip(ps, logs) if p.poll() is None]
say("RESULT", TOOL, "four at once: rounds", n, "median %.2f s" % statistics.median(times), ("HANGS %d of 4" % len(stuck)) if stuck else "no hang")
for l in stuck[:2]:
    print(open(l, encoding="utf-8", errors="replace").read()[:3500], flush=True)
sys.stdout.flush()
os._exit(0)
