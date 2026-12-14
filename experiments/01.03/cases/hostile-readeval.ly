\version "2.24.0"
% must be rejected: the score stays on Emmentaler and nothing is executed
\include "paths.ily"
\include "smufl-spike.ily"
\include "music.ily"
#(smufl-spike:load spike-mapping spike-profile-hostile-readeval)
\score { \new PianoStaff << \new Staff { \smuflSpikeOn \upper } \new Staff \lower >> }
