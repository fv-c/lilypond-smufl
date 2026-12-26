;;; Microtonal accidentals (task 08.02, ADR-0019).
;;;
;;; Read by adapter.scm only when a score needs it, for two things:
;;;  - which table turned an alteration into a glyph of LilyPond (the facet alterationTable of
;;;    the mapping), when it is not the standard or the makam one of adapter.scm;
;;;  - the accidentals of a table whose values are "smufl.NAME", a glyph of the SMuFL font that
;;;    LilyPond does not have. They are put together as LilyPond does with its own glyphs
;;;    (lily/accidental.cc, lily/key-signature-interface.cc), with a glyph of LilyPond standing
;;;    for the place of each, and then given the clearances of those stand-ins (adapter.scm,
;;;    composed grobs). The pitch is never looked at beyond its alteration, and never changed.

;;; ------------------------------------------------------------------ tables

;; The tables of ly/arabic.ly, ly/persian.ly, ly/makam.ly and ly/turkish-makam.ly of LilyPond
;; 2.26.0 (the same in 2.27.6; GPL-3.0-or-later, as this repository). A table is known only as
;; a whole: one changed entry and it is another table.
(define smufl::lilypond-tables
  '(("arabic"
     (0 . "accidentals.natural") (-1/2 . "accidentals.flat") (1/2 . "accidentals.sharp")
     (3/4 . "accidentals.sharp.slashslash.stemstemstem") (1/4 . "accidentals.sharp.slashslash.stem")
     (-1/4 . "accidentals.flat.slash") (-3/4 . "accidentals.mirroredflat.flat")
     (1 . "accidentals.doublesharp") (-1 . "accidentals.flatflat"))
    ("persian"
     (-3/10 . "accidentals.flat.koron") (1/5 . "accidentals.sharp.sori") (0 . "accidentals.natural")
     (1/2 . "accidentals.sharp") (2/5 . "accidentals.sharp") (-1/2 . "accidentals.flat")
     (-3/5 . "accidentals.flat") (-1/10 . "") (-3/5 . "") (-1 . "accidentals.flatflat")
     (1 . "accidentals.doublesharp"))
    ("makam"
     (1 . "accidentals.doublesharp") (8/9 . "accidentals.sharp.slashslashslash.stemstem")
     (5/9 . "accidentals.sharp.slashslashslash.stem") (4/9 . "accidentals.sharp")
     (1/9 . "accidentals.sharp.slashslash.stem") (0 . "accidentals.natural")
     (-1/9 . "accidentals.mirroredflat") (-5/18 . "accidentals.mirroredflat")
     (-1/3 . "accidentals.mirroredflat") (-4/9 . "accidentals.flat.slash")
     (-5/9 . "accidentals.flat") (-8/9 . "accidentals.flat.slashslash")
     (-1 . "accidentals.flatflat"))
    ("turkish-makam"
     (11/12 . "accidentals.doublesharp") (5/6 . "accidentals.sharp.slashslashslash.stemstem")
     (1/2 . "accidentals.sharp.slashslashslash.stem") (5/12 . "accidentals.sharp")
     (1/3 . "accidentals.sharp.arrowdown") (1/12 . "accidentals.sharp.slashslash.stem")
     (0 . "accidentals.natural") (-1/12 . "accidentals.mirroredflat")
     (-1/3 . "accidentals.mirroredflat.backslash") (-1/4 . "accidentals.mirroredflat.backslash")
     (-5/12 . "accidentals.flat.slash") (-1/2 . "accidentals.flat")
     (-5/6 . "accidentals.flat.slashslash") (-11/12 . "accidentals.flatflat"))))

(define smufl::arrow-names
  '("accidentals.sharp.arrowup" "accidentals.sharp.arrowdown"
    "accidentals.natural.arrowup" "accidentals.natural.arrowdown"
    "accidentals.flat.arrowup" "accidentals.flat.arrowdown"))

(define (smufl::standard-entry? entry)
  (equal? (cdr entry) (assv-ref standard-alteration-glyph-name-alist (car entry))))

