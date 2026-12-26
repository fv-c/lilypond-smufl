%% Microtones and extended techniques with a SMuFL font (task 08.02).  From this
%% directory, once:
%%
%%   PYTHONPATH=../src python3 -m smufl_core profile /path/to/Bravura.otf \
%%     --metadata ../data/fonts/bravura/bravura_metadata.json -o /path/to/bravura.smufl.scm
%%   lilypond -I ../adapter/ly -I /path/to microtones.ly
%%
%% Three things stay apart.  The pitch is LilyPond's: cih is a quarter tone above c,
%% ceh a quarter tone below, and the MIDI output follows the pitch alone.  The sign is
%% chosen by the table of the staff, alterationGlyphs.  The font draws it.
\version "2.26.0"
\include "smufl/smufl.ily"

\smuflLoad "Bravura.otf" "bravura.smufl.scm"

\header { tagline = ##f }

%% courtesy (?) and forced (!) accidentals, then a key signature with quarter tones
quarterTones = \relative c'' {
  c4 cih cis cisih | c4 ceh ces ceseh | cih4 cih? cih! c |
  \key c #'((6 . -1/4) (3 . 1/4)) c4 b f b | \bar "|."
}

%% arrows for quarter tones (Gould): glyphs that LilyPond has, on a table of yours
arrows = #'((1/4 . "accidentals.natural.arrowup") (-1/4 . "accidentals.natural.arrowdown")
            (3/4 . "accidentals.sharp.arrowup") (-3/4 . "accidentals.flat.arrowdown")
            (0 . "accidentals.natural") (1/2 . "accidentals.sharp") (-1/2 . "accidentals.flat")
            (1 . "accidentals.doublesharp") (-1 . "accidentals.flatflat"))

%% Sagittal for the quarter tones: "smufl.NAME" is a glyph that only the font has.
%% The other signs are those of LilyPond's standard table.
sagittal = #'((1/4 . "smufl.accSagittal11MediumDiesisUp")
              (-1/4 . "smufl.accSagittal11MediumDiesisDown")
              (0 . "accidentals.natural") (1/2 . "accidentals.sharp") (-1/2 . "accidentals.flat")
              (1 . "accidentals.doublesharp") (-1 . "accidentals.flatflat"))

microtoneLayout = \layout {
  indent = 0
  \context {
    \Score
    \smuflOn
    %% a key signature prints the alterations that it finds here, in this order
    keyAlterationOrder = #'((6 . -1/2) (2 . -1/2) (5 . -1/2) (3 . 1/2) (0 . 1/2) (4 . 1/2)
                            (6 . -1/4) (3 . 1/4))
  }
}

\score {
  \new Staff \quarterTones
  \header { piece = "Quarter tones: LilyPond's standard table" }
  \layout { \microtoneLayout }
  \midi { }
}

\score {
  \new Staff \with { alterationGlyphs = \arrows } \quarterTones
  \header { piece = "The same pitches with arrows" }
  \layout { \microtoneLayout }
}

\score {
  \new Staff \with { alterationGlyphs = \sagittal }
  \relative c'' { c4 cih ceh cih? | \key c #'((6 . -1/4) (3 . 1/4)) c4 b f b | \bar "|." }
  \header { piece = "Sagittal signs for the quarter tones" }
  \layout { \microtoneLayout }
}

%% The same \stopped and \open say different things to different players
\score {
  <<
    \new Staff \relative c'' {
      c4\upbow c\downbow c\flageolet c\snappizzicato |
      c4\thumb c-3 c\tweak smufl-technique #'open-string \open
      c\tweak smufl-technique #'left-hand-pizzicato \stopped |
      c4\smuflScript "stringsOverpressureUpBow" c\smuflScript "stringsBowOnTailpiece" r2 |
      \bar "|."
    }
    \new Staff \relative c'' {
      c2\tweak smufl-technique #'brass-mute \stopped c\tweak smufl-technique #'brass-mute \open |
      c2\tweak smufl-technique #'percussion \stopped c\tweak smufl-technique #'percussion \open |
      r1 |
    }
  >>
  \header { piece = "Strings, brass mutes and percussion" }
  \layout { \microtoneLayout }
}
