\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c'' {
  \time 4/2 b\breve | \time 4/4 b1 | b2 b4 b8 b16 b32 b64 b64 |
  r1 | r2 r4 r8 r16 r32 r64 r64 |
  b8 r b16 r r8 b4.. b16 |
  \compressMMRests R1*4 \bar "|."
}
