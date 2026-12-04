# Set up an Arc Pro B70

Monitoring works without changing your driver. The development version guides driver installation and enrollment from the dashboard. **Version 1.1.0 lacks these helpers.** Use matching source and package versions. Existing installations with working tuning can skip setup.

The clean build has been verified. The staging and enrollment sequence still needs a full test on a separate physical installation. Kernel changes can prevent boot. Unstable voltage can hang the PC and corrupt unsaved work. Read [Recovery](recovery.md) first.

A fresh installation normally takes three power cycles. The first loads Xe, the second gives each card a separate factory reading, and the third activates controller access. Complete each step on all cards before powering off. ArcTune reopens Hardware while setup is unfinished.

## 1. Check compatibility

Open **Hardware**. The supported target for the helpers is an Intel Arc Pro B70 (8086:e223) with a 275 W factory limit, Ubuntu x86-64, kernel `7.2.6-070206-generic`, Xe built as a module, and dracut. Other combinations should stay in monitoring mode. A kernel version match alone does not establish compatibility.

Keep a working alternative kernel in your boot menu. Verify you can select it. Back up important files, stop other GPU tuning software and close GPU workloads. The module affects every Xe device on the system. Do not replace a working vendor or custom driver using these steps.

## 2. Enable tuning

Open **Hardware → Enable tuning** and review the changes. Approve the administrator prompt. Allow 8 GiB of available memory, 1 GiB in /var/cache and room for a second boot image. Keep the PC awake until setup finishes.

![Hardware setup before installation, shown with an example device](images/setup.png)

ArcTune checks the running kernel, module selection, boot tools and module signing requirements. It downloads the pinned Linux source and, if needed, matching [Ubuntu headers](https://kernel.ubuntu.com/mainline/v7.2.6/amd64/). It verifies SHA-256 digests before using them. Ubuntu supplies any missing build tools. ArcTune updates still come from GitHub Releases.

A temporary account builds Xe without network access. The installer checks the result, saves the existing boot image and verifies the replacement before switching it into place. No running module is unloaded. Systems that require signed modules need their distribution’s trusted module process. Keep those protections enabled.

## 3. Start the new driver

When ready, save your work and choose **Power off**. Start the same kernel again and check **Hardware → Tuning driver**. If missing, stop and consult [Recovery](recovery.md).

## 4. Enroll each board

1. Independently confirm factory settings for each board. Disable firmware and software tuning. Two matching readings alone cannot prove factory settings. If uncertain, stay in monitoring mode.
2. Open **Hardware**, confirm factory settings and choose **Save factory reference** for each B70. Approve the administrator prompt. The first pass records each board’s curve and limits separately.
3. Power off completely. Start at factory settings again and choose **Verify factory settings**. ArcTune compares all 86 points and the limits. It rejects a different reading or a second attempt during the same boot.
4. On a match, setup enables the controller and wake service, saves factory defaults and grants your account membership in the local arctune group. Members can control all enrolled cards. Only authorize trusted local accounts.
5. Power off once more, start again and verify **Controller → Connected** and **Applied → 0 mV** for each card. Startup and wake tuning start disabled.

## 5. Try a change

Record a factory baseline. Change one setting on one idle card and use **Test 60 s**. The controller attempts to revert unless you choose **Keep**. A crash can prevent timed recovery. Check the applied values and run your real workloads before enabling startup or wake restoration. A successful readback confirms the curve only.

After kernel changes, check Hardware again. Never reuse a module built for a different kernel.

## Optional manual build

From a matching source checkout, run `kernel/build-xe.sh linux-7.2.6.tar.xz` as a normal user with the matching headers and build tools installed. Review the resulting module and staging script before using `sudo kernel/stage-xe.sh --stage "$PWD/arctune-build/xe.ko"`. Manual staging uses the command-line recovery path. The graphical restore button is reserved for installations managed by the dashboard.
