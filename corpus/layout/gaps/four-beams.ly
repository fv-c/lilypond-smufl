\version "2.26.0"
%% G4. The space between beams set by Beam.length-fraction holds up to three beams; with four
%% LilyPond spaces them otherwise. 0.952 gives 0.25 staff spaces between two beams of 0.5.
\paper { ragged-right = ##t }
{
  \override Score.Beam.beam-thickness = #0.5
  \override Score.Beam.length-fraction = #0.952
  c''16[ c''] r8 c''64[ c''] r32 r16 r8 r2
}
