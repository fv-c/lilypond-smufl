% Essential corpus (contract 01.03, section 6): bar lines, repeats, brace, brackets, volta, ottava, navigation
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

<<
  \new StaffGroup <<
    \new Staff \relative c'' {
      \repeat volta 2 { c4 c c c | } \alternative { { c1 | } { c1 | } }
      \segnoMark \default c1 \bar "||" \codaMark \default c1 | \ottava #1 c'1 \ottava #0 c,1\arpeggio \bar "|."
    }
    \new Staff \relative c'' { c1 c c c c c c }
  >>
  \new PianoStaff <<
    \new Staff \relative c'' { \repeat volta 2 { c1 | } \alternative { { c1 | } { c1 | } } c1 c c <c e g>1\arpeggio }
    \new Staff \relative c { \clef bass c1 c c c c c c }
  >>
>>
