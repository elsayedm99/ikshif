# Exit plan

Ikshif is designed to outlive its founder, its first grant and any single maintainer. A clinic must never be stranded with a box nobody can update, or data nobody can return.

## What a clinic keeps if the project stops tomorrow

- **The software.** Apache-2.0 code, no licence server, no account, no phone-home. The box keeps working offline indefinitely.
- **The model.** A llamafile on the box's own disk. It needs no download or activation to keep running.
- **Its data.** The consented corrections and audit logs are plain JSONL files in `data/`, exportable with one command (`ikshif data export`).
- **The know-how.** The printed playbook, `docs/DEPLOYMENT.md`, and a reinstall that takes under an hour from USB.

## Who can still sign updates

- The update signing key is held by at least two named co-op maintainers, each with an offline copy.
- If both become unavailable, the co-op generates a new key pair and installs the new public key on each box during a maintenance visit. Bundles signed with the old key are then refused.

## Handover milestones

| When | What changes hands |
| --- | --- |
| Fellowship month 9 | A second maintainer co-holds the signing key and runs a release end to end |
| Fellowship month 11 | The co-op runs the fitness-label programme without the founder |
| Fellowship month 12 | Day-to-day running moves to the co-op; the founder becomes one member among others |

## End of a box's life

Before a box is retired, sold or recycled: export and hand over the clinic's data, then wipe the disk. With full-disk encryption, deleting the encryption key is enough.
