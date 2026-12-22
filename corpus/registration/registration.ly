\version "2.26.0"
% Registration of the glyphs of the SMuFL adapter (task 06.03): clefs, rests, time
% signatures, dynamics and ornaments, on several sizes of staff, tablature and percussion.
\header { tagline = ##f }
\paper { indent = 0  ragged-right = ##t  paper-width = 500\mm  paper-height = 600\mm  line-width = 480\mm }

clefs = { \clef treble c''4 \clef bass c4 \clef alto c'4 \clef tenor a4 \clef treble c''4
  \break \clef percussion c'4 \clef "treble_8" c'4 \clef varC c'4 \clef tenorG c'4 r2. | }
rests = { r1 | r2 r4 r8 r16 r32 r32 | r64 r64 r32 r16 r8 r4 r2 | R1 | R1\fermata |
  r\breve | \override Rest.style = #'classical r4 r4 r2 |
  \override Rest.style = #'z r4 r4 r2 | \revert Rest.style
  << { r4 r8 r8 r2 } \\ { r2 r4 r4 } >> | }
times = { \time 4/4 c''1 \time 2/2 c''1 \numericTimeSignature \time 4/4 c''1 \time 3/4 c''2.
  \time 12/16 c''8. c'' c'' c'' \time 5/8 c''2 c''8 \defaultTimeSignature \time 4/4 c''1 }
dynamics = { c''4\p c''\f c''\ff c''\mf | c'4\pp c'\sfz c'\fp c'\n |
  <c' e' g'>4\f c'''4\p c,4\f g'8\mp r | c''2\< c''2\f\> | c''1\p | c''4^\f c''_\p r2 | }
ornaments = { c''4\trill c''\turn c''\mordent c''\prall | c''4\reverseturn c''\prallprall
  c''\upprall c''\downmordent | c''4\fermata c'\fermata a''\trill c'\turn |
  c''4\shortfermata c''\longfermata c''\verylongfermata c''-> |
  c''4-. c''-- c''-^ c''-! | b'4-. f'-- d''-> g'-. |
  c''4 \breathe c'' \caesura c'' c''\segno | c''2 \caesura\fermata c'' | }
music = { \clefs \break \rests \break \times \break \dynamics \break \ornaments }

\score { \new Staff \music }
\score { \new Staff \with { \magnifyStaff #5/7 } \music }
\score { \new Staff \music \layout { #(layout-set-staff-size 14) } }
\score { \new Staff \music \layout { #(layout-set-staff-size 26) } }
\score { \new Staff \with { fontSize = #-3 } { \times \break \dynamics \break \ornaments } }
\score { <<
  \new TabStaff { c4 e g c' | r1 }
  \new TabStaff \with { stringTunings = #bass-tuning } { c,4 e, g, c | r1 }
>> }
\score { <<
  \new DrumStaff \drummode { bd4 sn hh r | R1 | r2 bd2\f }
  \new DrumStaff \with { \override StaffSymbol.line-count = #1 drumStyleTable = #percussion-style }
    \drummode { bd4 r8 r16 r r2 | R1 | bd1\fermata }
>> }
