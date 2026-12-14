\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c' {
  \clef treble \key d \major \time 4/4 d4 e fis g |
  \clef bass \key bes \major \time 3/4 bes,,4 c d |
  \clef alto \key c \minor \time 2/2 c'2 es |
  \clef tenor \key a \major \time 6/8 a4. cis |
  \clef percussion \time 5/4 c4 c c c c \bar "|."
}
