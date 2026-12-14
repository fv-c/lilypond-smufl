\version "2.24.0"
\include "paths.ily"
\include "smufl-spike.ily"
\include "music.ily"
#(smufl-spike:load spike-mapping spike-profile-bravura)
\score { \new PianoStaff << \new Staff { \smuflSpikeOn \repeat unfold 40 \upper } \new Staff \repeat unfold 40 \lower >> }
