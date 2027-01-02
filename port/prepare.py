"""Apply the K60E port to a synced tree, or test it against upstream files only."""
import argparse
import base64
import concurrent.futures
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
PROJECTS = {p.get("path"): p for p in ET.parse(HERE / "rembrandt.xml").findall("project")}
PATCHES = [
    ("device/xiaomi/rubens", "rubens"),
    ("device/xiaomi/mt6895-common", "mt6895"),
    ("vendor/xiaomi/mt6895-common", "vendor"),
    ("vendor/xiaomi/mt6895-common", "formatter"),
    ("vendor/xiaomi/mt6895-common", "beanpod"),
    ("hardware/xiaomi", "fingerprint"),
    ("hardware/mediatek", "telephony"),
    ("vendor/mediatek/ims", "ims"),
    ("external/zstd", "zstd"),
    ("packages/apps/GameSpace", "gamespace"),
    ("packages/apps/MoonWidget", "moonwidget"),
]
FILES = {
    "device/xiaomi/rubens": "AndroidProducts.mk lineage_rembrandt.mk device.mk BoardConfig.mk rembrandt/BoardConfig.mk modules/rembrandt/modules.load.vendor_boot modules/rembrandt/modules.load.recovery",
    "device/xiaomi/mt6895-common": "BoardConfigCommon.mk mt6895.mk init/fstab.mt6895 camera-provider/Android.bp",
    "vendor/xiaomi/rubens": "rubens-vendor.mk BoardConfigVendor.mk",
    "vendor/xiaomi/mt6895-common": "mt6895-common-vendor.mk BoardConfigVendor.mk Android.bp proprietary/vendor/lib64/libudf.so",
    "vendor/mediatek/ims": "ims.mk ims-vendor.mk Android.bp proprietary/system_ext/lib64/libsink-mtk.so proprietary/system_ext/lib64/libmtk_vt_service.so",
    "hardware/mediatek": "frameworks/mediatek-frameworks.mk frameworks/telephony-common/Android.bp wlan/wifi_hal/Android.bp wlan/Android.bp vintf/mediatek_framework_compatibility_matrix.xml",
    "hardware/xiaomi": "vintf/xiaomi_framework_compatibility_matrix.xml aidl/fingerprint/Android.bp aidl/fingerprint/Session.cpp",
    "device/mediatek/sepolicy_vndr": "SEPolicy.mk",
    "kernel/xiaomi/mt6895": "arch/arm64/configs/gki_defconfig arch/arm64/configs/vendor/xiaomi_mt6895.config arch/arm64/configs/vendor/rembrandt.config",
}
PLATFORM = {
    "vendor/avium": ("android_vendor_avium", "config/common_full_phone.mk config/version.mk vars/aosp_target_release build/tasks/bacon.mk"),
    "build/make": ("android_build", "core/config.mk envsetup.sh"),
    "hardware/lineage/compat": ("android_hardware_lineage_compat", "frameworks/compat.mk Android.bp libgui/GraphicBufferProducer.cpp"),
    "packages/resources/devicesettings": ("android_packages_resources_devicesettings", "Android.bp"),
}


WIDGET = "app/src/main/java/org/exthm/moonwidget/BatteryWidgetProvider.kt"


def download(job):
    url, dest = job
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=35) as response:
                data = response.read()
                dest.write_bytes(base64.b64decode(data) if url.endswith("?format=TEXT") else data)
            return
        except OSError as error:
            if attempt == 2:
                raise RuntimeError(f"Could not download {url}") from error
            time.sleep(2 ** attempt)


def fetch(root):
    jobs = []
    # Test these platform edges against the exact revisions used by the runners.
    lock = (HERE.parent / "ci/sources.lock").read_text().splitlines()
    revisions = {path: sha for sha, path in (line.split() for line in lock)}
    for path in ("external/zstd", "external/gson"):
        url = f"https://android.googlesource.com/platform/{path}/+/{revisions[path]}/Android.bp?format=TEXT"
        jobs.append((url, root / path / "Android.bp"))
    for path, repo, bp in [
        ("packages/apps/MoonWidget", "AviumUI/android_packages_apps_MoonWidget", WIDGET),
        ("external/rsync", "LineageOS/android_external_rsync", "Android.bp"),
        ("packages/apps/GameSpace", "AviumUI/android_packages_apps_GameSpace", "app/src/main/Android.bp"),
    ]:
        jobs.append((f"https://raw.githubusercontent.com/{repo}/{revisions[path]}/{bp}", root / path / bp))
    for path, project in PROJECTS.items():
        base = f"https://raw.githubusercontent.com/{project.get('name')}/{project.get('revision')}"
        jobs.extend((f"{base}/{f}", root / path / f) for f in FILES[path].split())
    for path, (repo, files) in PLATFORM.items():
        base = f"https://raw.githubusercontent.com/AviumUI/{repo}/avium-17.2"
        jobs.extend((f"{base}/{f}", root / path / f) for f in files.split())
    for f in ["default.xml", "snippets/avium.xml", "snippets/lineage.xml", "snippets/remove.xml"]:
        jobs.append((f"https://raw.githubusercontent.com/AviumUI/android_manifests/avium-17.2/{f}",
                     root / ".repo/manifests" / f))
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(download, jobs))
    print(f"Fetched {len(jobs)} upstream files for a source check.")


