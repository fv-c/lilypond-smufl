%% Music of the engraving defaults corpus (task 07.01, tools/engraving_check.py).
%% One staff group with every object whose size an entry of SMuFL engravingDefaults
%% could govern. Absolute pitches, so that each case stands on its own.

engravingUpper = {
  %% beams: two, then four
  c''16 d'' e'' f'' g''8 a'' r2 |
  c'64 d' e' f' g' a' b' c'' c''8 r4 r2 |
  %% ledger lines: quarter heads, one in each column
  c'''4 e''' a c' |
  %% solid slurs and ties of each kind
  g'4( g') b'~ b' |
  g'4\( g'\) d''\repeatTie d''\laissezVibrer |
  e'4\< f' g' a'\! \bar "||"
  b'1 \bar "!"
  b'1 \bar ".|:"
  b'1 \bar ":|."
  \ottava #1 c'''4 d''' e''' f''' \ottava #0 |
  \tuplet 3/2 { b'4 b' b' } b'2 |
  \once \override TextSpanner.bound-details.right.arrow = ##t
  b'4\startTextSpan b' b' b'\stopTextSpan |
  \mark \markup \box "A"
  \repeat volta 2 { b'1 | } \alternative { { b'1 } { b'1 } }
  \compressMMRests R1*14^\markup \box "B"
  %% the bar lines with brackets and segno take the same distances
  b'1 \bar ":|.:"
  b'1 \bar "[|:"
  b'1 \bar ":|]"
  b'1 \bar "|.S"
  %% the two thin lines under a segno are a double bar line with a distance of its own
  b'1 \bar "S"
  %% boxes around the other text instructions; \tempoMark is new in 2.27
  b'1^\markup \box "C"
  \textMark \markup \box "D" b'1
  \sectionLabel \markup \box "E" b'1
  \tempo \markup \box "F" b'1
  \jump \markup \box "G" b'1
  \set Staff.instrumentCueName = \markup \box "H" b'1
  %% the pedals written in words: their strings are the context's, a box is asked with a tweak
  \set Staff.pedalSustainStyle = #'text
  b'1-\tweak text \markup \box "K" \sostenutoOn-\tweak text \markup \box "L" \unaCorda
  b'1\sostenutoOff\treCorde
  b'1 \bar "|."
}

engravingLower = {
  \set Staff.pedalSustainStyle = #'bracket
  c'4\sustainOn c' c' c'\sustainOff |
}

%% two players on one staff: the part combiner writes the boxed text
engravingParts = \partCombine { c''2 c'' } { c''2 c'' }

engravingVoice = {
  c''2( d''4) e'' |
}
