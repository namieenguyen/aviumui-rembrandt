"""Compile one K60E resource overlay per worker and lock Avium/Lineage dependencies."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

PORT = Path(__file__).resolve().parents[1] / "port"
DEVICE = {p.get("path"): p for p in ET.parse(PORT / "rembrandt.xml").findall("project")}
OVERLAYS = [
    "FrameworksResOverlay", "NfcOverlayRembrandt", "SettingsProviderOverlay",
    "SettingsProviderOverlayRembandt", "SettingsResOverlay", "SystemUIOverlay",
    "WifiResOverlay", "WifiResOverlayRembrandt", "CarrierConfigOverlayMT6895",
    "FrameworksResOverlayMT6895", "SettingsOverlayMT6895", "SystemUIOverlayMT6895",
    "TetheringResOverlayMT6895", "WifiResOverlayMT6895", "LineageDialerMT6895",
    "LineageSettingsOverlayMT6895", "LineageSystemUIOverlayMT6895", "PowerOffAlarmOverlayMT6895",
]
OWNERS = {"avium": "AviumUI", "lineage": "LineageOS"}


def projects(manifest):
    defaults = {r.get("name"): r.get("revision") for r in ET.parse(manifest / "default.xml").findall("remote")}
    result = {}
    for name in OWNERS:
        for p in ET.parse(manifest / "snippets" / (name + ".xml")).findall("project"):
            remote = p.get("remote")
            if remote not in OWNERS:
                continue
            ref = p.get("revision", defaults[remote]).removeprefix("refs/heads/")
            url = f"https://github.com/{OWNERS[remote]}/{p.get('name')}.git"
            result[p.get("path")] = (p.get("name"), url, ref)
    return result


def resolve(url, branch):
    for retry in range(3):
        try:
            output = subprocess.check_output(
                ["git", "ls-remote", "--exit-code", "--heads", url, "refs/heads/" + branch],
                text=True, timeout=45)
            return output.split()[0]
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            if retry == 2:
                print(f"::warning::Could not resolve {url} {branch}: {exc}", flush=True)
                return None
            time.sleep(2 ** retry)


def worker(index, manifest, output):
    output.mkdir(exist_ok=True, parents=True)
    pins = {path: resolve(url, branch) for path, (_, url, branch)
            in sorted(projects(manifest).items())[index::len(OVERLAYS)]}
    (output / f"pins-{index}.json").write_text(json.dumps(pins, indent=2))
    print(f"Resolved {sum(bool(pin) for pin in pins.values())}/{len(pins)} source revisions")
    name = OVERLAYS[index]
    path = "device/xiaomi/" + ("rubens" if index < 8 else "mt6895-common")
    p = DEVICE[path]
    src = Path("device-tree")
    check = subprocess.check_call
    check(["git", "init", "-q", src])
    check(["git", "-C", src, "fetch", "-q", "--depth=1",
           "https://github.com/" + p.get("name") + ".git", p.get("revision")])
    check(["git", "-C", src, "checkout", "-q", "--detach", "FETCH_HEAD"])
    patch = "rubens" if index < 8 else "mt6895"
    check(["git", "-C", src, "apply", PORT / "patches" / (patch + ".patch")])
    folder = src / ("overlay-lineage" if index >= 14 else "overlay") / name
    module = re.search(r'name:\s*"([^"]+)"', (folder / "Android.bp").read_text())[1]
    makefile = src / ("device.mk" if index < 8 else "mt6895.mk")
    if not re.search(r"\b" + re.escape(module) + r"\b", makefile.read_text()):
        raise SystemExit(f"Overlay {module} absent from {makefile}")
    import os
    sdk = Path(os.environ["ANDROID_HOME"])
    def latest(paths):
        return max(paths, key=lambda p: tuple(map(int, re.findall(r"\d+", p.parent.name))))
    aapt = latest((sdk / "build-tools").glob("*/aapt2"))
    jar = latest((sdk / "platforms").glob("android-*/android.jar"))
    check([aapt, "compile", "--dir", folder / "res", "-o", "resources.zip"])
    apk = output / (module + ".apk")
    check([aapt, "link", "-I", jar, "--manifest", folder / "AndroidManifest.xml",
           "--auto-add-overlay", "--no-resource-deduping", "--no-resource-removal",
           "-o", apk, "resources.zip"])
    check([aapt, "dump", "badging", apk])
    print(f"Built {module} for resource validation only. Soong rebuilds and signs the ROM copy.")


def combine(manifest, inputs, destination):
    expected = projects(manifest)
    pins = {}
    for index in range(len(OVERLAYS)):
        file = inputs / f"pins-{index}.json"
        if file.exists():
            pins.update(json.loads(file.read_text()))
    doc = ET.Element("manifest")
    for path, (name, _, branch) in sorted(expected.items()):
        revision = pins.get(path)
        if not revision or not re.fullmatch("[0-9a-f]{40}", revision):
            print(f"::warning::Using original manifest for {path} ({branch})")
            continue
        ET.SubElement(doc, "extend-project", name=name, path=path, revision=revision,
                      upstream="refs/heads/" + branch)
    ET.indent(doc)
    ET.ElementTree(doc).write(destination, encoding="utf-8", xml_declaration=True)
    print(f"Pinned {len(doc)} of {len(expected)} projects from parallel jobs")


if __name__ == "__main__":
    if sys.argv[1] == "combine":
        combine(*map(Path, sys.argv[2:]))
    else:
        worker(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
