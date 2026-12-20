#!/usr/bin/env python3
"""Build a signed Kiwi Repo snapshot from the stable AppShelf GitHub release."""
import argparse
import base64
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from xml.etree import ElementTree

SOURCE = "derlocke-ng/appshelf"
TARGET = "derlocke-ng/kiwi-repo"
BASE = "https://derlocke-ng.github.io/kiwi-repo/"
KEY = "D10A8FCFB02CF1E398875EEF9EB5F0257DF9A799"
APP = "io.github.derlocke_ng.AppShelf"
REF = f"app/{APP}/x86_64/stable"
TEMPLATE = Path(__file__).resolve().parent / "site/index.html"


def run(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def version(value):
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value), "Expected a stable X.Y.Z version")
    return tuple(map(int, value.split(".")))


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def release_info(tag=None):
    fields = "tagName,isDraft,isPrerelease,assets"
    data = json.loads(run("gh", "release", "view", *([tag] if tag else []),
                          "--repo", SOURCE, "--json", fields))
    require(not data["isDraft"] and not data["isPrerelease"], "Refusing an unpublished or preview build")
    ver = data["tagName"].removeprefix("v")
    require(data["tagName"] == "v" + ver and (not tag or tag == data["tagName"]), "Unexpected tag")
    version(ver)
    name = f"appshelf-{ver}-x86_64.flatpak"
    assets = {a["name"]: a for a in data["assets"] if a["state"] == "uploaded"}
    for asset in (name, name + ".sha256"):
        require(asset in assets and re.fullmatch("sha256:[0-9a-f]{64}", assets[asset].get("digest") or ""),
                f"Missing asset or GitHub digest for {asset}")
    return ver, name, {a: assets[a]["digest"][7:] for a in (name, name + ".sha256")}


def check_assets(folder, name, digests):
    for asset, expected in digests.items():
        require(sha256(folder / asset) == expected, f"GitHub digest mismatch for {asset}")
    checksum = (folder / (name + ".sha256")).read_text().split()
    require(checksum == [digests[name], name], "Invalid SHA-256 checksum file")


def check_bundle(repo, ver):
    def ostree(*args):
        return run("ostree", f"--repo={repo}", *args)

    require(ostree("refs") == REF, "Unexpected Flatpak application, architecture or branch")
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    cfg.read_string(ostree("cat", REF, "/metadata"))
    sections = {"Application", "Context", "Session Bus Policy", "Build",
                f"Extension {APP}.Locale", f"Extension {APP}.Debug"}
    require(not cfg.defaults() and set(cfg.sections()) <= sections, "Review new metadata sections")
    require(dict(cfg["Application"]) == {"name": APP, "command": "appshelf",
            "runtime": "org.gnome.Platform/x86_64/50", "sdk": "org.gnome.Sdk/x86_64/50"},
            "Review changed application or runtime")
    context = {k: set(v.rstrip(";").split(";")) for k, v in cfg["Context"].items()}
    require(context == {"shared": {"ipc", "network"}, "sockets": {"x11", "fallback-x11", "wayland"},
                        "devices": {"dri"}, "filesystems": {"host"}}
            and dict(cfg["Session Bus Policy"]) == {"org.freedesktop.Flatpak": "talk"},
            "Review changed permissions before signing")
    meta = ElementTree.fromstring(ostree("cat", REF, f"/files/share/metainfo/{APP}.metainfo.xml"))
    release = meta.find("releases/release")
    require(meta.findtext("id") == APP and release is not None and release.get("type") == "stable"
            and release.get("version") == ver, "AppStream release does not match the tag")
    require(f"VERSION = '{ver}'" in ostree("cat", REF, "/files/bin/appshelf").splitlines(),
            "Launcher version does not match the tag")
    return ostree("rev-parse", REF)


