# Build and release channels

**Only two user-facing build channels: `test` and `main`.**

- `test`: experimental candidate. Source review, locked dependencies, build/tests, checksums and provenance. Never automatically publish or install as a stable release.
- `main`: only the exact candidate verified on target hardware (or application acceptance tests) and explicitly approved by the maintainer. Record the test run, commit, image hash, results and approval. Promote the same verified artifact where possible; any rebuild must match or be retested.
- Preserve upstream names, history, original signatures and licenses. Upstream-signed materials retain their original signatures. Modified artifacts require an authorized maintainer-controlled signing key; never impersonate upstream or use public test keys for production.
- Verify signatures against a trusted public key obtained independently. A checksum alone is not a signature.
- Keep backups, rollback, CI checks and security safeguards. Never publish untested firmware.

This document defines the intended policy. Existing internal build tracks, workflow files, publishing destinations and signing configuration are not changed by this documentation.
