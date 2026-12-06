"""Build a native CE 7.6 / Lua 5.3 ID1 table or a portable release package."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


MODULES = ("ce_mvp.lua", "mvp0_candidate_report.lua", "mvp0_foundlist_collector.lua",
           "mvp0_frozen_choice.lua", "mvp0_context_choice.lua")
CONFIG_MARKER = "local config_path=nil -- CE_MVP_CONFIG_PATH"
SOURCES_MARKER = "local sources={} -- CE_MVP_SOURCES"


def lua_path(path: str) -> str:
    if not path or any(ord(c) < 32 for c in path):
        raise ValueError("INVALID_CONFIG_PATH")
    return '"' + "".join(f"\\{byte:03d}" for byte in path.encode("utf-8")) + '"'


def lua_source(source: str) -> str:
    equals = "===="
    while "]" + equals + "]" in source:
        equals += "="
    # Lua skips the first newline in a long string, preserving source contents.
    return "[" + equals + "[\n" + source + "]" + equals + "]"


def prepare(source_dir: Path, output: Path | None = None, *, portable: bool = False) -> Path:
    source_dir = source_dir.resolve(strict=True)
    sources = {name: (source_dir / name).read_text(encoding="utf-8") for name in MODULES}
    template = (source_dir / "ce_mvp.CT").read_text(encoding="utf-8")
    for marker in (CONFIG_MARKER, SOURCES_MARKER):
        if template.count(marker) != 1:
            raise ValueError("INVALID_CT_TEMPLATE: " + marker)
    output = output or source_dir / "ce_mvp.local.CT"
    if output.is_symlink():
        raise ValueError("OUTPUT_IS_SYMLINK")
    output = output.absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    config = output.parent / "ce_mvp_config.local.lua"
    embedded = "local sources={\n" + ",\n".join(
        "  ['" + name + "']=" + lua_source(source) for name, source in sources.items()
    ) + "\n}"
    # Close/reopen XML CDATA if a module itself contains its terminator.
    embedded = embedded.replace("]]>", "]]]]><![CDATA[>")
    # An empty fallback requires the opened CT's directory; no build-machine
    # path is embedded in a release table. Local builds retain their fallback.
    fallback = "''" if portable else lua_path(config.as_posix())
    rendered = template.replace(CONFIG_MARKER, "local config_path=" + fallback)
    rendered = rendered.replace(SOURCES_MARKER, embedded)
    ET.fromstring(rendered)
    output.write_bytes(rendered.encode("utf-8"))
    return output


def package(source_dir: Path, output_dir: Path, version: str, source_commit: str) -> Path:
    """Build from public inputs only, refusing to reuse an output directory."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("INVALID_RELEASE_VERSION")
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise ValueError("INVALID_SOURCE_COMMIT")
    source_dir = source_dir.resolve(strict=True)
    repository = source_dir.parent
    header = (source_dir / "id1/version.hpp").read_text(encoding="utf-8")
    runtime = (source_dir / "ce_mvp.lua").read_text(encoding="utf-8")
    algorithm = json.loads((source_dir / "id1/algorithm.json").read_text(encoding="utf-8"))
    if (f'#define ID1_VERSION_STRING "{version}"' not in header
            or f"local version, model_name = '{version}', '{algorithm['ranking_model']}'" not in runtime
            or f'#define ID1_RANKING_MODEL "{algorithm["ranking_model"]}"' not in header):
        raise ValueError("RELEASE_METADATA_MISMATCH")
    if output_dir.is_symlink() or (output_dir.exists() and any(output_dir.iterdir())):
        raise ValueError("RELEASE_OUTPUT_NOT_EMPTY")
    table = prepare(source_dir, output_dir / "ce_mvp.local.CT", portable=True)
    config = (source_dir / "ce_mvp_config.example.lua").read_bytes()
    for name in ("ce_mvp_config.local.lua", "ce_mvp_config.example.lua"):
        (output_dir / name).write_bytes(config)
    (output_dir / "README.md").write_bytes((repository / "docs/ce_mvp_quickstart.md").read_bytes())
    (output_dir / "LICENSE").write_bytes((repository / "LICENSE").read_bytes())
    inputs = ["src/ce_mvp.CT", "src/prepare_ce_mvp.py", "src/ce_mvp_config.example.lua",
              "src/id1/version.hpp", "src/id1/algorithm.json", "docs/ce_mvp_quickstart.md",
              "LICENSE", *("src/" + name for name in MODULES)]
    files = (table.name, "ce_mvp_config.local.lua", "ce_mvp_config.example.lua", "README.md", "LICENSE")
    receipt = {
        "schema": "ct-id1-build/v1", "version": version, "package_kind": "release",
        "source_commit": source_commit, "algorithm": algorithm,
        "host": "Cheat Engine 7.6 x64", "lua_version": "5.3", "platform": "Windows x64",
        "config_resolution": "opened_table_directory",
        "table_sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
        "sources": {name: hashlib.sha256((repository / name).read_bytes()).hexdigest() for name in inputs},
        "files": {name: hashlib.sha256((output_dir / name).read_bytes()).hexdigest() for name in files},
    }
    (output_dir / "build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    archive = output_dir / f"armedforces-io-v{version}-ct-id1-ce76-lua53.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        for name in (*files, "build.json"):
            bundle.write(output_dir / name, name)
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Output CT path for a local table-only build.")
    parser.add_argument("--package-dir", type=Path, help="Empty output directory for a release ZIP.")
    parser.add_argument("--release-version", help="Product version without the v prefix.")
    parser.add_argument("--source-commit", help="Full commit SHA of the clean source export.")
    args = parser.parse_args()
    if args.package_dir:
        if args.output or not args.release_version or not args.source_commit:
            parser.error("--package-dir requires --release-version and --source-commit; omit --output")
    elif args.release_version or args.source_commit:
        parser.error("release metadata requires --package-dir")
    try:
        source = Path(__file__).resolve().parent
        output = (package(source, args.package_dir, args.release_version, args.source_commit)
                  if args.package_dir else prepare(source, args.output))
    except (OSError, ValueError, ET.ParseError) as exc:
        raise SystemExit(f"CE_MVP_PREPARE_FAILED: {exc}") from exc
    print(f"Prepared: {output}")
    print("Open this CT in CE and check ID1. Keep ce_mvp_config.local.lua beside it.")
    print("All runtime Lua is embedded; Python and repository modules are not needed in CE.")


if __name__ == "__main__":
    main()
