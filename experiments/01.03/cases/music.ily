%% Spike 01.03 corpus: clefs and clef changes, stems both ways, ledger lines,
%% whole/half/quarter heads, four rest values, sharp/flat/natural.
upper = {
  \clef treble \time 4/4
  c''4 d'' e'' f'' | g'1 | a'2 r2 | fis'4 bes' r8 c''8 r4 |
  cis''4 c'' d''' e''' | \clef bass c4 e g b | \clef treble b4 c' r2 \bar "|."
}
lower = {
  \clef bass
  c2 g, | c1 | r4 a, bes,2 | r2 r4 r8 g,8 |
  e,4 f, g, a, | c1 | r1
}
