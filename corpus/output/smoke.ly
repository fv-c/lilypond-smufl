% Smoke test of the output formats (task 05.03): notes, clefs, rests, accidentals,
% beams, lyrics and dynamics on two pages. All of it has a SMuFL glyph, so no
% glyph of Emmentaler may be left when the adapter is switched on.
\version "2.26.0"

\header { title = "Smoke" tagline = ##f }

upper = \relative c'' {
  \key d \major \time 4/4
  c4-.\mf d8 e16[ fis] g4-> r | bes2\fermata\f b\trill |
  r1 | \clef alto e,,8\p[ f g a] b4 r8 c16 d | \bar "|."
}

lower = \relative c {
  \clef bass \key d \major
  d8[ e fis g] a4 r | r2 gis?2 | d4.\pp c8 bes,2 | r4 r8 r16 r32 r64 r64 cis2 | \bar "|."
}

music = <<
  \new Staff \new Voice = "a" \upper
  \new Lyrics \lyricsto "a" { Ky -- ri -- e e -- le -- i -- son, Chri -- ste e -- le -- i -- son }
  \new Staff \lower
>>

\score { \music }
\pageBreak
\score { \music }
