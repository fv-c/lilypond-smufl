%% Spike 01.03 — NOT production code.
%%
%% Question measured: can an adapter for unmodified LilyPond draw SMuFL glyphs
%% from data generated offline (gen_profile.py), read with `read` only, with
%% extents and stem attachment taken from the font metadata?
%%
%% Usage:  \include "smufl-spike.ily"
%%         #(smufl-spike:load "mapping.scm" "profile.scm")
%%         { \smuflSpikeOn ... }
%%
%% Every measurement is printed once per glyph as a line starting with "SPIKE".

#(define smufl-spike:max-bytes (* 4 1024 1024))
#(define smufl-spike:font #f)
% SMuFL name -> glyph data; LilyPond glyph name -> SMuFL name
#(define smufl-spike:glyphs (make-hash-table 64))
#(define smufl-spike:names (make-hash-table 64))
#(define smufl-spike:defaults '())
#(define smufl-spike:seen (make-hash-table 64))

#(define (smufl-spike:say . items)
   (ly:message "SPIKE ~a"
     (string-join (map (lambda (x) (if (string? x) x (object->string x))) items) " ")))

#(define (smufl-spike:once key thunk)
   (if (not (hash-ref smufl-spike:seen key #f))
       (begin (hash-set! smufl-spike:seen key #t) (thunk))))

%% ---- reading: one datum, `read` only, bounded size, then structural checks

#(define (smufl-spike:read-datum file)
   (catch #t
     (lambda ()
       (let ((size (stat:size (stat file))))
         (if (> size smufl-spike:max-bytes)
             (throw 'smufl-spike "file too large" size))
         (call-with-input-file file
           (lambda (port)
             (let* ((datum (read port))
                    (rest (read port)))
               (if (not (eof-object? rest))
                   (throw 'smufl-spike "trailing data"))
               datum)))))
     (lambda (key . args)
       (ly:warning "smufl-spike: cannot read ~a: ~a ~a" file key args)
       (smufl-spike:say "read-error" (basename file) key)
       #f)))

#(define (smufl-spike:field datum key)
   (let ((entry (and (pair? datum) (assq key (filter pair? (cdr datum))))))
     (and entry (cdr entry))))

#(define (smufl-spike:finite? x)
   (and (real? x) (not (nan? x)) (not (inf? x)) (< (abs x) 64)))

#(define (smufl-spike:valid-glyph? g)
   ;; (name codepoint (bbox x0 y0 x1 y1) (anchor x y) ...)
   (and (list? g) (>= (length g) 3)
        (symbol? (car g))
        (integer? (cadr g)) (exact? (cadr g))
        (or (<= #xE000 (cadr g) #xF8FF) (<= #x1D100 (cadr g) #x1D1FF))
        (every (lambda (part)
                 (and (list? part) (symbol? (car part))
                      (memq (car part) '(bbox stemUpSE stemDownNW stemUpNW stemDownSW))
                      (= (length part) (if (eq? (car part) 'bbox) 5 3))
                      (every smufl-spike:finite? (cdr part))))
               (cddr g))
        (assq 'bbox (cddr g))))

#(define (smufl-spike:valid-profile? p)
   (and (list? p) (eq? (car p) 'smufl-profile)
        (equal? (smufl-spike:field p 'format) '(1))
        (let ((name (smufl-spike:field p 'font-name)))
          (and (list? name) (= 1 (length name)) (string? (car name))
               (< 0 (string-length (car name)) 65)))
        (let ((glyphs (smufl-spike:field p 'glyphs)))
          (and (list? glyphs) (every smufl-spike:valid-glyph? glyphs)))
        (let ((defaults (smufl-spike:field p 'engraving-defaults)))
          (and (list? defaults)
               (every (lambda (d) (and (list? d) (= 2 (length d)) (symbol? (car d))
                                       (smufl-spike:finite? (cadr d))))
                      defaults)))))

#(define (smufl-spike:valid-mapping? m)
   (and (list? m) (eq? (car m) 'smufl-mapping)
        (equal? (smufl-spike:field m 'format) '(1))
        (let ((entries (smufl-spike:field m 'entries)))
          (and (list? entries)
               (every (lambda (e) (and (list? e) (= 2 (length e))
                                       (string? (car e)) (symbol? (cadr e))))
                      entries)))))

#(define-public (smufl-spike:load mapping-file profile-file)
   (let ((mapping (smufl-spike:read-datum mapping-file))
         (profile (smufl-spike:read-datum profile-file)))
     (cond
      ((not (and mapping (smufl-spike:valid-mapping? mapping)))
       (ly:warning "smufl-spike: invalid mapping, staying on Emmentaler")
       (smufl-spike:say "rejected" "mapping"))
      ((not (and profile (smufl-spike:valid-profile? profile)))
       (ly:warning "smufl-spike: invalid profile, staying on Emmentaler")
       (smufl-spike:say "rejected" "profile"))
      (else
       (for-each (lambda (e) (hash-set! smufl-spike:names (car e) (cadr e)))
                 (smufl-spike:field mapping 'entries))
       (for-each (lambda (g) (hash-set! smufl-spike:glyphs (car g) g))
                 (smufl-spike:field profile 'glyphs))
       (set! smufl-spike:defaults (smufl-spike:field profile 'engraving-defaults))
       (set! smufl-spike:font (car (smufl-spike:field profile 'font-name)))
       (smufl-spike:say "loaded" smufl-spike:font
                        "glyphs" (length (smufl-spike:field profile 'glyphs))
                        "missing" (length (smufl-spike:field profile 'missing)))))))

%% ---- glyph lookup and stencils

#(define (smufl-spike:glyph lily-name)
   (and smufl-spike:font
        (let ((name (hash-ref smufl-spike:names lily-name #f)))
          (and name (hash-ref smufl-spike:glyphs name #f)))))

#(define (smufl-spike:part glyph key) (let ((p (assq key (cddr glyph)))) (and p (cdr p))))

#(define (smufl-spike:round x) (/ (round (* 1000 x)) 1000.0))

#(define (smufl-spike:ext->string e)
   (if (interval-empty? e) "empty"
       (format #f "~a,~a" (smufl-spike:round (car e)) (smufl-spike:round (cdr e)))))

#(define (smufl-spike:em-font-size layout)
   ;; font-size step that makes one em equal to four staff spaces (SMuFL).
   ;; Measured pitfall: in the output-def 'staff-height is in mm, while 'pt and
   ;; 'staff-space are in internal units; only the latter two can be mixed.
   (let ((staff-space (ly:output-def-lookup layout 'staff-space))
         (pt (ly:output-def-lookup layout 'pt))
         (text-size (ly:output-def-lookup layout 'text-font-size 11)))
     (* 6 (/ (log (/ (* 4 staff-space) (* text-size pt))) (log 2)))))

#(define (smufl-spike:raw-stencil grob glyph)
   (let* ((layout (ly:grob-layout grob))
          (size (+ (smufl-spike:em-font-size layout) (ly:grob-property grob 'font-size 0)))
          (props (cons (list (cons 'font-name smufl-spike:font) (cons 'font-size size))
                       (ly:grob-alist-chain grob (ly:output-def-lookup layout 'text-font-defaults)))))
     (interpret-markup layout props (make-char-markup (cadr glyph)))))

#(define (smufl-spike:meta-extents grob glyph)
   (let ((box (smufl-spike:part glyph 'bbox))
         (mag (magstep (ly:grob-property grob 'font-size 0))))
     (cons (cons (* mag (list-ref box 0)) (* mag (list-ref box 2)))
           (cons (* mag (list-ref box 1)) (* mag (list-ref box 3))))))

#(define (smufl-spike:stencil grob lily-name fallback)
   (let ((glyph (smufl-spike:glyph lily-name))
         (grob-name (grob::name grob)))
     (if (not glyph)
         (begin
           (smufl-spike:once (list 'fallback lily-name)
             (lambda ()
               (if smufl-spike:font
                   (ly:warning "smufl-spike: no SMuFL glyph for ~a, using Emmentaler" lily-name))
               (smufl-spike:say "fallback" grob-name lily-name
                                (hash-ref smufl-spike:names lily-name "unmapped"))))
           (fallback grob))
         (let* ((raw (smufl-spike:raw-stencil grob glyph))
                (meta (smufl-spike:meta-extents grob glyph))
                (old (fallback grob)))
           (smufl-spike:once (list 'glyph lily-name)
             (lambda ()
               (smufl-spike:say "glyph" grob-name lily-name (car glyph)
                                (string-append "pango-x=" (smufl-spike:ext->string (ly:stencil-extent raw X)))
                                (string-append "pango-y=" (smufl-spike:ext->string (ly:stencil-extent raw Y)))
                                (string-append "meta-x=" (smufl-spike:ext->string (car meta)))
                                (string-append "meta-y=" (smufl-spike:ext->string (cdr meta)))
                                (string-append "emmentaler-x=" (smufl-spike:ext->string (ly:stencil-extent old X)))
                                (string-append "emmentaler-y=" (smufl-spike:ext->string (ly:stencil-extent old Y))))))
           ;; drawing from Pango, extents from the SMuFL metadata
           (ly:make-stencil (ly:stencil-expr raw) (car meta) (cdr meta))))))

%% ---- grob callbacks

#(define (smufl-spike:note-head-name grob)
   ;; 2.26: for the default style 'glyph-name is unset and the name is chosen
   ;; inside note-head.cc by probing the font; 2.27: 'glyph-name is the full name.
   ;; The spike handles the default style only.
   (let ((raw (ly:grob-property grob 'glyph-name)))
     (smufl-spike:once (list 'raw-glyph-name raw)
       (lambda () (smufl-spike:say "notehead-glyph-name" (lilypond-version)
                                   (if (string? raw) raw "unset"))))
     (cond ((and (string? raw) (string-prefix? "noteheads." raw)) raw)
           ((and (string? raw) (not (string-null? raw))) (string-append "noteheads.s" raw))
           (else (format #f "noteheads.s~a"
                         (min 2 (ly:grob-property grob 'duration-log 2)))))))

#(define (smufl-spike:note-head-stencil grob)
   (smufl-spike:stencil grob (smufl-spike:note-head-name grob) ly:note-head::print))

#(define (smufl-spike:stem-attachment grob)
   (let* ((default (ly:note-head::calc-stem-attachment grob))
          (glyph (smufl-spike:glyph (smufl-spike:note-head-name grob)))
          (stem (ly:grob-object grob 'stem))
          (dir (if (ly:grob? stem) (ly:grob-property stem 'direction UP) UP))
          (anchor (and glyph (smufl-spike:part glyph (if (eqv? dir DOWN) 'stemDownNW 'stemUpSE)))))
     (if (not anchor)
         default
         (let* ((box (smufl-spike:part glyph 'bbox))
                (x0 (list-ref box 0)) (y0 (list-ref box 1))
                (x1 (list-ref box 2)) (y1 (list-ref box 3))
                (att (cons (/ (* 2 (- (car anchor) (/ (+ x0 x1) 2))) (- x1 x0))
                           (/ (* 2 (- (cadr anchor) (/ (+ y0 y1) 2))) (- y1 y0)))))
           (smufl-spike:once (list 'attach (car glyph) dir)
             (lambda ()
               (smufl-spike:say "stem-attachment" (car glyph) (if (eqv? dir DOWN) "down" "up")
                                (format #f "smufl=~a,~a" (smufl-spike:round (car att)) (smufl-spike:round (cdr att)))
                                (format #f "emmentaler=~a,~a" (smufl-spike:round (car default))
                                        (smufl-spike:round (cdr default))))))
           att))))

#(define (smufl-spike:rest-name grob)
   (format #f "rests.~a" (ly:grob-property grob 'duration-log)))

#(define (smufl-spike:rest-stencil grob)
   (smufl-spike:stencil grob (smufl-spike:rest-name grob) ly:rest::print))

#(define (smufl-spike:rest-axis axis fallback)
   (lambda (grob . rest)
     (let ((glyph (smufl-spike:glyph (smufl-spike:rest-name grob))))
       (if glyph
           ((if (eqv? axis X) car cdr) (smufl-spike:meta-extents grob glyph))
           (apply fallback grob rest)))))

#(define (smufl-spike:accidental-stencil grob)
   (smufl-spike:stencil grob (ly:grob-property grob 'glyph-name) ly:accidental-interface::print))

#(define (smufl-spike:clef-stencil grob)
   (smufl-spike:stencil grob (ly:grob-property grob 'glyph-name) ly:clef::print))

#(define (smufl-spike:default key)
   (let ((d (assq key smufl-spike:defaults))) (and d (cadr d))))

#(define (smufl-spike:thickness key fallback)
   ;; SMuFL gives staff spaces; LilyPond thickness is a multiple of line-thickness
   (lambda (grob)
     (let ((value (smufl-spike:default key)))
       (if value
           (let ((result (/ value (ly:output-def-lookup (ly:grob-layout grob) 'line-thickness))))
             (smufl-spike:once (list 'default key)
               (lambda () (smufl-spike:say "engraving-default" key value "thickness" (smufl-spike:round result))))
             result)
           fallback))))

smuflSpikeOn = {
  \override Score.NoteHead.stencil = #smufl-spike:note-head-stencil
  \override Score.NoteHead.stem-attachment = #smufl-spike:stem-attachment
  \override Score.Rest.stencil = #smufl-spike:rest-stencil
  \override Score.Rest.X-extent = #(smufl-spike:rest-axis X ly:rest::width)
  \override Score.Rest.Y-extent =
    #(ly:make-unpure-pure-container
      (smufl-spike:rest-axis Y ly:rest::height)
      (smufl-spike:rest-axis Y ly:rest::pure-height))
  \override Score.Accidental.stencil = #smufl-spike:accidental-stencil
  \override Score.Clef.stencil = #smufl-spike:clef-stencil
  \override Score.StaffSymbol.thickness = #(smufl-spike:thickness 'staffLineThickness 1)
  \override Score.Stem.thickness = #(smufl-spike:thickness 'stemThickness 1.3)
}
