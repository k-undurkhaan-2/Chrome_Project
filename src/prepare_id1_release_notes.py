"""Render candidate Release text from canonical notes and curated evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import quote


REPOSITORY_URL = "https://github.com/k-undurkhaan-2/Chrome_Project"


def render(source_root: Path, candidate_dir: Path, evidence_commit: str) -> str:
    manifest = json.loads((candidate_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest["schema"] != "id1-release-candidate/v1":
        raise ValueError("Unsupported candidate manifest schema.")
    version, commit = manifest["version"], manifest["source_commit"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid release version.")
    if not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (commit, evidence_commit)):
        raise ValueError("Use complete source and evidence commit SHAs.")
    evidence_path = manifest["evidence_path"]
    expected_path = (r"reports/20[0-9]{2}-[0-9]{2}-[0-9]{2}/id1-v"
                     + re.escape(version) + r"-release/candidates/candidate-[0-9]{3}")
    if (not re.fullmatch(expected_path, evidence_path)
            or evidence_path.rsplit("/", 1)[-1] != manifest["candidate"]):
        raise ValueError("Invalid candidate evidence path.")
    notes_path = source_root / "docs/releases" / f"v{version}.md"
    notes_bytes = notes_path.read_bytes()
    if hashlib.sha256(notes_bytes).hexdigest() != manifest["release_notes_sha256"]:
        raise ValueError("Release notes differ from the candidate source; use its clean export.")
    assets = manifest["assets"]
    expected_assets = {f"armedforces-io-v{version}-cpp-id1-win-x64.zip",
                       f"armedforces-io-v{version}-ct-id1-ce76-lua53.zip"}
    if len(assets) != 2 or {asset["name"] for asset in assets} != expected_assets:
        raise ValueError("Expected exactly the C++ and CT release assets.")
    if not all(re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]) for asset in assets):
        raise ValueError("Invalid asset SHA-256.")
    checksums = "".join(f"{asset['sha256']}  {asset['name']}\n" for asset in assets)
    if (candidate_dir / "SHA256SUMS.txt").read_text(encoding="utf-8") != checksums:
        raise ValueError("Checksum file does not match the candidate manifest.")

    def pin_link(match: re.Match) -> str:
        target = match[1]
        if "://" in target or target.startswith("#"):
            return match[0]
        path, separator, anchor = target.partition("#")
        resolved = posixpath.normpath("docs/releases/" + path)
        if not resolved.startswith("docs/") or not (source_root / resolved).is_file():
            raise ValueError(f"Unresolved documentation link: {target}")
        return f"]({REPOSITORY_URL}/blob/{commit}/{quote(resolved)}{separator}{anchor})"

    notes = re.sub(r"\]\(([^)]+)\)", pin_link, notes_bytes.decode("utf-8")).rstrip()
    evidence_url = f"{REPOSITORY_URL}/blob/{evidence_commit}/{quote(evidence_path)}"
    rows = []
    for name, result in manifest["validation"]["suites"].items():
        passed = result["tests"] - result["failures"] - result["errors"] - result["skipped"]
        rows.append(f"| {name} | {passed} | {result['failures']} | {result['errors']} | {result['skipped']} |")
    return notes + f"""

## Candidate evidence

Candidate: `{manifest['candidate']}`. Source commit:
[`{commit}`]({REPOSITORY_URL}/commit/{commit}). Both packages identify this source.
The separate [validation record]({evidence_url}/VALIDATION.md) and
[manifest]({evidence_url}/manifest.json) record the tested environments, CE smoke
result and manual-acceptance scope. Automated results do not extend that scope.

| Suite | Passed | Failed | Errors | Skipped |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

## SHA-256

```text
{checksums}```
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-dir", type=Path, required=True)
    parser.add_argument("--evidence-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    content = render(Path(__file__).resolve().parents[1], args.candidate_dir, args.evidence_commit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        output.write(content)
    print(args.output.resolve())


if __name__ == "__main__":
    main()