(define (smufl::table-name table)
  ;; The facet alterationTable of TABLE, or #f: nothing is guessed
  (cond
   ;; a table of the user: its other entries say which signs of LilyPond they mean
   ((any (lambda (e) (smufl::smufl-name (cdr e))) table)
    (and (every (lambda (e) (or (smufl::smufl-name (cdr e)) (smufl::standard-entry? e))) table)
         "standard"))
   ((find (lambda (known) (equal? table (cdr known))) smufl::lilypond-tables) => car)
   ;; arrows for quarter tones (Gould), a table that LilyPond leaves to the user: standard
   ;; signs and arrows, and the mapping checks that each arrow says its alteration
   ((and (any (lambda (e) (member (cdr e) smufl::arrow-names)) table)
         (every (lambda (e) (or (member (cdr e) smufl::arrow-names) (smufl::standard-entry? e)))
                table))
    "quarter-tone-arrows")
   (else #f)))

;;; ------------------------------------------------------------------ parts

(define (smufl::missing-alteration grob font alteration name)
  ;; What the table asks and no font gives: the sign of LilyPond's standard table for the same
  ;; alteration, nothing, or an error; always said
  (let* ((standard (assv-ref standard-alteration-glyph-name-alist alteration))
         (who (and font (smufl-font-name font)))
         (fallback (if font (smufl::fallback-of font) 'emmentaler))
         (text (if font
                   (format #f "alteration ~a: ~a does not have ~a" alteration who name)
                   (format #f "alteration ~a: no SMuFL font here for ~a" alteration name))))
    (cond
     ((eq? fallback 'error) (ly:error "~a" (string-append "smufl: " text)))
     ((and standard (eq? fallback 'emmentaler))
      (smufl::warn-once (list 'alteration who alteration name)
                        "~a; the sign of LilyPond is printed" text)
      (let ((glyph (ly:font-get-glyph (ly:grob-default-font grob) standard)))
        (cons glyph glyph)))
     (else
      (smufl::warn-once (list 'alteration who alteration name) "~a; nothing is printed" text)
      #f))))

(define (smufl::part grob font alteration name)
  ;; (OLD . NEW) for one sign: OLD the glyph of LilyPond that holds its place, NEW what is
  ;; printed there, both at their origin; #f if nothing is printed
  (let* ((metric (ly:grob-default-font grob))
         (old (lambda () (ly:font-get-glyph metric (smufl::stand-in name alteration))))
         (asked (smufl::smufl-name name)))
    (if asked
        (let* ((glyph (and font (smufl::lookup font asked)))
               (new (and glyph (smufl::draw font (ly:grob-layout grob) glyph
                                            (smufl::em-of-font metric)))))
          (if new
              (cons (old) new)          ; at its origin, as a single accidental of the mapping
              (smufl::missing-alteration grob font alteration asked)))
        ;; a sign of LilyPond in the same table: the mapping, as for the other accidentals
        (let ((new (and font (smufl::named-glyph font grob metric name 'x))))
          (cons (old) (or new (old)))))))

(define (smufl::edge mol part direction padding)
  ;; Where ly:stencil-combine-at-edge puts PART beside MOL
  (let ((at (ly:stencil-extent mol X))
        (own (ly:stencil-extent part X)))
    (cond ((or (interval-empty? at) (interval-empty? own)) 0)
          ((< direction 0) (- (car at) padding (cdr own)))
          (else (- (+ (cdr at) padding) (car own))))))

(define (smufl::apply-shifts leaves)
  ;; The new glyphs of the LEAVES #(OLD NEW), with the clearances of the old ones
  (fold (lambda (leaf shift out)
          (ly:stencil-add out (ly:stencil-translate-axis (vector-ref leaf 1) shift X)))
        empty-stencil leaves (smufl::shifts leaves)))

;;; ------------------------------------------------------------------ grobs

(define (smufl::accidental-stencil grob font table)
  ;; ly:accidental-interface::print: the sign, a natural before it, parentheses around
  (let* ((alteration (ly:grob-property grob 'alteration))
         (lilypond (lambda (name direction padding)
                     (list (smufl::part grob font 0 name) direction padding)))
         (parts (append
                 (list (list (smufl::part grob font alteration (assv-ref table alteration)) LEFT 0))
                 (if (ly:grob-property grob 'restore-first #f)
                     (list (lilypond "accidentals.natural" LEFT 0.1))
                     '())
                 (if (ly:grob-property grob 'parenthesized #f)
                     (list (lilypond "accidentals.leftparen" LEFT 0)
                           (lilypond "accidentals.rightparen" RIGHT 0))
                     '()))))
    (if (not (car (car parts)))
        empty-stencil                   ; no parentheses around nothing
        (let loop ((parts parts) (mol empty-stencil) (leaves '()))
          (if (null? parts)
              (smufl::apply-shifts leaves)
              (let* ((part (car (car parts)))
                     (x (smufl::edge mol (car part) (cadr (car parts)) (caddr (car parts))))
                     (old (ly:stencil-translate-axis (car part) x X)))
                (loop (cdr parts) (ly:stencil-add mol old)
                      (cons (vector old (ly:stencil-translate-axis (cdr part) x X)) leaves))))))))

(define (smufl::key-padding grob name last-name stand-in right last-left)
  (let ((padding (ly:grob-property grob 'padding 0.0))
        (pair (assoc (cons name last-name) (ly:grob-property grob 'padding-pairs '()))))
    (cond (pair (cdr pair))
          ((string=? stand-in "accidentals.natural")
           (let ((shared (interval-intersection right last-left)))
             (cond ((interval-empty? shared) padding)
                   ((> (interval-length shared) 0) (+ padding 0.3))
                   (else (+ padding 0.15)))))
          (else padding))))

(define (smufl::key-stencil grob font table)
  ;; ly:key-signature-interface::print: a column of one sign for each step, from the right
  (let ((c0 (ly:grob-property grob 'c0-position 0))
        (half (/ (ly:staff-symbol-staff-space grob) 2))
        (cancellation (grob::has-interface grob 'key-cancellation-interface)))
    (let loop ((entries (ly:grob-property grob 'alteration-alist '()))
               (mol empty-stencil) (last-name #f) (last-left empty-interval) (leaves '()))
      (if (null? entries)
          (let ((out (smufl::apply-shifts leaves)))
            (if (ly:stencil-empty? out) out (ly:stencil-aligned-to out X LEFT)))
          (let* ((entry (car entries))
                 (alteration (if cancellation 0 (cdr entry)))
                 (name (assv-ref table alteration))
                 (part (if name
                           (smufl::part grob font alteration name)
                           (begin
                             (ly:warning "smufl: no glyph for alteration ~a in the table" alteration)
                             #f))))
            (if (not part)
                (loop (cdr entries) mol last-name last-left leaves)
                (let* ((positions (key-signature-interface::alteration-positions entry c0 grob))
                       (right (fold (lambda (p all)
                                      (interval-union all (cons (- (* 2 p) 6) (+ (* 2 p) 3))))
                                    empty-interval positions))
                       (column (lambda (sign)
                                 (fold (lambda (p out)
                                         (ly:stencil-add
                                          out (ly:stencil-translate-axis sign (* p half) Y)))
                                       empty-stencil positions)))
                       (old (column (car part)))
                       (x (smufl::edge mol old LEFT
                                       (smufl::key-padding grob name last-name
                                                           (smufl::stand-in name alteration)
                                                           right last-left)))
                       (old (ly:stencil-translate-axis old x X)))
                  (loop (cdr entries) (ly:stencil-add mol old) name (coord-translate right 3)
                        (cons (vector old (ly:stencil-translate-axis (column (cdr part)) x X))
                              leaves)))))))))

(define (smufl::table-stencil grob)
  ;; The stencil of an accidental or key signature whose table asks for glyphs of SMuFL
  (let ((font (smufl::font-of grob))
        (table (ly:grob-property grob 'alteration-glyph-name-alist '())))
    (if (grob::has-interface grob 'key-signature-interface)
        (smufl::key-stencil grob font table)
        (smufl::accidental-stencil grob font table))))
