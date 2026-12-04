# Set up an Arc Pro B70

Monitoring works without changing your driver. For tuning, the development version adds a build script, an optional staging script and dashboard enrollment. **Version 1.1.0 lacks these helpers.** Use matching source and package versions. Existing installations with working tuning can skip setup.

The clean build has been verified. The staging and enrollment sequence still needs a full test on a separate physical installation. Kernel changes can prevent boot. Unstable voltage can hang the PC and corrupt unsaved work. Read [Recovery](recovery.md) first.

## 1. Check compatibility

Open **Hardware**. The supported target for the helpers is an Intel Arc Pro B70 (8086:e223) with a 275 W factory limit, Ubuntu x86-64, kernel `7.2.6-070206-generic`, Xe built as a module, and dracut. Other combinations should stay in monitoring mode. A kernel version match alone does not establish compatibility.

Keep a working alternative kernel in your boot menu. Verify you can select it. Back up important files, stop other GPU tuning software and close GPU workloads. The module affects every Xe device on the system. Do not replace a working vendor or custom driver using these steps.

## 2. Build the module as your normal user

Install build prerequisites and matching headers. Ubuntu mainline kernel headers may require separate installation from the same build as the running kernel.

```sh
sudo apt install build-essential gcc-15 flex bison bc libelf-dev libssl-dev dwarves patch xz-utils curl kmod
curl -fLO https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.2.6.tar.xz
/usr/lib/arctune/kernel/build-xe.sh linux-7.2.6.tar.xz
```

The helper checks the archive digest, applies the patch in a fresh directory, builds only Xe after preparing the kernel tree, and compares module version information. It leaves the installed driver untouched. Allow several GB of temporary space. In a source checkout use `kernel/` in place of `/usr/lib/arctune/kernel/`.

## 3. Stage for the next boot

Review the script before running it. It supports the tested unsigned-module configuration only. If your system requires signed modules, retain those protections and use your distribution’s trusted module process. Do not switch boot image generators to satisfy this script.

```sh
sudo /usr/lib/arctune/kernel/stage-xe.sh --stage "$PWD/arctune-build/xe.ko"
```

The helper checks the module, saves the current boot image under /var/backups/arctune, stages a separate override and checks the module embedded in a new boot image before replacing the original image. It does not unload Xe or reboot. If it stops, inspect the error before proceeding.

Power off fully, then start the same kernel. Check **Hardware → Tuning driver**. If missing, stop and consult Recovery.

## 4. Enroll each board

1. Independently confirm factory settings for each board. Disable firmware and software tuning. Two matching readings alone cannot prove factory settings. If uncertain, stay in monitoring mode.
2. Open **Hardware**, confirm factory settings and choose **Set up tuning** for each B70. Approve the administrator prompt. The first pass records each board’s curve and limits separately.
3. Power off completely. Start at factory settings again and repeat the check. ArcTune compares all 86 points and the limits. It rejects a different reading or a second attempt during the same boot.
4. On a match, setup enables the controller and wake service, saves factory defaults and grants your account membership in the local arctune group. Members can control all enrolled cards. Only authorize trusted local accounts.
5. Restart and verify **Controller → Connected** and **Applied → 0 mV** for each card. Startup and wake tuning start disabled.

## 5. Try a change

Record a factory baseline. Change one setting on one idle card and use **Test 60 s**. The controller attempts to revert unless you choose **Keep**. A crash can prevent timed recovery. Check the applied values and run your real workloads before enabling startup or wake restoration. A successful readback confirms the curve only.

After kernel changes, check Hardware again. Never reuse a module built for a different kernel.
