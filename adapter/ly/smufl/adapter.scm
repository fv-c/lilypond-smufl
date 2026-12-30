;;; SMuFL adapter for unmodified LilyPond (task 05.01, ADR-0010).
;;;
;;; LilyPond computes the stencil of a grob as always; the adapter reads in it
;;; the names of the Emmentaler glyphs, asks the mapping which SMuFL glyph has the
;;; same meaning, and puts the glyph of the chosen font in its place, with extents
;;; taken from the profile of that font. So the choice of a glyph (style, duration,
;;; ledger lines, version of LilyPond) is never repeated here. What has no SMuFL
;;; glyph stays as LilyPond printed it.
;;;
;;; Loaded by smufl.ily after profile.scm, at the first font of a document. Public,
;;; for a font of \smuflFont: smufl-font?, smufl-font-name, smufl-font-file,
;;; smufl-glyph-present?, smufl-glyph-stencil; `smufl::` is internal. Nothing here
;;; changes a default: only the overrides of \smuflOn and \smuflUse call it.
;;; A glyph asked by name or codepoint that the profile does not have is looked for
;;; by glyphs.scm, read then (task 08.01); microtonal tables are the work of
;;; alterations.scm, read only when a score has one (task 08.02). Signs that LilyPond
;;; builds from several pieces are composed by composite.scm, read likewise (task 08.03).

;;; ------------------------------------------------------------------ data

