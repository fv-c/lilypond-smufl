\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c'' {
  c8( d e f) g[ f e d] | \tuplet 3/2 { c8 d e } c4~ c8 c\( d e |
  f2\) \glissando c | \repeat tremolo 8 { c16 e } | c2:32 c2:16 \bar "|."
}
