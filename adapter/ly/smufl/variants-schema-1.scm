; Schema of the SMuFL variants file, format 1 (task 08.01).
;
; What one font adds to the standard glyphs of its profile: its own glyphs, those
; its metadata declare and its file cannot print, the alternates of each glyph and,
; from format 1.1 (task 08.03), its ligatures, each with the names of its components
; in order, separated by one space.
; Written next to the profile and read by the adapter only when a score asks for one
; of them by name. Grammar and schema language are those of the profile
; (profile-schema-1.scm), read by the same two readers.
;
; The path of a glyph is its outline, in font units, y upwards, as in an outline file
; (outlines-schema-1.scm): the adapter checks its syntax and draws it only with the
; svg backend.

(smufl-variants-schema
 (format 1 1)

 (limits
  (bytes 4194304) (depth 8) (nodes 131072) (list-length 4096)
  (string-length 65536) (symbol-length 64) (integer-digits 9) (fraction-digits 4))

 (patterns
  (name (chars "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789") (length 1 64))
  (sha256 (chars "0123456789abcdef") (length 64 64))
  (text (chars any) (length 1 256))
  (path (chars "MLCZ0123456789.- ") (length 1 65536))
  (components
   (chars "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 ") (length 3 2111)))

 (enums
  (anchor
   splitStemUpSE splitStemUpSW splitStemDownNE splitStemDownNW stemUpSE
   stemDownNW stemUpNW stemDownSW nominalWidth numeralTop numeralBottom
   cutOutNE cutOutSE cutOutSW cutOutNW graceNoteSlashSW graceNoteSlashNE
   graceNoteSlashNW graceNoteSlashSE repeatOffset noteheadOrigin opticalCenter))

 (records
  (smufl-variants
   (format required (args (integer 0 9999) (integer 0 9999)))
   (generator required (args (string text)))
   (font required (args) (rest fields font))
   (metadata required (args) (rest fields metadata))
   (glyphs required (args) (rest entries glyph 4000))
   (missing required (args) (rest entries own-name 4000))
   (alternates required (args) (rest entries base 4000))
   (ligatures optional (args) (rest entries ligature 4000)))
  (font
   (sha256 required (args (string sha256)))
   (size required (args (integer 1 33554432)))
   (units-per-em required (args (integer 16 16384))))
  (metadata
   (sha256 required (args (string sha256))))
  (glyph-part
   (advance required (args (real -256 256)))
   (bbox required (args (real -256 256) (real -256 256) (real -256 256) (real -256 256))
    (ordered 0 2) (ordered 1 3))
   (anchors optional (args) (rest entries anchor 64))
   (path required (args (string path)))))

 (entries
  (glyph (key (symbol name)) (args (integer-in (57344 63743))) (rest fields glyph-part))
  (own-name (key (symbol name)) (args))
  (base (key (symbol name)) (args) (rest entries own-name 64))
  (ligature (key (symbol name)) (args (string components)))
  (anchor (key (symbol-of anchor)) (args (real -256 256) (real -256 256)))))
