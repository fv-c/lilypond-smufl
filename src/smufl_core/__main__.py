"""Command line: ``PYTHONPATH=src python3 -m smufl_core <command>``.

  verify                      check pinned data (both manifests) offline
  build --out FILE            offline build of the catalog IR (smufl-ir 1.0)
  font FONT_ID                parse a versioned font fixture (data/fonts/manifest.json)
  metadata FILE               parse any SMuFL font metadata file
  ir-font (FONT_ID | --file F) --out FILE   font IR of a fixture or of any metadata file
  ir-check FILE [--catalog FILE]            read and validate an IR (or migratable) file
  ir-schema [--out FILE]      machine-readable schema of the IR
  query [--font ID | --font-ir FILE [--catalog FILE]] (TERM | --class NAME)
                              look up a glyph by name or U+XXXX, or a class; JSON output
  resolve (--font ID | --metadata FILE) [--otf FILE] [--policy strict|fallback|unsupported]
          [--allow-substitutes] NAME [facet=value ...]
                              what prints a LilyPond element with a SMuFL font; JSON output
  coverage (--font ID | --metadata FILE) [--otf FILE] [--out FILE] [--markdown FILE]
                              coverage of the LilyPond inventory; a summary without --out
  fonts [--font-dir DIR ...] [--system]       fonts and metadata found, as JSON
  locate (NAME | --file F) [--font-dir DIR ...] [--system] [--version V] [--sha256 H]
         [--metadata FILE]    identify one font and the metadata written for it; JSON output
  metrics FILE [--metadata FILE] [--staff-size PT] [--font-size STEPS] [GLYPH ...]
                              advance and ink of glyphs, by SMuFL name or U+XXXX, in font units,
                              staff spaces and millimetres; with --metadata also how far the
                              metadata are from the font file; JSON output
  profile FILE --metadata FILE -o FILE        profile of a font, read by the LilyPond adapter
  profile-check FILE          validate a profile as LilyPond will
  outlines FILE --metadata FILE -o FILE       glyph outlines, for the svg backend of LilyPond
  outlines-check FILE         validate an outline file, and every outline in it
  variants FILE --metadata FILE -o FILE       what a font adds to the standard glyphs (its own
                              glyphs, alternates, outlines), read by the adapter when asked
  glyphnames [--check] [-o FILE]
                              the standard names and codepoints read by the LilyPond adapter
  mapping [--check] [-o FILE] the mapping read by the LilyPond adapter, from the mapping table
  engraving [--check] [-o FILE]
                              the engraving defaults applied by the LilyPond adapter, from their table

``fonts`` and ``locate`` search only the directories given with --font-dir and, with
--system, the standard ones of the platform. Nothing is downloaded or installed. Metadata
of another version of the font are refused unless --allow-version-mismatch is given, here,
in ``metrics`` and with --otf.

With --font the glyphs are checked against the recorded cmap of the pinned font file, or
against --otf; with --metadata and no --otf only the metadata are known. ``resolve``
exits with 1 when the strict policy refuses the element.

Exit status: 0 ok, 1 data errors, 2 usage errors. Never uses the network.
Every input is read with a size bound before parsing; bad input gives
diagnostics, never a traceback (GATE-02).
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

from . import (adapterengraving as ae, adaptermap as am, build as b, codepoints as cp, coverage as cov, fontfile as ff, fontfinder as fd,
               fontcache as fc, fontmetrics as fm, fontview as fv, ir, manifest as mf, mapping as mp,
               metadata as md, namesfile as nf, outlinefile as of, profile as pf, query as q, resolver as rs, safejson,
               sexpr, units, variantsfile as vf)
from . import catalogue as cat
from .diagnostics import DataError, Diagnostic


class UsageError(Exception):
    pass


def _print(diags, verbose):
    for d in diags:
        if verbose or d.severity == "error":
            print(d, file=sys.stderr)


def cmd_verify(args):
    status = 0
    for path in (args.manifest, args.font_manifest):
        manifest = mf.load(path)
        diags = mf.verify(manifest)
        _print(diags, True)
        print(f"{manifest.path.name}: {len(manifest.files)} files, "
              f"{'OK' if not diags.errors else 'FAILED'}")
        status |= bool(diags.errors)
    return status


def _written(path, data, warnings):
    print(f"{path}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, {warnings} warnings")


def cmd_build(args):
    catalog = b.load_catalog(args.manifest)
    data = ir.serialize_checked(catalog)
    b.write_atomic(args.out, data)
    _print(catalog.diagnostics, args.verbose)
    _written(args.out, data, len(catalog.diagnostics))
    return 0


def _read_ir(path, catalog=None, kind=None):
    """Read an IR file with the IR size bound; raise DataError unless valid (and of ``kind``)."""
    path = Path(path)
    result = ir.read(safejson.read_bounded(path, ir.LIMITS.max_bytes), path.name, catalog)
    if not result.ok:
        raise DataError(result.diagnostics.sorted())
    if kind is not None and not isinstance(result.ir, kind):
        raise DataError([Diagnostic("error", "ir-field", path.name, "/kind",
                                    f"expected a {kind.__name__[:-2].lower()} IR")])
    return result


def _catalog(args):
    if getattr(args, "catalog", None):
        return _read_ir(args.catalog, kind=ir.CatalogIR).ir
    return b.load_catalog(args.manifest)


def _fixture_ir(args, font_id, catalog):
    try:
        return b.font_ir(args.font_manifest, font_id, catalog)
    except KeyError:
        raise UsageError(f"unknown font id {font_id!r}") from None


def cmd_ir_font(args):
    if (args.font_id is None) == (args.file is None):
        raise UsageError("give a FONT_ID or --file, not both")
    catalog = _catalog(args)
    font = _fixture_ir(args, args.font_id, catalog) if args.font_id else b.font_ir_from_file(args.file, catalog)
    data = ir.serialize_checked(font, catalog)
    b.write_atomic(args.out, data)
    _print(font.diagnostics, args.verbose)
    _written(args.out, data, len(font.diagnostics))
    return 0


def cmd_ir_check(args):
    path = Path(args.file)
    catalog = _catalog(args)
    try:
        result = _read_ir(path, catalog)
    except DataError as exc:
        _print(exc.diagnostics, True)
        print(f"{path.name}: INVALID ({sum(d.severity == 'error' for d in exc.diagnostics)} errors)")
        return 1
    _print(result.diagnostics.sorted(), args.verbose)
    x = result.ir
    what = (f"catalog SMuFL {x.smufl_version}, {len(x.registry.glyphs)} glyphs" if isinstance(x, ir.CatalogIR)
            else f"font {x.metadata.font_name} {x.metadata.font_version}")
    migrated = f", migrated from {result.migrated_from[0]} {result.migrated_from[1]}" \
        if result.migrated_from and result.migrated_from[0] != ir.FORMAT else ""
    print(f"{path.name}: OK, {what}, {len(x.diagnostics)} recorded warnings{migrated}")
    return 0


def cmd_ir_schema(args):
    data = ir.dumps(ir.schema_document())
    if args.out:
        b.write_atomic(args.out, data)
    else:
        sys.stdout.write(data.decode("ascii"))
    return 0


def _info(info):
    if info is None:
        return None
    out = {"name": info.name, "kind": info.kind, "codepoint": info.codepoint_text}
    if info.alternate_codepoint is not None:
        out["alternateCodepoint"] = cp.format_(info.alternate_codepoint)
    for key, value in (("description", info.description), ("range", info.range)):
        if value is not None:
            out[key] = value
    out["classes"] = list(info.classes)
    return out


def cmd_query(args):
    catalog = q.Catalog(_catalog(args))
    font = None
    if (args.term is None) == (args.cls is None):
        raise UsageError("give a TERM or --class, not both")
    if args.font:
        font = q.Font(catalog, _fixture_ir(args, args.font, catalog.ir))
    elif args.font_ir:
        font = q.Font(catalog, _read_ir(args.font_ir, catalog.ir, ir.FontIR).ir)
    target = font or catalog
    if args.cls is not None:
        out = {"class": args.cls, "members": list(target.members(args.cls))}
    elif args.term.startswith("U+"):
        try:
            value = q.codepoint(args.term)
        except ValueError as exc:
            raise UsageError(str(exc)) from None
        out = {"codepoint": args.term, "glyph": _info(target.by_codepoint(value)),
               "alternateOf": [_info(i) for i in catalog.by_alternate(value)]}
    else:
        info = target.glyph(args.term)
        out = {"name": args.term, "glyph": _info(info)}
        if font is not None and info is not None:
            bbox = font.bbox(args.term)
            out["bbox"] = None if bbox is None else {"bBoxSW": list(bbox.sw), "bBoxNE": list(bbox.ne)}
            out["anchors"] = {k: list(v) for k, v in sorted(font.anchors(args.term).items())}
            out["advanceWidth"] = font.advance_width(args.term)
    print(json.dumps(out, ensure_ascii=True, sort_keys=True, indent=1))
    found = out.get("members") or out.get("glyph") or out.get("alternateOf")
    return 0 if found else 1


def _registry(args):
    registry, diags, _ = b.load_registry(args.manifest)
    if diags.errors:
        raise DataError(diags.sorted())
    return registry


def _report(result, verbose):
    _print(result.diagnostics.sorted(), verbose)
    counts = collections.Counter((d.severity, d.code) for d in result.diagnostics)
    summary = ", ".join(f"{s[0]}:{c}={n}" for (s, c), n in sorted(counts.items()))
    m = result.metadata
    if m is None:
        print(f"unusable: {summary}")
    else:
        print(f"{m.font_name} {m.font_version}: {'OK' if result.ok else 'ERRORS'}; "
              f"bboxes={len(m.bboxes)} anchors={len(m.anchors)} advances={len(m.advance_widths)} "
              f"alternates={len(m.alternates)} ligatures={len(m.ligatures)} sets={len(m.sets)} "
              f"optional={len(m.glyphs.optional)} implicit={len(m.glyphs.implicit)}; {summary}")
    return 0 if result.ok else 1


def cmd_font(args):
    registry = _registry(args)
    try:
        result = b.load_font_metadata(args.font_manifest, args.font_id, registry)
    except KeyError:
        raise UsageError(f"unknown font id {args.font_id!r}") from None
    return _report(result, args.verbose)


def cmd_metadata(args):
    return _report(md.parse_file(args.file, _registry(args)), args.verbose)


def _mapping_and_font(args):
    if (args.font is None) == (args.metadata is None):
        raise UsageError("give --font or --metadata, not both")
    catalog = b.load_catalog(args.manifest)
    mapping = mp.load(args.mapping, catalog.registry)
    snapshot = None
    if args.font is not None:
        font = _fixture_ir(args, args.font, catalog)
        if args.otf is None:
            snapshot = fv.load_cmaps().get(args.font)
    else:
        font = b.font_ir_from_file(args.metadata, catalog)
    return mapping, catalog.registry, fv.view(font, args.otf, snapshot, args.allow_version_mismatch)


def cmd_resolve(args):
    mapping, registry, font = _mapping_and_font(args)
    try:
        policy = rs.Policy(args.policy, args.allow_substitutes)
        context = mp.context_from_text(args.context, mapping.facets)
    except (mp.ContextError, ValueError) as exc:
        raise UsageError(str(exc)) from None
    resolver = rs.Resolver(mapping, registry, font, policy)
    out = resolver.resolve(args.element, context)
    _print([n.diagnostic for n in resolver.notices], True)
    document = out.as_dict()
    if out.uses_smufl:
        document["codepoints"] = {g: rs.codepoint_text(registry, g) for g in out.glyphs}
    print(json.dumps(document, ensure_ascii=True, sort_keys=True, indent=1))
    return 1 if resolver.errors else 0


def cmd_coverage(args):
    document = cov.report(*_mapping_and_font(args))
    for path, data in ((args.out, cov.dumps(document)),
                       (args.markdown, cov.markdown(document).encode("utf-8"))):
        if path:
            b.write_atomic(path, data)
            _written(path, data, 0)
    for version, block in document["coverage"].items():
        counts = ", ".join(f"{c}={n}" for c, n in block["classes"].items())
        print(f"{document['font']['name']} {document['font']['version']}, LilyPond {version}: "
              f"{block['numerator']}/{block['denominator']} ({cov.percent(block)}); {counts}")
    return 0


def cmd_catalog(args):
    if (args.font is None) == (args.metadata is None):
        raise UsageError("give --font or --metadata, not both")
    catalog = b.load_catalog(args.manifest)
    mapping = mp.load(args.mapping, catalog.registry)
    if args.font is not None:
        font_ir = _fixture_ir(args, args.font, catalog)
        snapshot = fv.load_cmaps().get(args.font) if args.otf is None else None
    else:
        font_ir, snapshot = b.font_ir_from_file(args.metadata, catalog), None
    view = fv.view(font_ir, args.otf, snapshot, args.allow_version_mismatch)
    document = cat.report(mapping, catalog.registry, font_ir, view)
    for path, data in ((args.out, cat.dumps(document)),
                       (args.markdown, cat.markdown(document).encode("utf-8"))):
        if path:
            b.write_atomic(path, data)
            _written(path, data, 0)
    counts = document["counts"]
    print(f"{view.name} {view.version}: " + ", ".join(
        f"{kind} {counts[kind]['profile'] + counts[kind]['variants']} printable, {counts[kind]['none']} not"
        for kind in ("standard", "own")) + f"; {counts['mapped']} mapped")
    return 0


def _index(args):
    locations = [fd.Location(Path(d)) for d in args.font_dir]
    if args.system:
        locations += fd.platform_locations()
    return fd.scan(locations) if locations else None


def _json(document):
    print(json.dumps(document, ensure_ascii=True, sort_keys=True, indent=1))


def cmd_fonts(args):
    index = _index(args)
    if index is None:
        raise UsageError("give --font-dir or --system")
    _print(index.diagnostics, args.verbose)
    _json({"fonts": [{"path": str(e.path), "tier": e.tier, "refused": e.refusal,
                      "faces": [{"family": f.family, "style": f.style, "fullName": f.full_name,
                                 "postScriptName": f.postscript_name, "version": f.version}
                                for f in e.faces]} for e in index.fonts],
           "metadata": [{"path": str(m.path), "tier": m.tier, "fontName": m.font_name,
                         "fontVersion": m.font_version, "sha256": m.sha256} for m in index.metadata],
           "unreadable": len(index.diagnostics)})
    return 0


def cmd_locate(args):
    if (args.name is None) == (args.file is None):
        raise UsageError("give a NAME or --file, not both")
    if args.file is not None and (args.version or args.sha256):
        raise UsageError("--version and --sha256 select among fonts with one NAME")
    index = _index(args)
    if args.file is not None:
        font = fd.open_font(args.file)
    elif index is None:
        raise UsageError("give --font-dir or --system")
    else:
        _print(index.diagnostics, args.verbose)
        font = index.font(args.name, args.version, args.sha256)
    _print(font.diagnostics, True)
    document = {"font": {"path": str(font.path), "tier": font.tier,
                         "copies": [str(p) for p in font.copies], **font.file.identity()},
                "metadata": None}
    status = 0
    try:
        loaded = fd.load(font, b.load_catalog(args.manifest), index, args.metadata,
                         args.allow_version_mismatch)
    except DataError as exc:                 # the font is identified, but unusable as SMuFL
        _print(exc.diagnostics, True)
        status = 1
    else:
        _print(loaded.diagnostics, True)
        m, source = loaded.metadata.metadata, loaded.metadata.sources["metadata"]
        document["metadata"] = {"path": str(loaded.metadata_path), "fontName": m.font_name,
                                "fontVersion": m.font_version, "versions": loaded.versions,
                                "sha256": source.sha256, "size": source.size}
    _json(document)
    return status


def _glyph_json(glyph):
    return {"advance": glyph.advance, "ink": glyph.ink and list(glyph.ink.edges)}


def cmd_metrics(args):
    if not 1 <= args.staff_size <= 1000 or not -60 <= args.font_size <= 60:
        raise UsageError("--staff-size must be in 1..1000 points, --font-size in -60..60 steps")
    metrics = fm.read(args.file, args.file)
    document = {"font": metrics.file.identity(), "unitsPerEm": metrics.units_per_em,
                "staffSpaceMm": units.staff_space_mm(args.staff_size) * units.magstep(args.font_size),
                "glyphs": {}, "metadata": None}
    catalog, meta = None, None
    if args.metadata is not None or any(not g.startswith("U+") for g in args.glyphs):
        catalog = b.load_catalog(args.manifest)
    if args.metadata is not None:
        meta = b.font_ir_from_file(args.metadata, catalog).metadata
        versions = ff.check_metadata(metrics.file, meta.font_name, meta.font_version, args.metadata,
                                     args.allow_version_mismatch)
        _print(ff.version_warning(metrics.file, meta.font_version, args.metadata, versions), True)
        rows = fm.compare(metrics, meta, catalog.registry)
        off = fm.disagreements(rows, args.metadata)
        _print(off, True)
        document["metadata"] = {"compared": len(rows), "toleranceStaffSpaces": fm.TOLERANCE,
                                "disagreements": len(off), "optical": fm.optical(meta)}
    status = 0
    for term in args.glyphs:
        if term.startswith("U+"):
            try:
                value = q.codepoint(term)
            except ValueError as exc:
                raise UsageError(str(exc)) from None
        else:
            known = catalog.registry.glyph(term) or (meta and meta.glyphs.glyph(term))
            if not known:
                raise UsageError(f"unknown glyph {term!r}")
            value = known.codepoint
        glyph = metrics.codepoint(value)
        if glyph is None:
            status = 1
            document["glyphs"][term] = None
            continue
        document["glyphs"][term] = {
            "codepoint": cp.format_(value), "glyphId": glyph.gid, "fontUnits": _glyph_json(glyph),
            "staffSpaces": _glyph_json(metrics.staff_spaces(glyph)),
            "millimetres": _glyph_json(metrics.millimetres(glyph, args.staff_size, args.font_size))}
    _json(document)
    return status


def cmd_profile(args):
    catalog = b.load_catalog(args.manifest)
    entry = fc.FontCache(catalog).load(args.file, args.metadata, args.allow_version_mismatch)
    _print(entry.diagnostics, True)
    data = pf.generate(entry, catalog)
    b.write_atomic(args.out, data)
    glyphs = sum(1 for line in data.splitlines() if line.startswith(b"  ("))
    print(f"{args.out}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, "
          f"profile format 1.0, {entry.font_ir.metadata.font_name} {entry.font_ir.metadata.font_version}")
    return 0


def cmd_outlines(args):
    catalog = b.load_catalog(args.manifest)
    entry = fc.FontCache(catalog).load(args.file, args.metadata, args.allow_version_mismatch)
    _print(entry.diagnostics, True)
    data = of.generate(entry, catalog)
    b.write_atomic(args.out, data)
    glyphs = sum(1 for line in data.splitlines() if line.startswith(b"  ("))
    print(f"{args.out}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, "
          f"outlines format 1.0, {glyphs} glyphs, {entry.font_ir.metadata.font_name} "
          f"{entry.font_ir.metadata.font_version}")
    return 0


def cmd_outlines_check(args):
    path = Path(args.file)
    schema = of.load_schema()
    data = safejson.read_bounded(path, schema.limits.bytes, path.name)
    problem = of.check(data, schema)
    if problem is not None:
        code, where = problem
        at = f"@{where}" if isinstance(where, int) else f"/{where}" if where else ""
        raise DataError([Diagnostic("error", code, path.name, at, code)])
    datum = {str(x[0]): x[1:] for x in sexpr.read(data, schema.limits)[1:]}
    print(f"{args.file}: valid, format {datum['format'][0]}.{datum['format'][1]}, "
          f"{len(datum['glyphs'])} glyphs, font sha256 {dict((str(k), v) for k, v in datum['font'])['sha256']}")
    return 0


def cmd_mapping(args):
    table = mp.load(args.mapping, b.load_registry(args.manifest)[0])
    data = am.generate(table)
    if args.check:
        same = am.check(args.out, table)
        print(f"{args.out}: " + ("identical" if same else "differs"))
        return 0 if same else 1
    b.write_atomic(args.out, data)
    print(f"{args.out}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, "
          f"mapping format 1.1, {len(table.elements)} elements")
    return 0


def cmd_engraving(args):
    if args.check:
        same = ae.check(args.out, args.table)
        print(f"{args.out}: " + ("identical" if same else "differs"))
        return 0 if same else 1
    data = ae.generate(args.table)
    b.write_atomic(args.out, data)
    print(f"{args.out}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, engraving format 1.0")
    return 0


def cmd_variants(args):
    catalog = b.load_catalog(args.manifest)
    entry = fc.FontCache(catalog).load(args.file, args.metadata, args.allow_version_mismatch)
    _print(entry.diagnostics, True)
    data = vf.generate(entry, catalog)
    b.write_atomic(args.out, data)
    counts = {str(x[0]): len(x) - 1 for x in sexpr.read(data, vf.load_schema().limits)[1:]}
    print(f"{args.out}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, variants format 1.1, "
          f"{counts['glyphs']} glyphs, {counts['missing']} declared but not in the font file, "
          f"{counts['alternates']} glyphs with alternates, {entry.font_ir.metadata.font_name} "
          f"{entry.font_ir.metadata.font_version}")
    return 0


def cmd_glyphnames(args):
    catalog = b.load_catalog(args.manifest)
    if args.check:
        same = nf.check(args.out, catalog)
        print(f"{args.out}: " + ("identical" if same else "differs"))
        return 0 if same else 1
    data = nf.generate(catalog)
    b.write_atomic(args.out, data)
    print(f"{args.out}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, glyphnames format 1.0, "
          f"{len(catalog.registry.glyphs)} glyphs")
    return 0


def cmd_profile_check(args):
    datum = pf.load(args.file)
    fields = {str(x[0]): x[1:] for x in datum[1:] if isinstance(x, list) and x}
    font = {str(k): v for k, v in fields["font"]}
    print(f"{args.file}: valid, format {fields['format'][0]}.{fields['format'][1]}, "
          f"{len(fields['glyphs'])} glyphs, font {font['family']} {font['version']}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="smufl_core")
    parser.add_argument("--manifest", default=str(b.SPEC_MANIFEST))
    parser.add_argument("--font-manifest", default=str(b.FONT_MANIFEST))
    parser.add_argument("-v", "--verbose", action="store_true", help="print warnings too")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify").set_defaults(func=cmd_verify)
    p = sub.add_parser("build")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_build)
    p = sub.add_parser("font")
    p.add_argument("font_id")
    p.set_defaults(func=cmd_font)
    p = sub.add_parser("metadata")
    p.add_argument("file")
    p.set_defaults(func=cmd_metadata)
    p = sub.add_parser("ir-font")
    p.add_argument("font_id", nargs="?")
    p.add_argument("--file")
    p.add_argument("--catalog", help="catalog IR to bind to (default: build from pinned data)")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_ir_font)
    p = sub.add_parser("ir-check")
    p.add_argument("file")
    p.add_argument("--catalog")
    p.set_defaults(func=cmd_ir_check)
    p = sub.add_parser("ir-schema")
    p.add_argument("--out")
    p.set_defaults(func=cmd_ir_schema)
    p = sub.add_parser("query")
    p.add_argument("term", nargs="?")
    p.add_argument("--class", dest="cls")
    p.add_argument("--font")
    p.add_argument("--font-ir")
    p.add_argument("--catalog")
    p.set_defaults(func=cmd_query)
    for name, func in (("resolve", cmd_resolve), ("coverage", cmd_coverage), ("catalog", cmd_catalog)):
        p = sub.add_parser(name)
        p.add_argument("--font", help="id of a versioned fixture")
        p.add_argument("--metadata", help="metadata file of any SMuFL font")
        p.add_argument("--otf", help="font file whose cmap decides which glyphs exist")
        p.add_argument("--allow-version-mismatch", action="store_true",
                       help="accept metadata of another version than the font file")
        p.add_argument("--mapping", default=str(b.DATA / "mapping" / "lilypond-smufl.json"))
        p.set_defaults(func=func)
        if name == "resolve":
            p.add_argument("--policy", choices=rs.POLICIES, default="fallback")
            p.add_argument("--allow-substitutes", action="store_true")
            p.add_argument("element")
            p.add_argument("context", nargs="*")
        else:
            p.add_argument("--out", help="JSON report" if name == "coverage" else "JSON catalogue")
            p.add_argument("--markdown", help="readable report")
    for name, func in (("fonts", cmd_fonts), ("locate", cmd_locate)):
        p = sub.add_parser(name)
        p.add_argument("--font-dir", action="append", default=[], help="directory to search (repeatable)")
        p.add_argument("--system", action="store_true", help="also the standard directories of the platform")
        p.set_defaults(func=func)
        if name == "locate":
            p.add_argument("name", nargs="?")
            p.add_argument("--file", help="font file, instead of a name")
            p.add_argument("--version", help="which version, among fonts with one name")
            p.add_argument("--sha256", help="which file, among fonts with one name")
            p.add_argument("--metadata", help="metadata file, instead of searching for it")
            p.add_argument("--allow-version-mismatch", action="store_true")
    p = sub.add_parser("profile", help="write the profile of a font file and its metadata (GATE-04)")
    p.add_argument("file", help="font file")
    p.add_argument("--metadata", required=True, help="SMuFL metadata of that font")
    p.add_argument("--allow-version-mismatch", action="store_true")
    p.add_argument("-o", "--out", required=True, help="profile to write")
    p.set_defaults(func=cmd_profile)
    p = sub.add_parser("mapping", help="write the mapping read by the LilyPond adapter (05.01)")
    p.add_argument("--mapping", default=str(b.DATA / "mapping" / "lilypond-smufl.json"))
    p.add_argument("--check", action="store_true", help="compare the bytes instead of writing")
    p.add_argument("-o", "--out", default=str(am.OUTPUT))
    p.set_defaults(func=cmd_mapping)
    p = sub.add_parser("engraving", help="write the engraving defaults applied by the LilyPond adapter (07.02)")
    p.add_argument("--table", default=str(ae.TABLE))
    p.add_argument("--check", action="store_true", help="compare the bytes instead of writing")
    p.add_argument("-o", "--out", default=str(ae.OUTPUT))
    p.set_defaults(func=cmd_engraving)
    p = sub.add_parser("profile-check", help="validate a profile as LilyPond will (GATE-04)")
    p.add_argument("file")
    p.set_defaults(func=cmd_profile_check)
    p = sub.add_parser("outlines", help="write the glyph outlines of a font file, for the svg backend (SVG.02)")
    p.add_argument("file", help="font file")
    p.add_argument("--metadata", required=True, help="SMuFL metadata of that font")
    p.add_argument("--allow-version-mismatch", action="store_true")
    p.add_argument("-o", "--out", required=True, help="outline file to write, next to the profile")
    p.set_defaults(func=cmd_outlines)
    p = sub.add_parser("outlines-check", help="validate an outline file (SVG.02)")
    p.add_argument("file")
    p.set_defaults(func=cmd_outlines_check)
    p = sub.add_parser("variants", help="write the font's own glyphs and alternates for the adapter (08.01)")
    p.add_argument("file", help="font file")
    p.add_argument("--metadata", required=True, help="SMuFL metadata of that font")
    p.add_argument("--allow-version-mismatch", action="store_true")
    p.add_argument("-o", "--out", required=True, help="variants file to write, next to the profile")
    p.set_defaults(func=cmd_variants)
    p = sub.add_parser("glyphnames", help="write the standard names read by the LilyPond adapter (08.01)")
    p.add_argument("--check", action="store_true", help="compare the bytes instead of writing")
    p.add_argument("-o", "--out", default=str(nf.OUTPUT))
    p.set_defaults(func=cmd_glyphnames)
    p = sub.add_parser("metrics")
    p.add_argument("file", help="font file")
    p.add_argument("glyphs", nargs="*", metavar="GLYPH")
    p.add_argument("--metadata", help="metadata file to compare with the font")
    p.add_argument("--allow-version-mismatch", action="store_true")
    p.add_argument("--staff-size", type=float, default=20.0, help="LilyPond staff size in points (20)")
    p.add_argument("--font-size", type=float, default=0.0, help="relative font-size, 6 steps double it (0)")
    p.set_defaults(func=cmd_metrics)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):   # e.g. a Windows console in cp1252
            stream.reconfigure(errors="backslashreplace")
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except UsageError as exc:
        print(f"usage error: {exc}", file=sys.stderr)
        return 2
    except DataError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
