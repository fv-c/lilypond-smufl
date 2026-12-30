\version "2.26.0"
% Collisions of the glyphs of the SMuFL adapter (task 06.02): stacked and parenthesized
% accidentals, key signatures, dots, articulations, flags, ledger lines, scales,
% parentheses round notes, rests and the pitch of a trill.
\paper { indent = 0  ragged-right = ##t }

chordAccidentals = { <cis' dis' eis' fis'>4 <ces'' des'' ees''>4 <cisis'' eses'' gis''>4
  <c' cis'>4 | <cis' ees' g' bes' d'' fis'' a''>1 | <ces' c''>4 <ceses'' cisis'''>4 r2 | }
composed = { cis''?4 des''?4 eses''?4 cisis''?4 | <ces''? ees''? ges''?>4
  <cis''? eis''? gis''?>4 c''!4 r4 | \set Staff.extraNatural = ##t cisis''4 cis'' eses'' ees'' |
  \set Staff.extraNatural = ##f }
keys = { \key cis \major cis''4 \key ces \major ces''4 \key c \major c''4
  \key a \major a'4 \key f \minor f'4 \key c \major c'4 r2 | }
dots = { c'''4.... r64 r4 r4 | <ces'' d'' e''>4.. f''16 g'4.. r16 |
  \autoBeamOff f'8. f'16 cis'8. fis'16 f,8.. fis'32 a,8. ais'16 | \autoBeamOn }
scripts = { c''4-.-> c''-- c''\fermata c''-^ | c,4-. c'''-> <c, c'''>2\fermata |
  cis''4->\fermata des''-.-- <cis'' eis''>4-^ r4\fermata | }
ledgers = { c,4 cis, des, eis, | cis'''4 des''' <cisis''' eses'''>2 |
  <a, ais'>4 <b cis>4 <c''' dis'''>2 | }
small = { \tiny <cis''? eis''?>4 \normalsize \new CueVoice { des''?4 cis'' } r4 |
  \grace { cis''16 } des''4 \acciaccatura fis''8 ges''4 r2 | }
parentheses = { c''4 \parenthesize c'' \parenthesize g' \parenthesize r |
  <\parenthesize e' g'>2 \parenthesize cis''4 \parenthesize a''-. |
  \pitchedTrill c'4\startTrillSpan des' c''\stopTrillSpan \pitchedTrill c''2\startTrillSpan dis'' |
  c''1\stopTrillSpan | }

music = { \new Staff { \time 4/4 \chordAccidentals \break \composed \break \keys \break
  \dots \break \scripts \break \ledgers \break \small \break \parentheses } }
\score { \music }
\score { \new Staff \with { \magnifyStaff #5/7 } { \time 4/4 \composed \break \keys \break \dots \break \parentheses } }
