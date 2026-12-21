"""smufl_core — SMuFL data core for LilyPond (Python >= 3.10, standard library only).

Task 02.01 provides: bounded JSON loading (:mod:`.safejson`), pinned-data
manifests (:mod:`.manifest`), codepoint policy (:mod:`.codepoints`), the
standard glyph registry and font-specific optional glyphs (:mod:`.registry`)
and the offline build (:mod:`.build`); task 02.02 the typed metadata parser
(:mod:`.metadata`); task 02.03 the versioned IR (:mod:`.ir`) and the query API
(:mod:`.query`); task 04.01 font identity (:mod:`.fontfile`) and discovery
(:mod:`.fontfinder`); task 04.02 units (:mod:`.units`), outlines (:mod:`.outline`) and
glyph metrics (:mod:`.fontmetrics`); task 04.03 the per-document font cache
(:mod:`.fontcache`); GATE-04 the restricted S-expressions (:mod:`.sexpr`) and the
profile of format 1 (:mod:`.profile`). This package never uses the network.
"""

__version__ = "0.2.0"
