% Specialist corpus (task 08.03): drum staves and percussion signs
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 180\mm ragged-right = ##t }

\new DrumStaff \drummode {
  bd4 sn hh hho | hhc hhp cymc cymr | tomh tommh toml tomfl | ss <bd sn> <hh cymr> r |
  bd8 sn hh hh cymc4 cymra | cymca cymcb cyms cymch |
}

\new DrumStaff \with {
  drumStyleTable = #percussion-style
} \drummode {
  tamb4 cab mar gui | cb wbh wbl tri | trio trim boh bol | cgh cgl timh timl |
  agh agl vibs cl | whs whl rb hc |
}

\new DrumStaff \with {
  drumStyleTable = #timbales-style
  \override StaffSymbol.line-count = #2
} \drummode { timh4 ssh timl ssl | cb4 timh8 timh timl2 | }

\new DrumStaff \with { drumStyleTable = #agostini-drums-style } \drummode {
  bd4 sn hh hho | cymr tomh toml tomfl |
}

% ghost notes in parentheses
\new DrumStaff \drummode { sn4 \parenthesize sn \parenthesize hh sn }

% the words that LilyPond does not give a meaning to: the score says it
\new Staff \relative c'' {
  c4\tweak smufl-technique #'percussion \open
  c4\tweak smufl-technique #'percussion \stopped
  c4\open c4\stopped | c4\halfopen c4\flageolet c2 |
}
