% Specialist corpus (task 08.03): pedal marks and the delimiters of a system
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 180\mm ragged-right = ##t }

\new PianoStaff <<
  \new Staff { c''1 c'' c'' c'' c'' c'' c'' c'' }
  \new Staff {
    \clef bass
    c1\sustainOn c2\sustainOff\sustainOn c\sustainOff
    c1\sostenutoOn c\sostenutoOff c\unaCorda c\treCorde
    \set Staff.pedalSustainStyle = #'mixed c\sustainOn c\sustainOff
  }
>>

\new StaffGroup <<
  \new Staff { c''1 }
  \new StaffGroup \with { systemStartDelimiter = #'SystemStartSquare } <<
    \new Staff { c''1 }
    \new Staff { c''1 }
  >>
>>

\new ChoirStaff <<
  \new Staff { c''1 }
  \new Staff { c''1 }
>>
