% Essential corpus (contract 01.03, section 6): ties, slurs, phrasing slurs, tuplets, glissando
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c'' {
  c4~ c c( d | e) f\( g a | b2\) c,\glissando | \tuplet 3/2 { c8 d e } \tuplet 3/2 { c4 d e } c4 \bar "|."
}
