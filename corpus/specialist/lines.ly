% Specialist corpus (task 08.03): lines made of repeated glyphs, and percent repeats
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 180\mm ragged-right = ##f }

\new Staff \relative c' {
  c1\startTrillSpan d e\stopTrillSpan \break
  e1\startTrillSpan f g a\stopTrillSpan \break
  c,2.\startTrillSpan s4\stopTrillSpan
  \pitchedTrill c2\startTrillSpan d e2\stopTrillSpan r2 \break
  <c e g c>2\arpeggio \arpeggioArrowUp <c e g c>2\arpeggio \arpeggioArrowDown <c e g c>2\arpeggio
  \arpeggioNormal <c e>2\arpeggio <f, a c f a c f a>1\arpeggio <c' e g>8\arpeggio r r4 r2 \break
  \arpeggioBracket <c e g c>2\arpeggio \arpeggioParenthesis <c e g c>2\arpeggio \arpeggioNormal
  \override Glissando.style = #'trill c2\glissando g'
  \override Glissando.style = #'zigzag c,2\glissando g'
  \override TextSpanner.style = #'trill c,2\startTextSpan g'\stopTextSpan \break
  \repeat percent 2 { c,4 d e f } \repeat percent 2 { c1 d }
  \repeat percent 4 { c4 } \repeat percent 2 { c8 d } \repeat tremolo 8 { c16 e } c4:32 r
}

\new PianoStaff \with { connectArpeggios = ##t } <<
  \new Staff { <c' e' g'>1\arpeggio }
  \new Staff { \clef bass <c e g>1\arpeggio }
>>
