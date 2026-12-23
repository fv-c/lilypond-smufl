% Diagnostic corpus of the SVG audit (task SVG.01): one of everything that the SVG output has
% to carry, on two pages. Without the adapter it prints in Emmentaler; the tools of
% experiments/svg.01 switch a SMuFL font on from outside. SegnoMark, CodaMark, pedal, brace,
% \note and \musicglyph stay in Emmentaler on purpose: they are the fallback.
\version "2.26.0"

\header { title = "SVG <corpus> & \"text\"" composer = "Ordinary text, àéîõü" tagline = ##f }

upper = \relative c'' {
  \key es \major \time 4/4 \tempo "Allegro" 4 = 96
  c4-.\mf d8 e16 fis g4-> r | bes2\fermata\f b\trill | <c, e g>4 <cis dis gis> <f a c es>2 |
  \clef alto e,8\p f16 g a4 \clef tenor b8 r c16 r32 d64 r r8 | \break
  \time 3/8 \clef treble gis8-\prall ais-\turn b-\mordent | \time 2/2 c,1~ | c2..\sfz r8 |
  \segnoMark 1 cisis4 \< deses eis fes\! | \codaMark 1 \grace { d16 e } f4 \acciaccatura g8 a4 \appoggiatura b8 c2 |
  \new CueVoice { \stemUp e,8 f g4 } \stemNeutral r2 | \bar "|."
}

lower = \relative c {
  \clef bass \key es \major \time 4/4
  d8 e fis g a4 r | r2 gis?2 | d4.\pp c8 bes,2 | r4 r8 r16 r32 r64 r64 cis2 |
  \time 3/8 a'8-\upbow b-\downbow c-\flageolet | \time 2/2 r1 | R1 |
  c,4\sustainOn d e f\sustainOff | <c e g c>2 q | \breathe c4. d8 e2 | \bar "|."
}

music = <<
  \new PianoStaff <<
    \new Staff \new Voice = "a" \upper
    \new Lyrics \lyricsto "a" { Ky -- ri -- e e -- le -- i -- son, Chri -- ste __ e -- le -- i -- son }
    \new Staff \lower
  >>
>>

#(define-public (svg-attributes id) `((id . ,id) (class . "chosen") (data-voice . "upper")))

sizes =
#(define-music-function (id) (string?) #{ \relative c'' {
  \once \override NoteHead.output-attributes = #(svg-attributes id)
  c8 cis d-. es
  \once \override NoteHead.color = #red f4 \tweak font-size #-4 g |
  \once \override Script.rotation = #'(20 0 0) a4-> b\fermata c2\ff | \bar "|."
} #})

\markup \column {
  \line { "Music in text:" \note {8.} #UP \musicglyph "scripts.trill" \with-url "https://lilypond.org/" "a link" }
}
\score { \music }
\pageBreak
\score {
  <<
    \new Staff \with { instrumentName = "20" } \sizes "head-20"
    \new Staff \with { instrumentName = "14" \magnifyStaff #14/20 } \sizes "head-14"
    \new Staff \with { instrumentName = "26" \magnifyStaff #26/20 } \sizes "head-26"
    \new Staff \with { instrumentName = "-3" fontSize = #-3 } \sizes "head-3"
  >>
}
\score { \music }
