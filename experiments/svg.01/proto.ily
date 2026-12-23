%% SVG.01 prototypes, included after smufl.ily. NOT production code: it replaces an internal
%% function of the adapter, in memory, for the document that includes this file.
%%
%%   svg-proto-mode   'text     nothing changes: the text of the svg backend (strategy A)
%%                    'svgfont  the run of glyphs without its text: the svg backend draws it with
%%                              the SVG font <PostScript name>.svg of the include path (C, native)
%%                    'path     `path` stencils from outlines written by the Python core (C)
%%                    'cairo    `path` stencils from outlines that LilyPond's own Cairo writes to
%%                              a temporary file, one glyph at a time (hybrid of C and E)
%%   svg-proto-outlines   for 'path: ((FILE-NAME . FILE-OF-OUTLINES) ...)
\version "2.26.0"
#(use-modules (ice-9 regex) (ice-9 textual-ports))

#(define svg-proto-tables (make-hash-table 7))
#(define (svg-proto-table font)
   ;; codepoint -> (units-per-em command ...); the prototype trusts the file, SVG.02 must not
   (or (hash-ref svg-proto-tables (smufl-font-file font) #f)
       (let ((table (make-hash-table 1009))
             (data (call-with-input-file
                     (assoc-ref svg-proto-outlines (basename (smufl-font-file font))) read)))
         (for-each (lambda (g) (hashv-set! table (car g) (cons (car data) (cdr g)))) (cdr data))
         (hash-set! svg-proto-tables (smufl-font-file font) table)
         table)))

#(define (svg-proto-scale commands k)
   (map (lambda (x) (if (symbol? x) x (* k x))) commands))

%% ---- outlines through Cairo

%% Cairo rounds outlines to 1/256 point, so the glyph is drawn large. Always at the same size, in
%% points: above some size Cairo stops writing glyphs and writes a path placed on the page.
#(define svg-proto-em 4000)
#(define (svg-proto-parse d k)
   ;; the only commands Cairo writes in a glyph: M L C Z, absolute
   (let loop ((in (string-tokenize d)) (x #t) (out '()))
     (if (null? in)
         (reverse! out)
         (let ((n (string->number (car in))))
           (cond (n (loop (cdr in) (not x)
                          (cons (* k (if x n (- n))) out)))
                 (else (loop (cdr in) #t
                             (cons (case (string-ref (car in) 0)
                                     ((#\M) 'moveto) ((#\L) 'lineto) ((#\C) 'curveto)
                                     (else 'closepath)) out))))))))
#(define (svg-proto-by-cairo raw layout em)
   (let* ((points (/ (ly:output-def-lookup layout 'output-scale) (/ 25.4 72)))
          (blowup (/ svg-proto-em (* points em)))
          (base (format #f "~a/smufl-svg-~a" (or (getenv "TMPDIR") "/tmp") (getpid)))
          (big (ly:stencil-scale raw blowup blowup))
          (void (ly:cairo-output-stencil base big layout '("svg")))
          (text (call-with-input-file (string-append base ".svg") get-string-all))
          (void2 (delete-file (string-append base ".svg")))
          (path (string-match "<path [^>]*d=\"([^\"]*)\"" text))
          (k (/ 1 (* points blowup))))
     (and path
          ;; relative to the origin of the glyph, which is where the <use> puts it
          (svg-proto-parse (match:substring path 1) k))))

%% ---- the replacement

#(define (svg-proto-convert font layout glyph em raw)
   (define (drawn commands)
     (ly:stencil-outline
      (ly:make-stencil (list 'path 0 commands 'round 'round #t)
                       (ly:stencil-extent raw X) (ly:stencil-extent raw Y))
      raw))                             ; the skylines stay those of the glyph of the font
   (case svg-proto-mode
     ((svgfont)
      (let ((expr (ly:stencil-expr raw)))
        (ly:make-stencil (if (eq? (car expr) 'utf-8-string) (cadddr expr) expr)
                         (ly:stencil-extent raw X) (ly:stencil-extent raw Y))))
     ((path)
      (let ((found (hashv-ref (svg-proto-table font) (vector-ref glyph 0) #f)))
        (if found (drawn (svg-proto-scale (cdr found) (/ em (car found)))) raw)))
     ((cairo) (let ((commands (svg-proto-by-cairo raw layout em))) (if commands (drawn commands) raw)))
     (else raw)))

#(define (svg-proto-install)
   (smufl::load-code)
   (let ((original smufl::draw-new))
     (set! smufl::draw-new
           (lambda (font layout glyph em)
             (let ((raw (original font layout glyph em)))
               (if (and raw (vector-ref glyph 2))
                   (svg-proto-convert font layout glyph em raw)
                   raw))))))
#(if (not (eq? svg-proto-mode 'text)) (svg-proto-install))
