;;; SMuFL profile reader, format 1 (GATE-04).
;;;
;;; Reads a profile and checks it against adapter/ly/smufl/profile-schema-1.scm,
;;; exactly as smufl_core.sexpr and smufl_core.profile do in Python: same grammar,
;;; same limits, same order of checks, same error codes at the same offsets or
;;; paths. Specification: docs/implementation/contract/gate-04-profilo.md.
;;;
;;; Safety: the file is read as bytes (Latin-1 port) and parsed by this code,
;;; iteratively, with every limit checked before a value is built. Guile's `read`
;;; is never called on a profile, so no reader option, hash extension or
;;; `read-eval?` can apply to it; nothing is evaluated. `string->number` only sees
;;; tokens already checked to be canonical decimals of bounded length.
;;;
;;; Self-contained: core Guile only (no SRFI-1, no regex), so that the adapter and,
;;; through Guile, the native provider can load it. Nothing here is defined
;;; outside the `smufl-profile:` prefix.
;;;
;;; Public procedures:
;;;   (smufl-profile:load-schema PATH)          -> schema, or an error if PATH is not one
;;;   (smufl-profile:check-file PATH SCHEMA)    -> #f if valid, else (CODE . WHERE)
;;;   (smufl-profile:load PATH SCHEMA)          -> (ok . DATUM) or (error CODE WHERE)
;;; WHERE is a byte offset (integer) for reading errors, a path of keys (string)
;;; for schema errors.

(define smufl-profile:schema-limits
  '((bytes . 65536) (depth . 8) (nodes . 4096) (list-length . 256) (string-length . 256)
    (symbol-length . 64) (integer-digits . 9) (fraction-digits . 4)))

