;;; What LilyPond builds from several pieces (task 08.03): the line of an arpeggio, that of
;;; a trill, of a glissando or of a text spanner of style trill, the marks of the sustain
;;; pedal, the percent signs, and the note heads that
;;; SMuFL leaves to the program (longa and maxima: a head with its stem). Read by smufl.ily
;;; when a score with a SMuFL font first has a grob that may need it.
;;;
;;; Timing, pitch and MIDI are LilyPond's: only the stencil changes. Where the stencil is
;;; not the one that LilyPond makes, or the font lacks a glyph, it stays as it is; a sign
;;; of several glyphs is never printed in two fonts.

;;; ------------------------------------------------------------------ pieces of a stencil

(define (smufl::parts expr x y)
  ;; What EXPR draws, in order: #(NAME X Y METRIC) for a named glyph, #(#f X Y EXPR) for
  ;; anything else; #f instead of the list where a rotation makes the places unreadable
  (case (and (pair? expr) (car expr))
    ((named-glyph) (list (vector (caddr expr) x y (cadr expr))))
    ((translate-stencil)
     (smufl::parts (caddr expr) (+ x (car (cadr expr))) (+ y (cdr (cadr expr)))))
    ((combine-stencil)
     (let loop ((rest (cdr expr)) (out '()))
       (if (null? rest)
           out
           (let ((more (smufl::parts (car rest) x y)))
             (and more (loop (cdr rest) (append out more)))))))
    ((rotate-stencil) (and (zero? (car (cadr expr))) (smufl::parts (caddr expr) x y)))
    ((with-outline) (smufl::parts (caddr expr) x y))
    (else (if (member expr '(() "")) '() (list (vector #f x y expr))))))

(define (smufl::all-glyphs parts prefix)
  ;; whether PARTS are glyphs only, all of a name that starts with PREFIX
  (and (pair? parts)
       (every (lambda (p) (and (vector-ref p 0) (string-prefix? prefix (vector-ref p 0)))) parts)))

(define (smufl::named parts name)
  (filter (lambda (p) (equal? (vector-ref p 0) name)) parts))

(define (smufl::sum stencils)
  (fold (lambda (stencil out) (ly:stencil-add out stencil)) empty-stencil stencils))

(define (smufl::at stencil x y) (ly:stencil-translate stencil (cons x y)))

(define (smufl::ceiling-count value)
  (inexact->exact (ceiling (- value 1e-3))))

(define (smufl::true-ink stencil axis)
  ;; From the first to the last ink of STENCIL along AXIS: in Emmentaler, the box of a
  ;; glyph does not hold all of it
  (let ((sides (ly:skylines-for-stencil stencil (if (= axis X) Y X))))
    (cons (ly:skyline-max-height (car sides)) (ly:skyline-max-height (cdr sides)))))

;;; ------------------------------------------------------------------ arpeggio

;; LilyPond stacks squiggles from the lowest head, and reserves the place of an arrow
;; inside the chord (Arpeggio::print). So do the segments of SMuFL, which are horizontal
;; glyphs that the mapping turns by 90 degrees: the arrow up follows the segments, the
;; arrow down comes first. The count is the least that covers the heads.

(define (smufl::arpeggio-length grob old)
  ;; What LilyPond has to cover, in the units of the grob
  (let* ((space (ly:staff-symbol-staff-space grob))
         (positions (ly:grob-property grob 'positions #f))
         (heads (and (pair? positions) (not (interval-empty? positions))
                     (cons (- (* (car positions) space) 0.5) (* (cdr positions) space)))))
    (cond
     ((not heads) (interval-length (ly:stencil-extent old Y)))
     ((< (interval-length heads) (* 1.5 space)) (+ (interval-length heads) space))
     (else (interval-length heads)))))

(define (smufl::arpeggio font grob old)
  (let ((parts (smufl::parts (ly:stencil-expr old) 0 0)))
    (if (not (and parts (smufl::all-glyphs parts "scripts.arpeggio")))
        old
        (let* ((metric (vector-ref (car parts) 3))
               (em (smufl::em-of-font metric))
               (head (find (lambda (p) (string-prefix? "scripts.arpeggio.arrow." (vector-ref p 0))) parts))
               (segment (smufl::drawn font grob "scripts.arpeggio" em))
               (arrow (and head (smufl::drawn font grob (vector-ref head 0) em))))
          (cond
           ((or (eq? segment 'empty) (eq? arrow 'empty)) empty-stencil)
           ((or (not segment) (and head (not arrow))) old)
           (else
            (let* ((up (and head (string-suffix? ".1" (vector-ref head 0))))
                   (need (smufl::arpeggio-length grob old))
                   (advance (* (/ em 4.0) (vector-ref (cdr segment) 1)))
                   (seg (ly:stencil-extent (car segment) Y))
                   (tip (and arrow (ly:stencil-extent (car arrow) Y)))
                   (lead (if (and arrow (not up)) (* (/ em 4.0) (vector-ref (cdr arrow) 1)) 0))
                   ;; the bottom of the whole line, where the first piece is at the origin
                   (bottom (cond ((not arrow) (car seg))
                                 (up (car seg))
                                 (else (car tip))))
                   (n
                    (cond
                     ((not arrow)
                      (max 1 (+ 1 (smufl::ceiling-count (/ (- need (interval-length seg)) advance)))))
                     ((>= (+ (interval-length tip) 1e-3) need) 0)
                     (up (max 1 (smufl::ceiling-count (/ (- need (- (cdr tip) (car seg))) advance))))
                     (else
                      (max 1 (+ 1 (smufl::ceiling-count
                                   (/ (- need (- (+ lead (cdr seg)) (car tip))) advance)))))))
                   (column (smufl::center
                            (ly:stencil-extent (ly:font-get-glyph metric "scripts.arpeggio") X)))
                   (x (- column (smufl::center (ly:stencil-extent (car segment) X))))
                   (line (map (lambda (i) (smufl::at (car segment) x (+ lead (* i advance))))
                              (iota n)))
                   (whole (smufl::sum
                           (if arrow
                               (cons (smufl::at (car arrow) x (if up (* n advance) 0)) line)
                               line)))
                   (start (if (and arrow (= n 0)) (car tip) bottom)))
              (smufl::at whole 0 (- (car (ly:stencil-extent old Y)) start)))))))))

;;; ------------------------------------------------------------------ trill

;; LilyPond tiles scripts.trill_element over the length of the line, and puts "tr" before
;; it (Line_interface::make_trill_line). The segments of the font cover the same ink, never
;; more; the ornament takes the place of "tr", and the line keeps its distance from it.

(define (smufl::outlined stencil)
  ;; As LilyPond does for "tr": a flat outline, so that nothing slips under the letters
  (ly:stencil-outline stencil
                      (make-filled-box-stencil (ly:stencil-extent stencil X)
                                               (ly:stencil-extent stencil Y))))

(define (smufl::again part)
  ;; A part of a stencil as it was, at its place
  (smufl::at (if (vector-ref part 0)
                 (ly:font-get-glyph (vector-ref part 3) (vector-ref part 0))
                 (ly:make-stencil (vector-ref part 3) empty-interval empty-interval))
             (vector-ref part 1) (vector-ref part 2)))

(define (smufl::trill font grob old)
  (let ((parts (smufl::parts (ly:stencil-expr old) 0 0)))
    (if (not parts)
        old
        (let* ((run (smufl::named parts "scripts.trill_element"))
               (marks (smufl::named parts "scripts.trill"))
               (others (filter (lambda (p)
                                 (not (member (vector-ref p 0)
                                              '("scripts.trill_element" "scripts.trill"))))
                               parts))
               ;; "tr" before a line of another style stays with it: the line starts from it
               (mark (and (= (length marks) 1) (or (pair? run) (null? others)) (car marks))))
          (if (not (or (pair? run) mark))
              old
              (let* ((metric (vector-ref (if mark mark (car run)) 3))
                     (em (smufl::em-of-font metric))
                     (element (and (pair? run) (smufl::drawn font grob "scripts.trill_element" em)))
                     (ornament (and mark (smufl::drawn font grob "scripts.trill" em))))
                (cond
                 ((or (eq? element 'empty) (eq? ornament 'empty)) empty-stencil)
                 ((or (and (pair? run) (not element)) (and mark (not ornament))) old)
                 (else
                  (let* ((tr (and mark (smufl::true-ink (ly:font-get-glyph metric "scripts.trill") X)))
                         (tr-x (and mark
                                    (- (+ (vector-ref mark 1) (smufl::center tr))
                                       (smufl::center (ly:stencil-extent (car ornament) X)))))
                         (new
                          (append
                           (if mark
                               (list (smufl::outlined
                                      (smufl::at (car ornament) tr-x (vector-ref mark 2))))
                               '())
                           (if (pair? run)
                               (smufl::trill-line metric element em run mark tr tr-x
                                                  (and mark (car ornament)))
                               '())
                           (map smufl::again (if mark others (append marks others)))))
                         (whole (smufl::sum new)))
                    (if (null? others)
                        whole
                        ;; only the whole stencil of LilyPond knows the extents of the rest
                        (ly:make-stencil
                         (ly:stencil-expr whole)
                         (interval-union (ly:stencil-extent whole X) (ly:stencil-extent old X))
                         (interval-union (ly:stencil-extent whole Y) (ly:stencil-extent old Y)))))))))))))

(define (smufl::trill-line metric element em run mark tr tr-x ornament)
  ;; The segments that take the place of those of RUN, after ORNAMENT when MARK is replaced
  (let* ((old (ly:font-get-glyph metric "scripts.trill_element"))
         (ink (smufl::true-ink old X))
         (places (map (lambda (p) (vector-ref p 1)) run))
         (left (+ (apply min places) (car ink)))
         (right (+ (apply max places) (cdr ink)))
         ;; the distance of LilyPond between the ink of "tr" and that of the line
         (start (if mark
                    (+ tr-x (cdr (ly:stencil-extent ornament X))
                       (- left (+ (vector-ref mark 1) (cdr tr))))
                    left))
         (box (ly:stencil-extent (car element) X))
         (advance (* (/ em 4.0) (vector-ref (cdr element) 1)))
         ;; as many as fit, and one at least
         (n (+ 1 (max 0 (inexact->exact
                         (floor (/ (+ (- right start (interval-length box)) 1e-3) advance))))))
         (y (- (+ (vector-ref (car run) 2) (smufl::center (ly:stencil-extent old Y)))
               (smufl::center (ly:stencil-extent (car element) Y)))))
    (map (lambda (i) (smufl::at (car element) (+ (- start (car box)) (* i advance)) y))
         (iota n))))

;;; ------------------------------------------------------------------ lines of style trill

;; A glissando or a text spanner of style trill is a run of the trill element of LilyPond,
;; turned to the angle of the line. The run is made anew inside that turn: the line stays
;; where LilyPond put it, with its extents.

(define (smufl::element? expr)
  ;; one trill element, moved along its line
  (case (and (pair? expr) (car expr))
    ((named-glyph) (equal? (caddr expr) "scripts.trill_element"))
    ((translate-stencil) (smufl::element? (caddr expr)))
    (else #f)))

(define (smufl::relined expr make)
  ;; EXPR with each run of trill elements replaced by what MAKE gives for its parts
  (define (inside e) (smufl::relined e make))
  (if (smufl::element? expr)
      (make (smufl::parts expr 0 0))
      (case (and (pair? expr) (car expr))
        ((translate-stencil rotate-stencil) (list (car expr) (cadr expr) (inside (caddr expr))))
        ((combine-stencil)
         (call-with-values (lambda () (partition smufl::element? (cdr expr)))
           (lambda (run others)
             (cons 'combine-stencil
                   (append (if (null? run)
                               '()
                               (list (make (append-map (lambda (e) (smufl::parts e 0 0)) run))))
                           (map inside others))))))
        (else expr))))

(define (smufl::line font grob old)
  (let ((changed #f) (lacking #f))
    (define (make run)
      (let* ((metric (vector-ref (car run) 3))
             (em (smufl::em-of-font metric))
             (element (smufl::drawn font grob "scripts.trill_element" em)))
        (cond
         ((eq? element 'empty) (set! changed #t) "")
         ((not element) (set! lacking #t) "")
         (else (set! changed #t)
               (ly:stencil-expr
                (smufl::sum (smufl::trill-line metric element em run #f #f #f #f)))))))
    (let ((new (smufl::relined (ly:stencil-expr old) make)))
      (if (and changed (not lacking))
          (ly:make-stencil new (ly:stencil-extent old X) (ly:stencil-extent old Y))
          old))))

;;; ------------------------------------------------------------------ sustain pedal

;; "Ped" and its dot are one glyph in SMuFL, and the release is another. The new glyphs
;; keep the clearances that LilyPond left between those of Emmentaler.

(define (smufl::consuming font grob name next em)
  ;; The glyph of the mapping that covers NAME and NEXT after it, as smufl::drawn gives one
  (let* ((entry (hash-ref smufl::mapping name #f))
         (chosen (and entry
                      (find (lambda (c)
                              (member (list next) (or (smufl::field 'consumes (cdr c)) '())))
                            (cdr entry))))
         (glyph (and chosen (smufl::glyph font (car chosen)))))
    (cond
     ((not chosen) #f)
     ((not glyph) (smufl::missing font name (car chosen)))
     (else
      (let ((stencil (smufl::draw font (ly:grob-layout grob) glyph em)))
        (and stencil (cons stencil glyph)))))))

(define (smufl::pedal font grob old)
  (let ((parts (smufl::parts (ly:stencil-expr old) 0 0)))
    (if (not (and parts (smufl::all-glyphs parts "pedal.")))
        old
        (let ((em (smufl::em-of-font (vector-ref (car parts) 3))))
          (define (placed p)
            (smufl::at (ly:font-get-glyph (vector-ref p 3) (vector-ref p 0))
                       (vector-ref p 1) (vector-ref p 2)))
          (define (leaf new origin old-stencil)
            ;; #(OLD NEW), NEW centred on OLD and on the baseline of its first part
            (and (pair? new)
                 (vector old-stencil
                         (smufl::place (smufl::at (car new) (vector-ref origin 1) (vector-ref origin 2))
                                       (ly:stencil-extent old-stencil X)
                                       (ly:stencil-extent old-stencil Y)
                                       'x))))
          (let loop ((rest (sort parts (lambda (a b) (< (vector-ref a 1) (vector-ref b 1)))))
                     (leaves '()))
            (if (null? rest)
                (let ((leaves (reverse leaves)))
                  (smufl::sum (map (lambda (l shift) (ly:stencil-translate-axis (vector-ref l 1) shift X))
                                   leaves (smufl::shifts leaves))))
                (let* ((part (car rest))
                       (joined (and (equal? (vector-ref part 0) "pedal.Ped")
                                    (pair? (cdr rest))
                                    (equal? (vector-ref (cadr rest) 0) "pedal..")))
                       (new (if joined
                                (smufl::consuming font grob "pedal.Ped" "pedal.." em)
                                (smufl::drawn font grob (vector-ref part 0) em))))
                  (cond
                   ((eq? new 'empty) empty-stencil)
                   ((not new) old)
                   (else
                    (loop (if joined (cddr rest) (cdr rest))
                          (cons (leaf new part
                                      (if joined
                                          (ly:stencil-add (placed part) (placed (cadr rest)))
                                          (placed part)))
                                leaves)))))))))))

;;; ------------------------------------------------------------------ percent repeats

(define (smufl::shipped? grob . properties)
  ;; whether PROPERTIES of GROB have the values that LilyPond ships: else they are a wish
  ;; about its drawing, which a glyph cannot follow
  (let ((shipped (or (assq-ref all-grob-descriptions (grob::name grob)) '())))
    (every (lambda (p) (equal? (ly:grob-property grob p #f) (assq-ref shipped p))) properties)))

(define (smufl::percent font grob old)
  (let ((parts (smufl::parts (ly:stencil-expr old) 0 0)))
    (if (not (and parts
                  ;; the drawing of LilyPond: dots and slashes, no stencil of the user
                  (every (lambda (p)
                           (if (vector-ref p 0)
                               (equal? (vector-ref p 0) "dots.dot")
                               (and (pair? (vector-ref p 3)) (eq? (car (vector-ref p 3)) 'path))))
                         parts)
                  (= 2 (length (smufl::named parts "dots.dot")))
                  (smufl::shipped? grob 'thickness 'slope 'dot-negative-kern 'slash-negative-kern)))
        old
        (let ((new (smufl::drawn font grob "percent-repeats"
                                 (smufl::em-of-font (ly:grob-default-font grob)))))
          (cond
           ((eq? new 'empty) empty-stencil)
           ((not new) old)
           (else (smufl::place (car new) (ly:stencil-extent old X) (ly:stencil-extent old Y) 'xy)))))))

;;; ------------------------------------------------------------------ longa and maxima

;; SMuFL has the head, not the stem: the mapping says on which side it goes and which way.
;; It is as thick as the stems of the font, inside the edge of the head, and ends where the
;; ink of the glyph of LilyPond ends (the geometry of smufl_mapping.py).

(define (smufl::composite-head font grob element recipe old em)
  ;; (STENCIL . GLYPH) of RECIPE (HEAD SIDE DIRECTION) for ELEMENT, 'empty or #f
  (let ((glyph (smufl::glyph font (car recipe))))
    (if (not glyph)
        (smufl::missing font element (car recipe))
        (let ((head (smufl::draw font (ly:grob-layout grob) glyph em)))
          (and head
               (let* ((box (ly:stencil-extent head X))
                      (thickness (* (hashq-ref (vector-ref font 7) 'stemThickness 0.12) (/ em 4.0)))
                      (x (if (eq? (cadr recipe) 'left)
                             (cons (car box) (+ (car box) thickness))
                             (cons (- (cdr box) thickness) (cdr box))))
                      (ink (smufl::true-ink old Y))
                      (y (if (eq? (caddr recipe) 'up) (cons 0 (cdr ink)) (cons (car ink) 0)))
                      (blot (ly:output-def-lookup (ly:grob-layout grob) 'blot-diameter 0)))
                 (cons (ly:stencil-add head (ly:round-filled-box x y (min blot thickness)))
                       glyph)))))))

;;; ------------------------------------------------------------------ dispatch

(define (smufl::compose font grob old)
  "The stencil OLD of GROB with the glyphs of FONT, or OLD."
  (case (grob::name grob)
    ((Arpeggio) (smufl::arpeggio font grob old))
    ((TrillSpanner) (smufl::trill font grob old))
    ((Glissando TextSpanner DynamicTextSpanner VoiceFollower) (smufl::line font grob old))
    ((SustainPedal) (smufl::pedal font grob old))
    ((PercentRepeat DoublePercentRepeat) (smufl::percent font grob old))
    (else old)))
