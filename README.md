# AviumUI 17.2 for Redmi K60E

Experimental source port for **rembrandt**, Xiaomi model **22122RK93C**. The shared device directory is called `rubens`. Always select `lineage_rembrandt-cp4a-userdebug`. The K50, K60 and K60 Pro use different targets.

The source checks pass. A complete Android build and a physical K60E boot test are still outstanding. This package contains source patches and build tools. It contains no flashable images.

## Staged ROM build on standard public runners

Choose **Actions → K60E staged ROM build → Run workflow**. Select **fresh** for a clean build. The workflow runs five compilation phases in order. Each phase checks its expected output and passes the full incremental build tree to the next runner.

| Phase | Android build goals |
| --- | --- |
| Host tools and boot | `k60e-host bootimage vendorbootimage` |
| Native binaries and vendor partitions | `k60e-native vendorimage odmimage vendor_dlkmimage odm_dlkmimage` |
| Android system | `systemimage` |
| Extensions and product apps | `systemextimage productimage` |
| Final assembly and verification | `bacon`, SHA-256 and K60E metadata checks |

The first two custom goals select the host files and system binaries and libraries already in Android's install list for this product. Android resolves shared dependencies and can rebuild files as needed. The final target still checks the whole build. Each Ubuntu 24.04 runner syncs 1,276 pinned projects, applies the port and uses the same source timestamps, build number and version date.

A phase normally ends as soon as its targets finish. After 285 minutes including setup and downloads, an unfinished phase can save Ninja state and continue on one extra VM. A second timeout, compiler error, missing image or failed transfer stops the workflow. The jobs reserve about 70 minutes for uploads. Check **rembrandt-report** for the logs and **rembrandt-development-ota** for a successful build. Artifacts are public and expire after one day. Use **Re-run failed jobs** while the preceding checkpoint is available. Keep private signing keys off these runners.

The **test** mode exercises the same runner chain with a tiny Ninja project and a simulated interruption in the system phase. It produces no ROM. The **fallback** mode is specific to [the earlier four-session run](https://github.com/namieenguyen/aviumui-rembrandt/actions/runs/52705673393). It waits in the same concurrency group, skips compilation if that run succeeds, otherwise imports its latest available indexed checkpoint or starts clean if none is available. The import is restricted to that repository, run and commit. Subsequent checkpoints stay within the new workflow.

Each runner still needs space for the sources and accumulated build output. Repeated syncs and transfers add elapsed time. The small test cannot establish how much Soong will rebuild or whether a full checkpoint will fit. The transfer streams compressed output in 1 GiB blocks and verifies each block before extraction.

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

From the unpacked project, first run the lightweight check on a machine with Python 3 and Git.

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

- Pins nine K60E dependencies in [the local manifest](port/rembrandt.xml). The [AviumUI platform](https://github.com/AviumUI/android_manifests/tree/avium-17.2) follows its 17.2 branch. The workflow records resolved revisions after a successful build.
- Adapts the [ProjectRubens Android 17 device tree](https://github.com/ProjectRubens/device_xiaomi_rubens/tree/uwu-17) to AviumUI's own phone configuration. Removes the sibling K50 product from registration. Selects unofficial Vanilla, EROFS and the existing K60E module lists.
- Uses [Android 17 MT6895 common code](https://github.com/ProjectRubens/device_xiaomi_mt6895-common/tree/uwu-17), matching vendor files and IMS, plus LineageOS 24.0 hardware and device policies. Drops two overlays for absent LineageOS packages, removes duplicate telephony imports and selects Android's MediaTek Wi-Fi HAL. Gives the MediaTek formatter a distinct Soong module name while preserving the vendor filename `libformatter.so` needed by both video codecs. Retains verified boot with development keys. This is a development build unsuitable for production signing or bootloader relocking.
- Reuses the [AviumUI 16.2 K60E kernel configuration](https://github.com/AviumUI-Devices/kernel_xiaomi_mt6895/blob/avium-16.2/arch/arm64/configs/vendor/rembrandt.config). This is the main unverified compatibility assumption. A source check cannot confirm module loading, SELinux policy, firmware compatibility or hardware operation.

Before considering a device test, verify the package metadata and firmware prerequisites, back up data and have a tested stock recovery path. Validate early boot, encryption, display, touch, charging, both SIMs, calls and IMS, Wi-Fi, Bluetooth, NFC, cameras and fingerprint on a spare K60E before daily use. The scripts never flash or publish a release.

[Android host requirements](https://source.android.com/docs/setup/start/requirements) · [GitHub larger runners](https://docs.github.com/en/actions/reference/runners/larger-runners) · [Actions limits](https://docs.github.com/en/actions/reference/limits)
