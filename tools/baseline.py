#!/usr/bin/env python3
"""Reproducible LilyPond baseline (task 01.01). Python standard library only.

  fetch   download the pinned official binaries into .cache/ and check SHA-256
  render  compile the corpus into baseline/output (refuses to overwrite)
  verify  re-render into a temporary directory and compare with the manifest; with
          --with-adapter the SMuFL adapter is included but not switched on, and the
          output must still be the same (contract 01.03, section 5)
"""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "baseline"
CACHE = ROOT / ".cache"
MANIFEST = BASELINE / "manifest.json"
API = "https://gitlab.com/api/v4/projects/lilypond%2Flilypond/packages/generic/lilypond"
ADAPTER = ROOT / "adapter" / "ly" / "smufl" / "smufl.ily"
FORMATS = ("svg", "pdf")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pins():
    return load(BASELINE / "pins.json")["lilypond"]["releases"]


def host_key():
    return f"{platform.system().lower()}-{platform.machine()}"


def package_key():
    """Upstream package to use on this host (see packagePlatform in pins.json)."""
    overrides = load(BASELINE / "pins.json")["lilypond"].get("packagePlatform", {})
    return overrides.get(host_key(), host_key())


def binary(version):
    return CACHE / "lilypond" / version / package_key() / f"lilypond-{version}" / "bin" / "lilypond"


def clean_env():
    """Minimal environment, so that user configuration does not leak in."""
    env = {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C",
           "SOURCE_DATE_EPOCH": "0", "TZ": "UTC"}
    for name in ("HOME", "TMPDIR"):
        if name in os.environ:
            env[name] = os.environ[name]
    return env


def scrub(text):
    return text.replace(str(ROOT), "<repo>").replace(str(Path.home()), "<home>")


def run(command, cwd=None):
    return subprocess.run(command, cwd=cwd, env=clean_env(), capture_output=True,
                          text=True, errors="replace", timeout=600)


def fetch(_args):
    key = package_key()
    for version, release in pins().items():
        package = release["packages"].get(key)
        if package is None:
            sys.exit(f"no pinned package for {key}; add it to baseline/pins.json")
        archive = CACHE / "downloads" / package["file"]
        archive.parent.mkdir(parents=True, exist_ok=True)
        if not archive.exists():
            url = f"{API}/{version}/{package['file']}"
            print(f"downloading {url}")
            partial = archive.with_suffix(".part")
            # curl: verifies TLS against the system trust store (some Python
            # installs ship without CA certificates).
            subprocess.run(["curl", "--fail", "--location", "--proto", "=https",
                            "--max-filesize", str(package["size"]),
                            "--output", str(partial), url], check=True)
            partial.rename(archive)
        digest = sha256(archive)
        if digest != package["sha256"] or archive.stat().st_size != package["size"]:
            sys.exit(f"checksum/size mismatch for {archive.name}: {digest}")
        print(f"{archive.name}: sha256 OK")
        target = CACHE / "lilypond" / version / package_key()
        if not binary(version).exists():
            target.mkdir(parents=True, exist_ok=True)
            with tarfile.open(archive) as tar:
                tar.extractall(target, filter="data")
        print(f"{version}: {binary(version).relative_to(ROOT)}")


def render_into(version, outdir, include=None):
    """Compile every corpus file to SVG and PDF; return one record per run.

    ``include`` is a file read before every source, without touching the sources."""
    records = []
    for source in sorted((BASELINE / "corpus").glob("*.ly")):
        for fmt in FORMATS:
            target = outdir / fmt
            target.mkdir(parents=True, exist_ok=True)
            args = [f"--{fmt}", "-dno-point-and-click",
                    *([f"-dinclude-settings={include}"] if include else []),
                    "-o", str(target / source.stem), source.name]
            result = run([str(binary(version)), *args], cwd=source.parent)
            produced = target / f"{source.stem}.{fmt}"
            log = scrub(result.stdout + result.stderr)
            records.append({
                "source": source.name,
                "format": fmt,
                "command": scrub(f"lilypond {' '.join(args)}"),
                "exitCode": result.returncode,
                "warnings": len(re.findall(r"\bwarning:", log)),
                "file": produced.name if produced.exists() else None,
                "log": log,
            })
    return records


def content_hash(path):
    """Hash used for comparisons. PDF files carry run-dependent identifiers and
    dates, so only their inflated page/font streams are hashed."""
    data = path.read_bytes()
    if path.suffix != ".pdf":
        return hashlib.sha256(data).hexdigest()
    digest = hashlib.sha256()
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            stream = zlib.decompress(match.group(1))
        except zlib.error:
            stream = match.group(1)
        if b"<?xpacket" in stream or b"/XRef" in stream:
            continue
        digest.update(stream)
    return digest.hexdigest()


