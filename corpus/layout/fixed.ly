\version "2.26.0"
%% Line and page breaks fixed and nothing justified: what a change of the sizes does to the
%% natural spacing of the music, system by system (tools/layout_check.py).
\include "music.ily"

\paper {
  indent = 2\cm
  ragged-right = ##t
  ragged-bottom = ##t
  ragged-last-bottom = ##t
}

%% only the breaks below: LilyPond adds none, so the systems are the same whatever the sizes
\layout { \context { \Score \override NonMusicalPaperColumn.line-break-permission = ##f } }

\score {
  \comparisonStaves 1 {
    s1*2 \break s1*2 \pageBreak s1*3 \break s1*2 \pageBreak s1*3 \break s1*13
  }
}
