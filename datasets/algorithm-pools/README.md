# Public candidate-pool archive

This directory archives sanitized, annotated candidate-pool snapshots and
accompanying metadata. Its purpose is to preserve
published data for independent inspection and reuse.

The archive does not provide or manage model-training workflows. Training with
tools distributed elsewhere in this repository or alongside a release is the
consumer's responsibility. Consumers choose their own tools, install their
dependencies, configure their environments, adapt inputs where necessary, and
manage data splits, training, evaluation, and interpretation of results.
References to collection or analysis tools describe the data's origin and format;
they do not make those tools a required or managed training environment.

No snapshots have been published in this directory yet. The layout below describes
future archive entries; it is not a record of completed sanitization or validation.

## Location and contents

Raw collection outputs remain under `reports/YYYY-MM-DD/`. Prepare public entries
as separate sanitized copies, preserving the local originals. Case directory names
use anonymous identifiers without PIDs, usernames, or local paths.

```text
datasets/algorithm-pools/
  README.md
  cases/
    f32-100/
      case-000001/
        archive.json
        annotation.json
        capture.json
        scan.json
        initial-pool.bin
        value-observations.jsonl
        windows.cersnap/
    u32-3/
      case-000001/
        archive.json
        annotation.json
        capture.json
        request.json
        scan.json
        initial-pool.bin
        value-observations.jsonl
        windows.cersnap/
```

Each entry contains the sanitized snapshot and metadata needed to interpret it.
Retain the snapshot's manifest, referenced frame directories and all referenced
members, including empty required members. Preserve candidate-to-window mappings,
discovery values, captured bytes, validity masks, region observations, annotations,
query parameters, and completeness flags. Additional collection receipts such as
`operation.json`, `snapshot-request.json`, and `region-capability.json` may be
included after sanitization when they help document the capture.

Keep runtime logs, writer locks, pending files, original private configurations,
executables, launchers, training scripts, generated models, and training outputs
outside this archive. The repository's narrow JSONL exceptions allow static
snapshot metadata here; they do not establish that a file has been sanitized.

## Archive metadata

Each case's `archive.json` records:

- Its anonymous case identifier and, when available, an anonymous session/group
  identifier that preserves relationships between related captures.
- The collector/module, snapshot format version, tool versions or hashes when
  available, and the query type and value.
- The annotation status, completeness status, and references to the accompanying
  metadata. Preserve their original meaning rather than assuming a fully labeled
  or fully readable pool.
- Which identity, path, timestamp, or payload fields were changed, the method used,
  and any resulting loss of information. Keep replacement mappings private.
- Whether payload bytes were preserved or modified. If bytes were modified,
  describe the affected ranges, any redaction mask, and the reader behavior needed
  to exclude replacement bytes from observations.
- Integrity checksums for the other published files and any format/readability
  checks actually performed, including the tool/version, result, and limitations.

Use relative archive references. Do not include original sensitive values in the
sanitization description. Archive metadata describes the published copy; it does
not prescribe a training configuration, data split, model, or evaluation procedure.

## Sanitization and interpretation

Identity and path redaction must preserve required field types and consistent
references across the request, capture, scan, manifest, and frame metadata.
Candidate addresses, window bounds, region bounds, and allocation bases are data
relationships, not process IDs. Changing them requires preserving their mappings
and documenting any effect on pointer-related or address-related features.

Inspect payload bytes as well as metadata for sensitive content. Removing paths
or secrets from JSON alone does not establish that captured memory is suitable
for publication. Payload redaction is a change to the observed data: preserve
byte offsets, record the affected ranges, and do not present replacement bytes as
valid original observations. A separate redaction mask requires consumer tooling
that understands it; existing readers do not automatically apply an added mask.

After changing files, update dependent checksums, byte counts, observations and
statistics where affected, and verify the published copy. Newly computed hashes
establish consistency of that copy, not authenticity of the original capture.
Document checks on the original capture separately from checks on the public copy.

An operator-confirmed positive leaves other candidates unlabeled, not confirmed
negative. Preserve `not_in_pool` outcomes. Pending or unlabeled captures must not
be presented as annotated archive entries.
Keep discovery, byte-capture and region-metadata completeness distinct. Unreadable
bytes and undefined region fields are missing observations, not measured zeroes.

## Format references

- [Initial f32 pool and snapshot contract](../../docs/cer_initial_pool_snapshot.md)
- [Module2 u32 pool and snapshot contract](../../docs/cer_module2_pool_snapshot.md)

Compatibility with a particular reader is an entry-specific observation, not an
archive-wide promise. For example, the current Module2 analyzer checks provenance
and checksums, accepts u32=3 cases, and uses a recorded CER path to locate its SDK
unless the consumer supplies `--sdk-path`. Path redaction may therefore require
consumer configuration even when the snapshot's data is otherwise unchanged.
