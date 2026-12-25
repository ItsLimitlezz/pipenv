"""pipenv's search for Python in several processes, each start written down; if one hangs: which file, and what does Windows do?"""
import os
import subprocess
import sys
import threading
import time

T0 = time.time()
os.makedirs("stacks", exist_ok=True)
CODE = r"""
import faulthandler, subprocess, sys, time
log = open(sys.argv[1], "w", buffering=1, encoding="utf-8"); T = time.time()
faulthandler.dump_traceback_later(40, file=log)
real = subprocess.Popen.__init__
def init(self, args, *a, **k):
    t = time.time(); log.write("%.2f start %s\n" % (t - T, args if isinstance(args, str) else args[0]))
    try:
        real(self, args, *a, **k)
    finally:
        log.write("%.2f   started after %.2f\n" % (time.time() - T, time.time() - t))
subprocess.Popen.__init__ = init
from pipenv.vendor import pythonfinder
found = pythonfinder.Finder(system=False, global_search=True).find_all_python_versions()
print("search %.1f found %d" % (time.time() - T, len(found)), flush=True)
"""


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


def ps(title, code, limit=60):
    say("----", title)
    print(run(["powershell", "-NoProfile", "-Command", code], limit)["out"][:9000], flush=True)


STATE = "Get-Service AppXSvc,ClipSVC,InstallService,StateRepository,AppReadiness,wuauserv,UsoSvc,BITS,Appinfo,TokenBroker,WaaSMedicSvc,DoSvc,CryptSvc,BrokerInfrastructure,SystemEventsBroker -ErrorAction SilentlyContinue | ForEach-Object { $_.Name + ' ' + $_.Status + ' ' + $_.StartType }"
PROCS = "Get-CimInstance Win32_Process | Where-Object { $_.CreationDate -gt (Get-Date).AddMinutes(-9) } | Sort-Object CreationDate | ForEach-Object { '{0:HH:mm:ss} {1} {2} {3} {4}' -f $_.CreationDate, $_.ProcessId, $_.ParentProcessId, $_.Name, ([string]$_.CommandLine).Substring(0, [Math]::Min(150, ([string]$_.CommandLine).Length)) }"
EVENTS = "'Microsoft-Windows-AppXDeploymentServer/Operational','Microsoft-Windows-AppModel-Runtime/Admin','Microsoft-Windows-AppXDeployment/Operational','Microsoft-Windows-Store/Operational','Microsoft-Windows-WindowsUpdateClient/Operational','Application','System' | ForEach-Object { '== ' + $_; Get-WinEvent -FilterHashtable @{LogName=$_; StartTime=(Get-Date).AddMinutes(-7)} -MaxEvents 60 -ErrorAction SilentlyContinue | Sort-Object TimeCreated | ForEach-Object { $m = ($_.Message -replace '\\s+',' '); '{0:HH:mm:ss} {1} {2}' -f $_.TimeCreated, $_.Id, $m.Substring(0, [Math]::Min(200, $m.Length)) } }"

ps("system", "Get-Date; (Get-CimInstance Win32_OperatingSystem).LastBootUpTime; Get-AppxPackage *AppInstaller* | Format-List Name,Version,Status")
print("PATH", os.environ["PATH"].replace(os.pathsep, "\n     "), flush=True)
end, lap = time.time() + 300, 0
hung = []
while time.time() < end and not hung:
    lap += 1
    names = [f"stacks/{lap}-{i}.txt" for i in range(4)]
    t0 = time.time()
    procs = [subprocess.Popen([sys.executable, "-c", CODE, n], stdout=subprocess.PIPE, text=True) for n in names]
    while time.time() - t0 < 50 and any(p.poll() is None for p in procs):
        time.sleep(0.2)
    hung = [i for i, p in enumerate(procs) if p.poll() is None]
    if lap <= 2 or hung or lap % 20 == 0:
        say("lap", lap, "%.1f s," % (time.time() - t0), len(hung), "of 4 hang", [p.stdout.read().strip() for p in procs if p.poll() is not None][:1])
    if lap == 1:
        print(open(names[0], encoding="utf-8").read(), flush=True)
if hung:
    say("######## it hangs")
    for i in hung:
        print("---- process", i, "pid", procs[i].pid, "\n" + open(names[i], encoding="utf-8").read()[-2500:], flush=True)
    ps("services", STATE)
    ps("processes", PROCS, 90)
    ps("events", EVENTS, 120)
    ps("App Installer", "Get-AppxPackage *AppInstaller* | Format-List Name,Version,Status")
    apps = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WindowsApps")
    for f in [os.path.join(apps, n) for n in ("python.exe", "python3.exe", "winget.exe", "wt.exe")] + [r"C:\Windows\System32\where.exe", r"C:\Windows\py.exe"]:
        r = run([f, "--version"], 15)
        say("start", f, "->", "HANGS" if r["t"] is None else "%.2f s %s" % (r["t"], r["out"][:80]))
    t = time.time()
    while time.time() - t < 100 and any(procs[i].poll() is None for i in hung):
        time.sleep(2)
    say("still hanging after another %d s: %d of %d" % (time.time() - t, sum(procs[i].poll() is None for i in hung), len(hung)))
sys.stdout.flush()
os._exit(1 if hung else 0)
