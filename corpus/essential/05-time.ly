% Essential corpus (contract 01.03, section 6): numeric, common, cut, changes
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c'' {
  \time 4/4 c1 | \time 2/2 c1 | \numericTimeSignature \time 4/4 c1 | \time 3/4 c2. | \time 5/8 c8 c c c c |
  \time 6/8 c4. c | \time 12/16 c8. c c c | \time 9/8 c4. c c | \time 7/4 c1.. \bar "|."
}
