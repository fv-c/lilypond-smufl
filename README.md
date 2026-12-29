# lilypond-smufl

**Engrave LilyPond scores with SMuFL music fonts (Bravura, Leland, Petaluma), using an unmodified LilyPond.**

[![core](https://github.com/fv-c/lilypond-smufl/actions/workflows/core.yml/badge.svg)](https://github.com/fv-c/lilypond-smufl/actions/workflows/core.yml)
![LilyPond 2.26.0 | 2.27.6](https://img.shields.io/badge/LilyPond-2.26.0%20%7C%202.27.6-4a7a3a)
[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue)](LICENSE)

![The same four bars in Emmentaler, Bravura, Leland and Petaluma](docs/images/fonts.png)

[SMuFL](https://w3c.github.io/smufl/latest/) is the standard layout of music
symbols that most current notation fonts follow. LilyPond draws with its own font, Emmentaler.
This project lets a score ask for a SMuFL font instead:

```lilypond
\version "2.26.0"
\include "smufl/smufl.ily"

\smuflLoad "Bravura.otf" "bravura.smufl.scm"

\new Staff \relative c'' { c4 d e f }

\layout { \context { \Score \smuflOn } }
```

- **Opt-in.** Including the file changes nothing. A font that cannot be used gives one warning
  and the score stays in Emmentaler.
- **No fork, no font conversion, nothing to install.** The font is read where it is.
- **The music does not change.** Only what is drawn: pitch, timing and MIDI are LilyPond's.
- **More than glyph swapping.** Stems and flags attach at the font's anchors, and the font's
  `engravingDefaults` set the thickness of staff lines, stems, beams, bar lines and slurs.
  Your own `\override` and `\tweak` still win.

> [!NOTE]
> **Status:** the adapter is a release candidate for the scope declared in the
> [support matrix](docs/implementation/contract/08.03-matrice.md). There is no tagged release yet,
> and no claim of full SMuFL conformance. LilyPond was tested only with the official macOS x86_64
> binaries of 2.26.0 and 2.27.6. See [Known limits](#known-limits).

## Quick start

You need:

- LilyPond 2.26.0 or 2.27.6
- Python 3.10 or later (standard library only)
- a SMuFL font (`.otf`) and the metadata JSON **of the same version**

**1. Clone the repository**

```bash
git clone https://github.com/fv-c/lilypond-smufl.git
cd lilypond-smufl
```

**2. Get a font**

The repository ships no font files, but it has the metadata of these three versions. Download the
`.otf` you want into a folder of your own:

| Font | Version | Font file | Metadata in this repository |
|---|---|---|---|
| Bravura | 1.482 | [Bravura.otf](https://github.com/steinbergmedia/bravura/blob/37b194378b710cc40e406ab6c4b07608bb9548ae/redist/otf/Bravura.otf) | `data/fonts/bravura/bravura_metadata.json` |
| Leland | 0.80 | [Leland.otf](https://github.com/MuseScoreFonts/Leland/blob/d91cf5d21045e2c294541676ad386b7ffb4ac881/Leland.otf) | `data/fonts/leland/leland_metadata.json` |
| Petaluma | 1.065 | [Petaluma.otf](https://github.com/steinbergmedia/petaluma/blob/95d295f722128cfc8521c2899366615732896373/redist/otf/Petaluma.otf) | `data/fonts/petaluma/petaluma_metadata.json` |

For another version or another SMuFL font, use the metadata JSON that comes with it. Metadata of a
different version are refused.

**3. Write the font profile** (once per font)

```bash
export FONTS="$HOME/smufl-fonts"
```

```bash
export PYTHONPATH="$PWD/src"
```

```bash
python3 -m smufl_core profile "$FONTS/Bravura.otf" --metadata data/fonts/bravura/bravura_metadata.json -o "$FONTS/bravura.smufl.scm"
```

**4. Compile an example**

```bash
lilypond -I "$PWD/adapter/ly" -I "$FONTS" -o "$FONTS/essential" examples/essential.ly
```

`$FONTS/essential.pdf` holds the same music twice, in Emmentaler and in Bravura. For your own
scores, pass the same two `-I` options, with absolute paths.

## Usage

| Command | Effect |
|---|---|
| `\smuflLoad "F.otf" "f.smufl.scm"` | load a font and its profile |
| `\smuflOn` / `\smuflOff` | switch the loaded font on and off, in the music or in `\context { \Score }` |
| `name = \smuflFont "F.otf" "f.smufl.scm"` | keep a font as a value |
| `\smuflUse \name` | use that font from here on; `##f` is Emmentaler |
| `\smuflStaffUse \name` / `\smuflStaffOff` | one staff only, then back to the score's font |
| `\smuflByVariable` | one font for each book, bookpart or score, from `smufl-font` in `\paper` or `\layout` |

Options go **before** the font is loaded:

| Option | Values (default first) |
|---|---|
| `\smuflSet fallback …` | `emmentaler`, `empty`, `error`: what happens when the font has no glyph |
| `\smuflSet engraving-defaults …` | `font`, `lilypond`: whose line thicknesses to use |
| `\smuflSet svg-text …` | `refuse`, `keep`: whether the `svg` backend may write glyphs as text |

Set `set-global-staff-size` before `\smuflLoad`.

Examples: [essential](examples/essential.ly) · [two fonts](examples/two-fonts.ly) ·
[glyphs by name](examples/glyphs.ly) · [microtones](examples/microtones.ly) ·
[composite signs](examples/composites.ly). Each file starts with the commands to run it.

### Any glyph, by name

```lilypond
\markup \smuflGlyph "stringsUpBow"                      % SMuFL name or "U+E050"
\markup \smuflAlternate "gClef" "gClefSmall"            % an alternate of the font
\markup \smuflLigature #'("dynamicForte" "dynamicForte")
c4\smuflScript "stringsOverpressureUpBow"               % as an articulation
```

`\smuflWithFont` picks the font, or a list of fonts tried in order. Alternates, ligatures and the
font's own glyphs need a second file, written by `smufl_core variants`
([example](examples/glyphs.ly)).

### Microtones and extended techniques

LilyPond's tables of microtonal accidentals print with the font's glyphs, and a staff can map
alterations to other signs, such as Sagittal. Where `\stopped` and `\open` are ambiguous, the
score says which instrument is meant.

![Quarter tones in three notations, and string, brass and percussion techniques](docs/implementation/contract/08.02-microtoni.png)

## Output formats

| Format | Command | Notes |
|---|---|---|
| PDF | default | font embedded as a subset |
| PNG, PostScript | `--png`, `--ps` | |
| the same, via Cairo | add `-dbackend=cairo` | |
| SVG, self-contained | `-dbackend=cairo --svg` | all outlines, without point-and-click links |
| SVG with point-and-click | `--svg` | needs an outline file next to the profile |

Write the outline file once per font:

```bash
python3 -m smufl_core outlines "$FONTS/Bravura.otf" --metadata data/fonts/bravura/bravura_metadata.json -o "$FONTS/bravura.outlines.scm"
```

Without it the `svg` backend keeps Emmentaler, so that no SVG depends on an installed font.
Details: [output formats](docs/implementation/contract/05.03-output.md) (in Italian).

## What uses the font

Noteheads, rests, accidentals, key signatures, clefs, time signatures, flags, dots,
articulations, dynamics, arpeggios, trills, piano pedal marks, percent repeats, percussion and
microtones are replaced by the adapter. The level of support differs between categories and fonts:
the [support matrix](docs/implementation/contract/08.03-matrice.md) lists each one, with what was
measured.

### Known limits

- **Stay in Emmentaler:** segno and coda marks, multi-measure rest and tuplet numbers, volta and
  ottava brackets, the system brace, clef modifiers, figured bass, harp pedal diagrams, and a few
  shapes that SMuFL does not have.
- **Dynamics** are set letter by letter, without SMuFL's combined glyphs: "ff" looks wide in
  Bravura, and the letters of "mf" overlap in Petaluma.
- **Petaluma** time signature digits are tall and touch each other.
- **PDF text extraction:** with Leland and the default backend, music glyphs have no ToUnicode map.
- **Speed:** compiling with the adapter switched on took about 25% longer on the benchmark score.
- **Not tested:** LilyPond 2.24, arm64 builds, and LilyPond on Linux or Windows.

## How it works

```mermaid
flowchart LR
    F["Font .otf<br>+ metadata .json"] --> C["smufl_core<br>Python, offline"]
    C --> P["profile .scm<br>(+ outlines, variants)"]
    P --> A["adapter<br>Scheme, inside LilyPond"]
    S["your score .ly"] --> A
    A --> O["PDF · PNG · PS · SVG"]
```

`smufl_core` checks the font against its metadata and writes a profile. The adapter reads the
profile inside LilyPond and replaces the stencils of the grobs that you switched on. Font files
and metadata are treated as untrusted input: reads are bounded and the profile is parsed by a
restricted reader.

The core also works on its own: `python3 -m smufl_core --help` lists commands to inspect a font,
look up a glyph, measure it or report how much of LilyPond a font covers.

| Folder | Content |
|---|---|
| [`adapter/ly/smufl`](adapter/ly/smufl) | the LilyPond side |
| [`src/smufl_core`](src/smufl_core) | the Python core |
| [`data`](data) | SMuFL 1.4 registry, font metadata, the LilyPond to SMuFL mapping |
| [`examples`](examples) | scores to start from |
| [`corpus`](corpus), [`tests`](tests), [`tools`](tools) | test scores, unit tests, checks and benchmarks |
| [`baseline`](baseline) | reference output of unmodified LilyPond |
| [`docs/implementation`](docs/implementation) | design records, contracts and project log (in Italian) |

## Development

```bash
python3 -m unittest discover -s tests -v
```

Tests that need LilyPond skip when the pinned binaries are absent. To download them (verified by
SHA-256, kept in `.cache/`, macOS x86_64 only, Rosetta 2 on Apple Silicon):

```bash
python3 tools/baseline.py fetch
```

LilyPond can also be [built from source](docs/implementation/contract/09.00-build-da-sorgente.md)
with `tools/source_build.py`.

## Roadmap

| Milestone | Content | State |
|---|---|---|
| M1 | independent core: data, glyph mapping, font loader | done |
| M2 | adapter for unmodified LilyPond | done, with a [waiver](docs/implementation/contract/gate-08.md#deroga-sui-tempi) on the speed target |
| M3 | opt-in native support in LilyPond (C++) | not started |
| M4 | conformance testing, packaging, upstream proposal | not started |

Full plan: [ROADMAP](docs/implementation/ROADMAP.md).

## License and credits

The code is under the [GNU General Public License v3](LICENSE).

- The files in `data/smufl/` come from the SMuFL 1.4 specification of the W3C Music Notation
  Community Group and keep [their own terms](data/smufl/1.4/NOTICE.md).
- The font metadata in `data/fonts/` belong to
  [Bravura](https://github.com/steinbergmedia/bravura),
  [Leland](https://github.com/MuseScoreFonts/Leland) and
  [Petaluma](https://github.com/steinbergmedia/petaluma), all under the SIL Open Font License 1.1.
- [LilyPond](https://lilypond.org) is a GNU project. This repository is an independent effort and
  is not part of it.
