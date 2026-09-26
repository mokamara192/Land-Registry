"""Freeze an explicitly reviewed pip report using wheel hashes from exact PyPI releases.

Run only after reviewing requirements.in and a new dependency-install-report.json.
This does not choose versions, install packages or automatically upgrade dependencies.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

BASE = Path(__file__).resolve().parents[1]


def release(entry):
    name, version = entry["metadata"]["name"], entry["metadata"]["version"]
    url = f"https://pypi.org/pypi/{quote(name, safe='')}/{quote(version, safe='')}/json"
    with urlopen(url, timeout=30) as response:
        metadata = json.load(response)
    wheels = [
        item
        for item in metadata["urls"]
        if item["packagetype"] == "bdist_wheel" and not item["yanked"]
    ]
    hashes = sorted({item["digests"]["sha256"] for item in wheels})
    installed = entry["download_info"]["archive_info"]["hashes"]["sha256"]
    if not hashes or installed not in hashes:
        raise ValueError(f"Installed artifact missing from reviewed wheel release: {name}")
    return (
        name.lower(),
        version,
        hashes,
        dict(
            name=name,
            version=version,
            source=url,
            installed_sha256=installed,
            requires_python=metadata["info"]["requires_python"],
        ),
    )


def main():
    report = json.loads((BASE / "dependency-install-report.json").read_text(encoding="utf-8"))
    with ThreadPoolExecutor(max_workers=6) as pool:
        packages = sorted(pool.map(release, report["install"]))
    lines = [
        "# Resolved 2026-09-24; Python 3.14.7 / Windows x64 validated.",
        "# All non-yanked wheels for these exact releases; other platforms require validation.",
        "# Install with --require-hashes --only-binary=:all:. Includes development test tools.",
    ]
    for name, version, hashes, _ in packages:
        lines.append(f"{name}=={version} \\")
        lines.extend(
            f"    --hash=sha256:{digest}" + (" \\" if i < len(hashes) - 1 else "")
            for i, digest in enumerate(hashes)
        )
    (BASE / "requirements.lock").write_text("\n".join(lines) + "\n", encoding="utf-8")
    output = BASE.parents[1] / "docs/phase-5/dependencies.json"
    output.write_text(
        json.dumps(
            dict(
                validated_platform="Windows x64 / CPython 3.14.7",
                reviewed_at="2026-09-24",
                packages=[p[3] for p in packages],
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Locked {len(packages)} exact releases; installed wheel hashes match PyPI metadata.")


if __name__ == "__main__":
    main()
