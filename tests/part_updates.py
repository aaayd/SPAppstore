"""An app gets a new version in its repository: what its developer does with repo-tool.py, and what a unit that has the
app then offers. With SAMPLE_REPO=<folder> it is done with the packages of a copy of that repository."""
import importlib.util
import re
import zipfile

from harness import *

ID, VBF_ID = 0x4F490001, 0x00000081


def run(certs):
    repo, given = os.path.join(WORK, "repo"), os.environ.get("SAMPLE_REPO")
    folder, vbf_folder = os.path.join(WORK, "Hello"), os.path.join(WORK, "Capture")
    tool = lambda *a: subprocess.run(REPO_TOOL + list(a), capture_output=True, text=True)
    if given:
        shutil.copytree(given, repo, ignore=shutil.ignore_patterns(".git"))
        spec = importlib.util.spec_from_file_location("repo_tool", os.path.join(APP, "tools", "repo-tool.py"))
        repo_tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(repo_tool)
        zipfile.ZipFile(os.path.join(repo, "packages", "0x4F490001-1.0.0.zip")).extractall(folder)
        for name, data in repo_tool.vbf_files(open(os.path.join(repo, "packages", "0x00000081-SF.vbf"), "rb").read()).items():
            os.makedirs(os.path.dirname(os.path.join(vbf_folder, name)), exist_ok=True)
            open(os.path.join(vbf_folder, name), "wb").write(data)
    else:
        make_pkg(folder, ID, "Hello Tile", 100)
        make_pkg(vbf_folder, VBF_ID, "Capture", 1)
        tool("init", repo, "--name", "Updates")
        tool("add", repo, folder, "--version", "1.0.0")

    def number(where, n):
        """what a developer does: ApplicationVersion in ManifestFile.ini"""
        path = os.path.join(where, "ManifestFile.ini")
        text, k = re.subn(r"(?m)^(\s*ApplicationVersion\s*=\s*)\d+", r"\g<1>%d" % n, open(path, "rb").read().decode("utf-16"))
        assert k == 1
        open(path, "wb").write(b"\xff\xfe" + text.encode("utf-16-le"))

    def vbf(letters):
        out = os.path.join(WORK, "vbf-" + letters)
        subprocess.check_call([sys.executable, os.path.join(APP, "tools", "deploy-vbf.py"), "pack", vbf_folder, out, "--sw-version", letters], **QUIET)
        return os.path.join(out, os.listdir(out)[0])
    if not given:
        tool("add", repo, vbf("AA"), "--version", "SF", "--ihu", "3.0")
    serve_repo(repo, WEB_PORT, certs)
    root, _ = make_unit("unit", certs)
    svc = start_service(root)
    try:
        state()
        add_repo("https://localhost:%d/spappstore.json" % WEB_PORT)
        api("/api/ihu-any?on=1", post=True)
        find = lambda s, pid: [a for a in s["apps"] if int(a["id"], 16) == pid][0]
        look = lambda pid=ID: find(job("/api/refresh"), pid)
        install = lambda pid=ID: job("/api/install?repo=0&id=0x%08X" % pid)
        check("updates: an app that is not there can be installed", look()["state"] == "available")
        s = install()
        check("updates: installed, there is nothing to do", s["job"]["error"] == "" and find(s, ID)["state"] == "installed" and look()["state"] == "installed", s["job"])
        data = os.path.join(root, "HDD3", "Qt", "0x%08X" % ID, "data")
        os.makedirs(data, exist_ok=True)
        open(os.path.join(data, "settings.txt"), "w").write("mine")

        r = tool("add", repo, folder, "--version", "1.1.0")
        a = look()
        check("updates: only another version text is no update, and `add` says so", "will not be offered this as an update" in r.stdout and
              a["version"] == "1.1.0" and a["state"] == "installed", (r.stdout, a))
        number(folder, 101)
        open(os.path.join(folder, "new.txt"), "w").write("from 1.2.0")
        r = tool("add", repo, folder, "--version", "1.2.0")
        check("updates: `add` with a higher ApplicationVersion, and the repository is good", r.returncode == 0 and "note: the manifest" not in r.stdout and
              tool("check", repo).returncode == 0, r.stdout)
        check("updates: a unit shows it after its next refresh, not before", find(api("/api/state"), ID)["state"] == "installed" and look()["state"] == "update")
        api("/api/repo/switch?index=0&on=0", post=True)
        off = job("/api/refresh")["apps"]
        api("/api/repo/switch?index=0&on=1", post=True)
        check("updates: none while the repository is switched off", off == [] and look()["state"] == "update", off)
        s = install()
        mine = [i for i in s["installed"] if int(i["id"], 16) == ID]
        check("updates: the update goes in, once", s["job"]["error"] == "" and len(mine) == 1 and (mine[0]["version"], mine[0]["versionCode"]) == ("1.2.0", 101) and
              find(s, ID)["state"] == "installed" and os.path.isfile(os.path.join(os.path.dirname(data), "app", "new.txt")), (s["job"], s["installed"]))
        check("updates: the app's data folder is kept", open(os.path.join(data, "settings.txt")).read() == "mine")
        svc.terminate(); svc.wait()
        svc = start_service(root)
        state()
        check("updates: after a restart there is nothing to do", look()["state"] == "installed")
        number(folder, 99)
        tool("add", repo, folder, "--version", "0.9")
        check("updates: a lower ApplicationVersion is not offered", look()["state"] == "installed")

        s = install(VBF_ID)
        check("updates: an app from a VBF", s["job"]["error"] == "" and look(VBF_ID)["state"] == "installed", s["job"])
        number(vbf_folder, 2)
        r = tool("add", repo, vbf("AB"), "--version", "SG")
        a = look(VBF_ID)
        s = install(VBF_ID)
        check("updates: and its new version", a["state"] == "update" and a["version"] == "SG" and s["job"]["error"] == "" and
              find(s, VBF_ID)["state"] == "installed", (r.stdout, r.stderr, a, s["job"]))
    finally:
        svc.terminate(); svc.wait()
