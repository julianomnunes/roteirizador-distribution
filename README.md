# Roteirizador TMC distribution repository

This public repository is reserved for approved release files, signed update manifests, checksums, release notes, manuals, and required notices. It does not contain the proprietary application source.

The `synthetic-qualification-20261214` prerelease is an infrastructure test only. Its package and document placeholders contain synthetic material and are not product releases. The client application and its update origins have not been changed to use this repository.

Release assets are immutable and identified by their release tag and content hash. The current anonymous offer is stored under `updates/<channel>/latest.json`; scheduled automation validates the existing signature and package hash before it renews an offer, then publishes a new, uniquely named manifest asset and advances that pointer. The signing key is supplied only through a GitHub Actions secret. The public key in `keys/` is synthetic and must never be used for product releases.
