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
;;; outlines-schema-1.scm and against the profile, every string of it included: a file
;;; that cannot be used is refused before anything is drawn, so that no score is half
;;; in one font and half in the other. The string of a glyph is translated into the
;;; commands of a stencil when the glyph is first drawn, and the result is kept by
;;; smufl::draw.

(define smufl::outlines-schema #f)

(define (smufl::outlines-file profile)
  ;; The file of PROFILE, in the same folder
  (let ((cut (cond ((string-suffix? ".smufl.scm" profile) 10)
                   ((string-suffix? ".scm" profile) 4)
                   (else 0))))
    (string-append (string-drop-right profile cut) ".outlines.scm")))

;; What a string of a glyph must be, the grammar of smufl_core.outlinefile: closed
;; subpaths of M, L and C with canonical numbers. The regular expressions of LilyPond
;; check it, so that every string is checked when the file is read at a small part of
;; the price of translating it; the groups and quantifiers that keep what they took
;; (`?>`, `++`) bound the work on a long string.
(define smufl::path-pattern
  (let* ((number "(?!-0(?![.0-9]))-?+(?:0|[1-9][0-9]{0,8}+)(?:\\.[0-9]{0,2}[1-9])?+")
         (point (string-append number " " number))
         (subpath (string-append "M" point "(?>L" point "|C" point " " point " " point ")*+Z")))
    (ly:make-regex (string-append "^(?>" subpath ")++\\z"))))

(define (smufl::path? text)
  (and (ly:regex-exec smufl::path-pattern text) #t))

(define smufl::path-letters (string->char-set "MLCZ"))

(define (smufl::path-commands text scale)
  "The commands of a `path` stencil for the outline TEXT, its numbers times SCALE; TEXT
is one that smufl::path? accepts."
  (let ((n (string-length text)))
    (let loop ((at 0) (out '()))
      (if (= at n)
          (reverse! out)
          (let ((end (or (string-index text smufl::path-letters (+ at 1)) n)))
            (loop end
                  (let add ((tokens (if (= end (+ at 1))
                                        '()
                                        (string-split (substring text (+ at 1) end) #\space)))
                            (out (cons (case (string-ref text at)
                                         ((#\M) 'moveto)
                                         ((#\L) 'lineto)
                                         ((#\C) 'curveto)
                                         (else 'closepath))
                                       out)))
                    (if (null? tokens)
                        out
                        (add (cdr tokens)
                             (cons (* scale (smufl-profile:number (car tokens) 9 3)) out))))))))))

(define (smufl::outlines directory profile fields glyphs)
  "A procedure that draws the glyphs of the profile PROFILE, whose fields are FIELDS and
whose glyph records are GLYPHS, from the outline file next to it; or a string that says
why that file cannot be used. The procedure takes a glyph record, the em and the stencil
of the text, and gives the stencil of the outline."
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
                   (table (make-hash-table 4001))      ; glyph record -> string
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
                                (hashq-set! table (hashq-ref glyphs name) text)
                                (search (cdr all)))
                               (else name)))))))
                (cond
                 (other (invalid 'other-font (format #f "font/~a" other)))
                 (missing (invalid 'missing-glyph (format #f "glyphs/~a" missing)))
                 ;; all of them, also those that this score does not draw
                 ((find (lambda (g) (not (smufl::path? (cadr g))))
                        (smufl::field 'glyphs written))
                  => (lambda (g) (invalid 'bad-path (format #f "glyphs/~a" (car g)))))
                 (else
                  (let* ((units (field 'units-per-em font))
                         (draw (lambda (glyph em text)
                                 (ly:stencil-outline
                                  (ly:make-stencil
                                   (list 'path 0
                                         (smufl::path-commands (hashq-ref table glyph)
                                                               (exact->inexact (/ em units)))
                                         'round 'round #t)
                                   (ly:stencil-extent text X)
                                   (ly:stencil-extent text Y))
                                  text))))
                    ;; the glyphs that a variants file adds bring their own outlines
                    (set-procedure-property! draw 'smufl-add
                                             (lambda (glyph path)
                                               (and (smufl::path? path)
                                                    (begin (hashq-set! table glyph path) #t))))
                    draw)))))))))
