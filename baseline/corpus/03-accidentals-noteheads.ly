\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c' {
  cis4 des eisis feses | g! a? <bis d fis> <ces es ges> |
  \override NoteHead.style = #'cross c4 c
  \override NoteHead.style = #'diamond c c |
  \override NoteHead.style = #'slash c c
  \revert NoteHead.style \xNote c c \bar "|."
}