def link_ims(ims):
    # Soong checks shared_libs, while the device loader reads DT_NEEDED.
    # Keep both lists in sync, including when prepare runs twice.
    def needed(blob):
        return subprocess.check_output(["patchelf", "--print-needed", blob], text=True).splitlines()

    bp = (ims / "Android.bp").read_text()
    for module, deps in {
        "libsink-mtk": ["libgui_shim", "libstagefright_surface_utils"],
        "libmtk_vt_service": ["libgui_shim"],
    }.items():
        block = bp.split(f'name: "{module}",', 1)[1].split("\n}", 1)[0]
        blob = ims / "proprietary/system_ext/lib64" / (module + ".so")
        before = needed(blob)
        args = []
        for dep in deps:
            if f'"{dep}",' not in block:
                raise SystemExit(f"Missing {dep} in {module} shared_libs")
            if dep + ".so" not in before:
                args.extend(["--add-needed", dep + ".so"])
        if args:
            subprocess.run(["patchelf", "--page-size", "16384", *args, blob], check=True)
        after = needed(blob)
        if not set(before).issubset(after) or any(after.count(d + ".so") != 1 for d in deps):
            raise SystemExit(f"Incorrect runtime dependencies for {module}")


def update_unwindstack_import(blob):
    # Android 17 made Elf::GetRelPc const. Only the C++ name changed on arm64.
    mapping = HERE / "patches/libudf.symbols"
    old, new = mapping.read_text().split()

    def imports():
        table = subprocess.check_output(["readelf", "--dyn-syms", "--wide", blob], text=True)
        return sorted(row.split()[7] for row in table.splitlines()
                      if len(row.split()) >= 8 and row.split()[6] == "UND")

    before = imports()
    if old not in before and before.count(new) == 1:
        return
    if before.count(old) != 1 or new in before:
        raise SystemExit("Unexpected libudf unwindstack imports")
    subprocess.run(["patchelf", "--rename-dynamic-symbols", mapping, blob], check=True)
    if imports() != sorted(new if sym == old else sym for sym in before):
        raise SystemExit("Incorrect dynamic imports after updating libudf")


