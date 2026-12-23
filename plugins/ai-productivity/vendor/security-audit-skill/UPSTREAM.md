# Upstream

- Source: https://github.com/cloudflare/security-audit-skill (`LICENSE` from the root, the rest from `skills/security-audit/`)
- License: MIT, see `LICENSE`
- Commit: `ff8913ca900023b4b50b7d0db54fb9c321d7d29f`

The files are unmodified copies. Do not edit them: `make lint-vendor` checks them against `SHA256SUMS`.

Only the diff review is copied. Left out:

- `deps/`: it sends package names to OSV, including private ones (upstream issues #277 and #278).
- `unit-review/`, `delegate/`, the tests and the bench: not needed for a diff review.

`diff-review/gate.cjs` is here because `build-packet.cjs` requires it. We never run it.

## Update

1. Download the new commit into an empty directory outside this repo.
2. Read the diff of the copied files against this copy. Check for new `require` calls and new companion files.
3. Copy the files, keeping the folder layout.
4. From this folder, regenerate the checksums:

   ```bash
   find . ! -type d ! -path ./SHA256SUMS ! -path ./UPSTREAM.md -exec shasum -a 256 {} + | LC_ALL=C sort -k 2 > SHA256SUMS
   ```

5. Change the commit above.
6. Run `make lint test`.
