\version "2.26.0"
%% G1. legerLineExtension of Bravura is 0.4 staff spaces, 0.34 of the width of its head. LilyPond
%% shortens a ledger line near an accidental only for the head that has the accidental: in a
%% chord, the line of the other head runs into it. Without the override nothing overlaps.
\paper { ragged-right = ##t }
{ \override Staff.LedgerLineSpanner.length-fraction = #0.34 <g aes>4 <a bes>4 }
