\version "2.24.0"
% Bravura profile generated with --drop noteheadWhole --drop restHalf
\include "paths.ily"
\include "smufl-spike.ily"
\include "music.ily"
#(smufl-spike:load spike-mapping spike-profile-dropped)
\score { \new PianoStaff << \new Staff { \smuflSpikeOn \upper } \new Staff \lower >> }
