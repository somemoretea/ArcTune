# Recovery and troubleshooting

## The dashboard still works

Select the affected GPU, choose **Factory settings**, then **Apply**. Verify the voltage offset, cap and clock limits. Repeat per card. **Stock voltage** changes only the offset. Closing the window leaves applied settings active.

## Monitoring works but tuning is unavailable

| Symptom | Next step |
|---|---|
| Missing sensors | Check the installed Xe driver and Linux sensor support. Idle clocks and fans can read zero. |
| Tuning driver missing | Confirm the running kernel and matching module. See [Setup](development.md). |
| Permission denied | Check membership with `id -nG`. Sign out completely after a group change. |
| Controller disconnected | Inspect `systemctl status arctune.service` and `journalctl -u arctune.service -b`. |
| Factory reference mismatch | Stop. Verify the same physical board, slot and factory configuration. Keep the saved reference. |
| Wait for idle power | Close workloads and allow power to settle before retrying. |
| Missing after kernel upgrade | Use monitoring until a matching driver is available. Do not force-load an older module. |

## After a hang or unsafe startup preset

If normal startup fails, select the alternate working kernel in the boot menu. For a single recovery boot on systemd, append `systemd.mask=arctune.service systemd.mask=arctune-sleep.service` to the kernel command line in the boot editor. Save open work before powering down whenever possible.

Stop automatic restoration across all cards and retain a private copy of the original state.

```sh
sudo systemctl disable --now arctune-sleep.service arctune.service
sudo cp -a /var/lib/arctune "/var/backups/arctune-state-$(date +%s)"
```

Power off fully. Start the supported kernel at independently confirmed factory settings with the controller still disabled. Find each board’s PCI address locally using `lspci -Dnn`. Replace DEVICE below with the affected address. Run both commands for each affected card. The second command requires the development version or later.

```sh
cd /usr/lib/arctune
sudo /usr/bin/python3 -BEs -m arctune.service --disable-restore DEVICE
sudo /usr/bin/python3 -BEs -m arctune.service --recover-confirmed-factory DEVICE
```

The first command blocks restoration. The second compares untouched factory readings with the original saved reference. Only an exact match clears the block and resets the saved preset to factory with restoration off. If a check fails, leave services disabled. Never substitute a different card’s reference.

After reviewing every card, enable the services again and restart.

```sh
sudo systemctl enable arctune.service arctune-sleep.service
```

## Undo a staged driver

If the dashboard installed the driver, select **Hardware → Restore original driver**. Confirm only after saving your work and returning all cards to factory settings where possible. Power off when prompted.

If the dashboard is unavailable, for installations made by the matching staging helper only, boot the alternative kernel if needed and run the following before removing the package.

```sh
sudo /usr/lib/arctune/kernel/stage-xe.sh --restore
```

This disables both services, restores the saved image and removes the staged override from module selection. Power off completely before restarting. If the image or module changed, the script stops. Use your distribution’s recovery procedure to restore its Xe module and rebuild the affected kernel’s boot image. Avoid overwriting newer boot changes with an old image.

## Remove ArcTune

Return each card to factory settings, disable the services and undo any separately installed driver as described above. Then remove the desktop package with `sudo apt remove arctune`. Keep private profiles and factory references for recovery. Removing the dashboard alone cannot reset a running GPU.
