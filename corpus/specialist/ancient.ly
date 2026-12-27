% Specialist corpus (task 08.03): ancient notation
\version "2.26.0"
\header { tagline = ##f }
\paper { indent = 0 line-width = 180\mm ragged-right = ##t }

\new VaticanaVoice {
  \clef "vaticana-do3" c'4 \[ d'\pes f' \] \[ e'\flexa d' \] \divisioMaior g'1 \finalis
}

\new MensuralStaff \new MensuralVoice {
  \clef "petrucci-c3" c'\longa d'\breve e'1 f'2 g'4 a'8 r8 r4 r2 r1 r\breve
}

\new PetrucciStaff \new PetrucciVoice { \clef "petrucci-g" g'1 a'2 b'4 r4 }

\new GregorianTranscriptionStaff \new GregorianTranscriptionVoice { c'4 d' e' \divisioMinima f' }

\new KievanStaff \new KievanVoice { \clef "kievan-do" \kievanOn c'4 d' e'2 f'1 }
