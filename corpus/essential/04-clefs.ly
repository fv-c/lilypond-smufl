% Essential corpus (contract 01.03, section 6): treble, bass, alto, tenor, percussion, changes, octaves
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c' {
  \clef treble c4 c \clef bass c, c | \clef alto c' c \clef tenor c c |
  \clef percussion c4 c \clef "treble_8" c c | \clef "treble^8" c''4 c \clef "bass_8" c,,, c \bar "|."
}
\new Staff { \clef bass c1 }
\new Staff { \clef alto c'1 }
\new Staff { \clef percussion c'1 }
