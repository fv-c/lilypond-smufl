; Schema of the SMuFL profile, format 1 (GATE-04).
;
; One specification, read as data by both consumers: the Python core
; (smufl_core.profile) and the Scheme reader of the adapter (profile.scm), which
; the native provider will call through Guile. Neither evaluates it. The grammar
; of this file and of every profile is the restricted one of
; docs/implementation/contract/gate-04-profilo.md: lists, symbols, strings without
; escapes, canonical decimal numbers, comments; nothing else.

(smufl-profile-schema
 (format 1 0)

 ; Applied while reading, before any value is built.
 (limits
  (bytes 1048576) (depth 8) (nodes 131072) (list-length 4096)
  (string-length 256) (symbol-length 64) (integer-digits 9) (fraction-digits 4))

 (patterns
  (name (chars "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789") (length 1 64))
  (sha256 (chars "0123456789abcdef") (length 64 64))
  (text (chars any) (length 1 256)))

 (enums
  (outlines cff truetype)
  (versions equal different)
  (engraving-default
   staffLineThickness stemThickness beamThickness beamSpacing legerLineThickness
   legerLineExtension slurEndpointThickness slurMidpointThickness tieEndpointThickness
   tieMidpointThickness thinBarlineThickness thickBarlineThickness dashedBarlineThickness
   dashedBarlineDashLength dashedBarlineGapLength barlineSeparation
   thinThickBarlineSeparation repeatBarlineDotSeparation bracketThickness
   subBracketThickness hairpinThickness octaveLineThickness pedalLineThickness
   repeatEndingLineThickness arrowShaftThickness lyricLineThickness
   textEnclosureThickness tupletBracketThickness hBarThickness)
  (anchor
   splitStemUpSE splitStemUpSW splitStemDownNE splitStemDownNW stemUpSE
   stemDownNW stemUpNW stemDownSW nominalWidth numeralTop numeralBottom
   cutOutNE cutOutSE cutOutSW cutOutNW graceNoteSlashSW graceNoteSlashNE
   graceNoteSlashNW graceNoteSlashSE repeatOffset noteheadOrigin opticalCenter))

 ; (KEY required|optional (args TYPE ...) [(rest fields RECORD)] [(rest entries ENTRY MAX)]
 ;  [(ordered I J) ...])
 (records
  (smufl-profile
   (format required (args (integer 0 9999) (integer 0 9999)))
   (smufl-version required (args (string text)))
   (generator required (args (string text)))
   (catalog required (args) (rest fields catalog))
   (font required (args) (rest fields font))
   (metadata required (args) (rest fields metadata))
   (engraving-defaults required (args) (rest entries engraving-default 64))
   (glyphs required (args) (rest entries glyph 4000)))
  (catalog
   (glyphnames required (args (string sha256)))
   (classes required (args (string sha256)))
   (ranges required (args (string sha256))))
  (font
   (family required (args (string text)))
   (version required (args (string text)))
   (sha256 required (args (string sha256)))
   (size required (args (integer 1 33554432)))
   (units-per-em required (args (integer 16 16384)))
   (outlines required (args (symbol-of outlines))))
  (metadata
   (font-name required (args (string text)))
   (font-version required (args (string text)))
   (sha256 required (args (string sha256)))
   (versions required (args (symbol-of versions))))
  (glyph-part
   (advance required (args (real -256 256)))
   (bbox optional (args (real -256 256) (real -256 256) (real -256 256) (real -256 256))
    (ordered 0 2) (ordered 1 3))
   (anchors optional (args) (rest entries anchor 64))))

 ; (NAME (key TYPE) (args TYPE ...) [(rest fields RECORD)])
 (entries
  (engraving-default (key (symbol-of engraving-default)) (args (real 0 256)))
  (anchor (key (symbol-of anchor)) (args (real -256 256) (real -256 256)))
  (glyph (key (symbol name)) (args (integer-in (57344 63743) (119040 119295)))
   (rest fields glyph-part))))
