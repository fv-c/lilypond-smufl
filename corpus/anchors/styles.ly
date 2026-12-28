\version "2.26.0"
% The side of the head on which a stem stands, for every head style of LilyPond that has
% stems (GATE-08). tools/anchor_check.py compares it with the run with Emmentaler: only
% what the support matrix declares under `movedStems` may differ.
\header { tagline = ##f }
\paper { indent = 0 ragged-right = ##t }

% both directions, forced, whatever the pitch
both = #(define-music-function (music) (ly:music?)
  #{ \stemUp #music \stemDown $(ly:music-deep-copy music) \stemNeutral \break #})
style = #(define-music-function (name) (symbol?) #{ \override NoteHead.style = #name #})
heads = { c''2 c''4 c''8 r8 }
scale = { c'2 d'2 e'2 f'2 g'2 a'2 b'2 c'4 d'4 e'4 f'4 g'4 a'4 b'4 }

\new Staff \with { \omit TimeSignature } {
  \cadenzaOn \autoBeamOff
  \style #'default \both \heads \style #'altdefault \both \heads
  \style #'baroque \both \heads \style #'neomensural \both \heads
  \style #'mensural \both \heads \style #'petrucci \both \heads
  \style #'blackpetrucci \both \heads \style #'semipetrucci \both \heads
  \style #'harmonic \both \heads \style #'harmonic-black \both \heads
  \style #'harmonic-mixed \both \heads \style #'diamond \both \heads
  \style #'cross \both \heads \style #'xcircle \both \heads
  \style #'triangle \both \heads \style #'slash \both \heads
}

\new Staff \with { \omit TimeSignature } {
  \cadenzaOn \autoBeamOff
  \aikenHeads \both \scale
  \sacredHarpHeads \both \scale
  \southernHarmonyHeads \both \scale
  \funkHeads \both \scale
  \walkerHeads \both \scale
  \aikenThinHeads \both \scale
}

% the notation of the context chooses other glyphs for the same styles
\new MensuralStaff \new MensuralVoice { \both { f'2 f'4 } }
\new PetrucciStaff \new PetrucciVoice { \both { f'2 f'4 } }

% and so do drum styles: the `mensural` head of the Chinese cymbal is a black diamond,
% with anchors also in a font that has none for the heads of a Staff
\new DrumStaff \drummode { \both { cymch2 cymch4 } }
