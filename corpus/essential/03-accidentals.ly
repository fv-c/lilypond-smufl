% Essential corpus (contract 01.03, section 6): accidentals, cautionary, key signatures with cancellation
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c' {
  \key d \major cis4 des eisis feses | g! a? bes? <bis d fis> |
  \key es \major es4 e bes b | \key c \major ces4 c cis c |
  \key cis \major c4 cis \key ces \major c ces \bar "|."
}
