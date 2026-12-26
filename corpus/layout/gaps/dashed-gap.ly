\version "2.26.0"
%% G3. BarLine.gap sets the dash and the space of a dashed bar line together, one staff space in
%% all. Bravura asks dashes of 0.5 and spaces of 0.25: with the space, the dash is 0.75.
\paper { ragged-right = ##t }
{ \override Score.BarLine.gap = #0.25 c''1 \bar "!" c''1 }
