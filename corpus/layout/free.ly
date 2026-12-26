\version "2.26.0"
%% The music twice, with the line and page breaks of LilyPond: whether a change of the sizes
%% moves them (tools/layout_check.py).
\include "music.ily"

\paper { indent = 2\cm }

\score {
  \comparisonStaves 2 { }
}