def tool_version(*command):
    if shutil.which(command[0]) is None:
        return None
    result = subprocess.run(command, capture_output=True, text=True, errors="replace")
    lines = (result.stdout or result.stderr).strip().splitlines()
    return scrub(lines[0]) if lines else None


def toolchain():
    return {
        "platform": host_key(),
        "os": f"macOS {platform.mac_ver()[0]}" if platform.mac_ver()[0]
              else platform.platform(),
        "python": platform.python_version(),
        "tools": {name: tool_version(name, "--version") for name in (
            "git", "clang", "gcc", "make", "autoconf", "bison", "flex",
            "pkg-config", "guile", "gs", "fontforge", "mf", "mpost",
            "texi2any", "t1asm", "meson", "ninja")},
    }


def render(args):
    outroot = BASELINE / "output"
    if outroot.exists() and not args.force:
        sys.exit("baseline/output exists; use --force to replace it deliberately")
    for version in pins():
        if run([str(binary(version)), "--version"]).returncode != 0:
            sys.exit(f"{version}: binary does not run; nothing was changed")
    for directory in (outroot, BASELINE / "logs"):
        shutil.rmtree(directory, ignore_errors=True)
    (BASELINE / "logs").mkdir(parents=True)
    manifest = {
        "schemaVersion": 1,
        "toolchain": toolchain(),
        "corpus": {p.name: sha256(p)
                   for p in sorted((BASELINE / "corpus").glob("*.ly"))},
        "builds": {},
    }
    failed = 0
    for version, release in pins().items():
        exe = binary(version)
        banner = run([str(exe), "--version"])
        if banner.returncode != 0 or not banner.stdout:
            sys.exit(f"{version}: binary does not run: {scrub(banner.stderr)}")
        records = render_into(version, outroot / version)
        log = [f"$ lilypond --version\n{scrub(banner.stdout)}exit={banner.returncode}\n"]
        for record in records:
            text = record.pop("log")
            log.append(f"$ {record['command']}\n{text}exit={record['exitCode']}\n")
            if record["file"]:
                produced = outroot / version / record["format"] / record["file"]
                record["sha256"] = sha256(produced)
                record["contentSha256"] = content_hash(produced)
            failed += record["exitCode"] != 0 or not record["file"]
        (BASELINE / "logs" / f"smoke-{version}.log").write_text(
            "\n".join(log), encoding="utf-8")
        manifest["builds"][version] = {
            "role": release["role"],
            "commit": release["commit"],
            "origin": "official upstream binary (not built from source here)",
            "versionBanner": banner.stdout.splitlines()[0],
            "packageSha256": release["packages"][package_key()]["sha256"],
            "packagePlatform": package_key(),
            "launcherSha256": sha256(exe),
            "runs": records,
        }
        print(f"{version}: {len(records)} runs, "
              f"{sum(r['exitCode'] == 0 for r in records)} exit 0, "
              f"{sum(r['warnings'] for r in records)} warnings")
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    sys.exit(1 if failed else 0)


def verify(args):
    manifest = load(MANIFEST)
    problems, total = [], 0
    for name, digest in manifest["corpus"].items():
        if sha256(BASELINE / "corpus" / name) != digest:
            problems.append(f"corpus changed: {name}")
    with tempfile.TemporaryDirectory() as temp:
        for version, build in manifest["builds"].items():
            outdir = Path(temp) / version
            fresh = {(r["source"], r["format"]): r
                     for r in render_into(version, outdir, ADAPTER if args.with_adapter else None)}
            for expected in build["runs"]:
                total += 1
                key = (expected["source"], expected["format"])
                got = fresh.get(key)
                label = f"{version} {key[0]} {key[1]}"
                if not got or got["exitCode"] != 0 or not got["file"]:
                    problems.append(f"{label}: render failed")
                elif args.with_adapter and got["warnings"] != expected["warnings"]:
                    problems.append(f"{label}: warnings differ")
                elif content_hash(outdir / key[1] / got["file"]) != expected["contentSha256"]:
                    problems.append(f"{label}: output differs")
    for problem in problems:
        print(problem)
    print(f"verify: {total} outputs compared, {len(problems)} problems")
    sys.exit(1 if problems or not total else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch").set_defaults(func=fetch)
    renderer = commands.add_parser("render")
    renderer.add_argument("--force", action="store_true")
    renderer.set_defaults(func=render)
    verifier = commands.add_parser("verify")
    verifier.add_argument("--with-adapter", action="store_true")
    verifier.set_defaults(func=verify)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
