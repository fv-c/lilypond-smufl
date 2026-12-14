\version "2.26.0"
\include "fontdir.ily"
ekmFont = "Bravura"
\include "cosmufl.ily"
\include "music.ily"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }
\score {
  \new Staff \music
  \layout { \context { \Score \ekmSmuflOn #'all } }
}
