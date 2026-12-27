;;; Glyphs that the profile does not answer for (task 08.01): those that a font adds,
;;; its alternates and ligatures (task 08.03), a glyph asked by codepoint, and what is
;;; said when there is none.
;;; Read by smufl.ily at the first request that the profile cannot answer, so that a
;;; score that asks only for standard glyphs of its font pays nothing for this.
;;;
;;; The files are data, read by the restricted reader of profile.scm:
;;; glyphnames.smufl.scm, the standard names and codepoints, and the variants file of a
;;; font, next to its profile (smufl_core.variantsfile). A glyph of these is printed only
;;; when asked for by name or codepoint: the mapping never takes one.

(define smufl::names #f)          ; (name -> codepoint) and (codepoint -> name), as a pair
(define smufl::variants-schema #f)

(define (smufl::standard-names)
  (if (not smufl::names)
      (let ((found (smufl-profile:load
                    (string-append smufl::directory "/glyphnames.smufl.scm")
                    (smufl-profile:load-schema
                     (string-append smufl::directory "/glyphnames-schema-1.scm"))))
            (by-name (make-hash-table 3001))
            (by-code (make-hash-table 3001)))
        (if (not (eq? (car found) 'ok))
            (ly:error "smufl: the glyph names of the adapter are damaged: ~a at ~a"
                      (cadr found) (caddr found)))
        (for-each (lambda (g)
                    (hashq-set! by-name (car g) (cadr g))
                    (hashv-set! by-code (cadr g) (car g)))
                  (smufl::field 'glyphs (cddr found)))
        (set! smufl::names (cons by-name by-code))))
  smufl::names)

(define (smufl::standard-name? name) (hashq-ref (car (smufl::standard-names)) name #f))
(define (smufl::standard-at code) (hashv-ref (cdr (smufl::standard-names)) code #f))

(define (smufl::text name) (if (symbol? name) (symbol->string name) name))

(define (smufl::codepoint text)
  ;; The codepoint that TEXT writes; 'bad if it starts with U+ and is not one of the
  ;; private use area of SMuFL written as U+XXXX; #f if TEXT is not a codepoint
  (and (string-prefix? "U+" text)
       (let ((hex (substring text 2)))
         (or (and (= (string-length hex) 4)
                  (string-every (string->char-set "0123456789ABCDEF") hex)
                  (let ((code (string->number hex 16)))
                    (and (<= #xE000 code #xF8FF) code)))
             'bad))))

;;; ------------------------------------------------------------------ variants

(define (smufl::variants-file profile)
  ;; The file of PROFILE, in the same folder
  (let ((cut (cond ((string-suffix? ".smufl.scm" profile) 10)
                   ((string-suffix? ".scm" profile) 4)
                   (else 0))))
    (string-append (string-drop-right profile cut) ".variants.scm")))

(define (smufl::variants-of font) (smufl::variants-file (vector-ref (vector-ref font 8) 0)))

;; Variants of a font: #(OWN BY-CODE ALTERNATES MISSING LIGATURES)
;;   OWN: name -> glyph record, as those of the profile; BY-CODE: codepoint -> the same
;;   ALTERNATES: name of a glyph -> the names of its alternates
;;   MISSING: names that the metadata declare and the font file does not print
;;   LIGATURES: ((name component ...) ...), names as text, in the order of the file
(define (smufl::read-variants font)
  (define source (vector-ref font 8))
  (define file (smufl::variants-of font))
  (define (unusable reason)
    (let ((text (format #f "the variants of ~a cannot be used: ~a: ~a" (smufl-font-name font) file reason)))
      (if (eq? (smufl::fallback-of font) 'error)
          (ly:error "~a" (string-append "smufl: " text))
          (smufl::warn-once (list 'variants file) "~a" text)))
    #f)
  (define (same? key ours theirs) (equal? (smufl::field key ours) (smufl::field key theirs)))
  (and
   (file-exists? file)
   (begin
     (if (not smufl::variants-schema)
         (set! smufl::variants-schema
               (smufl-profile:load-schema (string-append smufl::directory "/variants-schema-1.scm"))))
     (let ((found (smufl-profile:load file smufl::variants-schema)))
       (if (not (eq? (car found) 'ok))
           (unusable (format #f "~a at ~a" (cadr found) (caddr found)))
           (let* ((fields (cddr found))
                  (of (smufl::field 'font fields))
                  (glyphs (smufl::field 'glyphs fields))
                  (own (make-hash-table 601))
                  (by-code (make-hash-table 601))
                  (alternates (make-hash-table 251))
                  (missing (make-hash-table 401))
                  ;; with the svg backend and no text, the outlines draw the glyphs
                  (add (and (vector-ref font 6) (procedure-property (vector-ref font 6) 'smufl-add))))
             (cond
              ((not (and (same? 'sha256 of (vector-ref source 1))
                         (same? 'size of (vector-ref source 1))
                         (same? 'units-per-em of (vector-ref source 1))
                         (same? 'sha256 (smufl::field 'metadata fields) (vector-ref source 2))))
               (unusable "written for another font file or other metadata than the profile"))
              ((let loop ((rest glyphs))
                 (and (pair? rest)
                      (let* ((g (car rest))
                             (parts (cddr g))
                             (record (vector (cadr g) (car (smufl::field 'advance parts))
                                             (smufl::field 'bbox parts)
                                             (or (smufl::field 'anchors parts) '()))))
                        (hashq-set! own (car g) record)
                        (hashv-set! by-code (cadr g) record)
                        (if (and add (not (add record (car (smufl::field 'path parts)))))
                            (car g)
                            (loop (cdr rest))))))
               => (lambda (name) (unusable (format #f "bad-path at glyphs/~a" name))))
              (else
               (for-each (lambda (e)
                           (hashq-set! alternates (car e) (map car (cdr e))))
                         (smufl::field 'alternates fields))
               (for-each (lambda (e) (hashq-set! missing (car e) #t))
                         (smufl::field 'missing fields))
               (vector own by-code alternates missing
                       (map (lambda (e) (cons (symbol->string (car e)) (string-split (cadr e) #\space)))
                            (or (smufl::field 'ligatures fields) '())))))))))))

(define (smufl::variants font)
  ;; read at the first request, once for each font
  (if (eq? (vector-ref font 9) 'unread)
      (vector-set! font 9 (smufl::read-variants font)))
  (vector-ref font 9))

;;; ------------------------------------------------------------------ lookup

(define (smufl::other-glyph font name)
  ;; The glyph record for NAME where the profile has no glyph of that name, or #f
  (let* ((text (smufl::text name))
         (code (smufl::codepoint text)))
    (cond
     ((eq? code 'bad) #f)
     (code
      (or (hash-fold (lambda (key g found) (if (= (vector-ref g 0) code) g found))
                     #f (vector-ref font 2))
          (and (not (smufl::standard-at code))
               (let ((variants (smufl::variants font)))
                 (and variants (hashv-ref (vector-ref variants 1) code #f))))))
     (else
      (let ((key (string->symbol text)))
        (and (not (smufl::standard-name? key))
             (let ((variants (smufl::variants font)))
               (and variants (hashq-ref (vector-ref variants 0) key #f)))))))))

;;; ------------------------------------------------------------------ messages

(define (smufl::families fonts) (string-join (map smufl-font-name fonts) ", "))

(define (smufl::without-variants fonts)
  ;; "" when every font of FONTS has its variants, else what to do
  (let ((font (find (lambda (f) (not (smufl::variants f))) fonts)))
    (if font
        (format #f "; the glyphs that a font adds need its variants file, ~a (python3 -m smufl_core variants)"
                (smufl::variants-of font))
        "")))

(define (smufl::declared-missing? fonts key)
  (any (lambda (f)
         (let ((variants (smufl::variants f)))
           (and variants (hashq-ref (vector-ref variants 3) key #f))))
       fonts))

(define (smufl::why-not fonts name)
  ;; Why none of FONTS prints NAME
  (let* ((text (smufl::text name))
         (code (smufl::codepoint text))
         (in (smufl::families fonts)))
    (cond
     ((eq? code 'bad)
      (format #f "~a is not a SMuFL codepoint (U+E000 to U+F8FF, written U+XXXX)" text))
     (code
      (let ((standard (smufl::standard-at code)))
        (if standard
            (format #f "no glyph ~a (~a) in ~a" text standard in)
            (format #f "no glyph at ~a in ~a~a" text in (smufl::without-variants fonts)))))
     ((smufl::standard-name? (string->symbol text)) (format #f "no glyph ~a in ~a" text in))
     ((smufl::declared-missing? fonts (string->symbol text))
      (format #f "no glyph ~a in ~a: its metadata declare it, its font file does not print it" text in))
     ((every smufl::variants fonts)
      (format #f "unknown glyph name ~a: not in SMuFL 1.4, not declared by ~a" text in))
     (else
      (format #f "unknown glyph name ~a: not in SMuFL 1.4~a" text (smufl::without-variants fonts))))))

(define (smufl::no-glyph fonts name command)
  ;; The first font says how much it matters
  (let ((text (string-append "smufl: " command ": " (smufl::why-not fonts name))))
    (if (eq? (smufl::fallback-of (car fonts)) 'error)
        (ly:error "~a" text)
        (ly:warning "~a" text))
    empty-stencil))

;;; ------------------------------------------------------------------ alternates

(define (smufl::markup-alternate fonts layout base alternate size)
  ;; \smuflAlternate: ALTERNATE of BASE from the first of FONTS that declares and has it
  (define base-key (string->symbol base))
  (define alternate-key (string->symbol alternate))
  (define (declared font)
    (let ((variants (smufl::variants font)))
      (if variants (hashq-ref (vector-ref variants 2) base-key '()) '())))
  (or (let loop ((rest fonts))
        (and (pair? rest)
             (or (and (memq alternate-key (declared (car rest)))
                      (smufl-glyph-stencil (car rest) layout alternate size))
                 (loop (cdr rest)))))
      (let* ((known (delete-duplicates (append-map declared fonts)))
             (unknown-base
              (and (null? known)
                   (not (smufl::standard-name? base-key))
                   (not (any (lambda (f) (smufl::lookup f base)) fonts))
                   (not (smufl::declared-missing? fonts base-key))))
             (reason
              (cond
               (unknown-base (smufl::why-not fonts base))
               ((memq alternate-key known)
                (format #f "no glyph ~a in ~a: an alternate of ~a that the font file does not print"
                        alternate (smufl::families fonts) base))
               (else
                (format #f "~a is not a known alternate of ~a in ~a~a~a"
                        alternate base (smufl::families fonts)
                        (if (null? known) ""
                            (format #f " (alternates of ~a: ~a)" base
                                    (string-join (map symbol->string known) ", ")))
                        (smufl::without-variants fonts))))))
        (define (say message . args)
          (ly:warning "~a" (apply format #f (string-append "smufl: \\smuflAlternate: " message) args)))
        (case (smufl::fallback-of (car fonts))
          ((error) (ly:error "~a" (string-append "smufl: \\smuflAlternate: " reason)))
          ((empty) (say "~a; nothing is printed" reason) empty-stencil)
          (else
           (if unknown-base
               (begin (say "~a" reason) empty-stencil)
               (begin (say "~a; ~a is printed" reason base)
                      (smufl::markup-glyph fonts layout base size))))))))

;;; ------------------------------------------------------------------ ligatures

(define (smufl::markup-ligature fonts layout components size)
  ;; \smuflLigature: the ligature of exactly COMPONENTS of the first of FONTS that declares
  ;; one and prints it; else the components side by side, all from one font
  (define em (* 4 (ly:output-def-lookup layout 'staff-space) (magstep size)))
  (define (ligature font)
    (let* ((variants (smufl::variants font))
           (found (and variants
                       (find (lambda (e) (equal? (cdr e) components)) (vector-ref variants 4)))))
      (and found (smufl-glyph-stencil font layout (car found) size))))
  (define (side-by-side font)
    (let loop ((rest components) (x 0) (out empty-stencil))
      (if (null? rest)
          out
          (let* ((glyph (and (smufl::usable? font) (smufl::lookup font (car rest))))
                 (stencil (and glyph (smufl::draw font layout glyph em))))
            (and stencil
                 (loop (cdr rest)
                       (+ x (* (/ em 4.0) (vector-ref glyph 1)))
                       (ly:stencil-add out (ly:stencil-translate-axis stencil x X))))))))
  (define (first-of print)
    (let loop ((rest fonts))
      (and (pair? rest) (or (print (car rest)) (loop (cdr rest))))))
  (or (first-of ligature)
      (let ((made (first-of side-by-side)))
        (if (not made)
            (let ((missing (find (lambda (c) (not (any (lambda (f) (smufl::lookup f c)) fonts)))
                                 components)))
              (if missing
                  (smufl::no-glyph fonts missing "\\smuflLigature")
                  (let ((text (format #f "smufl: \\smuflLigature: no one of ~a has all of ~a"
                                      (smufl::families fonts) (string-join components ", "))))
                    (if (eq? (smufl::fallback-of (car fonts)) 'error)
                        (ly:error "~a" text)
                        (ly:warning "~a" text))
                    empty-stencil)))
            (let ((why (smufl::without-variants fonts)))
              (if (not (string=? why ""))
                  (smufl::warn-once (list 'ligatures why) "\\smuflLigature: the components are printed~a" why))
              made)))))
