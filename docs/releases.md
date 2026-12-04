# GitHub Releases

ArcTune follows stable releases at [somemoretea/ArcTune](https://github.com/somemoretea/ArcTune/releases). Users need no GitHub account. A daily check contacts GitHub during desktop sessions. Turn it off in Updates to check manually. No GPU details or profiles are sent.

## Maintainer setup

1. Back up the dedicated Ed25519 signing key offline. Only its public half belongs in packaging/release-public.pem. Keep the same key across versions. A new key needs a transition release trusted by existing installations.
2. In GitHub, create a protected environment named `release`. Restrict it to release tags, protect those tags and review releases. Set the environment secret `ARCTUNE_SIGNING_KEY` to the private PEM. Never commit it.
3. Version 1.1.0 uses the original signed package. The workflow skips this tag. Keep releases available and never reuse version numbers. For an already distributed build, upload its original signed files instead of rebuilding.
4. For each new release bump VERSION, add docs/notes/X.Y.Z.md, test compatibility and push the reviewed commit with tag vX.Y.Z. GitHub Actions tests, builds, signs, verifies and publishes. Ordinary pushes do not ship updates. Keep the latest stable release newer than its predecessor.
5. Test upgrades on a disposable installation before publishing. Keep profile and controller formats backward compatible. Back up before any future schema migration. Replace the placeholder package contact with a public project address when available.

## Installation and recovery

The SHA-256 fingerprint of the original public PEM file is `05268af0c86057d3e3a7a5537c14282abd9c0aa9c927832bca8164f20692c8d3`.

For first installation, obtain the public key through a trusted channel. Verify the manifest with OpenSSL, then compare the package SHA-256 with the signed manifest before opening the Debian installer.

```sh
openssl pkeyutl -verify -pubin -inkey release-public.pem -rawin -in arctune-release.json -sigfile arctune-release.json.sig
sha256sum arctune_*_all.deb
```

Subsequent updates verify the signature, version, package identity and digest before and after administrator approval. The installer retains verified packages under /var/lib/arctune-updates. A failed install or startup version check triggers reinstallation of the previous package. After interrupted installation or failed recovery, reinstall the known working package from that directory using the system package installer. Recovery does not undo external system changes or incompatible data migrations.

Reopen the dashboard after updating. Controller changes take effect after reboot. The dashboard flags changed kernel patches separately. Review kernel compatibility and driver instructions before manually rebuilding. A dashboard update never applies a kernel patch. The signed driver fingerprint covers sorted patch filenames, a separator and file contents as defined in arctune/releases.py. Use trusted release sources for manual driver builds.
