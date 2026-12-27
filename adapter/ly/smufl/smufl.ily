%% SMuFL adapter for unmodified LilyPond (tasks 05.01 and 05.02, ADR-0010, ADR-0011).
%%
%%   \include "smufl/smufl.ily"                          no effect on its own
%%   \smuflLoad "Bravura.otf" "bravura.smufl.scm"        font file and its profile
%%   \layout { \context { \Score \smuflOn } }            or \smuflOn ... \smuflOff in the music
%%   \markup \smuflGlyph "gClef"                         one glyph by its SMuFL name
%%
%% Glyphs by name (task 08.01): they are pictures, with no musical meaning; pitch and
%% MIDI never change.
%%   \smuflGlyph "U+E050"                        a glyph by its codepoint
%%   \smuflAlternate "gClef" "gClefSmall"        an alternate that the font declares
%%   \smuflLigature #'("gClef" "noteheadBlack")  the ligature of these, else side by side
%%   \smuflWithFont \leland ...                   in this markup, this font
%%   \smuflWithFont #(list leland bravura) ...   the first of these that has the glyph
%% The glyphs that a font adds to SMuFL, its alternates and ligatures are in a variants file next to
%% the profile, bravura.variants.scm for bravura.smufl.scm, written once by
%%   python3 -m smufl_core variants Bravura.otf --metadata bravura_metadata.json -o bravura.variants.scm
%% and read only when a score asks for one of them.
%%
%% Microtones and techniques (task 08.02). The pitch is LilyPond's and never changes.
%%   \set Staff.alterationGlyphs = #'((1/4 . "smufl.accidentalQuarterToneSharpArrowUp") ...)
%%                                a glyph of the font for an alteration, in LilyPond's table
%%   \tweak smufl-technique #'brass-mute \stopped    also percussion,
%%                                left-hand-pizzicato and, for \open, open-string
%%   c4\smuflScript "stringsOverpressureUpBow"      a sign of the font as an articulation
%%
%% Two fonts or more:
%%   leland = \smuflFont "Leland.otf" "leland.smufl.scm"  a font as a value
%%   \smuflUse \leland            the score uses it from here on; ##f is Emmentaler
%%   \smuflStaffUse \leland       this staff only; \smuflStaffOff returns to the score's
%%   \smuflSet fallback error     emmentaler (default), empty or error; before the load
%%   \smuflSet svg-text keep      accept text glyphs with the svg backend; before the load
%%   \smuflSet engraving-defaults lilypond   only the glyphs of the font; before the load
%%
%% A font also gives the sizes of its engravingDefaults (thickness of staff lines, stems,
%% beams, bar lines, slurs and so on, in staff spaces): where the property still has the
%% definition that LilyPond ships. Your \override, \tweak or context definition wins, as do
%% the values of grace notes, cue voices, ancient notation and, for beams, \magnifyMusic;
%% stems, slurs and ties inside \magnifyMusic take those of the font. A value outside its
%% range is ignored with a warning. Ledger lines are never longer than those of LilyPond
%% (contract 07.02).
%%
%% Output: PDF, PostScript and PNG with either backend, SVG with -dbackend=cairo and,
%% with the outlines of the font, with the svg backend of LilyPond (--svg alone). That
%% backend writes a glyph as text that needs the font installed, so there the glyphs
%% are drawn from a file of outlines next to the profile, bravura.outlines.scm for
%% bravura.smufl.scm, written once by
%%   python3 -m smufl_core outlines Bravura.otf --metadata bravura_metadata.json -o bravura.outlines.scm
%% Without it, or if it cannot be used, the font is not used and the score stays in
%% Emmentaler; \smuflSet svg-text keep gives the text, outlines or not.
%%
%% One font for each book, bookpart or score:
%%   \layout { \context { \Score \smuflByVariable } }
%%   \paper { smufl-font = \leland }        or in \layout, which comes first
%%
%% The profile is written once by
%%   python3 -m smufl_core profile Bravura.otf --metadata bravura_metadata.json -o bravura.smufl.scm
%% File names are looked up as \include does. A font or profile that cannot be used
%% gives one warning and the score stays in Emmentaler. Set the staff size
%% (set-global-staff-size) before \smuflLoad: LilyPond forgets added fonts there.
%% Documentation: docs/implementation/contract/05.01-adapter.md, 05.02-scoping.md and
%% 05.03-output.md; the svg backend: svg.02-implementazione.md.

