\version "2.26.0"
% minimal reproduction of the structure used by lyp-packages/smufl
#(begin
  (define-markup-command (probe layout props) ()
    point-stencil)
  (define (use-it) (markup #:probe)))
#(use-it)
{ c'4 }
