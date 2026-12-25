"""Real pipenv on real Windows: which folder does VS Code's finder see for the new virtualenv?"""
import json, os, subprocess, sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
build, exe, pet = sys.argv[1], sys.argv[2], sys.argv[3]
base = Path("C:/t") / build
envs = base / "envs"
envs.mkdir(parents=True, exist_ok=True)
env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHONUTF8", "PYTHONIOENCODING", "PIPENV"))}
env["WORKON_HOME"] = str(envs)
env["PIPENV_NOSPIN"] = "1"
import locale
print(f"### {build}  Python {sys.version.split()[0]}  default encoding {locale.getencoding()}  utf8_mode {sys.flags.utf8_mode}")


def tail(b, n=2):
    lines = [l for l in b.decode("utf-8", "replace").splitlines() if l.strip()]
    return " | ".join(l.strip()[:170] for l in lines[-n:])


for name in ["plain", "Jürgen", "Łódź", "日本語"]:
    folder = base / name
    folder.mkdir(exist_ok=True)
    (folder / "Pipfile").write_bytes(b"[packages]\n")
    before = set(envs.iterdir())
    r = subprocess.run([exe, "-m", "pipenv", "install"], cwd=folder, env=env, capture_output=True)
    print(f"\n[{name}] pipenv install -> exit code {r.returncode}")
    if r.returncode:
        print("   last lines:", tail(r.stderr, 3))
        r2 = subprocess.run([exe, "-m", "pipenv", "install"], cwd=folder, env=env, capture_output=True)
        print(f"   second try -> exit code {r2.returncode}", "" if not r2.returncode else tail(r2.stderr))
    for venv in set(envs.iterdir()) - before:
        f = venv / ".project"
        data = f.read_bytes() if f.exists() else None
        try:
            ok = data is not None and data.decode("utf-8") == str(folder)
            seen = "the right folder" if ok else f"something else: {data!r}"
        except UnicodeDecodeError as e:
            seen = f"not readable ({e.reason} at {e.start})"
        print("   .project as UTF-8:", seen)
    p = subprocess.run([pet, "find", "--list", "--json", "--kind", "pipenv"], cwd=base.parent, env=env, capture_output=True)
    try:
        found = json.loads(p.stdout.decode("utf-8"))["environments"]
    except Exception as e:
        print("   pet:", p.returncode, repr(e), p.stdout[-300:], p.stderr[-300:]); continue
    mine = [e for e in found if any(str(v).lower() in (e.get("prefix") or e.get("executable") or "").lower() for v in set(envs.iterdir()) - before)]
    print("   VS Code's finder:", [(e.get("kind"), e.get("project")) for e in mine] or "does not list it")
