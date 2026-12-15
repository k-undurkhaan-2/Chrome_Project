# Module2 u32 candidate-pool archive

This series contains 19 sanitized CER V3 candidate pools from exact
u32=3 scans, with 12,437,599 candidate records and 19 operator-confirmed
positive labels. Only captures whose annotation status is `labeled` are included.
The inventory contained 23 u32 captures; one `unlabeled` and three `pending`
captures are excluded. Each selected pool is retained in full, including the
other candidates, which remain unlabeled rather than confirmed negatives.

This is a data archive for independent inspection and reuse. It does not provide
or manage a training workflow. Consumers choose their own readers, dependencies,
data splits, training and evaluation. See the [shared archive policy](../README.md).

## Packaging and files

`catalog.json` identifies every case, its counts, completeness, and ordered ZIP
parts. `SHA256SUMS.txt` covers every other published file in this series,
including documentation and Git rules. Each part is at most 90 MiB. There are
19 parts totaling 929,174,537 compressed bytes.
Even a one-part case uses the `.zip.part001` suffix; larger archives continue
with `.part002`, `.part003`, and so on. Parts are pieces of one ordinary ZIP,
not independently extractable ZIP files. No Git LFS client is required.

Each public `case-*` directory exposes three files for review without unpacking:

| File | Meaning |
| --- | --- |
| `archive.json` | Query, annotation, completeness, sanitization, validation, and hashes of every other expanded member |
| `annotation.json` | The unchanged positive-label semantics and candidate key |
| `redactions.json` | Payload byte offsets, lengths, screening-rule categories, and invalidated-byte counts; no original text |

The expanded ZIP contains those files plus `capture.json`, `request.json`,
`scan.json`, `operation.json`, `region-capability.json`, `snapshot-request.json`,
`initial-pool.bin`, `value-observations.jsonl`, and `windows.cersnap/`.
The snapshot contains its manifest and `frame-00000000/` with `frame.json`,
`blocks.jsonl`, `scan-blocks.jsonl`, `sources.jsonl`, `data.bin`, `valid.bin`,
`selection.bin`, and `discovery.bin`. Empty required members remain present.
Runtime logs, private source mappings, executables, SDKs, training scripts and
generated models are not included.

## Restore and verify

Run the following PowerShell from the repository root. It verifies the series
manifest, joins parts in catalog order, checks each assembled ZIP, extracts into
a new dated report directory, and verifies every expanded member. Adjust the
input/output locations if the archive was copied elsewhere. The restored pools
need several GiB of free space; the report directory must not already exist.

```powershell
$seriesRoot = (Resolve-Path 'datasets/algorithm-pools/u32').Path
$restoreRoot = Join-Path (Get-Location).Path (Join-Path (Join-Path 'reports' (Get-Date -Format 'yyyy-MM-dd')) 'u32-restored')
if (Test-Path -LiteralPath $restoreRoot) { throw 'Choose a new restore directory.' }
$catalog = Get-Content -LiteralPath (Join-Path $seriesRoot 'catalog.json') -Raw | ConvertFrom-Json
foreach ($line in Get-Content -LiteralPath (Join-Path $seriesRoot 'SHA256SUMS.txt')) {
    $expected, $relative = $line -split '  ', 2
    $actual = (Get-FileHash -LiteralPath (Join-Path $seriesRoot $relative) -Algorithm SHA256).Hash
    if ($actual -ne $expected) { throw "Checksum mismatch: $relative" }
}
New-Item -ItemType Directory -Path $restoreRoot -ErrorAction Stop | Out-Null
foreach ($case in $catalog.cases) {
    $joinedPath = Join-Path $restoreRoot ($case.case_id + '.zip')
    $joinedStream = [IO.File]::Create($joinedPath)
    try {
        foreach ($part in $case.packaging.parts) {
            $partStream = [IO.File]::OpenRead((Join-Path $seriesRoot $part.path))
            try { $partStream.CopyTo($joinedStream) } finally { $partStream.Dispose() }
        }
    } finally { $joinedStream.Dispose() }
    if ((Get-FileHash -LiteralPath $joinedPath -Algorithm SHA256).Hash -ne $case.packaging.archive_sha256) {
        throw "ZIP checksum mismatch: $($case.case_id)"
    }
    Expand-Archive -LiteralPath $joinedPath -DestinationPath $restoreRoot
    $caseRoot = Join-Path $restoreRoot $case.case_id
    if ((Get-FileHash -LiteralPath (Join-Path $caseRoot 'archive.json') -Algorithm SHA256).Hash -ne $case.archive_sha256) {
        throw "Metadata checksum mismatch: $($case.case_id)"
    }
    $metadata = Get-Content -LiteralPath (Join-Path $caseRoot 'archive.json') -Raw | ConvertFrom-Json
    foreach ($member in $metadata.files) {
        $memberPath = Join-Path $caseRoot $member.path
        if ((Get-Item -LiteralPath $memberPath).Length -ne $member.bytes -or
            (Get-FileHash -LiteralPath $memberPath -Algorithm SHA256).Hash -ne $member.sha256) {
            throw "Member mismatch: $($case.case_id)/$($member.path)"
        }
    }
}
```

