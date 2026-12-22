%% SMuFL adapter for unmodified LilyPond (task 05.01, ADR-0010).
%%
%%   \include "smufl/smufl.ily"                          no effect on its own
%%   \smuflLoad "Bravura.otf" "bravura.smufl.scm"        font file and its profile
%%   \layout { \context { \Score \smuflOn } }            or \smuflOn ... \smuflOff in the music
%%   \markup \smuflGlyph "gClef"                         one glyph by its SMuFL name
%%
%% The profile is written once by
%%   python3 -m smufl_core profile Bravura.otf --metadata bravura_metadata.json -o bravura.smufl.scm
%% File names are looked up as \include does. A font or profile that cannot be used
%% gives one warning and the score stays in Emmentaler. Set the staff size
%% (set-global-staff-size) before \smuflLoad: LilyPond forgets added fonts there.
%% Documentation: docs/implementation/contract/05.01-adapter.md.

\version "2.26.0"

#(define smufl::directory (dirname (car (ly:input-file-line-char-column (*location*)))))
%% The font of the last \smuflLoad, or #f.
#(define smufl::font #f)

%% The code is read by the first \smuflLoad, and compiled in memory (nothing is written):
%% that takes about 0.1 s and saves twice as much on the profile of a large font.
#(define smufl::code-loaded #f)
#(define (smufl::load-code)
   (define (forms file)
     (call-with-input-file (string-append smufl::directory "/" file)
       (lambda (port)
         (let loop ((out '()))
           (let ((form (read port)))
             (if (eof-object? form) (reverse out) (loop (cons form out))))))))
   (if (not smufl::code-loaded)
       (begin
         ((@ (system base compile) compile)
          (cons 'begin (append (forms "profile.scm") (forms "adapter.scm")))
          #:env (current-module) #:optimization-level 1)
         (set! smufl::code-loaded #t))))

smuflLoad =
#(define-void-function (font-file profile-file) (string? string?)
   (_i "Use the SMuFL font in @var{font-file}, described by @var{profile-file}, from the
next @code{\\smuflOn} on.")
   (smufl::load-code)
   (set! smufl::font (smufl-load-font smufl::directory font-file profile-file)))

smuflOn =
#(define-music-function () ()
   (_i "Print with the SMuFL font of the last @code{\\smuflLoad}.")
   (make-sequential-music
    (if smufl::font
        (map (lambda (o) #{ \override Score.#(list (car o) (cadr o)) = #(caddr o) #})
             (smufl::overrides smufl::font))
        '())))

smuflOff =
#(define-music-function () ()
   (_i "Undo the last @code{\\smuflOn}.")
   (make-sequential-music
    (if smufl::font
        (map (lambda (o) #{ \revert Score.#(list (car o) (cadr o)) #})
             (smufl::overrides smufl::font))
        '())))

#(define-markup-command (smuflGlyph layout props name) (string?)
   #:category music
   #:properties ((font-size 0))
   "Print the glyph @var{name} of the SMuFL font of the last @code{\\smuflLoad}."
   (or (and smufl::font (smufl-glyph-stencil smufl::font layout name font-size))
       (begin
         (ly:warning "smufl: \\smuflGlyph: no glyph ~a" name)
         empty-stencil)))
