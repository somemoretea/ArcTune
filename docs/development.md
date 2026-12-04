# Hardware integration

The desktop reads standard Linux sensors. The optional controller uses the ArcTune Xe interface and a local group-restricted socket. Keep controller code root-owned and limit group membership to trusted operators.

The supplied patch targets Linux 7.2.6. Apply it in an isolated source tree and build against matching headers and symbols. Keep an independently bootable recovery path. Only one controller should manage a device.

Enrollment requires an independently established factory curve on a clean boot. Compare the full curve with the known baseline before authorizing writes. Matching repeated reads alone cannot establish factory state. Local identity includes bus location and board IDs. Recheck enrollment after hardware changes.

The service owns trial timeouts and records interrupted changes. Recovery may require disabling restoration, a cold boot and fresh enrollment. Idle power sampling is a heuristic. Suspend during active workloads, unusual hardware replacement and interrupted restoration need further testing.

The packaged units require administrator provisioning and enrollment. Wider distribution still needs guided driver setup, per-board compatibility review and recovery documentation across distributions.
