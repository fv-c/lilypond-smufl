\version "2.26.0"
%% G6. The staff lines are read when the staff begins: a value set later, as \smuflOn in the
%% middle of the music sets it, changes what is counted in lines and not the lines themselves.
\paper { ragged-right = ##t }
{ c''4 \override Staff.StaffSymbol.thickness = #1.3 c''4 c''2 }