def prepare(root, synced):
    def require(ok, message):
        if not ok:
            raise SystemExit(message)

    def contains(path, *strings):
        data = (root / path).read_text()
        for token in strings:
            require(token in data, f"{path} is missing {token!r}")

    require(PROJECTS.keys() == FILES.keys(), "Unexpected local manifest projects")
    base = root / ".repo/manifests"
    manifest = ET.parse(base / "default.xml")
    require(manifest.find("default").get("revision") == "android17-qpr2-release",
            "Unexpected AOSP revision")
    paths = {p.get("path") for doc in [manifest] + [ET.parse(base / i.get("name")) for i in manifest.findall("include")]
             for p in doc.findall("project")}
    require(not paths.intersection(PROJECTS), "Upstream now defines a local project")
    require(paths.issuperset(PLATFORM), "Missing platform dependencies")
    for path, project in PROJECTS.items():
        if synced:
            head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root / path, text=True).strip()
            require(head == project.get("revision"), f"Wrong revision in {path}")
        for f in FILES[path].split():
            require((root / path / f).is_file(), f"Missing {path}/{f}")

    for path, label in PATCHES:
        patch = str(HERE / "patches" / (label + ".patch"))
        cmd = ["git", "apply"]
        cwd = root / path
        if subprocess.run(cmd + ["--reverse", "--check", patch], cwd=cwd,
                          stderr=subprocess.DEVNULL).returncode:
            subprocess.run(cmd + ["--check", patch], cwd=cwd, check=True)
            subprocess.run(cmd + [patch], cwd=cwd, check=True)

    contains("hardware/xiaomi/aidl/fingerprint/Session.cpp", "#include <functional>")
    contains("hardware/mediatek/frameworks/telephony-common/Android.bp", '"telephony_flags_core_java_lib",')
    contains("hardware/lineage/compat/Android.bp", 'name: "libgui_shim",')
    contains("hardware/lineage/compat/libgui/GraphicBufferProducer.cpp",
             "_ZN7android7SurfaceC1ERKNS_2spINS_22IGraphicBufferProducerEEEbRKNS1_INS_7IBinderEEE(")
    link_ims(root / "vendor/mediatek/ims")
    update_unwindstack_import(root / "vendor/xiaomi/mt6895-common/proprietary/vendor/lib64/libudf.so")
    contains("packages/apps/MoonWidget/" + WIDGET, "import android.content.res.Configuration",
             "Configuration.UI_MODE_NIGHT_MASK")
    contains("external/rsync/Android.bp", 'name: "rsync"', '"libzstd",')
    contains("external/zstd/Android.bp", 'name: "libzstd"', '"//external/rsync",')
    contains("external/gson/Android.bp", 'name: "gson"')
    game = "packages/apps/GameSpace/app/src/main/Android.bp"
    contains(game, 'name: "GameSpace"', '"gson",')
    require('"gson-prebuilt-jar-2.9.1"' not in (root / game).read_text(), "GameSpace uses restricted Gson")
    contains("device/xiaomi/rubens/lineage_rembrandt.mk", "PRODUCT_DEVICE := rembrandt",
             "PRODUCT_MODEL := 22122RK93C", "vendor/avium/config/common_full_phone.mk",
             "AVIUM_IS_OFFICIAL := false", "WITH_GMS := false")
    contains("device/xiaomi/rubens/rembrandt/BoardConfig.mk", "include device/xiaomi/rubens/BoardConfig.mk")
    contains("device/xiaomi/rubens/BoardConfig.mk", "modules/rembrandt/modules.load.vendor_boot")
    contains("kernel/xiaomi/mt6895/arch/arm64/configs/vendor/rembrandt.config", "CONFIG_TARGET_PRODUCT_REMBRANDT=y")
    contains("device/xiaomi/mt6895-common/BoardConfigCommon.mk", "vendor/$(PRODUCT_DEVICE).config", "BOARD_WLAN_DEVICE := MediaTek")
    contains("vendor/xiaomi/rubens/rubens-vendor.mk", "rembrandtimx582")
    # Both MediaTek codecs link libformatter.so. Only the Soong module name
    # changes to avoid the host Rust library of the same name.
    vendor = root / "vendor/xiaomi/mt6895-common"
    bp = (vendor / "Android.bp").read_text()
    for codec in ("libcodec2_mtk_vdec", "libcodec2_mtk_venc"):
        _, found, tail = bp.partition(f'name: "{codec}",')
        block = tail.partition("\n}")[0]
        require(found and '"libformatter_mtk"' in block and '"libformatter"' not in block,
                f"Incorrect formatter dependency in {codec}")
    contains("vendor/xiaomi/mt6895-common/Android.bp", 'name: "libformatter_mtk",\n    stem: "libformatter",',
             '"proprietary/vendor/lib64/libformatter.so"')
    contains("vendor/xiaomi/mt6895-common/mt6895-common-vendor.mk", "libformatter_mtk")
    contains("vendor/mediatek/ims/ims.mk", "hardware/lineage/compat/frameworks/compat.mk",
             "hardware/mediatek/frameworks/mediatek-frameworks.mk")
    contains("hardware/mediatek/wlan/Android.bp", "libwifi-hal-mediatek")
    contains("packages/resources/devicesettings/Android.bp", "org.lineageos.settings.resources")
    contains("vendor/avium/vars/aosp_target_release", "cp4a")
    contains("vendor/avium/config/version.mk", "AVIUM_MAJOR_VERSION := 17", "AVIUM_MINOR_VERSION := 2")
    contains("vendor/avium/build/tasks/bacon.mk", "bacon:")
    contains("build/make/core/config.mk", "vendor/avium/config/BoardConfigAvium.mk")
    for path, needles in {
        "device/xiaomi/rubens/AndroidProducts.mk": ["uwu_rubens"],
        "device/xiaomi/rubens/lineage_rembrandt.mk": ["vendor/lineage/"],
        "device/xiaomi/mt6895-common/mt6895.mk": ["LineageSDKOverlay", "LineageApertureOverlay", "libwifi-hal-wrapper"],
        "vendor/xiaomi/mt6895-common/mt6895-common-vendor.mk": ["libwifi-hal-wrapper"],
    }.items():
        require(not any(n in (root / path).read_text() for n in needles), f"Stale reference in {path}")
    print("K60E patch and dependency checks passed. Compilation and boot are separate tests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", type=Path, metavar="SYNCED_ANDROID_ROOT")
    args = parser.parse_args()
    if args.apply:
        prepare(args.apply.resolve(), True)
    else:
        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory)
            fetch(tree)
            prepare(tree, False)
