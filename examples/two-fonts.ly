%% Two SMuFL fonts in one file (task 05.02): a font for each bookpart, and one staff with
%% another. From this directory, once for Bravura and once for Leland:
%%
%%   PYTHONPATH=../src python3 -m smufl_core profile /path/to/Bravura.otf \
%%     --metadata ../data/fonts/bravura/bravura_metadata.json -o /path/to/bravura.smufl.scm
%%   lilypond -I ../adapter/ly -I /path/to two-fonts.ly
\version "2.26.0"
\include "smufl/smufl.ily"

bravura = \smuflFont "Bravura.otf" "bravura.smufl.scm"
leland = \smuflFont "Leland.otf" "leland.smufl.scm"

\header { tagline = ##f }
\layout { \context { \Score \smuflByVariable } }

music = \relative c'' { \key d \major c4-. d8 e16 fis g4-> r | bes2\fermata b\trill | \bar "|." }

\book {
  \bookpart {
    \paper { smufl-font = \bravura }
    \score { \music \header { piece = "Bravura, from the paper of the bookpart" } }
  }
  \bookpart {
    \paper { smufl-font = \leland }
    \score { \music \header { piece = "Leland, from the paper of the bookpart" } }
    \score {
      <<
        \new Staff \music
        \new Staff \with { \smuflStaffUse \bravura } \music
      >>
      \header { piece = "Leland, and Bravura on the second staff" }
    }
  }
}
