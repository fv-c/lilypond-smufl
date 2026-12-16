% Essential corpus (contract 01.03, section 6): cue notes, magnified staff, grace notes, staff sizes 14, 20, 26
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

music = \relative c'' {
  \time 4/4 c4. d8 \grace { e16 } f4-. r8 fis | \clef bass c,,4 \acciaccatura d8 e4 \clef treble
  \new CueVoice { \voiceOne c''8 d16 e~ e4 } \bar "|."
}
\score { \new Staff \music \layout { #(layout-set-staff-size 14) } }
\score { \new Staff \music \layout { #(layout-set-staff-size 20) } }
\score { \new Staff \music \layout { #(layout-set-staff-size 26) } }
\score { \new Staff \with { \magnifyStaff #2/3 } \music }
