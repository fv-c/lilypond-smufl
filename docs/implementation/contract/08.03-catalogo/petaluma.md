# Catalogue of Petaluma 1.065

SMuFL 1.4; mapping `lilypond-smufl.json` (sha256 `df4cc2fc6f175b727207bbbc84fe96f1405c163415df4d17580ccb365a7aebf6`); metadata sha256 `5f8e67c8b6e2a9d6f16f933307903149957a9335b8b1577f056daa9564f7bed1`; cmap: `Petaluma.otf` (snapshot, sha256 `33e43610a2a753985b19a9e7bd83dd93aa789f749db7dbed84d3b7f75348d993`).

**Direct access** means that `\smuflGlyph` prints the glyph: `profile` for the standard glyphs, `variants` for those of the font's own, which need its variants file. **Mapped** means that an element of LilyPond names it as target: neither says that metrics, engraving or musical meaning have been verified (see the support matrix, `08.03-matrice.md`). The row of every glyph is in the JSON file next to this one.

| Glyphs declared | direct, profile | direct, variants | not printable |
|---|---:|---:|---:|
| standard of SMuFL | 1336 | 0 | 31 |
| of the font's own | 0 | 151 | 348 |

Mapped and printable: 294. Glyphs with alternates: 199. Ligatures declared: 201, printable: 0. Sets: 0.

Not printable, by reason: `glyph-not-in-font` 347, `glyph-not-in-cmap` 1, `glyph-blank` 31.

## Ranges of SMuFL

