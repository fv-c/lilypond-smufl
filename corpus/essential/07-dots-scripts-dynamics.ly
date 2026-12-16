% Essential corpus (contract 01.03, section 6): dots, articulations, trill, fermata, dynamics, hairpins
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 160\mm }

\new Staff {
  d'4..^. d''8._. d''8^> d'4_> | d'4^- d''_- d'^^ d''_^ | d'4^! d''_! d'^_ d''__ |
  d''4^\fermata d'_\fermata d''\trill d''\prall | d''\mordent d''\turn d''\reverseturn d''\upbow |
  d''\downbow d''-\flageolet d''-\stopped d''-\open |
  d''4\ppppp d''\pppp d''\ppp d''\pp | d''\p d''\mp d''\mf d''\f | d''\ff d''\fff d''\sf d''\sfz |
  d''\fp d''\rfz d''2\< | d''2\! d''2\> | d''1\! |
  d''4\sustainOn d'' d'' d''\sustainOff | d''2 \breathe d'' \bar "|."
}
