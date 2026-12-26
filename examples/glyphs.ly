%% Glyphs by name (task 08.01): specialist symbols, a codepoint, alternates and a font that
%% takes over where another has no glyph. From this directory, once for Bravura and once for
%% Petaluma:
%%
%%   PYTHONPATH=../src python3 -m smufl_core profile /path/to/Bravura.otf \
%%     --metadata ../data/fonts/bravura/bravura_metadata.json -o /path/to/bravura.smufl.scm
%%   PYTHONPATH=../src python3 -m smufl_core variants /path/to/Bravura.otf \
%%     --metadata ../data/fonts/bravura/bravura_metadata.json -o /path/to/bravura.variants.scm
%%   lilypond -I ../adapter/ly -I /path/to glyphs.ly
%%
%% A glyph printed by name is a picture: it has no musical meaning. The Koron sign over
%% the F below does not change its pitch, in print or in MIDI.
\version "2.26.0"
\include "smufl/smufl.ily"

bravura = \smuflFont "Bravura.otf" "bravura.smufl.scm"
petaluma = \smuflFont "Petaluma.otf" "petaluma.smufl.scm"

\header { tagline = ##f }
\paper { smufl-font = \bravura }

\markup \column {
  \line { "Standard names:" \smuflGlyph "stringsUpBow" \smuflGlyph "pluckedSnapPizzicatoAbove"
          \smuflGlyph "accidentalKoron" \smuflGlyph "ornamentTremblement"
          \smuflGlyph "keyboardPedalPed" \smuflGlyph "harpPedalRaised"
          \smuflGlyph "handbellsMartellato" \smuflGlyph "pictXyl" }
  \line { "By codepoint, U+E050:" \smuflGlyph "U+E050" }
  \line { "Alternates:" \smuflGlyph "gClef" \smuflAlternate "gClef" "gClefSmall"
          \smuflGlyph "noteheadBlack" \smuflAlternate "noteheadBlack" "noteheadBlackOversized"
          \smuflGlyph "flag8thUp" \smuflAlternate "flag8thUp" "flag8thUpStraight" }
  \line { "A glyph that the font adds, by its name:" \smuflGlyph "gClefSmall" }
  \line { "Petaluma, and Bravura where Petaluma has no glyph:"
          \smuflWithFont #(list petaluma bravura) {
            \smuflGlyph "gClef" \smuflGlyph "accdnPush" } }
}

\score {
  \new Staff \relative c'' {
    c4^\markup \smuflGlyph "stringsUpBow"
    fis4^\markup \smuflGlyph "accidentalKoron"
    a4_\markup \smuflWithFont \petaluma \smuflGlyph "keyboardPedalPed"
    c4
  }
  \layout { }
  \midi { }
}
