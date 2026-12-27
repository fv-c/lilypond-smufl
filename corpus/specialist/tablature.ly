% Specialist corpus (task 08.03): tablature with its staff
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 180\mm ragged-right = ##t }

music = \relative c { c4 e g c | <c, e g c e>2 r | c'8\2 d\harmonic e( f) g4-. a-> | }
\new StaffGroup <<
  \new Staff { \clef "treble_8" \music }
  \new TabStaff { \tabFullNotation \music }
>>
