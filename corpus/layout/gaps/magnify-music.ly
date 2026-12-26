\version "2.26.0"
%% G7. Through the adapter (the tool compiles this with Bravura). \magnifyMusic below 1 writes
%% again, in the context, the numbers of LilyPond for stems, slurs and ties, which the font does
%% not take the place of: they are counted in staff lines, so with the lines of the font they are
%% thicker than the same objects outside, which take the sizes of the font.
\paper { ragged-right = ##t }
{ c''8( d'') e''4~ e''4 r4 \magnifyMusic #0.63 { c''8( d'') e''4~ e''4 r4 } }
