\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff \relative c'' {
  c4-.\ppp c-> c-- c-^ | c-!\mf c\fermata c\trill c\turn |
  c\mordent\sfz c\prall c\upbow c\downbow |
  c\<  c c c\fff | c\sustainOn c c c\sustainOff \segnoMark \default |
  d4 d d d | \codaMark \default \grace d8 c2 \acciaccatura d8 c2 \arpeggioNormal |
  <c e g>1\arpeggio \bar "|."
}
