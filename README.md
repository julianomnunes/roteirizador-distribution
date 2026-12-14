# Distribution repository

This public repository stores approved release assets, signed update manifests, checksums, release notes, manuals, and required notices. It never contains proprietary application source.

The `synthetic-qualification-*` prereleases are infrastructure tests only. Packages and document placeholders contain synthetic material and are not product releases. The application and its update origins have not been changed to use this repository.

`publish-synthetic.yml` publishes only synthetic qualification assets and can be triggered manually or by the private automation using `repository_dispatch`. `renew-manifest.yml` accepts only the synthetic qualification channel and signing key and can also be triggered manually or by the private automation. No scheduled workflow runs in this public repository. The daily trigger belongs to the private source repository because GitHub may disable schedules in public repositories after 60 days without activity.

Release assets are immutable and identified by tag and content hash. The anonymous pointer is `updates/<channel>/latest.json`. Product signing keys and proprietary source remain in the private repository; the synthetic public key under `keys/` is never used for product releases.

Historic signed manifests are preserved as issued. Their old repository URLs redirect after the native repository rename; the current pointer and all new assets use this repository name.
