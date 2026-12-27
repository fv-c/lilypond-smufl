% Specialist corpus (task 08.03): harp pedal diagrams, which LilyPond draws
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 180\mm ragged-right = ##t }

\new Staff { c''1^\markup \harp-pedal "^v-|vv-^" c''1^\markup \harp-pedal "ov^-|-v^-" }
