%% Essential example of the SMuFL adapter (task 05.01): one score in Emmentaler, the
%% same score with a SMuFL font. From this directory, once:
%%
%%   PYTHONPATH=../src python3 -m smufl_core profile /path/to/Bravura.otf \
%%     --metadata ../data/fonts/bravura/bravura_metadata.json -o /path/to/bravura.smufl.scm
%%   lilypond -I ../adapter/ly -I /path/to essential.ly
\version "2.26.0"
\include "smufl/smufl.ily"

\smuflLoad "Bravura.otf" "bravura.smufl.scm"

\header { tagline = ##f }

music = <<
  \new Staff \relative c'' {
    \key d \major \time 4/4
    c4-. d8 e16 fis g4-> r | bes2\fermata b\trill | \time 12/8 c4.\mf d8 r4 r2.\ff |
    \clef alto c,1. \bar ":|."
  }
  \new Staff \relative c { \clef bass \key d \major d1 | d2 r | d1. | gis?1. }
>>

\score { \music \header { piece = "Emmentaler" } }

\score {
  \music
  \header { piece = \markup \concat { "SMuFL " \smuflGlyph "gClef" } }
  \layout { \context { \Score \smuflOn } }
}