;; Element name -> (STATUS CASE ...), a CASE being (GLYPH FIELD ...), or for a head that
;; composite.scm composes (recipe HEAD SIDE DIRECTION); #f until loaded.
(define smufl::mapping #f)
(define smufl::profile-schema #f)
(define smufl::seen (make-hash-table 31))      ; warnings already given
(define smufl::outlines #f)    ; of outlines.scm, read with the svg backend only

;; Font record: #(name file glyphs usable drawn fallback outlines engraving source variants)
;;   GLYPHS: name -> #(codepoint advance bbox anchors)
;;   DRAWN:  layout -> ((codepoint . em) -> stencil); by layout, because the fonts that
;;           LilyPond writes in the output are those asked through it
;;   OUTLINES: what draws a glyph from its outline (outlines.scm, svg backend), or #f
;;   ENGRAVING: key of engravingDefaults -> staff spaces, those applied (engraving.scm)
;;   SOURCE: #(profile-file font-fields metadata-fields), which a variants file must match
;;   VARIANTS: 'unread until glyphs.scm reads that file; then what it holds, or #f
(define (smufl-font? x) (and (vector? x) (= (vector-length x) 10) (hash-table? (vector-ref x 2))))
(define (smufl-font-name font) (vector-ref font 0))
(define (smufl-font-file font) (vector-ref font 1))
(define (smufl::glyph font name) (hashq-ref (vector-ref font 2) name #f))
(define (smufl::usable? font) (vector-ref font 3))
(define (smufl::fallback-of font) (vector-ref font 5))
(define (smufl::lookup font name)
  ;; The glyph NAME of the profile, else what glyphs.scm finds: a glyph that the font
  ;; adds, or the glyph of a codepoint U+XXXX
  (or (smufl::glyph font (if (string? name) (string->symbol name) name))
      ((smufl::of-glyphs 'smufl::other-glyph) font name)))
(define (smufl-glyph-present? font name)
  (and (smufl::lookup font name) #t))

(define (smufl::warn-once key message . args)
  (if (not (hash-ref smufl::seen key #f))
      (begin
        (hash-set! smufl::seen key #t)
        (ly:warning "~a" (apply format #f (string-append "smufl: " message) args)))))

(define (smufl::field key items) (let ((f (assq key items))) (and f (cdr f))))

(define (smufl::load-tables directory)
  ;; The mapping and the schemas are part of the adapter: a problem there is an error.
  (if (not smufl::mapping)
      (let ((found (smufl-profile:load
                    (string-append directory "/mapping.smufl.scm")
                    (smufl-profile:load-schema (string-append directory "/mapping-schema-1.scm"))))
            (table (make-hash-table 1009)))
        (if (not (eq? (car found) 'ok))
            (ly:error "smufl: the mapping of the adapter is damaged: ~a at ~a" (cadr found) (caddr found)))
        (for-each
         (lambda (e)
           (let ((recipe (smufl::field 'recipe (cdr e))))
             (hash-set! table (car e)
                        (if recipe
                            (list 'recipe (car (smufl::field 'head recipe))
                                  (car (smufl::field 'stem recipe))
                                  (cadr (smufl::field 'stem recipe)))
                            (cons (car (smufl::field 'status (cdr e)))
                                  (map cdr (or (smufl::field 'cases (cdr e)) '())))))))
         (smufl::field 'elements (cddr found)))
        (set! smufl::profile-schema
              (smufl-profile:load-schema (string-append directory "/profile-schema-1.scm")))
        (set! smufl::mapping table)))
  (smufl::load-engraving directory))

(define (smufl::find-file name)
  ;; Absolute path without links, or #f; relative names as \include looks for them.
  (let ((found (ly:find-file name)))
    (and found (not (file-is-directory? found)) (canonicalize-path found))))

(define (smufl::give-up fallback text)
  ;; A font that cannot be used: an error if the user asked for one, else a warning.
  (if (eq? fallback 'error)
      (ly:error "~a" (string-append "smufl: " text))
      (ly:warning "~a" (string-append "smufl: " text "; the score stays in Emmentaler")))
  #f)

(define (smufl::load-font loaded directory font-file profile-file fallback svg-text engraving)
  "The font in FONT-FILE described by PROFILE-FILE, or #f after a warning; LOADED keeps
the fonts of the document, so that a profile is read once."
  (define (refuse message . args)
    (smufl::give-up fallback (apply format #f message args)))
  (smufl::load-tables directory)
  (let ((file (smufl::find-file font-file))
        (profile (smufl::find-file profile-file))
        ;; the svg backend would write a glyph as text, a private codepoint of an
        ;; installed font: unless the text is asked for, its outline is drawn
        (paths (and (eq? (ly:get-option 'backend) 'svg) (eq? svg-text 'refuse))))
    (cond
     ((not file) (refuse "font file not found: ~a" font-file))
     ((not profile) (refuse "profile not found: ~a" profile-file))
     ((hash-ref loaded (list file profile fallback paths engraving) #f)
      => (lambda (font)
           ;; again: a change of staff size makes LilyPond forget added fonts
           (ly:font-config-add-font file)
           (vector-set! font 3 #t)
           font))
     (else
      (let ((found (smufl-profile:load profile smufl::profile-schema)))
        (if (not (eq? (car found) 'ok))
            (refuse "invalid profile ~a: ~a at ~a" profile-file (cadr found) (caddr found))
            (let* ((fields (cddr found))
                   (font (smufl::field 'font fields))
                   (name (car (smufl::field 'family font)))
                   (glyphs (make-hash-table 4001)))
              (cond
               ((not (= (stat:size (stat file)) (car (smufl::field 'size font))))
                (refuse "~a is not the font file described by ~a" font-file profile-file))
               ((string-index name #\,)
                (refuse "font family with a comma: ~a" name))
               (else
                (for-each
                 (lambda (g)
                   (let ((parts (cddr g)))
                     (hashq-set! glyphs (car g)
                                 (vector (cadr g) (car (smufl::field 'advance parts))
                                         (smufl::field 'bbox parts)
                                         (or (smufl::field 'anchors parts) '())))))
                 (smufl::field 'glyphs fields))
                ;; before the font is added: a refusal leaves no trace in the document
                (let ((outlines (and paths (smufl::outlines directory profile fields glyphs))))
                  (if (string? outlines)
                      (refuse "the svg backend does not put the glyphs of ~a in the file: ~a; write it with python3 -m smufl_core outlines FONT --metadata FILE -o FILE, or use -dbackend=cairo --svg, or \\smuflSet svg-text keep"
                              font-file outlines)
                      (let ((record (vector name file glyphs #t (make-weak-key-hash-table 7) fallback
                                            outlines
                                            (if (eq? engraving 'lilypond)
                                                (make-hash-table 1)
                                                (smufl::engraving-values
                                                 name (or (smufl::field 'engraving-defaults fields) '())
                                                 fallback))
                                            (vector profile font (smufl::field 'metadata fields))
                                            'unread)))
                        (ly:font-config-add-font file)
                        (hash-set! loaded (list file profile fallback paths engraving) record)
                        record))))))))))))

;;; ------------------------------------------------------------------ drawing

(define (smufl::em-of-font metric)
  ;; em of a music font of LilyPond, in the units of its grobs (4 at font-size 0)
  (* (ly:font-design-size metric) (ly:font-magnification metric)))

(define (smufl::glyph-string-file expr)
  ;; File from which Pango took the glyphs of the first glyph-string in EXPR, or #f.
  (and (pair? expr)
       (if (eq? (car expr) 'glyph-string)
           (list-ref expr 6)
           (let loop ((xs (cdr expr)))
             (and (pair? xs)
                  (or (and (pair? (car xs)) (smufl::glyph-string-file (car xs)))
                      (loop (cdr xs))))))))

(define (smufl::draw font layout glyph em)
  ;; smufl::draw-new, once for each layout, glyph and size
  (let* ((by-layout (vector-ref font 4))
         (drawn (or (hashq-ref by-layout layout #f)
                    (hashq-set! by-layout layout (make-hash-table 127))))
         (key (cons (vector-ref glyph 0) em)))
    (or (hash-ref drawn key #f)
        (let ((new (smufl::draw-new font layout glyph em)))
          (if new (hash-set! drawn key new))
          new))))

(define (smufl::draw-new font layout glyph em)
  ;; Stencil of GLYPH with an em of EM units, extents from the profile; #f if Pango did
  ;; not take it from the file of FONT, which is then no longer used.
  (let* ((text (* (ly:output-def-lookup layout 'text-font-size 11) (ly:output-def-lookup layout 'pt)))
         (step (* 6 (/ (log (/ em text)) (log 2))))
         ;; the final comma: a name that ends with a number is not a size for Pango
         (props (cons (list (cons 'font-name (string-append (smufl-font-name font) ","))
                            (cons 'font-size step))
                      (layout-extract-page-properties layout)))
         (raw (ly:stencil-expr (interpret-markup layout props (make-char-markup (vector-ref glyph 0)))))
         (used (smufl::glyph-string-file raw))
         (box (vector-ref glyph 2))
         (scale (/ em 4.0)))
    (cond
     ((and (string? used)
           (or (string=? used (smufl-font-file font))
               (and (file-exists? used)
                    (string=? (canonicalize-path used) (smufl-font-file font)))))
      (if box
          (let ((text (ly:make-stencil raw
                                       (cons (* scale (list-ref box 0)) (* scale (list-ref box 2)))
                                       (cons (* scale (list-ref box 1)) (* scale (list-ref box 3)))))
                (outlines (vector-ref font 6)))
            (if outlines (outlines glyph em text) text))
          empty-stencil))
     (else
      (vector-set! font 3 #f)
      (let ((text (format #f "LilyPond took ~a from ~a, not from ~a (set the staff size before \\smuflLoad)"
                          (smufl-font-name font) (or used "no file") (smufl-font-file font))))
        (if (eq? (smufl::fallback-of font) 'error)
            (ly:error "~a" (string-append "smufl: " text)))
        (smufl::warn-once (list 'file (smufl-font-file font))
                          "~a; Emmentaler is used from here on" text))
      #f))))

(define (smufl-glyph-stencil font layout name size)
  "Stencil of the SMuFL glyph NAME of FONT, SIZE font-size steps from the staff; #f without it.
NAME is a standard name, a name of a glyph that the font adds or a codepoint U+XXXX."
  (let ((glyph (and (smufl::usable? font) (smufl::lookup font name))))
    (and glyph (smufl::draw font layout glyph
                            (* 4 (ly:output-def-lookup layout 'staff-space) (magstep size))))))

(define (smufl::first-stencil fonts layout name size)
  (and (pair? fonts)
       (or (smufl-glyph-stencil (car fonts) layout name size)
           (smufl::first-stencil (cdr fonts) layout name size))))

(define (smufl::markup-glyph fonts layout name size)
  ;; \smuflGlyph: the first of FONTS that has NAME, else a warning or an error
  (or (smufl::first-stencil fonts layout name size)
      ((smufl::of-glyphs 'smufl::no-glyph) fonts name "\\smuflGlyph")))

;;; ------------------------------------------------------------------ mapping

(define smufl::roles
  '((TimeSignature . "time-signature") (Dots . "augmentation") (BarLine . "repeat")
    (BreathingSign . "breath-mark")))

(define smufl::mensural-styles
  '(mensural neomensural petrucci blackpetrucci semipetrucci))
(define smufl::common-styles
  '(default altdefault baroque harmonic harmonic-black harmonic-mixed diamond cross xcircle
    triangle slash))
(define smufl::shape-styles
  '(do re mi miMirror fa sol la ti
    doThin reThin miThin faThin solThin laThin tiThin
    doFunk reFunk miFunk faFunk solFunk laFunk tiFunk
    doWalker reWalker miWalker faWalker solWalker laWalker tiWalker))

(define (smufl::facet grob element facet)
  ;; Value of a facet of the mapping as text, or #f when LilyPond does not say it.
  (define (property key) (ly:grob-property grob key #f))
  (case facet
    ((direction)
     (assv-ref '((1 . "up") (-1 . "down") (0 . "none"))
               (if (eq? (grob::name grob) 'Arpeggio)   ; its direction is the side of the chord
                   (let ((arrow (property 'arpeggio-direction))) (if (ly:dir? arrow) arrow 0))
                   (property 'direction))))
    ((duration) (let ((log (property 'duration-log))) (and (integer? log) (number->string log))))
    ((style) (let ((style (property 'style))) (and (symbol? style) (symbol->string style))))
    ((notation)
     ;; the styles of a drum staff are not those of shape notes, whatever their names
     (let ((style (or (property 'style) 'default))
           (cause (property 'cause)))
       (cond ((and (ly:stream-event? cause) (ly:event-property cause 'drum-type #f)) "common")
             ((memq style smufl::common-styles) "common")
             ((memq style smufl::mensural-styles) "mensural")
             ((memq style smufl::shape-styles) "shape-note")
             (else #f))))
    ((repeatUnit)
     (assq-ref '((PercentRepeat . "measure") (DoublePercentRepeat . "two-measures"))
               (grob::name grob)))
    ((role)
     (if (and (eq? (grob::name grob) 'Script) (string=? element "scripts.uupbow"))
         "bowing"
         (assq-ref smufl::roles (grob::name grob))))
    ((alterationTable)
     (let ((table (property 'alteration-glyph-name-alist)))
       (cond ((or (not table) (equal? table standard-alteration-glyph-name-alist)) "standard")
             ((equal? table makam-alteration-glyph-name-alist) "makam")
             (else ((smufl::of-alterations 'smufl::table-name) table)))))
    ((technique)          ; what the user says \stopped or \open mean: LilyPond does not
     (let ((technique (property 'smufl-technique)))
       (cond ((not (symbol? technique)) #f)
             ((smufl-technique-or-false? technique) (symbol->string technique))
             (else                 ; \tweak does not check the type of what it sets
              (smufl::warn-once (list 'technique technique)
                                "smufl-technique: ~a is not a technique" technique)
              #f))))
    ((alteration)
     ;; a key signature has no alteration of its own: the one for which its table has this
     ;; sign, when there is only one
     (let* ((a (or (property 'alteration)
                   (let ((entries (filter (lambda (e) (equal? (cdr e) element))
                                          (or (property 'alteration-glyph-name-alist) '()))))
                     (and (= (length entries) 1) (car (car entries)))))))
       (and (number? a) (exact? a) (number->string a))))
    ((staffLines)
     (let ((staff (ly:grob-object grob 'staff-symbol #f)))
       (and staff (number->string (ly:grob-property staff 'line-count 5)))))
    (else #f)))

(define (smufl::choose grob element cases)
  ;; The case whose facets all hold, 'no-case or 'needs-context.
  (let loop ((cases cases) (missing #f))
    (if (null? cases)
        (if missing 'needs-context 'no-case)
        (let ((verdict
               (let every ((when (or (smufl::field 'when (cdr (car cases))) '())) (absent #f))
                 (if (null? when)
                     (if absent 'absent #t)
                     (let ((value (smufl::facet grob element (car (car when)))))
                       (cond ((not value) (every (cdr when) #t))
                             ((or (assoc value (cdr (car when))) (assoc "*" (cdr (car when))))
                              (every (cdr when) absent))
                             (else #f)))))))
          (if (eq? verdict #t)
              (car cases)
              (loop (cdr cases) (or missing (eq? verdict 'absent))))))))

(define (smufl::missing font name glyph-name)
  ;; What the user wants where FONT lacks GLYPH-NAME for NAME: #f, Emmentaler; 'empty
  (let ((text (format #f "~a: ~a does not have ~a" name (smufl-font-name font) glyph-name)))
    (case (smufl::fallback-of font)
      ((error) (ly:error "~a" (string-append "smufl: " text)))
      ((empty)
       (smufl::warn-once (list 'glyph (smufl-font-name font) name 'empty)
                         "~a; nothing is printed" text)
       'empty)
      (else
       (smufl::warn-once (list 'glyph (smufl-font-name font) name 'missing)
                         "~a; Emmentaler is used" text)
       #f))))

(define (smufl::resolve font grob name)
  ;; (GLYPH . CASE) for an Emmentaler glyph name or an element of the mapping, (recipe HEAD
  ;; SIDE DIRECTION) for a head to compose, or #f when LilyPond's glyph stays: without a
  ;; warning if SMuFL has nothing with this meaning, else with one (contract, section 2).
  ;; 'empty if the font lacks the glyph and the user wants nothing in its place.
  (define (keep message . args)
    (smufl::warn-once (list 'glyph (smufl-font-name font) name message)
                      "~a: ~a; Emmentaler is used" name (apply format #f message args))
    #f)
  (let ((entry (or (hash-ref smufl::mapping name #f)
                   ;; LilyPond looks up "rests.-1" as "rests.M1"
                   (hash-ref smufl::mapping
                             (string-map (lambda (c) (if (char=? c #\-) #\M c)) name)
                             #f))))
    (cond
     ((not entry) (keep "not an element of the mapping"))
     ((eq? (car entry) 'recipe) entry)
     ((eq? (car entry) 'unsupported) #f)
     ((null? (cdr entry)) (keep "made of several parts, which the adapter does not compose"))
     (else
      (let ((case (smufl::choose grob name (cdr entry))))
        (cond
         ((eq? case 'no-case) #f)
         ((eq? case 'needs-context) (keep "the glyph depends on context that LilyPond does not give"))
         ((assq 'loss (cdr case)) #f)               ; substitutes are never taken silently
         ((or (assq 'fit (cdr case)) (assq 'consumes (cdr case)))
          (keep "scaled or joined glyphs are not done by the adapter"))
         (else
          (let ((glyph (smufl::glyph font (car case))))
            (if glyph
                (cons glyph case)
                (smufl::missing font name (car case)))))))))))

;;; ------------------------------------------------------------------ anchors

;; The anchors of SMuFL take the place of the attachment points of Emmentaler, only for
;; a grob whose glyph was replaced (contract 06.01, ADR-0013). Fallback without the
;; anchor: for a notehead, the relative position that LilyPond gives for its own glyph
;; of the same meaning, applied to the bbox of the SMuFL one; for a flag, its origin at
;; the end of a stem of normal length.
(define smufl::anchored (make-weak-key-hash-table 101)) ; NoteHead, Flag -> #(GLYPH UNITS EXCESS)
(define smufl::lengthened (make-weak-key-hash-table 101)) ; Stem -> the length it was given

;; SMuFL centres a dynamic on a note by its opticalCenter, or else by half its advance;
;; LilyPond centres the box of the stencil (contract 06.03, ADR-0015).
(define smufl::centred (make-weak-key-hash-table 101)) ; DynamicText -> (X-EXTENT . CENTRE)
(define smufl::moved (make-weak-key-hash-table 101))   ; DynamicText -> the X-offset it was given

(define (smufl::anchor glyph name) (assq-ref (vector-ref glyph 3) name))

(define (smufl::record grob)
  ;; What the stencil of GROB printed of the font, or #f: the user's own stencil stays
  (and (ly:stencil? (ly:grob-property grob 'stencil #f))
       (hashq-ref smufl::anchored grob #f)))

(define (smufl::user-set? grob property)
  ;; Whether PROPERTY was given a value, not only the callbacks of LilyPond and ours
  (let loop ((alist (ly:grob-basic-properties grob)))
    (and (pair? alist)
         (or (let ((entry (car alist)))
               (and (pair? entry) (eq? (car entry) property)
                    (or (number? (cdr entry)) (pair? (cdr entry)))))
             (loop (cdr alist))))))

;; stemUpSE and stemDownNW are the sides of a head. The stem of a mensural head stands in
;; its middle: there LilyPond's attachment stays, whatever the font gives (ADR-0013).
(define smufl::middle-stems '(blackpetrucci mensural neomensural petrucci semipetrucci))

(define (smufl::stem-attachment grob old)
  ;; The anchor in the units of the property: -1 and 1 are the edges of the head
  (let* ((found (and (not (smufl::user-set? grob 'stem-attachment))
                     (not (memq (ly:grob-property grob 'style #f) smufl::middle-stems))
                     (smufl::record grob)))
         (stem (and found (ly:grob-object grob 'stem #f)))
         (anchor (and (ly:grob? stem)
                      (smufl::anchor (vector-ref found 0)
                                     (if (eqv? DOWN (ly:grob-property stem 'direction))
                                         'stemDownNW 'stemUpSE))))
         (box (and anchor (vector-ref (vector-ref found 0) 2))))
    (define (relative value low high)
      (if (= low high) 0 (/ (- (* 2 value) low high) (- high low))))
    (if box
        (let ((x (relative (car anchor) (list-ref box 0) (list-ref box 2))))
          ;; An anchor on the other side of the head than LilyPond's stem is not followed:
          ;; Petaluma mirrors those of noteShapeTriangleLeftBlack, and the flag of an up
          ;; stem then covers the head (ADR-0013)
          (if (and (pair? old) (< (* x (car old)) 0))
              old
              (cons x (relative (cadr anchor) (list-ref box 1) (list-ref box 3)))))
        old)))

(define (smufl::flag-excess grob glyph old units)
  ;; How much closer to the heads the flag GLYPH comes than OLD, the flag of Emmentaler it
  ;; replaces, both at the end of the same stem. SMuFL draws flags for stems of normal
  ;; length, and LilyPond shortens many of them.
  (let ((box (vector-ref glyph 2))
        (up (eqv? UP (ly:grob-property (ly:grob-parent grob X) 'direction)))
        (extent (ly:stencil-extent old Y))
        (blot (/ (ly:output-def-lookup (ly:grob-layout grob) 'blot-diameter 0) 2)))
    (if (and box (not (interval-empty? extent)))
        (max 0 (- (* units (if up (- (list-ref box 1)) (list-ref box 3)))
                  (+ blot (if up (- (car extent)) (cdr extent)))))
        0)))

(define (smufl::stem-length grob old)
  ;; The anchor of a flag is where its stem ends, measured from the end of a stem of
  ;; normal length: LilyPond's stem gets longer or shorter by that, and longer by what
  ;; the flag would otherwise come closer to the heads. A beam has no flag. Nested
  ;; contexts apply this more than once: a length already given is left alone.
  (let* ((flag (and (number? old)
                    (not (eqv? old (hashq-ref smufl::lengthened grob #f)))
                    (not (ly:grob? (ly:grob-object grob 'beam #f)))
                    (not (smufl::user-set? grob 'length))
                    (ly:grob-object grob 'flag #f)))
         ;; a mensural flag stays LilyPond's (the mapping has none), and asking for its
         ;; stencil while the stem is measured is a cycle
         (found (and (ly:grob? flag)
                     (not (eq? (ly:grob-property flag 'style #f) 'mensural))
                     (smufl::record flag))))
    (if found
        (let* ((direction (ly:grob-property grob 'direction))
               (anchor (or (smufl::anchor (vector-ref found 0)
                                          (if (eqv? UP direction) 'stemUpNW 'stemDownSW))
                           '(0 0)))
               (more (+ (* direction (cadr anchor) (vector-ref found 1)) (vector-ref found 2)))
               (new (+ old (/ (* 2 more) (ly:staff-symbol-staff-space grob)))))   ; in half spaces
          (hashq-set! smufl::lengthened grob new)
          new)
        old)))

(define (smufl::optical-offset grob old)
  ;; LilyPond has put the middle of the box where the optical centre belongs. Only for a
  ;; stencil that is the word alone, centred, with no X-offset of the user. Nested
  ;; contexts apply this more than once: an offset already given is left alone.
  (let ((stencil (ly:grob-property grob 'stencil #f))     ; which records the word
        (found (hashq-ref smufl::centred grob #f)))
    (if (and found
             (number? old)
             (not (eqv? old (hashq-ref smufl::moved grob #f)))
             (ly:stencil? stencil)
             (equal? (ly:stencil-extent stencil X) (car found))
             (eqv? CENTER (ly:grob-property grob 'self-alignment-X #f))
             (not (smufl::user-set? grob 'X-offset)))
        (let ((new (+ old (- (smufl::center (car found)) (cdr found)))))
          (hashq-set! smufl::moved grob new)
          new)
        old)))

;;; ------------------------------------------------------------------ stencils

;; How a glyph takes the place of the old one: `origin` keeps the reference point, `x`
;; puts its centre on that of the old one, `xy` both axes, `flag` joins it to the stem;
;; `tip` keeps the edge of a tip of a bracket that meets the line;
;; `digits` is `x`, and raises the digits of a time signature: their origin is at mid
;; height in SMuFL, at the bottom in Emmentaler, where they are two staff spaces high.
;; Alone, the glyph of a grob placed by its extents keeps its origin.
(define smufl::grobs
  '((NoteHead . origin) (AmbitusNoteHead . origin) (TrillPitchHead . origin)
    (Rest . origin) (MultiMeasureRest . x)
    (Accidental . x) (AccidentalCautionary . x) (AccidentalSuggestion . x)
    (AmbitusAccidental . x) (TrillPitchAccidental . x)
    (KeySignature . x) (KeyCancellation . x)
    (Clef . origin) (CueClef . origin) (CueEndClef . origin)
    (TimeSignature . digits) (Flag . flag) (Dots . x) (BarLine . xy)
    (SystemStartBracket . tip)
    (Script . xy) (MultiMeasureRestScript . xy) (CaesuraScript . xy)
    (DynamicText . x) (BreathingSign . xy)))

(define (smufl::center interval) (/ (+ (car interval) (cdr interval)) 2))

(define (smufl::place stencil old-x old-y how)
  ;; STENCIL moved onto the box of the old glyph as HOW says
  (define (shift axis old)
    (let ((new (ly:stencil-extent stencil axis)))
      (if (or (interval-empty? new) (interval-empty? old)) 0
          (- (smufl::center old) (smufl::center new)))))
  (define (edge)                        ; the lower one of a tip above its line, else the upper
    (let ((new (ly:stencil-extent stencil Y))
          (end (if (> (smufl::center old-y) 0) car cdr)))
      (if (or (interval-empty? new) (interval-empty? old-y)) 0
          (- (end old-y) (end new)))))
  (ly:stencil-translate stencil
                        (cons (if (memq how '(x xy digits)) (shift X old-x) 0)
                              (case how ((xy) (shift Y old-y)) ((tip) (edge)) (else 0)))))

(define (smufl::flag-offset grob glyph scale)
  ;; SMuFL flags start at the left side of the stem, Emmentaler's at the right one. Their
  ;; anchor is the point that the end of a stem reaches: the stem of LilyPond ends there.
  (let* ((stem (ly:grob-parent grob X))
         (width (interval-length (ly:grob-extent stem stem X)))
         (up (eqv? UP (ly:grob-property stem 'direction)))
         (anchor (or (smufl::anchor glyph (if up 'stemUpNW 'stemDownSW)) '(0 0)))
         (blot (/ (ly:output-def-lookup (ly:grob-layout grob) 'blot-diameter 0) 2)))
    (cons (- (+ width (* scale (car anchor))))
          (- (if up blot (- blot)) (* scale (cadr anchor))))))

(define (smufl::slash-offset font grob stencil em)
  ;; A grace slash, centred between the two anchors that the flag of this grob gives for
  ;; it, or #f: then it keeps the place LilyPond gave it relative to the stem.
  (let* ((flag (ly:grob-property grob 'glyph-name #f))
         (found (and (string? flag) (smufl::resolve font grob flag)))
         (glyph (and (pair? found) (car found)))
         (up (and glyph (eqv? UP (ly:grob-property (ly:grob-parent grob X) 'direction))))
         (from (and glyph (smufl::anchor glyph (if up 'graceNoteSlashSW 'graceNoteSlashNW))))
         (to (and glyph (smufl::anchor glyph (if up 'graceNoteSlashNE 'graceNoteSlashSE)))))
    (and from to
         (let ((offset (smufl::flag-offset grob glyph (/ em 4.0)))
               (middle (lambda (at) (* (/ em 4.0) (/ (+ (at from) (at to)) 2)))))
           (cons (- (+ (car offset) (middle car)) (smufl::center (ly:stencil-extent stencil X)))
                 (- (+ (cdr offset) (middle cadr)) (smufl::center (ly:stencil-extent stencil Y))))))))

(define (smufl::drawn font grob name em . old)
  ;; (STENCIL . GLYPH) at its own origin for the Emmentaler glyph NAME, or #f. OLD, the
  ;; glyph of LilyPond, gives the length of the stem of a composed head.
  (let ((found (smufl::resolve font grob name)))
    (cond
     ((not found) #f)
     ((eq? found 'empty) 'empty)
     ((eq? (car found) 'recipe)
      (and (pair? old)
           ((smufl::of-composite 'smufl::composite-head)
            font grob name (cdr found) (car old) em)))
     (else
         (let* ((fields (cddr found))
                (scale (car (or (smufl::field 'scale fields) '(1))))
                (rotate (car (or (smufl::field 'rotate fields) '(0))))
                (stencil (smufl::draw font (ly:grob-layout grob) (car found) (* em scale))))
           (and stencil
                (cons (if (zero? rotate) stencil (ly:stencil-rotate-absolute stencil rotate 0 0))
                      (car found))))))))

(define (smufl::named-glyph font grob metric name how)
  (let ((old (ly:font-get-glyph metric name))
        (em (smufl::em-of-font metric)))
    (let ((new (smufl::drawn font grob name em old)))
      (cond
       ((not new) #f)
       ((eq? new 'empty) empty-stencil)
       ((and (eq? how 'flag) (not (string-suffix? "grace" name)))
        (hashq-set! smufl::anchored grob
                    (vector (cdr new) (/ em 4.0) (smufl::flag-excess grob (cdr new) old (/ em 4.0))))
        (ly:stencil-translate (car new) (smufl::flag-offset grob (cdr new) (/ em 4.0))))
       (else
        (if (eq? (grob::name grob) 'NoteHead)
            (hashq-set! smufl::anchored grob (vector (cdr new) (/ em 4.0) 0)))
        (let ((offset (and (eq? how 'flag) (smufl::slash-offset font grob (car new) em))))
          (if offset
              (ly:stencil-translate (car new) offset)
              (smufl::place (car new) (ly:stencil-extent old X) (ly:stencil-extent old Y)
                            (if (eq? how 'flag) 'xy how)))))))))

(define (smufl::run-box items)
  ;; (X-EXTENT . Y-EXTENT) of the items (WIDTH Y-EXTENT DX DY CID NAME) of a glyph-string
  (let loop ((items items) (x 0) (y empty-interval))
    (if (null? items)
        (cons (cons 0 x) y)
        (loop (cdr items) (+ x (car (car items))) (interval-union y (cadr (car items)))))))

(define (smufl::run font grob expr how)
  ;; Letters or digits of Emmentaler set by Pango: all replaced, or none, so that a word
  ;; is never in two fonts. Glyphs follow each other by the advances of the profile.
  (let* ((items (list-ref expr 5))
         (em (* (list-ref expr 3)      ; the size is in mm; output-scale of a \layout may
                                        ; not be the unit of its grobs, its mm is
                (ly:output-def-lookup (ly:grob-layout grob) 'mm)))
         (box (smufl::run-box items)))
    (let loop ((items items) (x 0) (out empty-stencil) (glyphs '()))
      (if (null? items)
          (let ((placed (smufl::place out (car box) (cdr box) how)))
            (if (eq? (grob::name grob) 'DynamicText)
                (smufl::note-centre grob out placed glyphs x (/ em 4.0)))
            (ly:stencil-translate-axis placed (if (eq? how 'digits) (/ em 4.0) 0) Y))
          (let ((new (smufl::drawn font grob (last (car items)) em)))
            (cond
             ((eq? new 'empty) empty-stencil)   ; a word is never printed in part
             (new
                 (loop (cdr items) (+ x (* (/ em 4.0) (vector-ref (cdr new) 1)))
                       (ly:stencil-add out (ly:stencil-translate-axis (car new) x X))
                       (cons (cdr new) glyphs)))
             (else #f)))))))

(define (smufl::note-centre grob out placed glyphs advance units)
  ;; OUT is the word of GLYPHS from the origin, ADVANCE long; PLACED is where it is printed
  (let ((box (ly:stencil-extent placed X)))
    (if (not (interval-empty? box))
        (let* ((anchor (and (null? (cdr glyphs)) (smufl::anchor (car glyphs) 'opticalCenter)))
               (centre (if anchor (* units (car anchor)) (/ advance 2))))
          (hashq-set! smufl::centred grob
                      (cons box (+ centre (- (car box) (car (ly:stencil-extent out X))))))))))

(define (smufl::music-run? expr)
  (and (eq? (car expr) 'glyph-string) (string? (list-ref expr 2))
       (string-prefix? "Emmentaler" (list-ref expr 2))))

(define (smufl::count expr)
  ;; Emmentaler glyphs or runs in EXPR
  (cond ((not (pair? expr)) 0)
        ((or (eq? (car expr) 'named-glyph) (smufl::music-run? expr)) 1)
        ((memq (car expr) '(combine-stencil translate-stencil utf-8-string color))
         (let loop ((xs (cdr expr)) (n 0))
           (if (pair? xs) (loop (cdr xs) (+ n (smufl::count (car xs)))) n)))
        (else 0)))

;;; ------------------------------------------------------------------ composed grobs

;; LilyPond sets parentheses, naturals and key signatures side by side from the outlines
;; of its own glyphs. With the glyphs of another width in the same places they would
;; overlap or drift apart, so the same clearances are given to the new ones (contract
;; 06.02, ADR-0014). The outlines are those of the skylines of LilyPond: neither the bbox
;; nor the cut-outs of the metadata stand for them.
(define smufl::composed
  '(Accidental AccidentalCautionary AccidentalSuggestion AmbitusAccidental
    TrillPitchAccidental KeySignature KeyCancellation))

(define (smufl::leaves font grob expr how x y)
  ;; #(OLD NEW) at its place for each glyph of EXPR, in the order in which smufl::rewrite
  ;; meets them; #f if something is not a replaced glyph, and nothing is then moved.
  (define (at stencil) (ly:stencil-translate stencil (cons x y)))
  (case (and (pair? expr) (car expr))
    ((named-glyph)
     (let ((new (smufl::named-glyph font grob (cadr expr) (caddr expr) how)))
       (and (ly:stencil? new) (not (ly:stencil-empty? new))
            (list (vector (at (ly:font-get-glyph (cadr expr) (caddr expr))) (at new))))))
    ((translate-stencil)
     (smufl::leaves font grob (caddr expr) how (+ x (car (cadr expr))) (+ y (cdr (cadr expr)))))
    ((combine-stencil)
     (let loop ((parts (reverse (cdr expr))) (out '()))
       (if (null? parts)
           out
           (let ((more (smufl::leaves font grob (car parts) how x y)))
             (and more (loop (cdr parts) (append out more)))))))
    ((color) (smufl::leaves font grob (caddr expr) how x y))
    (else (and (member expr '(() "")) '()))))

;; what was placed -> its shifts: key signatures repeat, and skylines cost
(define smufl::placed (make-hash-table 127))

(define (smufl::sides stencil) (ly:skylines-for-stencil stencil Y))

(define (smufl::clearance left right)
  ;; Between two skyline pairs side by side; +inf.0 if they never meet
  (- (ly:skyline-distance (cdr left) (car right))))

(define (smufl::shifts leaves)
  ;; How far to move each glyph, in the order of LEAVES, so that its smallest clearance
  ;; from the glyphs on its left is that of Emmentaler. The leftmost stays.
  (let ((key (map (lambda (leaf)
                    (cons (ly:stencil-expr (vector-ref leaf 0)) (ly:stencil-expr (vector-ref leaf 1))))
                  leaves)))
    (or (hash-ref smufl::placed key #f)
        (hash-set! smufl::placed key (smufl::new-shifts leaves)))))

(define (smufl::new-shifts leaves)
  (define (middle leaf) (smufl::center (ly:stencil-extent (vector-ref leaf 0) X)))
  (let* ((old (list->vector (map (lambda (l) (smufl::sides (vector-ref l 0))) leaves)))
         (new (list->vector (map (lambda (l) (smufl::sides (vector-ref l 1))) leaves)))
         (middles (list->vector (map middle leaves)))
         (shifts (make-vector (length leaves) 0)))
    (let loop ((order (sort (iota (length leaves))
                            (lambda (a b) (< (vector-ref middles a) (vector-ref middles b)))))
               (left '())
               (last 0))
      (if (null? order)
          (vector->list shifts)
          (let* ((i (car order))
                 (clearance (fold (lambda (n m)
                                    (min m (smufl::clearance (vector-ref old n) (vector-ref old i))))
                                  (inf) left))
                 (need (fold (lambda (n m)
                               (max m (- (vector-ref shifts n)
                                         (smufl::clearance (vector-ref new n) (vector-ref new i)))))
                             (- (inf)) left))
                 (shift (cond ((not (finite? need)) last)
                              ((finite? clearance) (+ clearance need))
                              (else (max last need))))) ; only these meet: no overlap
            (vector-set! shifts i shift)
            (loop (cdr order) (cons i left) shift))))))

(define (smufl::beside new old offset middle)
  ;; A dot of a repeat bar line keeps the side that faces the lines where LilyPond had
  ;; it, so that its distance from them stays the kern of the bar line, whatever the width
  ;; of the dot (task 07.02). OFFSET is where OLD is, MIDDLE that of the whole bar line.
  (let ((from (ly:stencil-extent old X))
        (to (ly:stencil-extent new X)))
    (define (keep end)
      (ly:stencil-translate-axis new (- (end from) (end to)) X))
    (cond ((or (interval-empty? from) (interval-empty? to)) new)
          ((> (+ offset (smufl::center from)) (+ middle 1e-6)) (keep car))
          ((< (+ offset (smufl::center from)) (- middle 1e-6)) (keep cdr))
          (else new))))

(define (smufl::rewrite font grob stencil)
  "STENCIL with its Emmentaler glyphs replaced; the same object if none is."
  (let* ((name (grob::name grob))
         (single (= 1 (smufl::count (ly:stencil-expr stencil))))
         (how (or (assq-ref smufl::grobs name) 'x))
         (how (if (and single (eq? how 'x)) 'origin how))
         (leaves (and (not single) (memq name smufl::composed)
                      (smufl::leaves font grob (ly:stencil-expr stencil) how 0 0)))
         (shifts (if leaves (smufl::shifts leaves) '()))
         (replaced #f)
         (opaque #f))                   ; something whose extents only the whole stencil knows
    (define (leaf expr)
      (set! opaque #t)
      (ly:make-stencil expr empty-interval empty-interval))
    (define middle
      (and (eq? name 'BarLine) (smufl::center (ly:stencil-extent stencil X))))
    (define (walk expr x)               ; X: where EXPR is in the stencil
      (cond
       ((not (pair? expr)) empty-stencil)
       (else
        (case (car expr)
          ((named-glyph)
           (let ((new (smufl::named-glyph font grob (cadr expr) (caddr expr) how)))
             (if new (set! replaced #t))
             (cond ((pair? shifts)
                    (let ((shift (car shifts)))
                      (set! shifts (cdr shifts))
                      (ly:stencil-translate-axis new shift X)))
                   ((and new middle (ly:stencil? new) (string=? (caddr expr) "dots.dot"))
                    (smufl::beside new (ly:font-get-glyph (cadr expr) (caddr expr)) x middle))
                   (new new)
                   (else (ly:font-get-glyph (cadr expr) (caddr expr))))))
          ((translate-stencil)
           (ly:stencil-translate (walk (caddr expr) (+ x (car (cadr expr)))) (cadr expr)))
          ((combine-stencil)            ; drawn from the last to the first
           (let loop ((parts (reverse (cdr expr))) (out empty-stencil))
             (if (null? parts) out
                 (loop (cdr parts) (ly:stencil-add out (walk (car parts) x))))))
          ((utf-8-string) (if (= 1 (smufl::count expr)) (walk (cadddr expr) x) (leaf expr)))
          ((glyph-string)
           (let ((new (and (smufl::music-run? expr) (smufl::run font grob expr how))))
             (if new
                 (begin (set! replaced #t) new)
                 (let ((box (smufl::run-box (list-ref expr 5))))
                   (ly:make-stencil expr (car box) (cdr box))))))
          ((color)
           (let ((inner (walk (caddr expr) x)))
             (ly:make-stencil (list 'color (cadr expr) (ly:stencil-expr inner))
                              (ly:stencil-extent inner X) (ly:stencil-extent inner Y))))
          (else (leaf expr))))))
    (if (zero? (smufl::count (ly:stencil-expr stencil)))
        stencil
        (let ((new (walk (ly:stencil-expr stencil) 0)))
          (cond
           ((not replaced) stencil)
           ((eq? how 'tip)              ; LilyPond places a bracket by its line, not its tips
            (ly:make-stencil (ly:stencil-expr new)
                             (ly:stencil-extent stencil X)
                             (interval-union (ly:stencil-extent new Y) (ly:stencil-extent stencil Y))))
           (opaque
            (ly:make-stencil (ly:stencil-expr new)
                             (interval-union (ly:stencil-extent new X) (ly:stencil-extent stencil X))
                             (interval-union (ly:stencil-extent new Y) (ly:stencil-extent stencil Y))))
           (else new))))))

;;; ------------------------------------------------------------------ tables of the user

;; A value "smufl.NAME" in alterationGlyphs is a glyph of the SMuFL font, which LilyPond
;; cannot print: alterations.scm does, in the place of its print function, and only there.
;; A stencil of the user, anywhere under the commands of the adapter, stays.
(define (smufl::smufl-name value)
  (and (string? value) (string-prefix? "smufl." value) (substring value 6)))

(define (smufl::stand-in name alteration)
  ;; The glyph of LilyPond that the glyph NAME of a table stands in for: its place and its
  ;; clearances are those of NAME, and LilyPond shortens ledger lines by it
  (cond ((not (smufl::smufl-name name)) name)
        ((not (number? alteration)) name)
        ((positive? alteration) "accidentals.sharp")
        ((negative? alteration) "accidentals.flat")
        (else "accidentals.natural")))

(define (smufl::uses-table? grob)
  ;; whether one of the glyphs that GROB takes from its table is such a value
  (let ((table (ly:grob-property grob 'alteration-glyph-name-alist '())))
    (define (asked? alteration) (smufl::smufl-name (assv-ref table alteration)))
    (and (pair? table)
         (if (grob::has-interface grob 'key-signature-interface)
             (let ((cancellation (grob::has-interface grob 'key-cancellation-interface)))
               (any (lambda (entry) (asked? (if cancellation 0 (cdr entry))))
                    (ly:grob-property grob 'alteration-alist '())))
             (asked? (ly:grob-property grob 'alteration #f))))))

(define (smufl::lilypond-print? definitions)
  ;; whether the first of DEFINITIONS that is not of the adapter is the print of LilyPond
  (let loop ((rest definitions))
    (and (pair? rest)
         (let ((entry (car rest)))
           (if (or (not (eq? (car entry) 'stencil)) (object-property (cdr entry) 'smufl-own))
               (loop (cdr rest))
               (memq (cdr entry)
                     (list ly:accidental-interface::print ly:key-signature-interface::print)))))))

(define (smufl::own definition)
  (set-object-property! definition 'smufl-own #t)
  definition)

(define (smufl::table-override)
  ;; Above the stencil transformer of the same command, which stays for every other grob
  (define (self grob)
    (let* ((found (member (cons 'stencil self) (ly:grob-basic-properties grob)))
           (below (if found (cdr found) '())))
      (if (and (smufl::uses-table? grob) (smufl::lilypond-print? below))
          ((smufl::of-alterations 'smufl::table-stencil) grob)
          (ly:unpure-call (assq-ref below 'stencil) grob))))
  (smufl::own self))

;;; ------------------------------------------------------------------ overrides

(define (smufl::rest-extent font grob axis old)
  ;; LilyPond measures a rest without its ledger line, whatever it prints: so does this.
  (let* ((log (ly:grob-property grob 'duration-log #f))
         (style (ly:grob-property grob 'style 'default))
         (suffix (if (or (not (symbol? style)) (eq? style 'default)
                         (and (memq style '(classical z)) (not (eqv? log 2)))
                         (and (memq style '(mensural neomensural)) (integer? log) (> log 4)))
                     "" (symbol->string style)))
         (new (and (integer? log)
                   (smufl::drawn font grob (format #f "rests.~a~a" log suffix)
                                 (smufl::em-of-font (ly:grob-default-font grob))))))
    (cond ((not (pair? new)) old)
          ((and (= axis Y) (< log 0))
           (coord-translate (ly:stencil-extent (car new) Y)
                            (- (ly:staff-symbol-staff-space grob)
                               (magstep (ly:grob-property grob 'font-size 0)))))
          (else (ly:stencil-extent (car new) axis)))))

;; The font is read from the grob when the transformer runs, not fixed in it: nested
;; contexts set their transformers one over the other, and all of them must give the
;; font of the innermost one. A second pass finds no Emmentaler glyph to replace.
(define (smufl::font-of grob)
  ;; The property; without it, the variable of \layout, \paper of the bookpart, of the
  ;; book and of the file, in this order. A property set to #f is Emmentaler.
  (let* ((own (ly:grob-property grob 'smufl-font 'unset))
         (font (if (eq? own 'unset)
                   (ly:output-def-lookup (ly:grob-layout grob) 'smufl-font #f)
                   own)))
    (and (smufl-font? font) (smufl::usable? font) font)))

;; Those whose stencil composite.scm builds anew, from several glyphs or in place of a
;; drawing of LilyPond
(define smufl::assembled
  '(Arpeggio TrillSpanner SustainPedal PercentRepeat DoublePercentRepeat
    Glissando TextSpanner DynamicTextSpanner VoiceFollower))

;; The two parentheses round a note or the pitch of a trill: LilyPond places them by their
;; width, so the glyphs are given to it before it does
(define smufl::parentheses '(Parentheses TrillPitchParentheses))

(define (smufl::grob-names)
  ;; those with glyphs, and those whose sizes the font may give
  (delete-duplicates (append (map car smufl::grobs) smufl::assembled smufl::parentheses
                             '(Fingering) (smufl::engraving-grobs))))

;; \thumb is a Fingering, the only one that is replaced: digits stay as they are
(define (smufl::thumb font grob expr)
  ;; EXPR with the thumb of FONT in place of that of LilyPond, or #f for any other fingering
  (define (inside e) (smufl::thumb font grob e))
  (case (and (pair? expr) (car expr))
    ((named-glyph)
     (and (equal? (caddr expr) "scripts.thumb")
          (smufl::named-glyph font grob (cadr expr) (caddr expr) 'xy)))
    ((scale-stencil)      ; the size of a fingering is a scale of its markup
     (let ((new (inside (caddr expr))))
       (and new (ly:stencil-scale new (car (cadr expr)) (cadr (cadr expr))))))
    ((translate-stencil)
     (let ((new (inside (caddr expr))))
       (and new (ly:stencil-translate new (cadr expr)))))
    (else #f)))

(define (smufl::facing font grob old side)
  ;; LilyPond puts each parenthesis at one end of what it encloses, by the side of the glyph
  ;; that faces it (SIDE, car or cdr of its X extent). The origin of a SMuFL glyph is
  ;; elsewhere, so that side stays where it is in Emmentaler
  (let* ((new (smufl::rewrite font grob old))
         (from (ly:stencil-extent old X))
         (to (ly:stencil-extent new X)))
    (if (or (eq? new old) (interval-empty? from) (interval-empty? to))
        new
        (ly:stencil-translate-axis new (- (side from) (side to)) X))))

(define (smufl::overrides)
  ;; ((GROB PROPERTY VALUE) ...): the value LilyPond or the user had set is transformed
  (append
   (map (lambda (entry)
          (list (car entry) 'stencil
                (smufl::own
                 (grob-transformer 'stencil
                   (lambda (grob old)
                     (let ((font (and (ly:stencil? old) (smufl::font-of grob))))
                       (if font (smufl::rewrite font grob old) old)))))))
        smufl::grobs)
   (map (lambda (name)
          (list name 'stencil
                (smufl::own
                 (grob-transformer 'stencil
                   (lambda (grob old)
                     (let ((font (and (ly:stencil? old) (smufl::font-of grob))))
                       (if font ((smufl::of-composite 'smufl::compose) font grob old) old)))))))
        smufl::assembled)
   (map (lambda (name)
          (list name 'stencils
                (grob-transformer 'stencils
                  (lambda (grob old)
                    (let ((font (and (list? old) (every ly:stencil? old) (smufl::font-of grob))))
                      (if font
                          (map (lambda (part side) (smufl::facing font grob part side))
                               old (list cdr car))     ; the left one, then the right one
                          old))))))
        smufl::parentheses)
   (list (list 'Fingering 'stencil
               (grob-transformer 'stencil
                 (lambda (grob old)
                   (let ((font (and (ly:stencil? old) (smufl::font-of grob))))
                     (or (and font (smufl::thumb font grob (ly:stencil-expr old))) old))))))
   (map (lambda (name) (list name 'stencil (smufl::table-override))) smufl::composed)
   (map (lambda (name)
          (list name 'glyph-name
                (grob-transformer 'glyph-name
                  (lambda (grob old)
                    (if (smufl::smufl-name old)
                        (smufl::stand-in old (ly:grob-property grob 'alteration #f))
                        old)))))
        (remove (lambda (name) (memq name '(KeySignature KeyCancellation))) smufl::composed))
   ;; engravingDefaults, read by every grob once after the music (engraving.scm)
   (map (lambda (name)
          (list name 'before-line-breaking
                (grob-transformer 'before-line-breaking
                  (lambda (grob old) (smufl::engrave grob) old))))
        (smufl::engraving-grobs))
   (list (list 'NoteHead 'stem-attachment
               (grob-transformer 'stem-attachment
                 (lambda (grob old)
                   (if (smufl::font-of grob) (smufl::stem-attachment grob old) old))))
         (list 'DynamicText 'X-offset
               (grob-transformer 'X-offset
                 (lambda (grob old)
                   (if (smufl::font-of grob) (smufl::optical-offset grob old) old))))
         (list 'Stem 'length
               (grob-transformer 'length
                 (lambda (grob old) (smufl::stem-length grob old)))))
   (map (lambda (property axis)
          (list 'Rest property
                (grob-transformer property
                  (lambda (grob old)
                    (let ((font (smufl::font-of grob)))
                      (if font (smufl::rest-extent font grob axis old) old))))))
        '(X-extent Y-extent) (list X Y))))