\version "2.26.0"

#(define smufl::directory (dirname (car (ly:input-file-line-char-column (*location*)))))
%% State of the document: LilyPond reads this file again, in a new module, for each
%% input file, so nothing below passes from one document to the next.
#(define smufl::font #f)  % of the last \smuflLoad, or #f
#(define smufl::fallback 'emmentaler)  % of the next load
#(define smufl::svg-text 'refuse)  % of the next load
#(define smufl::engraving-defaults 'font)  % of the next load
#(define smufl::loaded (make-hash-table 7))  % (font profile fallback paths engraving) -> font

%% The font of a grob. A property, so that contexts, \revert, \once and \tweak give the
%% precedence that they give to every other property. It has no effect unless a
%% command below has set the stencil transformers.
#(define (smufl-font-or-false? x) (or (not x) (vector? x)))
#(set-object-property! 'smufl-font 'backend-type? smufl-font-or-false?)
#(set-object-property! 'smufl-font 'backend-doc "SMuFL font of the grob, or #f.")
#(define (smufl-technique-or-false? x)
   (or (not x) (and (memq x '(brass-mute percussion left-hand-pizzicato open-string)) #t)))
#(set-object-property! 'smufl-technique 'backend-type? smufl-technique-or-false?)
#(set-object-property! 'smufl-technique 'backend-doc
                       "What \\stopped or \\open mean on this script, or #f.")

%% The code is read by the first \smuflLoad, and compiled in memory (nothing is written):
%% that takes about 0.15 s, repaid by reading the profile of a large font and, on a long
%% score, by drawing. The analyses of the compiler, which only give messages, are off:
%% they were a fifth of that time. A test compiles with them on (07.02).
#(define smufl::code-loaded #f)
#(define smufl::outlines-loaded #f)     % outlines.scm, read with the svg backend only
#(define smufl::glyphs-loaded #f)       % glyphs.scm, read for what the profile cannot answer
#(define smufl::alterations-loaded #f)  % alterations.scm, read for microtonal tables only
#(define smufl::composite-loaded #f)    % composite.scm, read for signs of several pieces
#(define smufl::module (current-module))  % where the code goes, also while typesetting
#(define smufl::compile-warnings 0)     % warning level of the compiler; a test raises it
%% PARTS: what else to read, of glyphs, alterations and composite
#(define (smufl::load-code . parts)
   (define (forms file)
     (call-with-input-file (string-append smufl::directory "/" file)
       (lambda (port)
         (let loop ((out '()))
           (let ((form (read port)))
             (if (eof-object? form) (reverse out) (loop (cons form out))))))))
   (define (compile-here list-of-forms)
     ((@ (system base compile) compile)
      (cons 'begin list-of-forms) #:env smufl::module #:optimization-level 1
      #:warning-level smufl::compile-warnings))
   (if (not smufl::code-loaded)
       (begin
         (compile-here (append (forms "profile.scm") (forms "adapter.scm")
                               (forms "units.scm") (forms "engraving.scm")))
         ;; the grobs that the commands override are those of the tables
         (smufl::load-tables smufl::directory)
         (set! smufl::code-loaded #t)))
   (if (and (not smufl::outlines-loaded) (eq? (ly:get-option 'backend) 'svg))
       (begin
         (compile-here (forms "outlines.scm"))
         (set! smufl::outlines-loaded #t)))
   (if (and (memq 'glyphs parts) (not smufl::glyphs-loaded))
       (begin
         (compile-here (forms "glyphs.scm"))
         (set! smufl::glyphs-loaded #t)))
   (if (and (memq 'alterations parts) (not smufl::alterations-loaded))
       (begin
         (compile-here (forms "alterations.scm"))
         (set! smufl::alterations-loaded #t)))
   (if (and (memq 'composite parts) (not smufl::composite-loaded))
       (begin
         (compile-here (forms "composite.scm"))
         (set! smufl::composite-loaded #t))))

#(define (smufl::of-glyphs name)
   (smufl::load-code 'glyphs)
   (module-ref smufl::module name))

#(define (smufl::of-alterations name)
   (smufl::load-code 'alterations)
   (module-ref smufl::module name))

#(define (smufl::of-composite name)
   (smufl::load-code 'composite)
   (module-ref smufl::module name))

smuflSet =
#(define-void-function (key value) (symbol? symbol?)
   (_i "Set the option @var{key} for the next fonts loaded: @code{fallback}
(@code{emmentaler}, @code{empty} or @code{error}), @code{svg-text}
(@code{refuse}: the svg backend draws outlines or does without the font; @code{keep}:
it writes text) or @code{engraving-defaults} (@code{font}: the sizes of the font are
defaults; @code{lilypond}: only its glyphs).")
   (cond
    ((and (eq? key 'fallback) (memq value '(emmentaler empty error)))
     (set! smufl::fallback value))
    ((and (eq? key 'svg-text) (memq value '(refuse keep)))
     (set! smufl::svg-text value))
    ((and (eq? key 'engraving-defaults) (memq value '(font lilypond)))
     (set! smufl::engraving-defaults value))
    (else (ly:error "smufl: \\smuflSet: not an option: ~a ~a" key value))))

smuflFont =
#(define-scheme-function (font-file profile-file) (string? string?)
   (_i "The SMuFL font in @var{font-file}, described by @var{profile-file}, for
@code{\\smuflUse}; @code{#f} after a warning if it cannot be used.")
   (smufl::load-code)
   (smufl::load-font smufl::loaded smufl::directory font-file profile-file smufl::fallback
                    smufl::svg-text smufl::engraving-defaults))

smuflLoad =
#(define-void-function (font-file profile-file) (string? string?)
   (_i "Load a font and make it the one of the next @code{\\smuflOn}.")
   (set! smufl::font #{ \smuflFont #font-file #profile-file #}))

%% In CONTEXT, from here on: the grobs take FONT; #f is Emmentaler, and needs nothing else.
#(define (smufl::use context font)
   (make-sequential-music
    (append
     (map (lambda (grob) #{ \override $context . $grob . smufl-font = #font #})
          (smufl::grob-names))
     (if font
         (map (lambda (o) #{ \override $context . $(car o) . $(cadr o) = #(caddr o) #})
              (smufl::overrides))
         '()))))

smuflByVariable =
#(define-music-function () ()
   (_i "Print with the font of the variable @code{smufl-font} of @code{\\layout} or
@code{\\paper}, where no other command chooses one.")
   (smufl::load-code)
   (make-sequential-music
    (map (lambda (o) #{ \override Score . $(car o) . $(cadr o) = #(caddr o) #})
         (smufl::overrides))))

% Only the choice of the font is undone: the transformers stay, and without a font
% they give what LilyPond computed. So the variable smufl-font is found again.
#(define (smufl::unuse context)
   (make-sequential-music
    (if smufl::code-loaded
        (map (lambda (grob) #{ \revert $context . $grob . smufl-font #}) (smufl::grob-names))
        '())))

#(define (smufl::use-checked context font)
   (if font
       (smufl::use context font)
       (if smufl::code-loaded (smufl::use context #f) (make-sequential-music '()))))

smuflOn =
#(define-music-function () ()
   (_i "Print the score with the SMuFL font of the last @code{\\smuflLoad}.")
   (if smufl::font (smufl::use 'Score smufl::font) (make-sequential-music '())))

smuflOff =
#(define-music-function () ()
   (_i "Undo the last @code{\\smuflOn} or @code{\\smuflUse}.")
   (smufl::unuse 'Score))

smuflUse =
#(define-music-function (font) (smufl-font-or-false?)
   (_i "Print the score with @var{font}; with @code{#f}, with Emmentaler.")
   (smufl::use-checked 'Score font))

smuflStaffUse =
#(define-music-function (font) (smufl-font-or-false?)
   (_i "Print this staff with @var{font}, whatever the score uses; @code{#f} is Emmentaler.")
   (smufl::use-checked 'Staff font))

smuflStaffOff =
#(define-music-function () ()
   (_i "Return this staff to the font of the score.")
   (smufl::unuse 'Staff))

%% The fonts that a markup may take: those of the property smufl-font (a font, or a list in
%% the order in which they are tried), else of the variable smufl-font of \layout or \paper,
%% else the last \smuflLoad. A font that could not be loaded is #f, and left out.
#(define (smufl::chain layout smufl-font)
   (let ((chosen (or smufl-font (ly:output-def-lookup layout 'smufl-font #f) smufl::font)))
     (filter vector? (if (list? chosen) chosen (list chosen)))))

#(define (smufl-fonts? x)
   (or (smufl-font-or-false? x) (and (list? x) (every smufl-font-or-false? x))))

#(define-markup-command (smuflGlyph layout props name) (string?)
   #:category music
   #:properties ((font-size 0) (smufl-font #f))
   "Print the glyph @var{name} of a SMuFL font, a picture with no musical meaning:
a standard SMuFL name, the name of a glyph that the font adds or a codepoint
@code{U+XXXX}. The font is that of the property @code{smufl-font}, else of the variable
@code{smufl-font} of @code{\\layout} or @code{\\paper}, else of the last
@code{\\smuflLoad}."
   (let ((fonts (smufl::chain layout smufl-font)))
     (if (pair? fonts)
         (smufl::markup-glyph fonts layout name font-size)
         (begin
           (ly:warning "smufl: \\smuflGlyph: no font for ~a" name)
           empty-stencil))))

#(define-markup-command (smuflAlternate layout props base alternate) (string? string?)
   #:category music
   #:properties ((font-size 0) (smufl-font #f))
   "Print the glyph @var{alternate}, one of the alternates that the SMuFL font declares
for the glyph @var{base}; the font is chosen as for @code{\\smuflGlyph}. Without it, what
@code{\\smuflSet fallback} says: @var{base}, nothing or an error."
   (let ((fonts (smufl::chain layout smufl-font)))
     (if (pair? fonts)
         ((smufl::of-glyphs 'smufl::markup-alternate) fonts layout base alternate font-size)
         (begin
           (ly:warning "smufl: \\smuflAlternate: no font for ~a" base)
           empty-stencil))))

#(define (smufl-components? x)
   (and (list? x) (<= 2 (length x) 32) (every string? x)))

#(define-markup-command (smuflLigature layout props components) (smufl-components?)
   #:category music
   #:properties ((font-size 0) (smufl-font #f))
   "Print the ligature that the SMuFL font declares for the glyphs named in
@var{components}, in this order; a font that declares none prints them side by side, each
by its width. The font is chosen as for @code{\\smuflGlyph}."
   (let ((fonts (smufl::chain layout smufl-font)))
     (if (pair? fonts)
         ((smufl::of-glyphs 'smufl::markup-ligature) fonts layout components font-size)
         (begin
           (ly:warning "smufl: \\smuflLigature: no font for ~a" (car components))
           empty-stencil))))

%% The stencil of \smuflScript: the glyph, at the size of the script, of the first font of its
%% chain that has it.
#(define ((smufl::script-stencil name) grob)
   (smufl::load-code)
   (let* ((layout (ly:grob-layout grob))
          (fonts (smufl::chain layout (ly:grob-property grob 'smufl-font #f))))
     (if (pair? fonts)
         (or (smufl::first-stencil fonts layout name (ly:grob-property grob 'font-size 0))
             ((smufl::of-glyphs 'smufl::no-glyph) fonts name "\\smuflScript"))
         (begin
           (ly:warning "smufl: \\smuflScript: no font for ~a" name)
           empty-stencil))))

smuflScript =
#(define-event-function (name) (string?)
   (_i "The glyph @var{name} of a SMuFL font as an articulation of the note: centred on it,
stacked like the other scripts, above unless @code{_} puts it below. It is placed as
@code{\\upbow} is, and has no effect on pitch or MIDI. The font is chosen as for
@code{\\smuflGlyph}.")
   #{ \tweak stencil #(smufl::script-stencil name) \upbow #})

#(define-markup-command (smuflWithFont layout props fonts arg) (smufl-fonts? markup?)
   "Print @var{arg} with @var{fonts} for its glyphs by name: a font of @code{\\smuflFont},
or a list of fonts tried in order. No other font is taken."
   (interpret-markup layout
                     (prepend-alist-chain 'smufl-font (if (list? fonts) fonts (list fonts)) props)
                     arg))
