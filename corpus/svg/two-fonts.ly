% Diagnostic corpus of the SVG audit (task SVG.01): two SMuFL fonts, Emmentaler and the glyph
% markup in one file. Needs the adapter and the profiles of Bravura and Leland on the include
% path; the options of the audit are set by experiments/svg.01.
\version "2.26.0"
\include "smufl/smufl.ily"
#(if (defined? 'svg-audit-options) (svg-audit-options))
bravura = \smuflFont "Bravura.otf" "bravura.smufl.scm"
leland = \smuflFont "Leland.otf" "leland.smufl.scm"
\header { tagline = ##f }
\layout { \context { \Score \smuflUse \bravura } }
music = \relative c'' { \clef treble \key d \major c4-.\mf d8 e16 fis g4-> r | bes2\fermata b\trill | \bar "|." }
\markup \line { "Bravura" \override #`(smufl-font . ,bravura) \smuflGlyph "gClef"
                "Leland" \override #`(smufl-font . ,leland) \smuflGlyph "gClef" }
\score { << \new Staff \music \new Staff \with { \smuflStaffUse \leland } \music
            \new Staff \with { \smuflStaffUse ##f } \music >> }
