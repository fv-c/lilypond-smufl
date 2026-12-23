;;; Glyph outlines for the svg backend (SVG.02, ADR-0016).
;;;
;;; The svg backend writes a glyph of an installed font as text, a private codepoint
;;; that whoever does not have the font sees as an empty box. Here the glyph is drawn
;;; instead with a `path` stencil, from the outlines that the core writes next to the
;;; profile (smufl_core.outlinefile); its box and its skylines stay those of the
;;; text. Read by smufl.ily after adapter.scm, and only with the svg backend: nobody
;;; else pays for it.
;;;
;;; The file is data: read by the restricted reader of profile.scm, checked against
;;; outlines-schema-1.scm and against the profile. The string of a glyph is read when
;;; the glyph is first drawn, and the result is kept by smufl::draw.

(define smufl::outlines-schema #f)

(define (smufl::outlines-file profile)
  ;; The file of PROFILE, in the same folder
  (let ((cut (cond ((string-suffix? ".smufl.scm" profile) 10)
                   ((string-suffix? ".scm" profile) 4)
                   (else 0))))
    (string-append (string-drop-right profile cut) ".outlines.scm")))

(define smufl::path-letters (string->char-set "MLCZ"))

(define (smufl::path-commands text scale)
  "The commands of a `path` stencil for the outline TEXT, its numbers times SCALE; #f if
TEXT is not closed subpaths of M, L and C with canonical numbers."
  (let ((n (string-length text)))
    (let loop ((at 0) (open #f) (out '()))
      (if (= at n)
          (and (not open) (pair? out) (reverse! out))
          (let* ((letter (string-ref text at))
                 (end (or (string-index text smufl::path-letters (+ at 1)) n))
                 (command (case letter                 ; (NAME . NUMBERS)
                            ((#\M) (and (not open) '(moveto . 2)))
                            ((#\L) (and open '(lineto . 2)))
                            ((#\C) (and open '(curveto . 6)))
                            ((#\Z) (and open '(closepath . 0)))
                            (else #f)))
                 (numbers (if (= end (+ at 1))
                              '()
                              (map (lambda (token) (smufl-profile:number token 9 3))
                                   (string-split (substring text (+ at 1) end) #\space)))))
            (and command
                 (= (length numbers) (cdr command))
                 (not (memq #f numbers))
                 (loop end
                       (not (eq? letter #\Z))
                       (let add ((values numbers) (out (cons (car command) out)))
                         (if (null? values)
                             out
                             (add (cdr values) (cons (* scale (car values)) out)))))))))))

(define (smufl::outlines directory profile fields glyphs)
  "A procedure that draws the glyphs of the profile PROFILE, whose fields are FIELDS and
whose glyph records are GLYPHS, from the outline file next to it; or a string that says
why that file cannot be used. The procedure takes a glyph record, the em and the stencil
of the text, and gives the stencil of the outline, or the same kind of string."
  (define file (smufl::outlines-file profile))
  (define (invalid code where)
    (format #f "invalid outline file ~a: ~a at ~a" file code where))
  (define (field key items) (car (smufl::field key items)))
  (if (not smufl::outlines-schema)
      (set! smufl::outlines-schema
            (smufl-profile:load-schema (string-append directory "/outlines-schema-1.scm"))))
  (if (not (file-exists? file))
      (format #f "no outline file ~a" file)
      (let ((found (smufl-profile:load file smufl::outlines-schema)))
        (if (not (eq? (car found) 'ok))
            (invalid (cadr found) (caddr found))
            (let* ((written (cddr found))
                   (of (smufl::field 'font written))
                   (font (smufl::field 'font fields))
                   (strings (make-hash-table 4001))
                   (table (make-hash-table 4001))      ; glyph record -> (NAME . TEXT)
                   (other (let differ ((keys '(sha256 size units-per-em)))
                            (and (pair? keys)
                                 (if (equal? (field (car keys) of) (field (car keys) font))
                                     (differ (cdr keys))
                                     (car keys))))))
              (for-each (lambda (g) (hashq-set! strings (car g) (cadr g)))
                        (smufl::field 'glyphs written))
              (let ((missing
                     (let search ((all (smufl::field 'glyphs fields)))
                       (and (pair? all)
                            (let* ((name (car (car all)))
                                   (text (hashq-ref strings name #f)))
                              (cond
                               ((not (smufl::field 'bbox (cddr (car all)))) (search (cdr all)))
                               (text
                                (hashq-set! table (hashq-ref glyphs name) (cons name text))
                                (search (cdr all)))
                               (else name)))))))
                (cond
                 (other (invalid 'other-font (format #f "font/~a" other)))
                 (missing (invalid 'missing-glyph (format #f "glyphs/~a" missing)))
                 (else
                  (let ((units (field 'units-per-em font)))
                    (lambda (glyph em text)
                      (let* ((entry (hashq-ref table glyph))
                             (commands (smufl::path-commands
                                        (cdr entry) (exact->inexact (/ em units)))))
                        (if commands
                            (ly:stencil-outline
                             (ly:make-stencil (list 'path 0 commands 'round 'round #t)
                                              (ly:stencil-extent text X)
                                              (ly:stencil-extent text Y))
                             text)
                            (invalid 'bad-path (format #f "glyphs/~a" (car entry)))))))))))))))
