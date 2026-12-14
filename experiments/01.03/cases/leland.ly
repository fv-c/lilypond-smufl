\version "2.24.0"
\include "paths.ily"
\include "smufl-spike.ily"
\include "music.ily"
#(smufl-spike:load spike-mapping spike-profile-leland)
\score { \new PianoStaff << \new Staff { \smuflSpikeOn \upper } \new Staff \lower >> }
