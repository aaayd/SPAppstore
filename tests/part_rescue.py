"""Homebrew_rescue.vbf, for a unit that restarts again and again: its version letters and what is in it."""
import importlib.util

from harness import *

sys.path.insert(0, APP)
import build


def run(certs):
    folder = os.path.join(WORK, "ci")                       # a copy: it writes the version into app.conf
    os.makedirs(os.path.join(folder, "tools"))
    script = shutil.copy(os.path.join(APP, "tools", "ci-version.py"), os.path.join(folder, "tools"))
    shutil.copy(os.path.join(APP, "app.conf"), folder)
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_OUTPUT"}
    spec = importlib.util.spec_from_file_location("ci_version", script)
    ci = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ci)

    def printed(n):
        text = subprocess.check_output([sys.executable, script, str(n)], env=env, text=True)
        return dict(l.split("=") for l in text.split())
    n = max(ci.TWO, ci.BASE_BUILD)
    out = printed(n)
    check("rescue: a build gives letters for Homebrew and for its rescue file", len(out.get("rescue", "")) == 2, out)
    given = [ci.letters(b, r) for b in range(ci.TWO, 240) for r in (0, 1)]
    check("rescue: from build TWO on each takes two, that of the rescue file later than Homebrew's, and the next build's later still",
          given == sorted(set(given)) and [out["letters"], out["rescue"]] == given[2 * (n - ci.TWO):][:2], (out, given[:6]))
    check("rescue: none of them is reserved for another file", not set(given) & set(ci.RESERVED), sorted(set(given) & set(ci.RESERVED)))
    check("rescue: the builds before keep what they had", [ci.letters(b) for b in (1, 6, 7, 28, 30, 31)] == ["BN", "BS", "BU", "DD", "DF", "DG"] and ci.letters(31, 1) == "BT")
    try:
        said = ci.letters(1000, 1)
    except SystemExit as e:
        said = str(e)
    check("rescue: when no letters are left it stops and says so", "used up" in said, said)

    build.OUT = WORK
    build.rescue(out["rescue"])
    unit = os.path.join(WORK, "unit")
    told = subprocess.check_output([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "unpack", os.path.join(WORK, "rescue", "Homebrew_rescue.vbf"), unit], text=True)
    check("rescue: the file has the letters it was built with", re.search(r'^sw_version +"%s"$' % out["rescue"], told, re.M) is not None, told)
    check("rescue: it holds the manifest and nothing else", re.findall(r"^ +\d+  (.+)$", told, re.M) == ["..\\Qt\\0x000000C1\\app\\ManifestFile.ini"], told)
    text = open(os.path.join(unit, STORE_APP, "ManifestFile.ini"), "rb").read().decode("utf-16")
    check("rescue: which names no service", "0x000000C1" in text and "ServiceProcessName" not in text, text[:300])