| Range | in SMuFL | printable | mapped |
|---|---:|---:|---:|
| Staff brackets and dividers | 14 | 14 | 3 |
| Staves | 21 | 0 | 0 |
| Barlines | 10 | 10 | 0 |
| Repeats | 14 | 14 | 5 |
| Clefs | 48 | 47 | 12 |
| Time signatures | 32 | 30 | 19 |
| Noteheads | 93 | 92 | 24 |
| Slash noteheads | 11 | 11 | 3 |
| Round and square noteheads | 14 | 14 | 0 |
| Note clusters | 40 | 0 | 0 |
| Note name noteheads | 96 | 96 | 0 |
| Shape note noteheads | 28 | 28 | 28 |
| Individual notes | 24 | 24 | 1 |
| Beamed groups of notes | 27 | 20 | 0 |
| Stems | 16 | 16 | 0 |
| Tremolos | 21 | 21 | 0 |
| Flags | 18 | 18 | 16 |
| Standard accidentals (12-EDO) | 14 | 14 | 7 |
| Gould arrow quartertone accidentals (24-EDO) | 12 | 12 | 6 |
| Stein-Zimmermann accidentals (24-EDO) | 6 | 6 | 4 |
| Extended Stein-Zimmermann accidentals | 13 | 13 | 0 |
| Sims accidentals (72-EDO) | 6 | 0 | 0 |
| Johnston accidentals (just intonation) | 8 | 0 | 0 |
| Extended Helmholtz-Ellis accidentals (just intonation) | 60 | 60 | 0 |
| Spartan Sagittal single-shaft accidentals | 16 | 0 | 0 |
| Spartan Sagittal multi-shaft accidentals | 38 | 0 | 0 |
| Athenian Sagittal extension (medium precision) accidentals | 40 | 0 | 0 |
| Trojan Sagittal extension (12-EDO relative) accidentals | 24 | 0 | 0 |
| Promethean Sagittal extension (high precision) single-shaft accidentals | 30 | 0 | 0 |
| Promethean Sagittal extension (high precision) multi-shaft accidentals | 64 | 0 | 0 |
| Herculean Sagittal extension (very high precision) accidental diacritics | 4 | 0 | 0 |
| Olympian Sagittal extension (extreme precision) accidental diacritics | 4 | 0 | 0 |
| Magrathean Sagittal extension (insane precision) accidental diacritics | 20 | 0 | 0 |
| Wyschnegradsky accidentals (72-EDO) | 22 | 0 | 0 |
| Arel-Ezgi-Uzdilek (AEU) accidentals | 8 | 8 | 8 |
| Turkish folk music accidentals | 8 | 8 | 0 |
| Persian accidentals | 2 | 2 | 2 |
| Other accidentals | 32 | 32 | 1 |
| Articulation | 30 | 30 | 12 |
| Holds and pauses | 24 | 23 | 19 |
| Rests | 23 | 23 | 19 |
| Bar repeats | 6 | 6 | 5 |
| Octaves | 16 | 16 | 0 |
| Dynamics | 42 | 41 | 7 |
| Lyrics | 6 | 6 | 2 |
| Common ornaments | 16 | 16 | 10 |
| Other baroque ornaments | 26 | 26 | 1 |
| Combining strokes for trills and mordents | 25 | 0 | 0 |
| Precomposed trills and mordents | 25 | 25 | 8 |
| Brass techniques | 32 | 32 | 2 |
| Wind techniques | 28 | 28 | 0 |
| String techniques | 27 | 27 | 6 |
| Plucked techniques | 13 | 12 | 3 |
| Vocal techniques | 12 | 12 | 0 |
| Keyboard techniques | 40 | 40 | 12 |
| Harp techniques | 30 | 30 | 0 |
| Tuned mallet percussion pictograms | 19 | 0 | 0 |
| Chimes pictograms | 9 | 0 | 0 |
| Drums pictograms | 21 | 0 | 0 |
| Wooden struck or scraped percussion pictograms | 13 | 0 | 0 |
| Metallic struck percussion pictograms | 2 | 0 | 0 |
| Bells pictograms | 11 | 0 | 0 |
| Cymbals pictograms | 11 | 0 | 0 |
| Gongs pictograms | 5 | 0 | 0 |
| Shakers or rattles pictograms | 9 | 0 | 0 |
| Whistles and aerophones pictograms | 11 | 0 | 0 |
| Miscellaneous percussion instrument pictograms | 8 | 0 | 0 |
| Beaters pictograms | 128 | 0 | 0 |
| Percussion playing technique pictograms | 31 | 31 | 3 |
| Handbells | 18 | 0 | 0 |
| Guitar | 30 | 26 | 0 |
| Chord diagrams | 11 | 0 | 0 |
| Analytics | 12 | 0 | 0 |
| Chord symbols | 13 | 13 | 0 |
| Tuplets | 11 | 11 | 0 |
| Conductor symbols | 11 | 0 | 0 |
| Accordion | 55 | 0 | 0 |
| Beams and slurs | 8 | 0 | 0 |
| Medieval and Renaissance staves | 9 | 0 | 0 |
| Medieval and Renaissance clefs | 12 | 0 | 0 |
| Medieval and Renaissance prolations | 32 | 0 | 0 |
| Medieval and Renaissance noteheads and stems | 29 | 3 | 3 |
| Medieval and Renaissance individual notes | 19 | 0 | 0 |
| Medieval and Renaissance oblique forms | 32 | 0 | 0 |
| Medieval and Renaissance plainchant single-note forms | 18 | 0 | 0 |
| Medieval and Renaissance plainchant multiple-note forms | 22 | 0 | 0 |
| Medieval and Renaissance plainchant articulations | 10 | 0 | 0 |
| Medieval and Renaissance accidentals | 6 | 0 | 0 |
| Medieval and Renaissance rests | 9 | 0 | 0 |
| Medieval and Renaissance miscellany | 17 | 0 | 0 |
| Medieval and Renaissance symbols in CMN | 11 | 0 | 0 |
| Daseian notation | 18 | 0 | 0 |
| Figured bass | 32 | 32 | 24 |
| Function theory symbols | 48 | 0 | 0 |
| Multi-segment lines | 100 | 100 | 5 |
| Electronic music pictograms | 65 | 0 | 0 |
| Arrows and arrowheads | 48 | 0 | 0 |
| Combining staff positions | 16 | 0 | 0 |
| Renaissance lute tablature | 17 | 0 | 0 |
| French and English Renaissance lute tablature | 22 | 0 | 0 |
| Italian and Spanish Renaissance lute tablature | 23 | 0 | 0 |
| German Renaissance lute tablature | 36 | 0 | 0 |
| Kievan square notation | 15 | 0 | 0 |
| Kodály hand signs | 7 | 0 | 0 |
| Simplified Music Notation | 11 | 0 | 0 |
| Miscellaneous symbols | 5 | 0 | 0 |
| Time signatures supplement | 7 | 7 | 0 |
| Octaves supplement | 9 | 9 | 0 |
| Metronome marks | 24 | 24 | 0 |
| Figured bass supplement | 3 | 1 | 0 |
| Shape note noteheads supplement | 14 | 14 | 0 |
| Turned time signatures | 12 | 0 | 0 |
| Reversed time signatures | 12 | 0 | 0 |
| Function theory symbols supplement | 4 | 0 | 0 |
| Fingering | 31 | 31 | 13 |
| Arabic accidentals | 9 | 9 | 1 |
| Articulation supplement | 8 | 0 | 0 |
| Stockhausen accidentals (24-EDO) | 15 | 0 | 0 |
| Standard accidentals for chord symbols | 7 | 7 | 0 |
| Clefs supplement | 1 | 1 | 0 |
| Fingering supplement | 16 | 14 | 0 |
| Kahnotation | 82 | 0 | 0 |
| German organ tablature | 64 | 0 | 0 |
| Extended Helmholtz-Ellis accidentals (just intonation) supplement | 10 | 0 | 0 |
| Other accidentals supplement | 10 | 0 | 0 |
| Techniques noteheads | 4 | 0 | 0 |
| Chop (percussive bowing) notation | 12 | 0 | 0 |
| Medieval and Renaissance prolations supplement | 5 | 0 | 0 |
| Noteheads supplement | 22 | 0 | 0 |
| Note name noteheads supplement | 27 | 0 | 0 |
| Scale degrees | 9 | 0 | 0 |

## Stylistic sets of the font

None.

The adapter does not select a set: its glyphs are printed by name (contract 08.01).
