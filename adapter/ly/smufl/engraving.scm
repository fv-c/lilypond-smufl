;;; The engravingDefaults of the font of a grob, as defaults of LilyPond (task 07.02, ADR-0017).
;;;
;;; A property takes the value of the font only where its definition is the one that
;;; LilyPond ships. Whatever anyone else wrote wins: \override before or after the font
;;; is switched on, \tweak, \once, a context definition, and what LilyPond itself sets
;;; for grace notes, cue voices, ancient notation and \magnifyMusic. There are two
;;; exceptions, where a command writes the number of LilyPond multiplied: the factor is
;;; kept and the value of the font takes the place of the number. \magnifyStaff does it
;;; with what it scales; \magnifyMusic with what it does not let shrink (stems, slurs,
;;; ties), where the number is told from someone's by the size of the note heads.
;;;
;;; The values are set on the grob, never in a context: \magnifyStaff and \magnifyMusic
;;; multiply what they find in the context, and fail on anything but a number (2.26.0).
;;; The hook is the property before-line-breaking, read once for every grob after the
;;; music is interpreted and before anything is measured or drawn.
;;;
;;; Loaded by smufl.ily after adapter.scm and units.scm. Internal: nothing public.

;; grob -> ((PROPERTY CANDIDATE ...) ...), a CANDIDATE being
;; #(KEY UNIT WHEN MAGNIFY-STAFF MAGNIFY-MUSIC),
;; in the order in which the properties are to be set; #f until loaded
(define smufl::engraving-targets #f)
(define smufl::engraving-ranges (make-hash-table 41))  ; key -> (LOW . HIGH), staff spaces

(define (smufl::load-engraving directory)
  ;; Part of the adapter, as the mapping: a problem there is an error.
  (if (not smufl::engraving-targets)
      (let ((found (smufl-profile:load
                    (string-append directory "/engraving.smufl.scm")
                    (smufl-profile:load-schema (string-append directory "/engraving-schema-1.scm"))))
            (grobs (make-hash-table 41)))
        (if (not (eq? (car found) 'ok))
            (ly:error "smufl: the engraving defaults of the adapter are damaged: ~a at ~a"
                      (cadr found) (caddr found)))
        (for-each
         (lambda (parameter)
           (let ((key (car parameter)))
             (hashq-set! smufl::engraving-ranges key
                         (apply cons (smufl::field 'range (cdr parameter))))
             (for-each
              (lambda (target)
                (let* ((grob (list-ref target 1))
                       (property (list-ref target 2))
                       (more (list-tail target 4))
                       (when (smufl::field 'when more))
                       (magnify (smufl::field 'magnify-staff more))
                       (music (smufl::field 'magnify-music more))
                       (candidate (vector key (list-ref target 3)
                                          (and when (map car when)) (and magnify (car magnify))
                                          (and music (car music))))
                       (properties (hashq-ref grobs grob '()))
                       (known (or (assq-ref properties property) '())))
                  ;; a candidate for some bar lines only comes before those for all
                  (hashq-set! grobs grob
                              (assq-set! properties property
                                         (stable-sort
                                          (append known (list candidate))
                                          (lambda (a b)
                                            (and (vector-ref a 2) (not (vector-ref b 2)))))))))
              (or (smufl::field 'targets (cdr parameter)) '()))))
         (smufl::field 'parameters (cddr found)))
        ;; assq-set! puts a new property first: the order of the table is restored, so
        ;; that line-thickness comes before thickness, beam-thickness before the spacing
        (hash-for-each-handle (lambda (handle) (set-cdr! handle (reverse (cdr handle)))) grobs)
        (set! smufl::engraving-targets grobs))))

(define (smufl::engraving-grobs)
  ;; those of the table that this LilyPond has: TempoMark is new in 2.27
  (filter (lambda (grob) (assq grob all-grob-descriptions))
          (hash-map->list (lambda (grob properties) grob) smufl::engraving-targets)))

(define (smufl::engraving-values name entries fallback)
  ;; key -> value for the entries of a profile that can be applied. A value outside its
  ;; range is not: one warning, or an error if the user asked for that.
  (let ((table (make-hash-table 41)))
    (for-each
     (lambda (entry)
       (let* ((key (car entry))
              (value (cadr entry))
              (range (hashq-ref smufl::engraving-ranges key #f)))
         (cond
          ((not range) #f)
          ((<= (car range) value (cdr range)) (hashq-set! table key value))
          (else
           (let ((text (format #f "~a: engraving default ~a ~a is outside ~a..~a"
                               name key value (car range) (cdr range))))
             (if (eq? fallback 'error)
                 (ly:error "~a" (string-append "smufl: " text)))
             (smufl::warn-once (list 'engraving name key value)
                               "~a; LilyPond's default is used" text))))))
     entries)
    table))

;;; ------------------------------------------------------------------ whose value

(define (smufl::multiplied grob property definition magnify)
  ;; The factor by which \magnifyStaff multiplied DEFINITION into the value that the
  ;; context gives to PROPERTY of GROB, or #f. The staff says the magnification: its space.
  (let ((basic (assq property (ly:grob-basic-properties grob)))
        (space (ly:staff-symbol-staff-space grob)))
    (and basic (number? (cdr basic)) (> (abs (- space 1)) 1e-9)
         (let ((factor (if (eq? magnify 'grow) (max 1 space) space)))
           (and (< (abs (- (cdr basic) (* definition factor))) 1e-9)
                factor)))))

(define (smufl::lines-factor grob)
  ;; How much \magnifyStaff thickened the lines of the staff of GROB. LilyPond lets them
  ;; grow with an enlarged staff and, with them, all that it counts in staff lines.
  (let ((staff (ly:grob-object grob 'staff-symbol #f)))
    (or (and (ly:grob? staff) (smufl::multiplied staff 'thickness 1 'grow))
        1)))

(define (smufl::own-factor grob property magnify)
  ;; 1 where PROPERTY of GROB still has the definition that LilyPond ships; the factor of
  ;; \magnifyStaff where that command multiplied it; #f where the value is someone's.
  (let* ((basic (assq property (ly:grob-basic-properties grob)))
         (shipped (assq property (or (assq-ref all-grob-descriptions (grob::name grob)) '())))
         (current (ly:grob-property-data grob property)))
    (cond
     ;; set on the grob itself: \tweak, an engraver, or this file
     ((not (eq? current (if basic (cdr basic) '()))) #f)
     ((if basic (and shipped (eq? (cdr basic) (cdr shipped))) (not shipped)) 1)
     (magnify (smufl::multiplied grob property (if shipped (cdr shipped) 1) magnify))
     (else #f))))

(define (smufl::first-head grob)
  ;; A note head of the music that a stem, slur or tie was made for: of a spanner, at its
  ;; beginning, whose context gave it its values. #f if there is none.
  (define (first-of object)
    (let ((found (if (ly:grob-array? object) (ly:grob-array->list object) '())))
      (and (pair? found) (car found))))
  (define (head-of column)
    (first-of (ly:grob-object column 'note-heads #f)))
  (case (grob::name grob)
    ((Stem) (head-of grob))
    ((Slur PhrasingSlur)
     (let ((columns (ly:grob-object grob 'note-columns #f)))
       (and (ly:grob-array? columns) (any head-of (ly:grob-array->list columns)))))
    ((Tie)
     (let ((head (ly:spanner-bound grob LEFT)))
       (and (grob::has-interface head 'note-head-interface) head)))
    ((RepeatTie LaissezVibrerTie)
     (let ((head (ly:grob-object grob 'note-head #f)))
       (and (ly:grob? head) head)))
    (else #f)))

(define (smufl::music-factor grob property)
  ;; The factor by which \magnifyMusic multiplied the definition that LilyPond ships into
  ;; the value of PROPERTY of GROB, or #f. It writes max(1, magnification) times what it
  ;; finds, also where that factor is 1, and makes the notes of another size: the note
  ;; heads say the magnification, over what the size of their definition (that of grace
  ;; notes) and of their staff give. So the number of LilyPond on notes that neither the
  ;; command nor \small and the like resized is someone's.
  (let* ((basic (assq property (ly:grob-basic-properties grob)))
         (shipped (assq property (or (assq-ref all-grob-descriptions (grob::name grob)) '())))
         (head (and basic (number? (cdr basic))
                    (eq? (ly:grob-property-data grob property) (cdr basic))
                    (smufl::first-head grob))))
    (and head
         (let ((size (- (ly:grob-property head 'font-size 0)
                        (or (assq-ref (ly:grob-basic-properties head) 'font-size) 0)
                        (magnification->font-size (ly:staff-symbol-staff-space grob)))))
           (and (> (abs size) 1e-6)
                (let ((factor (max 1 (magstep size))))
                  (and (< (abs (- (cdr basic) (* (if shipped (cdr shipped) 1) factor))) 1e-6)
                       factor)))))))

;;; ------------------------------------------------------------------ values

(define (smufl::head-width font grob)
  ;; Of the black head at the largest size among the heads of a LedgerLineSpanner, so that
  ;; grace notes get a shorter line, in staff spaces of its staff. The spanner itself keeps
  ;; the size of the normal staff also on a reduced one.
  (let* ((array (ly:grob-object grob 'note-heads #f))
         (heads (if (ly:grob-array? array) (ly:grob-array->list array) '())))
    (and (pair? heads)
         (let* ((size (apply max (map (lambda (head) (ly:grob-property head 'font-size 0)) heads)))
                (glyph (smufl::glyph font 'noteheadBlack))
                (box (and glyph (vector-ref glyph 2)))
                (width
                 (if box
                     (* (- (list-ref box 2) (list-ref box 0)) (magstep size)
                        (ly:output-def-lookup (ly:grob-layout grob) 'staff-space))
                     (interval-length
                      (ly:stencil-extent
                       (ly:font-get-glyph (ly:grob-default-font (car heads)) "noteheads.s2") X)))))
           (/ width (ly:staff-symbol-staff-space grob))))))

(define (smufl::engraving-value font grob unit value factor)
  ;; The value of the property, or #f if the grob cannot take it. Each size changes with
  ;; the staff as that of LilyPond does: what LilyPond counts in staff lines or in
  ;; line-thickness is counted here in the staff space of the layout, times what
  ;; \magnifyStaff did to it, so that a reduced staff keeps the thickness of its lines.
  (let* ((layout (ly:grob-layout grob))
         (space (ly:output-def-lookup layout 'staff-space 1))
         (layout-line (ly:output-def-lookup layout 'line-thickness))
         (staff-line (and (memq unit '(staff-lines curve-middle beam-gap))
                          (ly:staff-symbol-line-thickness grob))))
    (define (convert space* other)
      (smufl::engraving-property unit value space* staff-line layout-line other))
    (if (or (and staff-line (<= staff-line 0)) (<= layout-line 0))
        #f
        (case unit
          ((staff-lines) (convert (* space (smufl::lines-factor grob)) #f))
          ((curve-middle)
           ;; a middle thinner than the outline cannot be said: the outline alone
           (max 0 (convert (* space (smufl::lines-factor grob))
                           (ly:grob-property grob 'line-thickness))))
          ((beam-gap)
           (convert (ly:staff-symbol-staff-space grob) (ly:grob-property grob 'beam-thickness)))
          ((layout-lines) (* factor (convert space #f)))
          ((ledger-pair)          ; (staff lines . staff spaces): as thick as the staff lines
           (smufl::engraving-property unit (/ (* value space (smufl::lines-factor grob))
                                              (ly:staff-symbol-staff-space grob))
                                      #f #f #f #f))
          ((head-widths)
           ;; never longer than that of LilyPond, which shortens a ledger line near an
           ;; accidental only for the head that has it: with longer ones, in a chord, the
           ;; line of another head runs into the accidental (contract 07.02)
           (let* ((width (smufl::head-width font grob))
                  (new (and width (> width 0) (convert space width))))
             (and new
                  (< new (assq-ref (assq-ref all-grob-descriptions 'LedgerLineSpanner)
                                   'length-fraction))
                  new)))
          (else (convert space #f))))))

;;; ------------------------------------------------------------------ applying

(define (smufl::drawn-bar name)
  ;; LilyPond draws a bar line without what follows "-" in its name (strip-string-annotation,
  ;; private to bar-line.scm): ".|:-||" prints what ".|:" prints
  (let ((cut (string-index name #\-)))
    (if cut (substring name 0 cut) name)))

(define (smufl::engrave grob)
  "Set on GROB what the engraving defaults of its font give; a second call changes nothing."
  (let* ((font (smufl::font-of grob))
         (values (and font (vector-ref font 7))))
    (if values
        (for-each
         (lambda (entry)
           (smufl::engrave-property font values grob (car entry) (cdr entry)))
         (hashq-ref smufl::engraving-targets (grob::name grob) '())))))

(define (smufl::engrave-property font values grob property candidates)
  (let loop ((rest candidates))
    (if (pair? rest)
        (let* ((candidate (car rest))
               (value (hashq-ref values (vector-ref candidate 0) #f))
               (bars (vector-ref candidate 2)))
          (if (and value (or (not bars)
                             (member (smufl::drawn-bar (ly:grob-property grob 'glyph-name)) bars)))
              (let* ((factor (smufl::own-factor grob property (vector-ref candidate 3)))
                     (music (and (not factor) (vector-ref candidate 4)
                                 (smufl::music-factor grob property))))
                (if (or factor music)
                    (let ((unit (vector-ref candidate 1)))
                      ;; units counted in staff lines read those of the staff: set first
                      (if (memq unit '(staff-lines curve-middle beam-gap))
                          (let ((staff (ly:grob-object grob 'staff-symbol #f)))
                            (if (ly:grob? staff) (smufl::engrave staff))))
                      (let ((new (smufl::engraving-value font grob unit
                                                         (if music (* value music) value)
                                                         (or factor 1))))
                        (if new (ly:grob-set-property! grob property new))))))
              (loop (cdr rest)))))))
