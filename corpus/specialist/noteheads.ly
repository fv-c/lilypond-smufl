% Specialist corpus (task 08.03): note head styles, shape notes, longa and maxima
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 180\mm ragged-right = ##t }

heads = { c''\breve c''1 c''2 c''4 c''8 r8 \bar "|" }
style = #(define-music-function (name) (symbol?) #{ \override NoteHead.style = #name #})

\new Staff \with { \omit TimeSignature } {
  \cadenzaOn
  \heads \style #'altdefault \heads \break
  \style #'baroque \heads \style #'neomensural \heads \break
  \style #'mensural \heads \style #'petrucci \heads \break
  \style #'blackpetrucci \heads \style #'semipetrucci \heads \break
  \style #'harmonic \heads \style #'harmonic-black \heads \break
  \style #'harmonic-mixed \heads \style #'diamond \heads \break
  \style #'cross \heads \style #'xcircle \heads \break
  \style #'triangle \heads \style #'slash \heads
}

% shape notes: the seven degrees, in the styles that LilyPond ships
scale = \relative c' { c4 d e f g a b c c2 d e f g a b c \bar "|" }
\new Staff \with { \omit TimeSignature } {
  \cadenzaOn
  \aikenHeads \scale \break
  \sacredHarpHeads \scale \break
  \southernHarmonyHeads \scale \break
  \funkHeads \scale \break
  \walkerHeads \scale \break
  \aikenThinHeads \scale
}

% longa and maxima, stems up and down; the default style has no maxima
long = { e'\longa c''\longa \bar "|" }
maximas = { e'\maxima c''\maxima \bar "|" }
\new Staff \with { \omit TimeSignature } {
  \cadenzaOn
  \long \style #'baroque \long \maximas \break
  \style #'neomensural \long \maximas \style #'mensural \long \maximas \break
  \style #'petrucci \long \maximas \style #'blackpetrucci \long \maximas \break
  \style #'semipetrucci \long \maximas
}