(define (smufl-profile:fail code where)
  (throw 'smufl-profile code where))

(define (smufl-profile:limit limits key)
  (cdr (assq key limits)))

;;; ------------------------------------------------------------------ reading

(define (smufl-profile:read-text path limits)
  ;; At most bytes + 1 bytes, one character per byte; never decoded as UTF-8.
  (let ((most (+ (smufl-profile:limit limits 'bytes) 1))
        (port (open-file path "rb")))
    (dynamic-wind
      (lambda () #f)
      (lambda ()
        (call-with-output-string
          (lambda (out)
            (let loop ((n 0))
              (if (< n most)
                  (let ((c (read-char port)))
                    (if (not (eof-object? c))
                        (begin (write-char c out) (loop (+ n 1))))))))))
      (lambda () (close-port port)))))

(define (smufl-profile:printable? c) (and (>= c 32) (<= c 126)))
(define (smufl-profile:digit? c) (and (>= c 48) (<= c 57)))
(define (smufl-profile:alnum? c)
  (or (smufl-profile:digit? c) (and (>= c 65) (<= c 90)) (and (>= c 97) (<= c 122))))
(define (smufl-profile:atom-char? c)
  (or (smufl-profile:alnum? c) (= c 46) (= c 45)))
(define (smufl-profile:numeric-char? c)
  (or (smufl-profile:digit? c) (= c 46) (= c 45)))

(define (smufl-profile:all-codes? pred text start end)
  (let loop ((i start))
    (or (>= i end)
        (and (pred (char->integer (string-ref text i))) (loop (+ i 1))))))

(define (smufl-profile:number token limits)
  ;; The value of a numeric token, or #f if it is not canonical or too long.
  (let* ((n (string-length token))
         (negative (and (> n 0) (char=? (string-ref token 0) #\-)))
         (start (if negative 1 0))
         (dot (let find ((i start))
                (cond ((>= i n) #f)
                      ((char=? (string-ref token i) #\.) i)
                      (else (find (+ i 1))))))
         (whole-end (or dot n))
         (whole (- whole-end start)))
    (cond
     ((or (= whole 0)
          (not (smufl-profile:all-codes? smufl-profile:digit? token start whole-end))
          (> whole (smufl-profile:limit limits 'integer-digits))
          (and (> whole 1) (char=? (string-ref token start) #\0)))
      #f)
     (dot
      (let ((fraction (- n dot 1)))
        (if (or (= fraction 0)
                (not (smufl-profile:all-codes? smufl-profile:digit? token (+ dot 1) n))
                (char=? (string-ref token (- n 1)) #\0)
                (> fraction (smufl-profile:limit limits 'fraction-digits)))
            #f
            (exact->inexact (string->number token)))))
     ((and negative (= whole 1) (char=? (string-ref token start) #\0)) #f)
     (else (string->number token)))))

(define (smufl-profile:parse text limits)
  ;; The one datum of TEXT; throws 'smufl-profile (CODE OFFSET) at the first problem.
  (let ((n (string-length text))
        (max-bytes (smufl-profile:limit limits 'bytes))
        (max-depth (smufl-profile:limit limits 'depth))
        (max-nodes (smufl-profile:limit limits 'nodes))
        (max-list (smufl-profile:limit limits 'list-length))
        (max-string (smufl-profile:limit limits 'string-length))
        (max-atom (smufl-profile:limit limits 'symbol-length))
        (stack '())                     ; frames (count . reversed items), innermost first
        (depth 0)
        (done #f)
        (result #f)
        (nodes 0))
    (define (code i) (char->integer (string-ref text i)))
    (define (node at is-list)
      (if (and (null? stack) done) (smufl-profile:fail 'trailing-data at))
      (if (and (pair? stack) (>= (car (car stack)) max-list)) (smufl-profile:fail 'list-too-long at))
      (set! nodes (+ nodes 1))
      (if (> nodes max-nodes) (smufl-profile:fail 'too-many-nodes at))
      (if (and is-list (> (+ depth 1) max-depth)) (smufl-profile:fail 'too-deep at)))
    (define (finish value)
      (if (pair? stack)
          (let ((frame (car stack)))
            (set-car! frame (+ (car frame) 1))
            (set-cdr! frame (cons value (cdr frame))))
          (begin (set! done #t) (set! result value))))
    (define (atom-value start end)
      (let ((token (substring text start end)))
        (if (smufl-profile:all-codes? smufl-profile:numeric-char? token 0 (- end start))
            (let ((value (smufl-profile:number token limits)))
              (if value value (smufl-profile:fail 'bad-number start)))
            (if (or (not (smufl-profile:alnum? (code start)))
                    (not (smufl-profile:all-codes? (lambda (c) (not (= c 46))) token 0 (- end start))))
                (smufl-profile:fail 'bad-token start)
                (string->symbol token)))))
    (if (> n max-bytes) (smufl-profile:fail 'file-too-large max-bytes))
    (let loop ((i 0))
      (if (< i n)
          (let ((c (code i)))
            (cond
             ((or (= c 32) (= c 10)) (loop (+ i 1)))
             ((= c 59)                                          ; ; comment
              (let skip ((j (+ i 1)))
                (cond ((or (>= j n) (= (code j) 10)) (loop j))
                      ((smufl-profile:printable? (code j)) (skip (+ j 1)))
                      (else (smufl-profile:fail 'bad-character j)))))
             ((= c 40)                                          ; (
              (node i #t)
              (set! stack (cons (cons 0 '()) stack))
              (set! depth (+ depth 1))
              (loop (+ i 1)))
             ((= c 41)                                          ; )
              (if (null? stack) (smufl-profile:fail 'unbalanced i))
              (let ((frame (car stack)))
                (set! stack (cdr stack))
                (set! depth (- depth 1))
                (finish (reverse! (cdr frame))))
              (loop (+ i 1)))
             ((= c 34)                                          ; "
              (node i #f)
              (let str ((j (+ i 1)))
                (if (>= j n) (smufl-profile:fail 'unterminated i))
                (let ((b (code j)))
                  (cond ((= b 34) (finish (substring text (+ i 1) j)) (loop (+ j 1)))
                        ((or (not (smufl-profile:printable? b)) (= b 92))
                         (smufl-profile:fail 'bad-character j))
                        ((> (- j i) max-string) (smufl-profile:fail 'string-too-long i))
                        (else (str (+ j 1)))))))
             ((smufl-profile:atom-char? c)
              (node i #f)
              (let scan ((j i))
                (if (and (< j n) (smufl-profile:atom-char? (code j)))
                    (if (> (- (+ j 1) i) max-atom)
                        (smufl-profile:fail 'token-too-long i)
                        (scan (+ j 1)))
                    (begin (finish (atom-value i j)) (loop j)))))
             (else (smufl-profile:fail 'bad-character i))))))
    (if (pair? stack) (smufl-profile:fail 'unterminated n))
    (if (not done) (smufl-profile:fail 'empty n))
    result))

;;; ------------------------------------------------------------------ schema

(define (smufl-profile:assq-rest key items)
  (let ((found (assq key items))) (and found (cdr found))))

(define (smufl-profile:make-pattern clauses)
  ;; #(any? table min max): table is a vector of 128 booleans
  (let ((chars (car (smufl-profile:assq-rest 'chars clauses)))
        (len (smufl-profile:assq-rest 'length clauses)))
    (if (symbol? chars)
        (vector #t #f (car len) (cadr len))
        (let ((table (make-vector 128 #f)))
          (string-for-each (lambda (ch) (vector-set! table (char->integer ch) #t)) chars)
          (vector #f table (car len) (cadr len))))))

(define (smufl-profile:make-field spec key)
  ;; #(key required args rest ordered); SPEC is (KEY required|optional CLAUSE ...)
  ;; or, for an entry, (CLAUSE ...) with KEY given
  (let* ((clauses (if key spec (cddr spec)))
         (args (or (smufl-profile:assq-rest 'args clauses) '()))
         (rest (smufl-profile:assq-rest 'rest clauses))
         (ordered (let collect ((cs clauses) (out '()))
                    (cond ((null? cs) (reverse out))
                          ((eq? (car (car cs)) 'ordered)
                           (collect (cdr cs) (cons (cons (cadr (car cs)) (caddr (car cs))) out)))
                          (else (collect (cdr cs) out))))))
    (vector (or key (car spec)) (if key #t (eq? (cadr spec) 'required)) args rest ordered)))

(define (smufl-profile:load-schema path)
  ;; #(major minor limits patterns enums records entries)
  (let ((datum (smufl-profile:parse (smufl-profile:read-text path smufl-profile:schema-limits)
                                    smufl-profile:schema-limits)))
    (if (not (and (pair? datum) (eq? (car datum) 'smufl-profile-schema)))
        (error "not a profile schema:" path))
    (let* ((parts (cdr datum))
           (format (smufl-profile:assq-rest 'format parts)))
      (vector
       (car format) (cadr format)
       (map (lambda (l) (cons (car l) (cadr l))) (smufl-profile:assq-rest 'limits parts))
       (map (lambda (p) (cons (car p) (smufl-profile:make-pattern (cdr p))))
            (smufl-profile:assq-rest 'patterns parts))
       (map (lambda (e) (cons (car e) (cdr e))) (smufl-profile:assq-rest 'enums parts))
       (map (lambda (r) (cons (car r) (map (lambda (f) (smufl-profile:make-field f #f)) (cdr r))))
            (smufl-profile:assq-rest 'records parts))
       (map (lambda (e)
              (let ((clauses (cdr e)))
                (cons (car e)
                      (cons (car (smufl-profile:assq-rest 'key clauses))
                            (smufl-profile:make-field
                             (let drop ((cs clauses))
                               (cond ((null? cs) '())
                                     ((eq? (car (car cs)) 'key) (drop (cdr cs)))
                                     (else (cons (car cs) (drop (cdr cs))))))
                             (car e))))))
            (smufl-profile:assq-rest 'entries parts))))))

(define (smufl-profile:schema-limits-of schema) (vector-ref schema 2))

;;; ------------------------------------------------------------------ validation

(define (smufl-profile:join path key)
  (let ((key (if (symbol? key) (symbol->string key) key)))
    (if (string-null? path) key (string-append path "/" key))))

(define (smufl-profile:in-pattern? text pattern)
  ;; 'length, 'chars or #t
  (let ((n (string-length text)))
    (cond ((not (<= (vector-ref pattern 2) n (vector-ref pattern 3))) 'length)
          ((vector-ref pattern 0) #t)
          ((smufl-profile:all-codes?
            (lambda (c) (and (< c 128) (vector-ref (vector-ref pattern 1) c))) text 0 n) #t)
          (else 'chars))))

(define (smufl-profile:check-text-value text kind schema where)
  (let ((found (smufl-profile:in-pattern?
                text (cdr (assq (cadr kind) (vector-ref schema 3))))))
    (cond ((eq? found 'length) (smufl-profile:fail 'out-of-range where))
          ((eq? found 'chars) (smufl-profile:fail 'bad-value where)))))

(define (smufl-profile:check-value v kind schema where)
  (case (car kind)
    ((integer)
     (if (not (exact-integer? v)) (smufl-profile:fail 'wrong-type where))
     (if (not (<= (cadr kind) v (caddr kind))) (smufl-profile:fail 'out-of-range where)))
    ((integer-in)
     (if (not (exact-integer? v)) (smufl-profile:fail 'wrong-type where))
     (if (not (let any ((ranges (cdr kind)))
                (and (pair? ranges)
                     (or (<= (car (car ranges)) v (cadr (car ranges))) (any (cdr ranges))))))
         (smufl-profile:fail 'out-of-range where)))
    ((real)
     (if (not (real? v)) (smufl-profile:fail 'wrong-type where))
     (if (not (<= (cadr kind) v (caddr kind))) (smufl-profile:fail 'out-of-range where)))
    ((string)
     (if (not (string? v)) (smufl-profile:fail 'wrong-type where))
     (smufl-profile:check-text-value v kind schema where))
    ((symbol)
     (if (not (symbol? v)) (smufl-profile:fail 'wrong-type where))
     (smufl-profile:check-text-value (symbol->string v) kind schema where))
    ((symbol-of)
     (if (not (symbol? v)) (smufl-profile:fail 'wrong-type where))
     (if (not (memq v (cdr (assq (cadr kind) (vector-ref schema 4)))))
         (smufl-profile:fail 'bad-value where)))
    (else (error "unknown type in the schema:" kind))))

(define (smufl-profile:record items fields schema path open)
  (let loop ((items items) (seen '()))
    (if (pair? items)
        (let ((item (car items)))
          (if (not (and (pair? item) (symbol? (car item))))
              (smufl-profile:fail 'not-a-field path))
          (let* ((key (car item))
                 (where (smufl-profile:join path key)))
            (if (memq key seen) (smufl-profile:fail 'duplicate-field where))
            (let ((spec (let find ((fs fields))
                          (cond ((null? fs) #f)
                                ((eq? (vector-ref (car fs) 0) key) (car fs))
                                (else (find (cdr fs)))))))
              (cond (spec (smufl-profile:field-values (cdr item) spec schema where open))
                    ((not open) (smufl-profile:fail 'unknown-field where))))
            (loop (cdr items) (cons key seen))))
        (for-each (lambda (spec)
                    (if (and (vector-ref spec 1) (not (memq (vector-ref spec 0) seen)))
                        (smufl-profile:fail 'missing-field
                                            (smufl-profile:join path (vector-ref spec 0)))))
                  fields))))

(define (smufl-profile:field-values values spec schema where open)
  (let* ((args (vector-ref spec 2))
         (count (length args))
         (len (length values))
         (rest (vector-ref spec 3)))
    (if (if rest (< len count) (not (= len count)))
        (smufl-profile:fail 'wrong-arity where))
    (for-each (lambda (v kind) (smufl-profile:check-value v kind schema where))
              (list-head values count) args)
    (for-each (lambda (o)
                (if (> (list-ref values (car o)) (list-ref values (cdr o)))
                    (smufl-profile:fail 'out-of-order where)))
              (vector-ref spec 4))
    (if rest
        (let ((tail (list-tail values count)))
          (if (eq? (car rest) 'fields)
              (smufl-profile:record tail (cdr (assq (cadr rest) (vector-ref schema 5)))
                                    schema where open)
              (smufl-profile:entries tail rest schema where open))))))

(define (smufl-profile:entries items rest schema where open)
  (let* ((entry (cdr (assq (cadr rest) (vector-ref schema 6))))
         (key-type (car entry))
         (spec (cdr entry))
         (seen (make-hash-table 64)))
    (if (> (length items) (caddr rest)) (smufl-profile:fail 'too-many-entries where))
    (let loop ((items items))
      (if (pair? items)
          (let ((item (car items)))
            (if (not (and (pair? item) (symbol? (car item))))
                (smufl-profile:fail 'not-an-entry where))
            (let* ((key (car item))
                   (at (smufl-profile:join where key))
                   (known
                    (if (eq? (car key-type) 'symbol-of)
                        (or (memq key (cdr (assq (cadr key-type) (vector-ref schema 4))))
                            (if open #f (smufl-profile:fail 'unknown-entry at)))
                        (catch 'smufl-profile
                          (lambda () (smufl-profile:check-value key key-type schema at) #t)
                          (lambda (k code w) (smufl-profile:fail 'bad-value at))))))
              (if known
                  (begin
                    (if (hashq-ref seen key #f) (smufl-profile:fail 'duplicate-entry at))
                    (hashq-set! seen key #t)
                    (smufl-profile:field-values (cdr item) spec schema at open))))
            (loop (cdr items)))))))

(define (smufl-profile:validate datum schema)
  (if (not (and (pair? datum) (eq? (car datum) 'smufl-profile)))
      (smufl-profile:fail 'wrong-root ""))
  (let ((found (let find ((xs (cdr datum)))
                 (cond ((null? xs) #f)
                       ((and (pair? (car xs)) (eq? (car (car xs)) 'format)) (car xs))
                       (else (find (cdr xs)))))))
    (if (not found) (smufl-profile:fail 'missing-field "format"))
    (if (not (and (= (length found) 3)
                  (exact-integer? (cadr found)) (>= (cadr found) 0)
                  (exact-integer? (caddr found)) (>= (caddr found) 0)))
        (smufl-profile:fail 'wrong-type "format"))
    (if (not (= (cadr found) (vector-ref schema 0)))
        (smufl-profile:fail 'unknown-format "format"))
    (smufl-profile:record (cdr datum) (cdr (assq 'smufl-profile (vector-ref schema 5)))
                          schema "" (> (caddr found) (vector-ref schema 1)))
    #t))

;;; ------------------------------------------------------------------ public

(define (smufl-profile:load path schema)
  ;; Only the file system errors of reading become unreadable-file: a defect of
  ;; this code or of the schema is not hidden as a problem of the profile.
  (let* ((limits (smufl-profile:schema-limits-of schema))
         (text (catch #t
                 (lambda () (smufl-profile:read-text path limits))
                 (lambda (key . args) #f))))
    (if (not text)
        (list 'error 'unreadable-file "")
        (catch 'smufl-profile
          (lambda ()
            (let ((datum (smufl-profile:parse text limits)))
              (smufl-profile:validate datum schema)
              (cons 'ok datum)))
          (lambda (key code where) (list 'error code where))))))

(define (smufl-profile:check-file path schema)
  (let ((found (smufl-profile:load path schema)))
    (if (eq? (car found) 'ok) #f (cons (cadr found) (caddr found)))))
