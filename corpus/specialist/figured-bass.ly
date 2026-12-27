% Specialist corpus (task 08.03): figured bass
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 180\mm ragged-right = ##t }

<<
  \new Staff { \clef bass c4 d e f | g2 c | }
  \figures { <6>4 <6 4> <7 5+> <4\+ 2> | <5/ 3->2 <_+> | }
>>
