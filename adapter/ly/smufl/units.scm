;;; From a value of SMuFL engravingDefaults to the value of a LilyPond property
;;; (task 07.01, contract 07.01). The table of the targets and of their units is
;;; data/mapping/engraving-defaults.json. Arithmetic only: who gets which value is in
;;; engraving.scm (task 07.02).
;;;
;;; VALUE is the entry of the font, in staff spaces. SPACE is the staff space in which it
;;; is counted, that of the grob or of the layout (engraving.scm),
;;; LINE the thickness of the lines of its staff and LAYOUT-LINE the line-thickness of its
;;; layout, the three in the units of the grobs: (ly:staff-symbol-staff-space grob),
;;; (ly:staff-symbol-line-thickness grob) and
;;; (ly:output-def-lookup (ly:grob-layout grob) 'line-thickness). OTHER is what some units
;;; need besides.

(define (smufl::engraving-property unit value space line layout-line other)
  (case unit
    ((staff-spaces) value)                              ; LilyPond multiplies by SPACE
    ((staff-lines) (/ (* value space) line))
    ((layout-lines) (/ (* value space) layout-line))
    ((layout-lines-per-space) (/ value layout-line))    ; LilyPond multiplies by both
    ((absolute) (* value space))
    ((ledger-pair) (cons 0 value))                      ; (staff lines . staff spaces)
    ((head-widths) (/ value other))                     ; width of the head, in staff spaces
    ;; a slur or tie is, at its middle, 3/4 of `thickness` staff lines plus its outline
    ;; of `line-thickness` staff lines, which is OTHER
    ((curve-middle) (* 4/3 (- (/ (* value space) line) other)))
    ;; OTHER is beam-thickness, in staff spaces
    ((beam-gap) (/ (+ (* 3 other) (* 2 value)) (+ 2 (/ line space))))
    ((dash-of-space) (- 1 value))
    ((gap-of-space) value)
    (else (ly:error "smufl: unknown unit of an engraving default: ~a" unit))))
