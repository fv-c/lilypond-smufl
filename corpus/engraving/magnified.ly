\version "2.26.0"
%% The same music on staves of two thirds: what \magnifyStaff does to each value.
\include "music.ily"

\paper { indent = 2\cm }


\score {
  <<
    \new StaffGroup <<
      \new Staff { \magnifyStaff #2/3 \engravingUpper }
      \new Staff { \magnifyStaff #2/3 \engravingLower }
      \new StaffGroup \with { systemStartDelimiter = #'SystemStartSquare } <<
        \new Staff { \magnifyStaff #2/3 s1*30 }
        \new Staff { \magnifyStaff #2/3 s1*30 }
      >>
    >>
    \new Staff \with { \magnifyStaff #2/3 aDueText = \markup \box "I" } \engravingParts
    \new Staff \new Voice = "sung" { \magnifyStaff #2/3 \engravingVoice }
    \new Lyrics \lyricsto "sung" { la __ la }
  >>
}
