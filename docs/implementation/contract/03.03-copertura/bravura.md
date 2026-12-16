# Coverage of Bravura 1.482

SMuFL 1.4; mapping `lilypond-smufl.json` (sha256 `df4cc2fc6f175b727207bbbc84fe96f1405c163415df4d17580ccb365a7aebf6`).
Evidence: metadata+cmap; cmap: `Bravura.otf` (snapshot, sha256 `cdf0f893ee1fdb64b7f6713d71ee0dcfc349c0ac01429a8e451b01a9e79f5f3b`).

**Numerator = covered + contextual.** It says that the font has glyphs with the same meaning, not that their metrics fit nor that a score was engraved. Geometric elements stay in the denominator and are not counted as covered.

## LilyPond 2.26.0: 572 / 690

| Family | numerator | denominator | % | covered | contextual | partial | substitute | missing | geometric | unsupported |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| noteheads | 209 | 237 | 88.1 % | 194 | 15 | 0 | 20 | 0 | 3 | 5 |
| flags | 34 | 59 | 57.6 % | 34 | 0 | 0 | 0 | 0 | 1 | 24 |
| clefs | 42 | 58 | 72.4 % | 23 | 19 | 0 | 14 | 0 | 0 | 2 |
| accidentals | 37 | 42 | 88.0 % | 25 | 12 | 0 | 0 | 0 | 0 | 5 |
| rests | 34 | 36 | 94.4 % | 34 | 0 | 0 | 1 | 0 | 1 | 0 |
| articulations | 10 | 10 | 100.0 % | 6 | 4 | 0 | 0 | 0 | 0 | 0 |
| dynamics | 7 | 8 | 87.5 % | 7 | 0 | 0 | 0 | 0 | 1 | 0 |
| ornaments | 21 | 22 | 95.4 % | 20 | 1 | 0 | 0 | 0 | 1 | 0 |
| special | 178 | 218 | 81.6 % | 104 | 74 | 5 | 5 | 0 | 17 | 13 |
| **total** | 572 | 690 | 82.8 % | 447 | 125 | 5 | 40 | 0 | 24 | 49 |

Elements that need a fallback in some or every context: 94 printed with Emmentaler, 0 drawn by LilyPond.

## LilyPond 2.27.6: 576 / 694

| Family | numerator | denominator | % | covered | contextual | partial | substitute | missing | geometric | unsupported |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| noteheads | 209 | 237 | 88.1 % | 194 | 15 | 0 | 20 | 0 | 3 | 5 |
| flags | 34 | 59 | 57.6 % | 34 | 0 | 0 | 0 | 0 | 1 | 24 |
| clefs | 42 | 58 | 72.4 % | 23 | 19 | 0 | 14 | 0 | 0 | 2 |
| accidentals | 37 | 42 | 88.0 % | 25 | 12 | 0 | 0 | 0 | 0 | 5 |
| rests | 34 | 36 | 94.4 % | 34 | 0 | 0 | 1 | 0 | 1 | 0 |
| articulations | 10 | 10 | 100.0 % | 6 | 4 | 0 | 0 | 0 | 0 | 0 |
| dynamics | 7 | 8 | 87.5 % | 7 | 0 | 0 | 0 | 0 | 1 | 0 |
| ornaments | 21 | 22 | 95.4 % | 20 | 1 | 0 | 0 | 0 | 1 | 0 |
| special | 182 | 222 | 81.9 % | 107 | 75 | 5 | 5 | 0 | 17 | 13 |
| **total** | 576 | 694 | 82.9 % | 450 | 126 | 5 | 40 | 0 | 24 | 49 |

Elements that need a fallback in some or every context: 94 printed with Emmentaler, 0 drawn by LilyPond.

## Glyphs that the font cannot print

None of the declared targets.

## Elements covered in part (5)

`scripts.daccentus`, `scripts.dsemicirculus`, `scripts.snappizzicato`, `scripts.uaccentus`, `scripts.usemicirculus`

## Elements with a substitute only (40)

`clefs.blackmensural.c`, `clefs.blackmensural.c_change`, `clefs.hufnagel.do`, `clefs.hufnagel.do_change`, `clefs.hufnagel.fa`, `clefs.hufnagel.fa_change`, `clefs.medicaea.do`, `clefs.medicaea.do_change`, `clefs.medicaea.fa`, `clefs.medicaea.fa_change`, `clefs.mensural.c`, `clefs.mensural.c_change`, `clefs.varC`, `clefs.varC_change`, `noteheads.d1doWalker`, `noteheads.d1reWalker`, `noteheads.d2doWalker`, `noteheads.d2reWalker`, `noteheads.s0doWalker`, `noteheads.s0reWalker`, `noteheads.s0triangle`, `noteheads.s1triangle`, `noteheads.s2triangle`, `noteheads.u0doFunk`, `noteheads.u0reFunk`, `noteheads.u0tiFunk`, `noteheads.u1doFunk`, `noteheads.u1reFunk`, `noteheads.u1tiFunk`, `noteheads.u1tiWalker`, `noteheads.u2doFunk`, `noteheads.u2reFunk`, `noteheads.u2tiFunk`, `noteheads.u2tiWalker`, `rests.M3mensural`, `scripts.halfopen`, `scripts.laltcomma`, `scripts.lcomma`, `scripts.lvarcomma`, `scripts.rvarcomma`

## Elements whose glyph is missing (0)

None.

## Elements that SMuFL does not support (49)

`accidentals.flat.arrowboth`, `accidentals.flatflat.slash`, `accidentals.mirroredflat.backslash`, `accidentals.natural.arrowboth`, `accidentals.sharp.arrowboth`, `accordion.oldEE`, `backslash`, `clefs.hufnagel.do.fa`, `clefs.hufnagel.do.fa_change`, `custodes.hufnagel.d0`, `custodes.hufnagel.d1`, `custodes.hufnagel.d2`, `endash`, `figuredash`, `flags.mensurald03`, `flags.mensurald04`, `flags.mensurald05`, `flags.mensurald06`, `flags.mensurald13`, `flags.mensurald14`, `flags.mensurald15`, `flags.mensurald16`, `flags.mensurald23`, `flags.mensurald24`, `flags.mensurald25`, `flags.mensurald26`, `flags.mensuralu03`, `flags.mensuralu04`, `flags.mensuralu05`, `flags.mensuralu06`, `flags.mensuralu13`, `flags.mensuralu14`, `flags.mensuralu15`, `flags.mensuralu16`, `flags.mensuralu23`, `flags.mensuralu24`, `flags.mensuralu25`, `flags.mensuralu26`, `hyphen`, `noteheads.shufnagel.lpes`, `noteheads.shufnagel.punctum`, `noteheads.shufnagel.virga`, `noteheads.smedicaea.rvirga`, `noteheads.smedicaea.virga`, `period`, `space`, `u2007`, `u2009`, `u200A`

## Elements drawn by LilyPond by design (24)

`arpeggio-bracket`, `bar-lines`, `beams`, `divisio`, `hairpins`, `horizontal-brackets`, `ledger-lines`, `line-spanners`, `lyric-lines`, `measure-grouping`, `mensural-flexa`, `multi-measure-rest-bar`, `ottava-brackets`, `parentheses`, `piano-pedal-brackets`, `slurs`, `staff-lines`, `stem-tremolo`, `stems`, `system-start-bar`, `ties`, `tuplet-brackets`, `vaticana-join`, `volta-brackets`
