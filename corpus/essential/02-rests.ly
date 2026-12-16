% Essential corpus (contract 01.03, section 6): breve to 128th, ledger lines, multi-measure rests
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff {
  \time 4/2 r\breve | a''\breve\rest | \time 4/4 r1 | r2 r4 r8 r16 r32 r64 r128 r128 |
  a''1\rest | c'1\rest | a''2\rest c'2\rest | \compressMMRests { R1*2 | R1*9 | R1*16 } \bar "|."
}
