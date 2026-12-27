# Catalogue of Leland 0.80

SMuFL 1.4; mapping `lilypond-smufl.json` (sha256 `df4cc2fc6f175b727207bbbc84fe96f1405c163415df4d17580ccb365a7aebf6`); metadata sha256 `41a3dcd41aac3e0512aaceacec6147a4fcb8bae6002bbab6c1055987c5f84f79`; cmap: `Leland.otf` (snapshot, sha256 `293788a40584b1908e3a0f219833f6a13e9a1aaf671e08fd26ad18fad2631b35`).

**Direct access** means that `\smuflGlyph` prints the glyph: `profile` for the standard glyphs, `variants` for those of the font's own, which need its variants file. **Mapped** means that an element of LilyPond names it as target: neither says that metrics, engraving or musical meaning have been verified (see the support matrix, `08.03-matrice.md`). The row of every glyph is in the JSON file next to this one.

| Glyphs declared | direct, profile | direct, variants | not printable |
|---|---:|---:|---:|
| standard of SMuFL | 438 | 0 | 1 |
| of the font's own | 0 | 46 | 3 |

Mapped and printable: 186. Glyphs with alternates: 30. Ligatures declared: 7, printable: 4. Sets: 0.

Not printable, by reason: `glyph-not-in-cmap` 3, `glyph-blank` 1.

## Ranges of SMuFL

| Range | in SMuFL | printable | mapped |
|---|---:|---:|---:|
| Staff brackets and dividers | 14 | 10 | 3 |
| Staves | 21 | 0 | 0 |
| Barlines | 10 | 0 | 0 |
| Repeats | 14 | 7 | 5 |
| Clefs | 48 | 23 | 11 |
| Time signatures | 32 | 13 | 13 |
| Noteheads | 93 | 37 | 11 |
| Slash noteheads | 11 | 0 | 0 |
| Round and square noteheads | 14 | 2 | 0 |
| Note clusters | 40 | 2 | 0 |
| Note name noteheads | 96 | 0 | 0 |
| Shape note noteheads | 28 | 0 | 0 |
| Individual notes | 24 | 24 | 1 |
| Beamed groups of notes | 27 | 0 | 0 |
| Stems | 16 | 0 | 0 |
| Tremolos | 21 | 17 | 0 |
| Flags | 18 | 18 | 16 |
| Standard accidentals (12-EDO) | 14 | 14 | 7 |
| Gould arrow quartertone accidentals (24-EDO) | 12 | 12 | 6 |
| Stein-Zimmermann accidentals (24-EDO) | 6 | 6 | 4 |
| Extended Stein-Zimmermann accidentals | 13 | 0 | 0 |
| Sims accidentals (72-EDO) | 6 | 0 | 0 |
| Johnston accidentals (just intonation) | 8 | 0 | 0 |
| Extended Helmholtz-Ellis accidentals (just intonation) | 60 | 0 | 0 |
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
| Arel-Ezgi-Uzdilek (AEU) accidentals | 8 | 4 | 4 |
| Turkish folk music accidentals | 8 | 0 | 0 |
| Persian accidentals | 2 | 0 | 0 |
| Other accidentals | 32 | 0 | 0 |
| Articulation | 30 | 28 | 12 |
| Holds and pauses | 24 | 13 | 11 |
| Rests | 23 | 19 | 19 |
| Bar repeats | 6 | 6 | 5 |
| Octaves | 16 | 16 | 0 |
| Dynamics | 42 | 34 | 7 |
| Lyrics | 6 | 0 | 0 |
| Common ornaments | 16 | 16 | 10 |
| Other baroque ornaments | 26 | 21 | 1 |
| Combining strokes for trills and mordents | 25 | 3 | 0 |
| Precomposed trills and mordents | 25 | 12 | 8 |
| Brass techniques | 32 | 8 | 2 |
| Wind techniques | 28 | 0 | 0 |
| String techniques | 27 | 6 | 5 |
| Plucked techniques | 13 | 3 | 2 |
| Vocal techniques | 12 | 0 | 0 |
| Keyboard techniques | 40 | 8 | 6 |
| Harp techniques | 30 | 4 | 0 |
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
| Percussion playing technique pictograms | 31 | 0 | 0 |
| Handbells | 18 | 0 | 0 |
| Guitar | 30 | 0 | 0 |
| Chord diagrams | 11 | 0 | 0 |
| Analytics | 12 | 0 | 0 |
| Chord symbols | 13 | 4 | 0 |
| Tuplets | 11 | 11 | 0 |
| Conductor symbols | 11 | 0 | 0 |
| Accordion | 55 | 0 | 0 |
| Beams and slurs | 8 | 0 | 0 |
| Medieval and Renaissance staves | 9 | 0 | 0 |
| Medieval and Renaissance clefs | 12 | 0 | 0 |
| Medieval and Renaissance prolations | 32 | 0 | 0 |
| Medieval and Renaissance noteheads and stems | 29 | 2 | 2 |
| Medieval and Renaissance individual notes | 19 | 0 | 0 |
| Medieval and Renaissance oblique forms | 32 | 0 | 0 |
| Medieval and Renaissance plainchant single-note forms | 18 | 0 | 0 |
| Medieval and Renaissance plainchant multiple-note forms | 22 | 0 | 0 |
| Medieval and Renaissance plainchant articulations | 10 | 0 | 0 |
| Medieval and Renaissance accidentals | 6 | 0 | 0 |
| Medieval and Renaissance rests | 9 | 0 | 0 |
| Medieval and Renaissance miscellany | 17 | 0 | 0 |
| Medieval and Renaissance symbols in CMN | 11 | 2 | 0 |
| Daseian notation | 18 | 0 | 0 |
| Figured bass | 32 | 0 | 0 |
| Function theory symbols | 48 | 0 | 0 |
| Multi-segment lines | 100 | 5 | 5 |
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
| Time signatures supplement | 7 | 0 | 0 |
| Octaves supplement | 9 | 0 | 0 |
| Metronome marks | 24 | 8 | 0 |
| Figured bass supplement | 3 | 0 | 0 |
| Shape note noteheads supplement | 14 | 0 | 0 |
| Turned time signatures | 12 | 0 | 0 |
| Reversed time signatures | 12 | 0 | 0 |
| Function theory symbols supplement | 4 | 0 | 0 |
| Fingering | 31 | 10 | 10 |
| Arabic accidentals | 9 | 0 | 0 |
| Articulation supplement | 8 | 0 | 0 |
| Stockhausen accidentals (24-EDO) | 15 | 0 | 0 |
| Standard accidentals for chord symbols | 7 | 0 | 0 |
| Clefs supplement | 1 | 0 | 0 |
| Fingering supplement | 16 | 10 | 0 |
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
