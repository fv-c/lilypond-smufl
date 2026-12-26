; Schema of the standard glyph names read by the adapter, format 1 (task 08.01).
;
; Generated from the pinned glyphnames.json of SMuFL by `smufl_core glyphnames`.
; Grammar and schema language are those of the profile (profile-schema-1.scm).

(smufl-glyphnames-schema
 (format 1 0)

 (limits
  (bytes 262144) (depth 4) (nodes 16384) (list-length 4096)
  (string-length 256) (symbol-length 64) (integer-digits 9) (fraction-digits 4))

 (patterns
  (name (chars "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789") (length 1 64))
  (sha256 (chars "0123456789abcdef") (length 64 64))
  (text (chars any) (length 1 256)))

 (enums)

 (records
  (smufl-glyphnames
   (format required (args (integer 0 9999) (integer 0 9999)))
   (smufl-version required (args (string text)))
   (generator required (args (string text)))
   (source required (args (string sha256)))
   (glyphs required (args) (rest entries glyph 4000))))

 (entries
  (glyph (key (symbol name)) (args (integer-in (57344 63743))))))
