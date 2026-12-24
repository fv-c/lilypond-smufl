; Schema of the SMuFL outline file, format 1 (SVG.02, ADR-0016).
;
; The glyph outlines of one font file, written next to its profile and read by the
; adapter only with the svg backend. Grammar and schema language are those of the
; profile (profile-schema-1.scm), read by the same two readers.
;
; A glyph is keyed by its SMuFL name, as in the profile; its outline is one string,
; in font units, y upwards: closed subpaths of the commands M, L and C. The schema
; bounds only its characters and its length: the adapter checks the syntax of every
; string when it reads the file, and translates a string into drawing commands when
; it first draws the glyph.

(smufl-outlines-schema
 (format 1 0)

 (limits
  (bytes 8388608) (depth 4) (nodes 16384) (list-length 4096)
  (string-length 65536) (symbol-length 64) (integer-digits 9) (fraction-digits 4))

 (patterns
  (name (chars "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789") (length 1 64))
  (sha256 (chars "0123456789abcdef") (length 64 64))
  (text (chars any) (length 1 256))
  (path (chars "MLCZ0123456789.- ") (length 1 65536)))

 (enums)

 (records
  (smufl-outlines
   (format required (args (integer 0 9999) (integer 0 9999)))
   (generator required (args (string text)))
   (font required (args) (rest fields font))
   (glyphs required (args) (rest entries glyph 4000)))
  (font
   (sha256 required (args (string sha256)))
   (size required (args (integer 1 33554432)))
   (units-per-em required (args (integer 16 16384)))))

 (entries
  (glyph (key (symbol name)) (args (string path)))))
