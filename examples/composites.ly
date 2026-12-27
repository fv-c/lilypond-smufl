%% Signs made of several glyphs, percussion and ligatures with a SMuFL font (task 08.03).
%% From this directory, once:
%%
%%   PYTHONPATH=../src python3 -m smufl_core profile /path/to/Bravura.otf \
%%     --metadata ../data/fonts/bravura/bravura_metadata.json -o /path/to/bravura.smufl.scm
%%   PYTHONPATH=../src python3 -m smufl_core variants /path/to/Bravura.otf \
%%     --metadata ../data/fonts/bravura/bravura_metadata.json -o /path/to/bravura.variants.scm
%%   lilypond -I ../adapter/ly -I /path/to composites.ly
%%
%% The music is plain LilyPond: what is sounded does not change, only what is drawn.
\version "2.26.0"
\include "smufl/smufl.ily"

\smuflLoad "Bravura.otf" "bravura.smufl.scm"

\header { tagline = ##f }
\paper { indent = 0 line-width = 170\mm ragged-right = ##f }

%% arpeggios, trills, lines of style trill, percent repeats
\new Staff \relative c' {
  <c e g c>2\arpeggio \arpeggioArrowUp <c e g c>\arpeggio \arpeggioNormal
  e1\startTrillSpan | f2 g\stopTrillSpan \break
  \override Glissando.style = #'trill c,2\glissando g''
  \repeat percent 2 { c,,4 e g e } \break
  \repeat percent 2 { c1 d } \cadenzaOn g\longa c\longa \bar "|."
}

%% the sustain pedal
\new PianoStaff <<
  \new Staff { c''1 c'' }
  \new Staff { \clef bass c2\sustainOn d\sustainOff\sustainOn e\sustainOff r }
>>

%% percussion: the heads are those of the drum style; that "open" and "stopped" are those of
%% a drum is said by the score
\new DrumStaff \with { \override Script.smufl-technique = #'percussion }
  \drummode { bd4 sn hhc hho | \parenthesize sn4 cymc tomh tomfl }
\new Staff \relative c'' {
  c4\tweak smufl-technique #'percussion \stopped
  c4\tweak smufl-technique #'percussion \open c2 |
}

%% ligatures that the font declares, by the names of their components
\markup \line {
  \smuflLigature #'("accidentalParensLeft" "accidentalSharp" "accidentalParensRight")
  \smuflLigature #'("dynamicForte" "dynamicForte" "dynamicForte" "dynamicForte" "dynamicForte")
}

\layout { \context { \Score \smuflOn } }