def sign_and_render(root, bundle, ver, digest):
    keydir = Path(os.environ["KIWI_KEY_HOME"]).resolve(strict=True)
    require(keydir.is_dir() and keydir.stat().st_uid == os.getuid() and not keydir.stat().st_mode & 0o077,
            "The dedicated signing directory must be private")
    require(not keydir.is_relative_to(root) and not root.is_relative_to(keydir), "Separate key and site paths")
    gpg = ["gpg", "--no-options", "--batch", "--homedir", str(keydir)]
    fingerprints = [line.split(":")[9] for line in run(*gpg, "--with-colons", "--list-secret-keys", KEY).splitlines()
                    if line.startswith("fpr:")]
    require(fingerprints and fingerprints[0] == KEY, "Incorrect signing key")
    pub = subprocess.check_output([*gpg, "--export", KEY])
    require(pub, "Could not export public key")
    repo = root / "repo"
    run("ostree", f"--repo={repo}", "init", "--mode=archive")
    run("flatpak", "build-import-bundle", "--no-update-summary", repo, bundle)
    commit = check_bundle(repo, ver)
    signing = [f"--gpg-homedir={keydir}", f"--gpg-sign={KEY}"]
    run("flatpak", "build-sign", *signing, "--arch=x86_64", repo, APP, "stable")
    run("flatpak", "build-update-repo", *signing, "--title=Kiwi Repo", "--default-branch=stable",
        "--homepage=" + BASE, "--generate-static-deltas", repo)
    require((repo / "summary.sig").is_file(), "Missing signed summary")
    (repo / ".lock").unlink(missing_ok=True)
    (root / ".nojekyll").touch()
    (root / "kiwi.gpg").write_bytes(pub)
    common = f"Url={BASE}repo/\nGPGKey={base64.b64encode(pub).decode()}\n"
    (root / "kiwi.flatpakrepo").write_text(
        f"[Flatpak Repo]\nTitle=Kiwi Repo\nHomepage={BASE}\nDefaultBranch=stable\n"
        "Comment=Signed stable Flatpak releases from derlocke-ng\n" + common)
    (root / "appshelf.flatpakref").write_text(
        f"[Flatpak Ref]\nName={APP}\nTitle=AppShelf\nIsRuntime=false\nBranch=stable\n"
        "SuggestRemoteName=kiwi\nRuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo\n" + common)
    html = TEMPLATE.read_text().replace("@VERSION@", ver).replace("@FINGERPRINT@", KEY)
    (root / "index.html").write_text(html)
    info = {"app": APP, "version": ver, "commit": commit, "sha256": digest, "fingerprint": KEY}
    (root / "version.json").write_text(json.dumps(info, indent=2) + "\n")
    print(f"Signed {REF} version {ver}, commit {commit}")


def newer(info, ver, digest):
    require(info["app"] == APP and info["fingerprint"] == KEY, "Unexpected channel or key")
    old, new = version(info["version"]), version(ver)
    require(new >= old, "Refusing to downgrade the repository")
    require(new != old or info["sha256"] == digest, "Published release changed under the same tag")
    return new > old


def push_site(root, ver, previous):
    # Publish only generated files. Never execute code from the Pages branch.
    require(not any(p.is_symlink() for p in root.rglob("*")), "Unexpected symlink in the generated site")
    git = ["git", "-c", "credential.https://github.com.helper=!gh auth git-credential"]
    url = f"https://github.com/{TARGET}.git"
    run(*git, "init", "-q", "-b", "gh-pages", cwd=root)
    if previous:
        run(*git, "fetch", "--no-tags", "--depth=1", url, "refs/heads/gh-pages", cwd=root)
        require(run(*git, "rev-parse", "FETCH_HEAD", cwd=root) == previous, "Pages changed during build")
        run(*git, "update-ref", "refs/heads/gh-pages", previous, cwd=root)
    run(*git, "add", "--force", "--", ".nojekyll", "index.html", "version.json", "kiwi.gpg",
        "kiwi.flatpakrepo", "appshelf.flatpakref", "repo", cwd=root)
    run(*git, "-c", "user.name=Kiwi Repo", "-c", "user.email=derlocke-ng@users.noreply.github.com",
        "commit", "-q", "-m", f"Publish AppShelf {ver}", cwd=root)
    run(*git, "push", "--no-follow-tags", url, "HEAD:refs/heads/gh-pages", cwd=root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--stage", type=Path, help="Build and sign a local snapshot without publishing")
    modes.add_argument("--publish", action="store_true", help="Publish the latest stable release if newer")
    modes.add_argument("--bootstrap", action="store_true", help="Create the initial gh-pages branch")
    parser.add_argument("--tag", help="Select an older release for local testing only")
    opt = parser.parse_args()
    if opt.tag:
        require(opt.stage and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", opt.tag), "--tag requires --stage")
    ver, name, digests = release_info(opt.tag)
    previous = None
    if opt.publish:
        previous = run("gh", "api", f"repos/{TARGET}/commits/gh-pages", "--jq", ".sha")
        data = run("gh", "api", "-H", "Accept: application/vnd.github.raw+json",
                   f"repos/{TARGET}/contents/version.json?ref={previous}")
        if not newer(json.loads(data), ver, digests[name]):
            print(f"Kiwi Repo already serves AppShelf {ver}.")
            return
    with tempfile.TemporaryDirectory(prefix="kiwi-repo-") as work:
        work = Path(work)
        run("gh", "release", "download", "v" + ver, "--repo", SOURCE, "--dir", work,
            "--pattern", name, "--pattern", name + ".sha256")
        check_assets(work, name, digests)
        root = opt.stage.resolve() if opt.stage else work / "public"
        root.mkdir()
        sign_and_render(root, work / name, ver, digests[name])
        if not opt.stage:
            push_site(root, ver, previous)


if __name__ == "__main__":
    main()
