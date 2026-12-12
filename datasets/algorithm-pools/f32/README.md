# Module1 f32 candidate-pool archive

This series archives sanitized, annotated CER V3 snapshots from an exact f32=100
initial scan. It contains 16 cases, 214,077 candidate records, and 16
operator-confirmed positive labels. These are preserved observations for
independent inspection and reuse.

This directory provides data and metadata only. It does not provide or manage a
training workflow, including training through tools distributed with this
repository. Consumers independently choose and configure tools, dependencies,
input adapters, data splits, training, evaluation, and interpretation. See the
[archive policy](../README.md) for the shared scope.

## First-batch selection

The local inventory contained 31 f32 captures. All 23 annotated V3 captures were
considered, including captures with incomplete candidate discovery. Eight other
captures were outside that schema/annotation selection. Among the 23:

| Disposition | Cases | Meaning |
| --- | ---: | --- |
| Included | 16 | Sanitized copies passed the recorded checks |
| Omitted as duplicate | 1 | Same candidate, window, region, and label observations |
| Held outside the archive | 6 | Unresolved path-like or URL-like payload matches |

Deduplication compares candidate addresses, selection and window mappings,
discovery values, captured bytes, validity masks, scan-block mappings, module and
region metadata, query, completeness, labels, and value observations. Point
timestamps are excluded from that comparison. Original locations, identities,
and exclusion mappings remain private. Held captures are absent from this tree;
their payloads have not been replaced with synthetic bytes.

| Completeness property | Complete | Incomplete |
| --- | ---: | ---: |
| Candidate discovery | 8 | 8 |
| Window-byte capture | 6 | 10 |
| Region metadata | 16 | 0 |
| All three properties | 1 | 15 |

Each case retains its own flags in `capture.json` and the snapshot frame.
`eligible_for_complete_pool_evaluation` is the collector's discovery-specific
flag: it does not imply complete window bytes or full labels. Incomplete discovery
does not establish the absence of candidates outside the recorded pool.

## Files and labels

`catalog.json` lists cases and aggregate counts. `SHA256SUMS.txt` covers every
other file in this series, including metadata, documentation, and Git rules.
Each anonymous `case-*` directory contains:

| File or directory | Contents |
| --- | --- |
| `archive.json` | Sanitization, selection context, validation, and member hashes |
| `annotation.json` | One operator-confirmed positive; other candidates are unlabeled |
| `capture.json` | Query, candidate counts, completeness, and observation hashes |
| `scan.json` | Sanitized scan metadata and discovery statistics |
| `operation.json` | Historical capture/annotation completion receipt |
| `region-capability.json` | Sanitized region-query capability receipt |
| `snapshot-request.json` | Sanitized snapshot request |
| `initial-pool.bin` | Little-endian u64 candidate addresses without a header |
| `value-observations.jsonl` | Discovery/capture values, validity, and relative intervals |
| `windows.cersnap/manifest.json` | CER V3 manifest and frame hash |
| `windows.cersnap/frame-00000000/` | Frame metadata and all seven referenced members |

The frame members are `frame.json`, `blocks.jsonl`, `scan-blocks.jsonl`,
`sources.jsonl`, `data.bin`, `valid.bin`, `selection.bin`, and `discovery.bin`.
The empty `sources.jsonl` remains present because the format requires it.
No executables, SDKs, training scripts, models, runtime logs, writer locks, or
pending files are distributed in this archive.

For the current algorithm regression, the default is to match only the
`labeled` candidate identified by `annotation.json` with `status: "labeled"`.
It is the sole candidate considered for matching in each case.

All 16 confirmed positives occur in their recorded pools. Other candidates are
unlabeled; they are not confirmed negatives. Candidate records from different
cases are not asserted to be unique examples. `session_group` is null because
reliable grouping has not been established. Anonymous case IDs do not establish
capture order, independent sessions, or an appropriate training/evaluation split.

## Sanitization and preserved meaning

PID fields use consistent case-local synthetic integers. Process creation times
and scan handles use synthetic integer 1. Snapshot outputs use `windows.cersnap`,
scan roots use a relative dot, and the frame directory has a fixed anonymous
name. Every point timestamp is shifted by the same private origin within its
case; time intervals and measured durations remain unchanged. Absolute capture
times and cross-case temporal relationships are unavailable.

Candidate addresses, window bounds, region bounds, allocation bases, module
bases, discovery values, payload bytes, and validity masks are unchanged. These
addresses preserve relationships within the observations; they are not reusable
live-process locations. Unreadable bytes retain their original validity markers
and must not be interpreted as measured zeroes. No payload-redaction mask is
needed for this batch because no payload bytes were modified.

Metadata string values and binary members were screened for local paths, known
local identifiers, email addresses, URLs, private-key headers, selected token
formats, and credential assignments. Binary screening covers byte patterns and
ASCII text represented in UTF-16LE/BE. This is bounded pattern screening; it does
not establish absence of all sensitive data or cover arbitrary encodings,
compressed content, or secrets without recognizable structure.

## Validation and portability

The original 23 selected snapshots passed the CER native verifier. Each included
copy was then checked with CER 0.7.0 and its Python snapshot SDK. The collector
version recorded in the snapshots remains 0.6.2. Validator executable/SDK hashes
and actual results are recorded in each `archive.json`.

The preparation also checked candidate/selection/discovery alignment, observation
values and masks against window bytes, annotation membership, completeness
consistency, and source-file preservation. Public observation fingerprints match
their originals. Required members, including empty members, are retained.
Changed JSON/JSONL hashes, frame hashes, file lengths, observation hashes, and
frame file-byte totals were recomputed. These checks establish internal
consistency and observed reader compatibility, not authenticity of the original
capture or compatibility with every consumer tool.

The scoped `.gitattributes` preserves exact JSON/JSONL and binary bytes through
Git checkout. Keep the directory structure and member contents intact when
copying an entry. Consumers may choose CER or another compatible reader and must
configure their own installation; original executable and filesystem locations
are not supplied. Verification and offline reading do not require a live process.

The snapshot format and label semantics are described in the
[Module1 capture contract](../../../docs/cer_initial_pool_snapshot.md).
