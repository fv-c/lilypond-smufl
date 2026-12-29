#!/usr/bin/env python3
"""Build LilyPond from source on macOS (phase 09 prerequisite). Python standard library only.

  fetch              download GNU make and FontForge, check size and SHA-256
  toolchain          build both into a private prefix under the work directory
  build VERSION      export the pinned commit, then autogen, configure, make, install
  smoke VERSION      compile baseline/corpus with the binary just built, to SVG and PDF
  regression VERSION run the groups of upstream's "make test", one exit code each

Nothing is installed outside the work directory (default .cache/source-build). Libraries
(Guile, Pango, cairo and so on) come from Homebrew and Metafont from TeX Live: their versions
are recorded in logs/host.json, not pinned. Commands and exit codes go to logs/commands.log.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "baseline"
TOOL_PINS = BASELINE / "source-build-pins.json"
BREW = Path(os.environ.get("HOMEBREW_PREFIX", "/opt/homebrew"))
TEXBIN = Path("/Library/TeX/texbin")
FONTFORGE_OPTIONS = (
    "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_SHARED_LIBS=OFF", "-DENABLE_GUI=OFF",
    "-DENABLE_PYTHON_SCRIPTING=ON", "-DENABLE_PYTHON_EXTENSION=OFF", "-DENABLE_DOCS=OFF",
    "-DENABLE_LIBSPIRO=OFF", "-DENABLE_LIBGIF=OFF", "-DENABLE_LIBJPEG=OFF",
    "-DENABLE_LIBTIFF=OFF", "-DENABLE_LIBREADLINE=OFF", "-DENABLE_WOFF2=OFF",
)
# Version probes for the host tools that are used but not pinned.
HOST_PROBES = {
    "clang": ["gcc", "--version"], "autoconf": ["autoconf", "--version"],
    "bison": ["bison", "--version"], "flex": ["flex", "--version"],
    "cmake": ["cmake", "--version"], "guile": ["guile", "--version"],
    "gs": ["gs", "--version"], "mpost": ["mpost", "--version"],
    "mf-nowin": ["mf-nowin", "--version"], "t1asm": ["t1asm", "--version"],
}
HOST_LIBRARIES = ("bdw-gc", "cairo", "fontconfig", "freetype2", "glib-2.0", "gobject-2.0",
                  "guile-3.0", "libpng", "pangoft2", "libxml-2.0", "zlib")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_download(path, pin):
    """Return None when the file matches the pin, otherwise the reason."""
    size = path.stat().st_size
    if size != pin["size"]:
        return f"size {size}, expected {pin['size']}"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != pin["sha256"]:
        return f"SHA-256 {digest}, expected {pin['sha256']}"
    return None


def scrub(text):
    return text.replace(str(ROOT), "<repo>").replace(str(Path.home()), "<home>")


class Work:
    """The work directory, the environment of the build and its logs."""

    def __init__(self, root, python, jobs):
        self.root = root.resolve()
        self.jobs = str(jobs)
        self.prefix = self.root / "toolchain"
        self.logs = self.root / "logs"
        path = [self.prefix / "bin", BREW / "opt" / "bison" / "bin", BREW / "bin", TEXBIN,
                "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
        self.env = {"PATH": os.pathsep.join(map(str, path)),
                    "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"}
        # Keeps build systems from reading the version of the repository that holds the
        # work directory (FontForge would embed it).
        self.env["GIT_CEILING_DIRECTORIES"] = str(self.root)
        for name in ("HOME", "TMPDIR"):
            if name in os.environ:
                self.env[name] = os.environ[name]
        self.python = python or shutil.which("python3", path=self.env["PATH"])
        if self.python:
            self.env["PYTHON"] = self.python

    def run(self, step, command, cwd, check=True):
        """Run a command, append its output to logs/<step>.log and return the exit code."""
        self.logs.mkdir(parents=True, exist_ok=True)
        command = [str(part) for part in command]
        line = scrub(f"({Path(cwd).relative_to(self.root)}) $ {' '.join(command)}")
        print(line, flush=True)
        log = self.logs / f"{step}.log"
        with log.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()
            code = subprocess.run(command, cwd=cwd, env=self.env, stdin=subprocess.DEVNULL,
                                  stdout=handle, stderr=subprocess.STDOUT).returncode
            handle.write(f"exit={code}\n\n")
        with (self.logs / "commands.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{line}\nexit={code}\n")
        print(f"exit={code}", flush=True)
        if check and code:
            sys.exit(f"step '{step}' failed with exit {code}: see {log}")
        return code

    def output(self, command):
        result = subprocess.run(command, env=self.env, capture_output=True, text=True,
                                errors="replace")
        lines = (result.stdout or result.stderr).strip().splitlines()
        return scrub(lines[0]) if result.returncode == 0 and lines else None

    def fresh(self, path):
        """Empty directory inside the work directory."""
        path.relative_to(self.root)  # refuse to delete anything outside
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True)
        return path


def fetch(work, _args):
    downloads = work.root / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    for name, pin in load(TOOL_PINS)["tools"].items():
        target = downloads / pin["url"].rsplit("/", 1)[1]
        if not target.exists():
            work.run("fetch", ["curl", "-sSfL", "--proto", "=https", "-o", target, pin["url"]],
                     downloads)
        reason = check_download(target, pin)
        if reason:
            target.unlink()
            sys.exit(f"{name}: {reason}; file removed")
        print(f"{name} {pin['version']}: size and SHA-256 match")


def unpack(work, name):
    pin = load(TOOL_PINS)["tools"][name]
    archive = work.root / "downloads" / pin["url"].rsplit("/", 1)[1]
    reason = check_download(archive, pin)
    if reason:
        sys.exit(f"{name}: {reason}")
    target = work.fresh(work.root / "toolchain-src" / name)
    work.run("toolchain", ["tar", "-xf", archive, "-C", target], target)
    (source,) = [path for path in target.iterdir() if path.is_dir()]
    return source


def toolchain(work, _args):
    work.fresh(work.prefix)
    source = unpack(work, "make")
    work.run("toolchain", ["./configure", f"--prefix={work.prefix}", "--program-prefix=g"],
             source)
    work.run("toolchain", ["make", f"-j{work.jobs}"], source)
    work.run("toolchain", ["make", "install"], source)

    source = unpack(work, "fontforge")
    work.run("toolchain", ["cmake", "-S", ".", "-B", "build",
                           f"-DCMAKE_INSTALL_PREFIX={work.prefix}",
                           f"-DPython3_EXECUTABLE={work.python}", *FONTFORGE_OPTIONS], source)
    work.run("toolchain", ["cmake", "--build", "build", "--parallel", work.jobs], source)
    work.run("toolchain", ["cmake", "--install", "build"], source)
    work.run("toolchain", [work.prefix / "bin" / "gmake", "--version"], source)
    work.run("toolchain", [work.prefix / "bin" / "fontforge", "-version"], source)


def host(work):
    record = {"platform": " ".join(os.uname()[::2]), "python": work.output([work.python, "-V"]),
              "macOS": work.output(["sw_vers", "-productVersion"]),
              "tools": {name: work.output(command) for name, command in HOST_PROBES.items()},
              "libraries": {name: work.output(["pkg-config", "--modversion", name])
                            for name in HOST_LIBRARIES}}
    work.logs.mkdir(parents=True, exist_ok=True)
    (work.logs / "host.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def pinned_source(work, version, source):
    """A git repository holding the pinned commit, either given or cloned."""
    lilypond = load(BASELINE / "pins.json")["lilypond"]
    release = lilypond["releases"][version]
    step = f"build-{version}"
    if source is None:
        source = work.root / "sources" / f"lilypond-{version}"
        if not source.exists():
            source.parent.mkdir(parents=True, exist_ok=True)
            work.run(step, ["git", "clone", "--depth", "1", "--branch", release["tag"],
                            lilypond["repository"], source], source.parent)
    found = work.output(["git", "-C", str(source), "rev-parse", f"{release['tag']}^{{commit}}"])
    if found != release["commit"]:
        sys.exit(f"{version}: tag {release['tag']} is {found}, expected {release['commit']}")
    return Path(source).resolve(), release["commit"]


def build(work, args):
    version = args.version
    step = f"build-{version}"
    (work.logs / f"{step}.log").unlink(missing_ok=True)
    host(work)
    repository, commit = pinned_source(work, version, args.source)
    tree = work.fresh(work.root / version)
    src = tree / "src"
    src.mkdir()
    archive = tree / "src.tar"
    work.run(step, ["git", "-C", repository, "archive", "--format=tar", f"--output={archive}",
                    commit], tree)
    with tarfile.open(archive) as handle:
        handle.extractall(src, filter="data")
    archive.unlink()

    work.run(step, ["./autogen.sh", "--noconfigure"], src)
    out = src / "build"
    out.mkdir()
    # Without the gettext paths configure reports success, but the binary never calls
    # setlocale and cannot open files whose names are not ASCII.
    gettext = BREW / "opt" / "gettext"
    work.run(step, ["../configure", "--disable-documentation",
                    f"--prefix={tree / 'install'}", f"CPPFLAGS=-I{gettext / 'include'}",
                    f"LDFLAGS=-L{gettext / 'lib'}"], out)
    if "#define HAVE_GETTEXT 1" not in (out / "config.hh").read_text(encoding="utf-8"):
        sys.exit(f"{version}: configure did not find gettext")
    gmake = work.prefix / "bin" / "gmake"
    for targets in ([f"-j{work.jobs}"], [f"-j{work.jobs}", "bytecode"], ["install"],
                    ["install-bytecode"]):
        work.run(step, [gmake, *targets], out)


def smoke(work, args):
    version = args.version
    step = f"smoke-{version}"
    (work.logs / f"{step}.log").unlink(missing_ok=True)
    tree = work.root / version
    lilypond = tree / "install" / "bin" / "lilypond"
    out = work.fresh(tree / "smoke")
    work.run(step, [lilypond, "--version"], out)
    work.run(step, ["file", lilypond], out)

    manifest = load(BASELINE / "manifest.json")["builds"][version]["runs"]
    official = {(run["source"], run["format"]): run["contentSha256"] for run in manifest}
    # Regression guard for the locale set-up, which the corpus does not exercise.
    accented = out / "accented-\u00e8-\u97f3.ly"
    accented.write_text(f'\\version "{version}"\n{{ c\'4 }}\n', encoding="utf-8")
    results = []
    for source in [*sorted((BASELINE / "corpus").glob("*.ly")), accented]:
        for kind in ("svg", "pdf"):
            stem = out / kind / source.stem
            stem.parent.mkdir(exist_ok=True)
            log = work.logs / f"{step}.log"
            start = log.stat().st_size
            code = work.run(step, [lilypond, "--verbose", f"--{kind}", "-dno-point-and-click",
                                   "-o", stem, source], out, check=False)
            text = log.read_bytes()[start:].decode("utf-8", "replace")
            produced = stem.with_suffix(f".{kind}")
            result = {"source": source.name, "format": kind, "exitCode": code,
                      "warnings": text.count("warning:"),
                      "bytes": produced.stat().st_size if produced.exists() else 0}
            reference = BASELINE / "output" / version / kind / produced.name
            if kind == "svg" and produced.exists() and (source.name, kind) in official:
                digest = hashlib.sha256(produced.read_bytes()).hexdigest()
                result["sameAsOfficialBinary"] = digest == official.get((source.name, kind))
                # Another build may write the same elements in a different order.
                result["sameLinesAsOfficialBinary"] = (
                    sorted(produced.read_bytes().splitlines())
                    == sorted(reference.read_bytes().splitlines()))
            results.append(result)
    (work.logs / f"{step}.json").write_text(json.dumps(results, indent=2) + "\n",
                                            encoding="utf-8")
    failed = [r for r in results if r["exitCode"] or not r["bytes"]]
    print(f"{len(results) - len(failed)}/{len(results)} outputs produced, "
          f"{sum(r['warnings'] for r in results)} warnings")
    if failed:
        sys.exit(1)


def regression_groups(makefile):
    """The (directory, arguments) pairs that upstream's "test" target runs, in order."""
    recipe = makefile.split("\ntest: test-pre\n", 1)[1].split("\ntest-baseline-pre:", 1)[0]
    recipe = recipe.replace("\\\n", " ")
    return [(directory, arguments.split()) for directory, arguments
            in re.findall(r"^\t\$\(MAKE\) -C (\S+)[ \t]+(.*)$", recipe, re.MULTILINE)]


