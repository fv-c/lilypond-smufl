% Essential corpus (contract 01.03, section 6): heads, stems, chords, ledger lines, seconds
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c' {
  \time 4/2 c\breve | d'\breve | \time 4/4 e1 | f2 c,2 | c4 c'' e,8 [ f ] g16 [ a b c ] |
  <c, e g>4 <c d e f>4 <a' b c>2 | a,4 f d'''4 f | <g,, a b c d>1 \bar "|."
}
