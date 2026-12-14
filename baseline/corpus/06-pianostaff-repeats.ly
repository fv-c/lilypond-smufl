\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new PianoStaff <<
  \new Staff \relative c'' {
    \repeat volta 2 { c4 e g c | }
    \alternative { { b1 } { c1 } }
    \ottava #1 c'4 c c c | \ottava #0 c,,1 \fine
  }
  \new Staff \relative c {
    \clef bass
    \repeat volta 2 { c2 g' | }
    \alternative { { g,1 } { c1 } }
    c4 c c c | c1
  }
>>
