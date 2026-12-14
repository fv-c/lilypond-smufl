\version "2.26.0"
\include "fontdir.ily"
\paper {
  #(define fonts (set-global-fonts #:music "BMusicFont" #:brace "profondo"))
}
\include "bmusicdefinitions.ily"
\include "music.ily"
\score { \new Staff \music \layout { \context { \Score \bravuraOn } } }
