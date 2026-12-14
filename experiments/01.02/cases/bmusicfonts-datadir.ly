\version "2.26.0"
\include "fontdir.ily"
\include "music.ily"
\include "bmusicdefinitions.ily"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm
  property-defaults.fonts.music = "BMusicFont" }
\score { \new Staff \music \layout { \context { \Score \bravuraOn } } }
