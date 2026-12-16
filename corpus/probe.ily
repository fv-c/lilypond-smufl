% Evidence probe (GATE-03): prints, for every grob that prints something, the glyphs of
% its stencil and the properties from which the mapping context is derived. It only reads
% the finished layout; it is loaded with -dinclude-settings and changes no score.
\version "2.26.0"

#(define (probe-font-name font)
   (let ((file (and (ly:font-metric? font) (ly:font-file-name font))))
     (if (string? file) (basename file ".otf") "?")))

#(define (probe-walk expr)
   "Glyphs and drawing primitives of a stencil expression, in drawing order."
   (cond
    ((not (pair? expr)) '())
    ((eq? (car expr) 'named-glyph)
     (list (list 'glyph (probe-font-name (cadr expr)) (caddr expr))))
    ((eq? (car expr) 'glyph-string)          ; text set by Pango: font, name, size, cid, glyphs
     (let ((name (list-ref expr 2)) (glyphs (list-ref expr 5)))
       (if (string-prefix? "Emmentaler" name)
           (map (lambda (g) (list 'glyph name (last g))) glyphs)
           (list (list 'text-font name)))))
    ((eq? (car expr) 'grob-cause) (probe-walk (caddr expr)))
    ((eq? (car expr) 'utf-8-string) (probe-walk (cadddr expr)))
    ((memq (car expr) '(combine-stencil translate-stencil scale-stencil rotate-stencil color
                        delay-stencil-evaluation output-attributes with-outline transparent-stencil
                        footnote start-enclosing-id-node end-enclosing-id-node))
     (append-map probe-walk
                 (filter (lambda (e) (and (pair? e) (symbol? (car e)))) (cdr expr))))
    (else (list (list 'draw (car expr))))))

#(define (probe-page-systems layout pages)
   (for-each
    (lambda (page)
      (for-each
       (lambda (line)
         (let ((system (ly:prob-property line 'system-grob #f)))
           (if (ly:grob? system)
               (for-each
                (lambda (grob)
                  (let ((stencil (ly:grob-property grob 'stencil #f)))
                    (if (and (ly:stencil? stencil) (not (ly:stencil-empty? stencil)))
                        (format #t "PROBE ~s\n"
                                (list (grob::name grob)
                                      (probe-walk (ly:stencil-expr stencil))
                                      (ly:grob-property grob
                                        (if (eq? (grob::name grob) 'Arpeggio) 'arpeggio-direction 'direction) #f)
                                      (ly:grob-property grob 'duration-log #f)
                                      (ly:grob-property grob 'style #f)
                                      (ly:grob-property grob 'alteration #f)
                                      (interval-length (ly:stencil-extent stencil Y))
                                      (ly:staff-symbol-staff-space grob))))))
                (ly:grob-array->list (ly:grob-object system 'all-elements))))))
       (ly:prob-property page 'lines)))
    pages))

\paper { page-post-process = #probe-page-systems }