The same parts can be concatenated in catalog order with another binary-safe
tool and extracted with a ZIP64-capable reader. Do not use text concatenation.
Compression and splitting are lossless relative to the sanitized files; they
do not restore information removed by sanitization. Hashes establish consistency
of this archive, not authenticity of the original memory capture.

## Labels, format and completeness

`initial-pool.bin` contains sorted little-endian u64 addresses without a header.
The discovery value is the four bytes `03 00 00 00`. Candidate keys use
`address:<16-digit-uppercase-hex>:04`. For matching the confirmed positive, use
the candidate identified by `annotation.json`. All 19 positive addresses occur
in their corresponding initial pools; other candidates are not negative labels.

| Property | Complete cases | Incomplete cases |
| --- | ---: | ---: |
| Candidate discovery | 18 | 1 |
| Window-byte availability | 0 | 19 |
| Region metadata | 19 | 0 |
| All three | 0 | 19 |

`eligible_for_complete_pool_evaluation` describes discovery coverage only.
Respect the native byte-validity bitmap and `win32.valid_fields`; unavailable
bytes and undefined region fields are missing observations, not measured zeroes.
Discovery and window capture occur at different times. Changed values remain
in the pool. Repeated records across cases are not asserted to be independent.
`session_group` is null and case identifiers do not establish capture order.

## Sanitization

Target and host PIDs, process creation times, scan handles, run IDs, local paths,
and absolute point timestamps are replaced with type-compatible anonymous
values. One private time origin is subtracted consistently per case, preserving
relative intervals and measured durations. Tool hashes are preserved, while
executable names are generic relative placeholders rather than bundled tools.
Private source-to-case mappings remain outside this archive.

Payload screening identified text runs containing local paths, known local
identifiers, email addresses, URLs, private-key headers, selected token formats,
or credential assignments. Matched ASCII and UTF-16 ASCII text runs are replaced
with zero bytes, and every corresponding native validity bit is cleared.
`redactions.json` records the exact ranges and categories. Replacement zeroes
are unavailable observations and must never be treated as measured values.
Existing CER readers honor these native validity bits; a separate mask adapter
is not required.

Across this series, 412,294 payload bytes were replaced,
including 412,293 previously valid bytes.
9 candidate scalar observations
were affected. Candidate addresses, selection/window mappings, discovery values,
annotations and region address relationships are preserved. Payload bytes outside
the recorded ranges are unchanged. Public scalar observations, readable-byte and
valid-record counts, hashes, lengths and completeness are recomputed. Original
read-attempt and read-transferred counters describe historical collection work,
not current public byte availability.

Screening is bounded and cannot prove absence of all sensitive content. It does
not cover arbitrary encodings, compressed content or unstructured secrets. A
pattern match is handled conservatively and need not be a genuine credential.
Pool, selection and discovery binaries are validated numeric structures; textual
coincidences in those encodings are not interpreted as captured strings.

## Validation

Every original and sanitized snapshot passed the CER 0.7.0 native verifier.
Every sanitized snapshot also passed its Python SDK verifier. Per-case metadata
records validator hashes; the collector's recorded version remains unchanged.
Validation checked candidate mappings, request provenance, label membership,
source observations against raw bytes and masks, redaction ranges, source-file
preservation, and decompressed ZIP member hashes. The byte-preserving Git rules
protect checksums through checkout. Reading and verification need no live process.
