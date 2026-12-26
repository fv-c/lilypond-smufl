\version "2.26.0"
%% G5. Grace notes take beam-thickness from the settings that LilyPond gives them, over the value
%% for the score: the size of the font never reaches them (the same holds for cue voices).
\paper { ragged-right = ##t }
{ \override Score.Beam.beam-thickness = #0.5 c''8[ d''] \grace { e''16[ f''] } g''8[ a''] r2 }
