\version "2.26.0"
\include "music.ily"

\paper { indent = 2\cm }

\score {
  <<
    \new StaffGroup <<
      \new Staff \engravingUpper
      \new Staff \engravingLower
      \new StaffGroup \with { systemStartDelimiter = #'SystemStartSquare } <<
        \new Staff { s1*30 }
        \new Staff { s1*30 }
      >>
    >>
    \new Staff \with { aDueText = \markup \box "I" } \engravingParts
    \new Staff \new Voice = "sung" \engravingVoice
    \new Lyrics \lyricsto "sung" { la __ la }
  >>
}
