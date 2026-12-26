%% The comparison score of the engraving defaults (task 07.03, tools/layout_check.py): every
%% object whose size SMuFL engravingDefaults can govern, with neighbours that it could run
%% into. A flute and two clarinets in a bracket with a sub-bracket (the second clarinet on a
%% staff of 5/7), a voice with lyrics and a piano. Twelve bars, twelve bars of rest and an
%% ending. Original music of this project; absolute pitches.

flute = {
  \key d \major \time 4/4
  %% 1-4: beams of 16th and 32nd, ledger lines, slurs, hairpins
  \mark \markup \box "A"
  d''16(\p e'' fis'' g'' a'' b'' cis''' d''') e'''8[ d'''] r4 |
  fis'''4\f\> e'''( cis'''2)\! |
  ais''32( b'' cis''' d''' e''' fis''' g''' a''') b'''8\sf[ fis'''] d'''[ a''] fis''[ d''] |
  a'8[ cis''!] e''\<[ a''] cis'''8.[ e'''16] a'''4\! \bar "||"
  %% 5-9: tuplets, a text spanner with an arrow, an ottava, a repeat with endings
  \tuplet 3/2 { b''4 cis''' d''' } \tuplet 3/2 { e'''8[ d''' cis'''] } b''4 |
  \once \override TextSpanner.bound-details.left.text = "rit."
  \once \override TextSpanner.bound-details.right.arrow = ##t
  a''4\startTextSpan g'' fis'' e''\stopTextSpan |
  \repeat volta 2 { \ottava #1 d'''8 e''' fis''' g''' a''' g''' fis''' e''' | \ottava #0 }
  \alternative { { d'''2~ d'''4 r4 } { d'''1\repeatTie } }
  %% 10-12: a dashed bar line, a glissando, tremolos
  \mark \markup \box "B"
  a''2 b''4 cis'''4^\markup \box "solo" \bar "!"
  g''4\glissando d'''4 c'''4:32 b''4:32 |
  \repeat tremolo 8 { a''16 d''' } |
  R1*12
  d''1\fermata \bar "|."
}

clarinetOne = {
  \key d \major
  a'2(\mp b'4 cis''~ |
  cis''4) d''8( e'') fis''2~\< |
  fis''4 g''\! a''2~ |
  a''1 |
  e''4\( fis'' g'' a''\) |
  <d'' fis''>2~ <d'' fis''>2 |
  b'8 cis'' d'' e'' fis'' e'' d'' cis'' |
  a'2~ a'4 r4 |
  a'1 |
  \grace { b'16[ cis''] } d''4 \acciaccatura e''8 fis''4 g''4 \appoggiatura a''8 g''4 |
  \new CueVoice { cis'''8( d''') } e''4\laissezVibrer r2 |
  \magnifyMusic #0.63 { b'8[ cis''] d''[ e''] } fis''2 |
  R1*12
  a'1\fermata |
}

clarinetTwo = {
  \key d \major
  fis'8[ a' d'' a'] fis'[ a' d'' a'] |
  g'16[ b' d'' b'] g'[ b' d'' b'] g'4~ g' |
  a4( b cis' d') |
  e'2~\> e'2\! |
  cis''4 cis'' cis'' cis'' |
  d''1\p |
  g'4 a' b' cis'' |
  fis'1 |
  fis'1 |
  e'4 e' e' e' |
  d'2 r2 |
  a4 a a a |
  R1*12
  fis'1\fermata |
}

voice = {
  \key d \major
  d''2 e''4( fis'') |
  g''2.( fis''4) |
  e''4 d'' cis'' b' |
  a'1 |
  b'4 cis'' d'' e'' |
  fis''2( e'') |
  d''4 d'' d'' d'' |
  d''2 r2 |
  d''1 |
  cis''4 cis'' cis'' cis'' |
  b'2 b' |
  a'2~ a' |
  R1*12
  d''1\fermata |
}

words = \lyricmode {
  Lu -- ce __ al __ mat -- ti -- no re __ sta qui con noi pa __
  ce del mon -- do sem -- pre qui con me nel cie -- lo A -- men __
}

pianoUpper = {
  \key d \major
  <d' e' a'>4 <cis' d' gis'> <d' fis' a' d''>2 |
  <g' b' d''>4 <g' bis' e''> <a' cis'' e''>2 |
  <a'' b'' d'''>4\arpeggio <bes'' c''' e'''> <gis'' a'' cis'''>2 |
  <cis' e' a'>1\fermata |
  d''8 e'' fis'' g'' a''4 a'' |
  <d' fis' a'>1~ |
  <d' fis' a'>2 r2 |
  <fis' a' d''>2 r2 |
  <fis' a' d''>1 |
  %% 10: cross-staff beams
  \repeat unfold 4 { \change Staff = "low" d16[ a \change Staff = "up" fis' a'] } |
  <cis'' e'' a''>2-> <d'' fis'' b''> |
  <e'' g'' cis'''>1 |
  R1*12
  <d' fis' a' d''>1\fermata |
}

pianoLower = {
  \clef bass \key d \major
  \set Staff.pedalSustainStyle = #'bracket
  <d, d>4\sustainOn <a,, a,> <d, d>2\sustainOff |
  <g,, g,>4\sustainOn <gis,, gis,> <a,, a,>2\sustainOff |
  <b,, b,>4 <c, c> <cis, cis>2 |
  <a,, e, a,>1 |
  d8 e fis g a4 a |
  d1~ |
  d2 r2 |
  <d a>2 r2 |
  d1 |
  s1 |
  a,2 b, |
  <a, cis>1 |
  R1*12
  <d, d>1\fermata |
}

%% The score: the music TIMES times, with EXTRA (the breaks of a fixed layout) on the flute.
comparisonStaves =
#(define-music-function (times extra) (index? ly:music?)
   #{
     <<
       \new StaffGroup <<
         \new Staff << \repeat unfold #times \flute #extra >>
         \new StaffGroup \with { systemStartDelimiter = #'SystemStartSquare } <<
           \new Staff \repeat unfold #times \clarinetOne
           \new Staff { \magnifyStaff #5/7 \repeat unfold #times \clarinetTwo }
         >>
       >>
       \new Staff \new Voice = "sung" \repeat unfold #times \voice
       \new Lyrics \lyricsto "sung" \words
       \new PianoStaff <<
         \new Staff = "up" \repeat unfold #times \pianoUpper
         \new Staff = "low" \repeat unfold #times \pianoLower
       >>
     >>
   #})

\layout { \context { \Score skipBars = ##t } }
