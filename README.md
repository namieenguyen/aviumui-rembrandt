# AviumUI 17.2 for Redmi K60E

Experimental source port for **rembrandt**, Xiaomi model **22122RK93C**. The shared device directory is called `rubens`. Always select `lineage_rembrandt-cp4a-userdebug`. The K50, K60 and K60 Pro use different targets.

**Development only.** [Run 53273583060](https://github.com/namieenguyen/aviumui-rembrandt/actions/runs/53273583060) produced a complete OTA. It still rebooted during networking startup on the K60E. The [next OTA](https://github.com/namieenguyen/aviumui-rembrandt/actions/runs/53293208824) installed through the patched recovery and reached netd initialization, where it rebooted. First boot remains unverified. This repository contains port scripts and patches.

### K60E compatibility changes

The build retains the Beanpod KeyMint dependencies and the Android 17.2 networking loader change for the rembrandt userdebug kernel 5.10.245. The shipped netd objects have no sockops program below 5.15. On that same 5.10.245 userdebug target at SDK 37.2 only, netd omits the sockops attachment and its query. TCP connection metrics and cloned socket handling need device tests. After full sync, `port/compat.py` corrects the Goodix performance path to SPI 3 in the pinned library and init script, labels that sysfs file, and packages the MediaTek video telephony service and both vendor libraries. It drops init references to the absent muxreport and Widevine migration helpers. The Widevine HAL remains enabled. Userspace is arm64 only.

For recovery sideloads, the rembrandt updater now asks libsnapshot to map legacy kernel snapshots. A failed mapping stops the update. Userspace snapshots retain the existing guard. **An older recovery still runs its own updater** and can repeat Error 7 even with a corrected OTA. Testing this change requires the matching boot and vendor_boot images from the new build.

The packaging checks inspect the staged vendor files and extract the recovery updater from `vendor_boot.img`. The patched recovery installed a full OTA with status 0. Startup, fingerprint enrollment and unlock, and carrier video calling still need hardware tests.

## Parallel ROM build on standard public runners

Choose **Actions → K60E parallel ROM build → Run workflow**. Select **fresh** for a clean build. After a small checkpoint test, four Ubuntu 24.04 runners can start together. GitHub controls scheduling. Each runner syncs the same 1,276 pinned projects, applies the port and uses the same timestamps and build number.

| Runner | Android goals |
| --- | --- |
| Host tools and boot | `k60e-host bootimage vendorbootimage` |
| Device partitions | `vendorimage odmimage vendor_dlkmimage odm_dlkmimage` |
| Android system | `systemimage` |
| Extensions and apps | `systemextimage productimage` |

The packaging job waits for all four builds. It restores the boot runner's full output, including kernel files. It then imports missing regular files under `out/soong/.intermediates/` from the system, device and app builds in that order. Existing files take priority. The import preserves timestamps, adds Ninja command records and translates file IDs in the dependency database. The final `m bacon` resolves dependencies again, builds anything outstanding and assembles the OTA. It checks the SHA-256 file and device metadata before uploading **rembrandt-development-ota**.

Each phase requests AviumUI's `droid` product graph with `SOONG_PARTIAL_ANALYSIS=droid`. Make still receives every goal in the table. The automatic selector treats `k60e-host`, `vendor_dlkmimage` and `odm_dlkmimage` as Soong modules. Blueprint can then fall back to analyzing the entire source tree, which exhausted the boot and vendor runners' RAM budgets.

The workflow selects Ninja explicitly because AviumUI's default N2 does not write the checkpoint format used here. Each phase, including packaging, can use up to four sequential sessions. The first three can pause after 285 minutes including setup and restore, leaving about 70 minutes for upload. A fourth timeout, compiler error, missing image or failed transfer fails that phase. See **rembrandt-report** for logs. A lost VM can leave no logs or checkpoint for that job. Use **Re-run failed jobs** while prerequisite artifacts are available. Routine builds use checkpoints from the same run and commit. Artifacts are public and expire after one day. Keep private signing keys off these runners.

Each hosted compile runs in its own Linux control group. Its RAM limit leaves 2.5 GiB outside the group and its CPU affinity leaves one core available to the runner on the standard four-core VM. Ninja and kernel Make each use up to two jobs. Soong uses a soft Go memory limit of at most 10 GiB and a GC growth target of 30 percent. The build log reports memory use, swap, disk space and control group memory events every minute. A rising `oom_kill` count indicates the kernel killed a process in the group. A runner disconnect alone does not establish the cause.

Select **test** to exercise the same resource limits and parallel workflow on a small C project with a simulated system interruption. It checks that the merged build needs no recompilation, preserves the shared object and correctly rebuilds the affected object when a header changes. It produces no ROM.

A full Android build is still experimental. Dependencies can overlap across runners. Parallel execution adds sync and transfer overhead and does not pool disk or memory. A runner must fit its own working tree and outputs, and the final runner must fit the combined build. A small transfer test cannot establish whether the full build will fit or finish faster.

### Resume OTA packaging

**K60E resume merged OTA** restores the [first OTA session from run 53105600328](https://github.com/namieenguyen/aviumui-rembrandt/actions/runs/53105600328/job/164588929932). That session saved a full build tree after merging the boot, system, vendor and apps work. The second session ran out of disk space while writing two libraries. Recovery uses the earlier complete snapshot and runs `m bacon` again without a second merge. Ninja checks dependencies and may recompile individual files.

The recovery job checks the repository, workflow, run, commit, archive type and artifact IDs in `ci/recovery.json`. The runner verifies each block during download and keeps the original build number 8 and timestamp. An incomplete or expired checkpoint stops recovery. Use **K60E parallel ROM build** for a fresh build after expiration.

Only the disposable OTA runners use Zstandard level 6, remove additional unused host SDKs and allocate 3 GiB of extra swap. Other phases keep 8 GiB of extra swap. OTA runners also compact smaller Git packs, clear duplicate Git LFS downloads and try Btrfs deduplication of identical large files. The scan is limited to 12 minutes. Disk usage and available memory are logged before compilation and during the build.

The hosted build syncs patched projects first, then toolchains and external sources, then the remaining projects. It frees duplicate Git data between batches and checks all revisions after the final sync. A compacted project is never synced again on the disposable runner. Downloads use three workers and exponential backoff. If a batch fails, the runner waits 90 seconds and retries with one worker, skipping pinned commits already available.

The port adds the fingerprint service's C++ functional header and the platform telephony flags to the MediaTek Java compile classpath. It uses `patchelf` on the build host to link two IMS video libraries to AviumUI's existing `libgui_shim` and the sink to `libstagefright_surface_utils`. It also updates the ARM64 import in Xiaomi's `libudf.so` to match the `const` version of `Elf::GetRelPc` and adds the missing Android configuration import to MoonWidget. Android's ELF checks remain enabled. Video calling still needs device testing.

## Parallel experiment on standard public runners

Dispatch **K60E parallel build experiment** in Actions. This public-repository workflow requests 20 Ubuntu 24.04 jobs simultaneously. Scheduling depends on available slots. Eighteen workers each resolve a share of the AviumUI and LineageOS branches and compile a K60E resource overlay using AAPT2. A separate job builds the kernel from the three K60E configuration inputs. The ROM job imports the resulting revision lists, checks the device sources, and attempts a full sync and `m bacon` on a compressed disposable filesystem.

The runners have independent disks and memory. The ROM job still needs space for one full Android build. Missing revision lists fall back to the original branches. Overlay APKs and standalone kernel outputs are diagnostic artifacts only. Soong rebuilds components from source for the final package. No workflow publishes a release or flashes a device.

To retry the ROM and kernel jobs without recompiling overlays, enter the earlier run ID in `reuse_run` while its 18 worker artifacts are still available. The two retry jobs run independently. Leave the field empty to request all 20 jobs.

The standard-runner experiment uses ThinLTO for the kernel and adds swap on the kernel VM. After the last sync the ROM job records resolved revisions, then drops duplicate Git file contents from large download packs on its temporary volume. The resulting checkout is for this build only. It cannot be reused as a complete Git clone. The ordinary self-hosted workflow keeps its checkout intact.

## Run on GitHub Actions

1. Copy this directory into a trusted GitHub repository. Include the hidden `.github/workflows/rembrandt.yml` file on the default branch.
2. Under **Actions → AviumUI 17.2 for Redmi K60E → Run workflow**, select **check**. This runs on standard Ubuntu, downloads selected source files and tests the patches. It does not sync Android.
3. For compilation, choose one of the runners below. Run **graph** first to sync the full tree and run Android's `m nothing` configuration and dependency checks. A full **build** also runs those checks as part of `m bacon`, so on a paid ephemeral machine you can skip a separate graph run to avoid syncing twice.
4. Inspect **Artifacts → rembrandt-log** on failure. A successful build uploads the unofficial Vanilla OTA ZIP, its SHA-256 file, available boot images, source revisions and patches. The outer Actions archive is a transport container. The inner OTA still needs hardware validation.

### Runner choices

- **Self-hosted, recommended.** Register an isolated, trusted Ubuntu 24.04 x86-64 runner with the label `avium-builder`. Run `bash port/setup-ubuntu.sh` once as the runner user. It uses sudo for packages and sets the account's Git identity if missing. The workflow only accepts manual runs. Restrict who can run code on this machine. The workflow allows up to 24 hours and reuses its Android checkout.
- **Paid GitHub-hosted larger runner.** Configure an Ubuntu 24.04 x64 larger runner, then set the repository Actions variable `AVIUM_RUNNER` to its label. The workflow runs the Ubuntu setup on that VM. A 16-core / 64 GB / 600 GB runner meets the usual hardware budget. GitHub-hosted jobs stop after six hours, including sync and upload. Completion in that time is unverified. Check spending limits and artifact storage before starting.

Use at least 400 GB of free SSD space for a clean build and aim for 64 GB RAM. Standard GitHub-hosted runners have insufficient disk. Set `AVIUM_BUILD_ROOT` to an absolute persistent directory outside the Actions workspace to use another volume. Set `AVIUM_BUILD_JOBS` to adjust parallelism (default 8). Leave both unset for the defaults.

## Run locally

From the unpacked project, first run the lightweight check on a Linux machine with Python 3, Git, `readelf` and `patchelf` 0.18 or newer.

```bash
bash build-rembrandt.sh 17.2 check
```

On a dedicated Ubuntu 24.04 build host with the Universe package repository enabled, run the following commands as a non-root user.

```bash
bash port/setup-ubuntu.sh
export BUILD_ROOT="$HOME/android"
bash build-rembrandt.sh 17.2 graph
bash build-rembrandt.sh 17.2 build
```

The checkout lives in `$BUILD_ROOT/avium-17.2-rembrandt`. The OTA is in `out/target/product/rembrandt/` under that checkout. Use a fresh build root if changing source revisions. The script does not force-reset local changes. To inspect the manifest alone, run `bash build-rembrandt.sh 17.2 --manifest`. The legacy 16 and 16.2 modes remain available separately.

## What the port changes

- Allows the Android `rsync` package to link `libzstd` and builds GameSpace with AOSP's `gson` module. The restricted Gson prebuilt stays private to Metalava.
- Pins nine K60E dependencies in [the local manifest](port/rembrandt.xml). The [AviumUI platform](https://github.com/AviumUI/android_manifests/tree/avium-17.2) follows its 17.2 branch. The workflow records resolved revisions after a successful build.
- Adapts the [ProjectRubens Android 17 device tree](https://github.com/ProjectRubens/device_xiaomi_rubens/tree/uwu-17) to AviumUI's own phone configuration. Removes the sibling K50 product from registration. Selects unofficial Vanilla, EROFS and the existing K60E module lists.
- Uses [Android 17 MT6895 common code](https://github.com/ProjectRubens/device_xiaomi_mt6895-common/tree/uwu-17), matching vendor files and IMS, plus LineageOS 24.0 hardware and device policies. Drops two overlays for absent LineageOS packages, removes duplicate telephony imports and selects Android's MediaTek Wi-Fi HAL. Gives the MediaTek formatter a distinct Soong module name while preserving the vendor filename `libformatter.so` needed by both video codecs. Retains verified boot with development keys. This is a development build unsuitable for production signing or bootloader relocking.
- Reuses the [AviumUI 16.2 K60E kernel configuration](https://github.com/AviumUI-Devices/kernel_xiaomi_mt6895/blob/avium-16.2/arch/arm64/configs/vendor/rembrandt.config). This is the main unverified compatibility assumption. A source check cannot confirm module loading, SELinux policy, firmware compatibility or hardware operation.

Before considering a device test, verify the package metadata and firmware prerequisites, back up data and have a tested stock recovery path. Validate early boot, encryption, display, touch, charging, both SIMs, calls and IMS, Wi-Fi, Bluetooth, NFC, cameras and fingerprint on a spare K60E before daily use. The scripts never flash or publish a release.

[Android host requirements](https://source.android.com/docs/setup/start/requirements) · [GitHub larger runners](https://docs.github.com/en/actions/reference/runners/larger-runners) · [Actions limits](https://docs.github.com/en/actions/reference/limits)