def regression(work, args):
    """"make test", one group at a time, so that a failing group does not hide the rest."""
    step = f"regression-{args.version}"
    (work.logs / f"{step}.log").unlink(missing_ok=True)
    src = work.root / args.version / "src"
    out = src / "build"
    gmake = [work.prefix / "bin" / "gmake", f"-j{work.jobs}", f"CPU_COUNT={work.jobs}"]
    # Without texi2any the HTML index of each group stops the run. The index is only for
    # reading, so a no-op stands in. Tests that need texinfo itself still fail.
    if "TEXI2ANY_PROGRAM = false" in (out / "config.make").read_text(encoding="utf-8"):
        gmake.append("TEXI2ANY_PROGRAM=true")
    # From a clean state: make would otherwise skip the outputs of an earlier run.
    work.run(step, [*gmake, "test-clean"], out)
    work.run(step, [*gmake, "test-pre"], out)
    makefile = (src / "GNUmakefile.in").read_text(encoding="utf-8")
    results = {directory: work.run(step, [*gmake, "-C", directory, *arguments], out, check=False)
               for directory, arguments in regression_groups(makefile)}
    (work.logs / f"{step}.json").write_text(json.dumps(results, indent=2) + "\n",
                                            encoding="utf-8")
    failed = [directory for directory, code in results.items() if code]
    print(f"{len(results) - len(failed)}/{len(results)} groups passed")
    if failed:
        sys.exit(f"failed: {', '.join(failed)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, default=ROOT / ".cache" / "source-build")
    parser.add_argument("--python", help="interpreter for the build (default: first in PATH)")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch").set_defaults(action=fetch)
    commands.add_parser("toolchain").set_defaults(action=toolchain)
    for name, action in (("build", build), ("smoke", smoke), ("regression", regression)):
        sub = commands.add_parser(name)
        sub.set_defaults(action=action)
        sub.add_argument("version", choices=sorted(load(BASELINE / "pins.json")
                                                   ["lilypond"]["releases"]))
        if name == "build":
            sub.add_argument("--source", type=Path,
                             help="existing git clone with the release tag (else it is cloned)")
    args = parser.parse_args()
    args.action(Work(args.work, args.python, args.jobs), args)


if __name__ == "__main__":
    main()
