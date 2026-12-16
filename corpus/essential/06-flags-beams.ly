% Essential corpus (contract 01.03, section 6): single flags up and down, beams, tremolo
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c' {
  \autoBeamOff e8 f16 g32 a64 g128 f128 r4 r2 | c''8 d16 e32 f64 e128 d128 r4 r2 |
  \autoBeamOn c,8 d e f g16 a b c d32 c b a g f e d | c8 [ d16 e32 f64 g ] r4 c,2:16 \bar "|."
}
