"""Report GuardDog findings for new or updated registry package versions."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urlsplit

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

MANIFESTS = {
    "npm": "frontend/package-lock.json",
    "pypi": "backend/requirements.txt",
}
NPM_NAME = re.compile(r"(?:@[a-zA-Z0-9._-]+/)?[a-zA-Z0-9._-]+")
NPM_VERSION = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.+-]+)?")
RULE_NAME = re.compile(r"[a-zA-Z0-9._-]+")
Package = tuple[str, str]


def npm_packages(text: str) -> tuple[set[Package], int]:
    packages = set()
    skipped = 0
    for path, entry in json.loads(text or "{}").get("packages", {}).items():
        if not path:
            continue
        name = entry.get("name") or path.rsplit("node_modules/", 1)[-1]
        version = entry.get("version", "")
        resolved = urlsplit(entry.get("resolved", ""))
        archive = f"{name.split('/')[-1]}-{version}.tgz"
        if (
            NPM_NAME.fullmatch(name)
            and NPM_VERSION.fullmatch(version)
            and resolved.scheme == "https"
            and resolved.netloc == "registry.npmjs.org"
            and unquote(resolved.path) == f"/{name}/-/{archive}"
            and not resolved.query
            and not resolved.fragment
        ):
            packages.add((name, version))
        else:
            skipped += 1
    return packages, skipped


def pypi_packages(text: str) -> tuple[set[Package], int]:
    packages = set()
    skipped = 0
    for line in text.splitlines():
        value = line.partition("#")[0].strip()
        if not value:
            continue
        try:
            requirement = Requirement(value)
        except InvalidRequirement:
            skipped += 1
            continue
        specs = list(requirement.specifier)
        if (
            requirement.url
            or len(specs) != 1
            or specs[0].operator != "=="
            or "*" in specs[0].version
        ):
            skipped += 1
            continue
        packages.add((canonicalize_name(requirement.name), specs[0].version))
    return packages, skipped


def manifest_at(path: str, commit: str) -> str:
    present = subprocess.run(
        ["git", "ls-tree", "--name-only", commit, "--", path],
        check=True,
        capture_output=True,
        text=True,
    )
    if not present.stdout:
        return ""
    return subprocess.run(
        ["git", "show", f"{commit}:{path}"], check=True, capture_output=True, text=True
    ).stdout


def scan(ecosystem: str, package: Package) -> tuple[str, bool]:
    name, version = package
    label = f"`{name}@{version}`"
    try:
        result = subprocess.run(
            [
                "guarddog",
                ecosystem,
                "scan",
                "--version",
                version,
                "--output-format",
                "json",
                "--",
                name,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )
        report = json.loads(result.stdout)
        count = report["issues"]
        if not isinstance(count, int) or report.get("errors"):
            raise ValueError("Incomplete GuardDog scan")
        rules = ", ".join(
            f"`{rule}`"
            for rule, matches in sorted(report.get("results", {}).items())
            if matches and RULE_NAME.fullmatch(rule)
        )
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError):
        return f"- {label} — scan incomplete.", False
    suffix = f" ({rules})" if count and rules else ""
    return f"- {label} — {count} findings{suffix}", True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline")
    parser.add_argument("--ecosystem", choices=("all", *MANIFESTS), default="all")
    args = parser.parse_args()
    if args.baseline and not re.fullmatch(r"[0-9a-f]{40}", args.baseline):
        parser.error("expected the baseline commit SHA")

    lines = ["## GuardDog dependency review"]
    failures = 0
    for ecosystem, path in MANIFESTS.items():
        if args.ecosystem not in {"all", ecosystem}:
            continue
        parse = npm_packages if ecosystem == "npm" else pypi_packages
        manifest = Path(path)
        packages, skipped = parse(manifest.read_text() if manifest.exists() else "")
        if args.baseline and args.baseline != "0" * 40:
            old, _ = parse(manifest_at(path, args.baseline))
            packages -= old

        lines += ["", f"### {ecosystem}", ""]
        if skipped:
            lines.extend((f"{skipped} non-registry or unpinned entries excluded.", ""))
        if not packages:
            lines.append("No eligible package versions to scan.")
            continue

        with ThreadPoolExecutor(max_workers=4) as pool:
            for line, completed in pool.map(
                lambda item: scan(ecosystem, item), sorted(packages)
            ):
                lines.append(line)
                failures += not completed

    output = "\n".join(lines) + "\n"
    print(output, end="")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as stream:
            stream.write(output)
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
