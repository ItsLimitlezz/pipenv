"""Does the hang come from an update of App Installer, the package with python.exe, python3.exe and winget.exe?"""
import os
import subprocess
import sys
import threading
import time

VARIANT = os.environ["VARIANT"]
T0 = time.time()
APPS = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "WindowsApps")
FILE = os.path.join(APPS, "python3.exe")
LIMIT = 420
CHILD = """import subprocess, sys, time
f, me, end = sys.argv[1], sys.argv[2], time.time() + float(sys.argv[3])
n, bad, slow = 0, 0, 0
while time.time() < end:
    t = time.time()
    open("beat" + me, "w").write(str(t))
    try:
        subprocess.run([f, "--version"], stdin=subprocess.DEVNULL, capture_output=True)
    except OSError as e:
        bad += 1
        if bad < 6:
            print(time.strftime("%H:%M:%S"), "process", me, "start", n, repr(e), flush=True)
        time.sleep(0.1)
    if time.time() - t > 2:
        print(time.strftime("%H:%M:%S"), "process", me, "start", n, "took %.1f s" % (time.time() - t), flush=True)
    n += 1
print(time.strftime("%H:%M:%S"), "process", me, "ends after", n, "starts,", bad, "refused", flush=True)
"""


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def ps(script, limit=60):
    r = ["NO ANSWER in %s s" % limit]

    def work():
        try:
            p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "$ProgressPreference='SilentlyContinue'; " + script], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            r[0] = p.stdout.decode("utf-8", "replace").strip().replace("\r", "")
        except Exception as e:
            r[0] = repr(e)[:300]

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(limit)
    return r[0]


def package():
    return ps("Get-AppxPackage Microsoft.DesktopAppInstaller | ForEach-Object { $_.Version + ' ' + $_.Status }")


EVENTS = r"""foreach ($log in 'Microsoft-Windows-AppXDeploymentServer/Operational','Microsoft-Windows-AppXDeployment/Operational','Microsoft-Windows-Store/Operational','Microsoft-Windows-TWinUI/Operational') {
  "-- $log"
  Get-WinEvent -FilterHashtable @{LogName=$log; StartTime=(Get-Date).AddMinutes(-25)} -ErrorAction SilentlyContinue | Where-Object { $_.Message -match 'DesktopAppInstaller' } | Sort-Object TimeCreated | Select-Object -First 45 | ForEach-Object { $m = ($_.Message -replace '\s+', ' '); '{0:HH:mm:ss.fff} {1} {2}' -f $_.TimeCreated, $_.Id, $m.Substring(0, [Math]::Min(330, $m.Length)) }
}"""
say("Windows", ps("(Get-CimInstance Win32_OperatingSystem | ForEach-Object { $_.Caption + ' ' + $_.Version + ' started ' + $_.LastBootUpTime.ToString('HH:mm:ss') }); (Get-Service InstallService,wuauserv,UsoSvc,AppXSvc,ClipSVC | ForEach-Object { $_.Name + ' ' + $_.Status + ' ' + $_.StartType }) -join ', '"))
say("App Installer", package())
if "noupdate" in VARIANT:
    say("updates off:", ps(r"""reg add HKLM\SOFTWARE\Policies\Microsoft\WindowsStore /v AutoDownload /t REG_DWORD /d 2 /f
Get-ScheduledTask -TaskPath '\Microsoft\Windows\InstallService\' | Disable-ScheduledTask | ForEach-Object { $_.TaskName + ' ' + $_.State }
foreach ($s in 'InstallService','wuauserv','UsoSvc') { Set-Service $s -StartupType Disabled; Stop-Service $s -Force }
(Get-Service InstallService,wuauserv,UsoSvc,AppXSvc | ForEach-Object { $_.Name + ' ' + $_.Status + ' ' + $_.StartType }) -join ', '""", 90))
side = {"quiet": 0, "one": 1}.get(VARIANT, 4)
start = time.time()
children = [subprocess.Popen([sys.executable, "-c", CHILD, FILE, str(i), str(LIMIT)]) for i in range(side)]
stuck, last, forced = [], package() if not side else None, "force" not in VARIANT
while time.time() - start < LIMIT + 5:
    time.sleep(1 if side else 5)
    if not side:
        now = package()
        if now != last:
            say("App Installer changed:", last, "->", now)
            last = now
    if not forced and time.time() - start > 25:
        forced = True
        say("register App Installer again:", ps("Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe; 'done'", 60))
    beats = []
    for i in range(side):
        try:
            beats.append(float(open("beat%d" % i).read()))
        except (OSError, ValueError):
            beats.append(time.time())
    stuck = [i for i, b in enumerate(beats) if time.time() - b > 40 and children[i].poll() is None]
    if stuck:
        # wait until the others are stuck as well or go on
        time.sleep(5)
        say("RESULT", VARIANT, "HANGS", len(stuck), "of", side, "since", [time.strftime("%H:%M:%S", time.localtime(beats[i])) for i in stuck], "after %.0f s" % (min(beats[i] for i in stuck) - start))
        break
    if side and all(c.poll() is not None for c in children):
        break
if not stuck:
    say("RESULT", VARIANT, "no hang in %.0f s" % (time.time() - start))
say("App Installer", package())
say("events\n" + ps(EVENTS, 120))
sys.stdout.flush()
os._exit(0)
