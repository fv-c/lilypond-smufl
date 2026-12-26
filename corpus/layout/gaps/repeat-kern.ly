\version "2.26.0"
%% G2. One BarLine.kern for every distance inside a bar line: in a repeat bar line the dots are
%% as far from the thin line as the thin line from the thick one. Bravura asks 0.16 and 0.4.
\paper { ragged-right = ##t }
{ c''1 \bar ":|." c''1 \override Score.BarLine.kern = #4 c''1 \bar ":|." }
