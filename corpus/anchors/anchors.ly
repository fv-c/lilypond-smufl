\version "2.26.0"
% Stems, noteheads and flags of the SMuFL adapter (task 06.01): every attachment point.
\paper { indent = 0  ragged-right = ##t }

heads = \relative { \time 4/4 f'4 f'' e,2 | g'2 g, | a4 a' c,8 c' r4 | }
flags = \relative { \cadenzaOn \autoBeamOff f'8 f'16 f,32 f''64 f,,128 f''256 r8 r16
  f,512 f'' f,,1024 f'' r4 r2 \autoBeamOn f,8 f f' f f,16 f' f, f' r4 \cadenzaOff }
chordNotes = \relative { <f' g>4 <f' g> <e, f g a>2 | <a' b d e>8 <c, d> <f a c f>4 <g a>2 |
  << { c4 d e f } \\ { a,4 b c2 } >> | }
small = \relative { \grace { f'16 } f4 \acciaccatura g8 f4 \slashedGrace a'8 g4
  \acciaccatura e,8 f4 | \tiny f8 \normalsize f'8 r \new CueVoice { f,8 g'4 f, } | }
forced = \relative { \stemDown f'4 f,8 r \stemUp f''4 f8 r | \stemNeutral
  \override NoteHead.font-size = #3 f,4 f'' \override NoteHead.font-size = #-4 f,, f''8 r |
  \revert NoteHead.font-size }
styles = \relative { \override NoteHead.style = #'cross f'4 f' \override NoteHead.style = #'diamond f, f'
  \override NoteHead.style = #'triangle f, f' \override NoteHead.style = #'slash f, f'
  \override NoteHead.style = #'harmonic f, f'2. \override NoteHead.style = #'xcircle f,4 f' r2 |
  \revert NoteHead.style }

\score { \new Staff { \heads \break \flags \break \chordNotes \break \small \break \forced \break \styles } }
