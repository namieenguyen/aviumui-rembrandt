"""Apply rembrandt fixes after full sync and verify the restored build's outputs."""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess

PATCHES = Path(__file__).resolve().parent / "patches"
GOODIX = "lib64/libgf_hal.so"
ORIGINAL = "a15c49ed41e9a574c3e587f7a089f8a3ee16deecc983730ffb5a4f79a51b573c"
CORRECTED = "e93262b00cc67c9c92673461b18a00b5ec5f6ef8aa7879d55bf9bdc0312a424b"
OLD = "/sys/bus/spi/devices/spi5.0/authen_fd/performance"
NEW = OLD.replace("spi5", "spi3")
VT = ("bin/hw/vtservice_hidl", "lib64/vendor.mediatek.hardware.videotelephony@1.0.so",
      "lib64/hw/vendor.mediatek.hardware.videotelephony@1.0-impl.so")


def require(ok, message):
    if not ok:
        raise SystemExit(f"rembrandt: {message}")


def check_vt(vendor):
    for name in VT:
        require((vendor / name).is_file(), f"missing {vendor / name}")
        with (vendor / name).open("rb") as file:
            require(file.read(5) == b"\x7fELF\x02", f"expected a 64-bit ELF in {name}, check Git LFS")


def apply():
    header = Path("system/fs/fs_mgr/libsnapshot/include/libsnapshot/snapshot.h").read_text()
    for api in ("MapUpdateSnapshot", "UpdateUsesSnapuserd"):
        require(f"virtual bool {api}(" in header, f"missing libsnapshot API {api}")
    check_vt(Path("vendor/xiaomi/mt6895-common/proprietary/vendor"))
    blob = Path("vendor/xiaomi/rubens/proprietary/vendor") / GOODIX
    data = blob.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest == ORIGINAL:
        data = data.replace(OLD.encode(), NEW.encode(), 1)
    require(hashlib.sha256(data).hexdigest() == CORRECTED,
            "unexpected Goodix library, check pinned revision and Git LFS")

    # Check all inputs before modifying the checkout. A session may resume
    # with already applied patches and output files newer than the sources.
    pending = []
    inputs = [blob]
    for project, label in (("device/xiaomi/mt6895-common", "goodix"),
                           ("vendor/xiaomi/mt6895-common", "vendor-services"),
                           ("system/update_engine", "recovery-snapshots")):
        patch = PATCHES / f"{label}.patch"
        cmd = ["git", "-C", project, "apply"]
        if subprocess.run(cmd + ["--reverse", "--check", patch], stderr=subprocess.DEVNULL).returncode:
            subprocess.run(cmd + ["--check", patch], check=True)
            pending.append(cmd + [patch])
        inputs.extend(Path(project) / line[6:] for line in patch.read_text().splitlines()
                      if line.startswith("+++ b/"))
    for cmd in pending:
        subprocess.run(cmd, check=True)
    if digest == ORIGINAL:
        blob.write_bytes(data)
    for source in inputs:
        source.touch()
    print("Applied rembrandt fingerprint, video telephony, init and recovery fixes")


def check_vendor():
    vendor = Path("vendor")
    init = vendor / "etc/init"
    check_vt(vendor)
    require(hashlib.sha256((vendor / GOODIX).read_bytes()).hexdigest() == CORRECTED,
            "stale Goodix library")
    rc = (init / "hw/init.fingerprint.rc").read_text()
    require(OLD not in rc and rc.count(NEW) == 2, "stale fingerprint init")
    policy = (vendor / "etc/selinux/vendor_sepolicy.cil").read_text()
    require('spi3.0/authen_fd/performance" (u object_r vendor_fingerprint_sysfs ' in policy,
            "fingerprint performance node lacks its SELinux label")
    require("service vtservice_hidl /vendor/bin/hw/vtservice_hidl" in
            (init / "init.vtservice_hidl.rc").read_text(), "missing VT service definition")
    require(not (init / "muxreport.rc").exists(), "stale muxreport init service")
    drm = (init / "android.hardware.drm@1.4-service.widevine.rc").read_text()
    require("vendor.move_data_sh" not in drm and "service vendor.drm-widevine-hal-1-4 " in drm,
            "unexpected Widevine service definition")
    print("Verified rembrandt vendor services and fingerprint path")


def check_recovery():
    # The pinned device uses a single LZ4 vendor ramdisk in vendor_boot v4.
    with Path("vendor_boot.img").open("rb") as image:
        header = image.read(2128)
        magic, version, page, size = struct.unpack_from("<8sII8xI", header)
        header_size, = struct.unpack_from("<I", header, 2096)
        count, = struct.unpack_from("<I", header, 2116)
        require((magic, version, count) == (b"VNDRBOOT", 4, 1) and 2128 <= header_size <= page,
                "unexpected vendor_boot image layout")
        image.seek(page)
        ramdisk = image.read(size)
        require(len(ramdisk) == size, "truncated vendor ramdisk")
    archive = subprocess.check_output(["lz4", "-dc"], input=ramdisk)
    updater = subprocess.check_output(["cpio", "-i", "--to-stdout", "*bin/update_engine_sideload"],
                                      input=archive)
    require(b"Rembrandt recovery mapping dm-snapshot " in updater,
            "vendor_boot has a stale recovery updater")
    print("Verified dm-snapshot mapping code in vendor_boot recovery")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["apply", "vendor", "recovery"])
    action = parser.parse_args().action
    {"apply": apply, "vendor": check_vendor, "recovery": check_recovery}[action]()
