%% Source of fonts.png, the picture at the top of the README: the same bars in Emmentaler
%% and in three SMuFL fonts.  From this directory, with the three profiles written as the
%% README says and FONTS the directory that holds fonts and profiles:
%%
%%   lilypond -I ../../adapter/ly -I FONTS --png -dresolution=220 -dcrop fonts.ly
%%
%% and keep fonts.cropped.png as fonts.png.
\version "2.26.0"
\include "smufl/smufl.ily"

bravura = \smuflFont "Bravura.otf" "bravura.smufl.scm"
leland = \smuflFont "Leland.otf" "leland.smufl.scm"
petaluma = \smuflFont "Petaluma.otf" "petaluma.smufl.scm"

\header { tagline = ##f }
\paper {
  indent = 0
  line-width = 165\mm
  ragged-right = ##f
}

music = \new Staff \relative c'' {
  \key a \major \time 4/4
  \partial 8 e8\p( |
  a4-.) gis8 fis e16 d cis b a8 r16 b |
  cis8\< e a4-> eis\f\fermata fis8 r |
  b2\trill a4 r \bar "|."
}

#(define-markup-command (name layout props text) (markup?)
   (interpret-markup layout props
                     #{ \markup \column { \vspace #0.8 \sans \bold \fontsize #1 #text } #}))

\markup \name "Emmentaler (LilyPond's own font)"
\score { \music }

\markup \name "Bravura"
\score { \music \layout { smufl-font = \bravura \context { \Score \smuflByVariable } } }

\markup \name "Leland"
\score { \music \layout { smufl-font = \leland \context { \Score \smuflByVariable } } }

\markup \name "Petaluma"
\score { \music \layout { smufl-font = \petaluma \context { \Score \smuflByVariable } } }
