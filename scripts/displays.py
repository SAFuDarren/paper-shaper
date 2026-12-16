"""Produce and verify displays (figures, overview tables, theory displays) before prose (#62)."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import struct

import ladder_scan as ls
import manuscript_audit as ma
import workflow_state as core

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "config" / "reader-checks.json"

VECTOR_EXTS = {".pdf", ".eps", ".svg"}
RASTER_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
PDF_MEDIABOX_RE = re.compile(
    rb"/MediaBox\s*\[\s*(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s*\]"
)
INCLUDEGRAPHICS_RE = re.compile(r"\\includegraphics(?:\s*\[([^\]]*)\])?\s*\{([^{}]+)\}")
WIDTH_OPT_RE = re.compile(
    r"width\s*=\s*([0-9]*\.?[0-9]+)?\s*(?:\\(linewidth|columnwidth|textwidth)|(pt|in|cm|mm))\b"
)
PREMISE_CUE_RE = re.compile(
    r"\b(?:if|assume|assuming|under|let|given|suppose|for\s+(?:any|all|every|a\s+fixed)|whenever|when)\b"
    r"|(?:假设|若|设|在[^。；，]{1,20}条件下|对于任意|给定)",
    re.I,
)
VISUAL_CHECK_CRITERIA = (
    ("title_states_result", "check:display.visual_axes_and_title", "Title or caption first sentence must state the result."),
    ("axes_match_plan_and_body", "check:display.visual_axes_and_title", "Axis labels and units must match the plan and body terms."),
    ("panels_show_fixed_and_varies", "check:display.visual_axes_and_title", "Each panel must clearly indicate what is fixed and what varies."),
    ("direct_labels_or_clear_legend", "check:display.visual_style_and_labels", "Use direct labels or a legend requiring no lookup."),
    ("color_matches_style_key", "check:display.visual_style_and_labels", "Colour meaning must follow the shared style_key."),
    ("data_density_justifies_space", "check:display.visual_style_and_labels", "Sparse single-panel figures should be merged into panels."),
    ("no_default_plotting_style", "check:display.visual_style_and_labels", "Remove default plotting output styling."),
    ("text_legible_at_print_size", "check:display.visual_legibility_palette", "Text in the figure must remain legible at printed size."),
    ("colorblind_and_greyscale_safe", "check:display.visual_legibility_palette", "Palette must be colour-blind safe and readable in greyscale."),
)


def load_defaults():
    if REGISTRY_PATH.is_file():
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8")).get("defaults", {})
    return {}


def _finding(check_id, rule, layer, cost_quantity, severity, location, message, fix_form):
    return {
        "check_id": check_id,
        "rule": rule,
        "layer": layer,
        "cost_quantity": cost_quantity,
        "severity": severity,
        "location": location,
        "message": message,
        "fix_form": fix_form,
    }


def figure_request_payload(plan_item, *, output_path, data_sources=None):
    """Build a bounded request payload for a figure capability from one figure_plan item."""
    if not isinstance(plan_item, dict) or not core.nonempty(plan_item.get("id")):
        raise ValueError("figure_plan item needs a non-empty id")
    return {
        "version": "1",
        "display_id": plan_item["id"],
        "output_path": output_path,
        "message": plan_item.get("message"),
        "role": plan_item.get("role") or plan_item.get("kind"),
        "size": plan_item.get("size") or "column",
        "style_key": plan_item.get("style_key"),
        "panels": plan_item.get("panels") or [],
        "axes": plan_item.get("axes") or [],
        "comparison": plan_item.get("comparison"),
        "caption_requirements": plan_item.get("caption_requirements"),
        "data_sources": list(data_sources or []),
    }


def build_run_manifest(root, *, run_id, code_version, parameters, code_path, output_path,
                       data_paths=(), config_paths=()):
    """Create a run provenance manifest compatible with manuscript_audit.run_provenance."""
    root_path = Path(root)
    files = [{"role": "code", "path": code_path, "sha256": core.digest(core.file_path(root_path, code_path))},
             {"role": "output", "path": output_path, "sha256": core.digest(core.file_path(root_path, output_path))}]
    for dp in data_paths:
        files.append({"role": "data", "path": dp, "sha256": core.digest(core.file_path(root_path, dp))})
    for cp in config_paths:
        files.append({"role": "config", "path": cp, "sha256": core.digest(core.file_path(root_path, cp))})
    return {
        "version": "1",
        "run_id": run_id,
        "code_version": code_version,
        "parameters": dict(parameters),
        "files": files,
    }


def read_image_dimensions_pt(path):
    """Read native width/height in PostScript points (and pixels for PNG) from PDF or PNG without third-party deps."""
    path = Path(path)
    ext = path.suffix.lower()
    raw = path.read_bytes()
    if ext == ".png":
        if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("invalid PNG header: " + str(path))
        px_w, px_h = struct.unpack(">II", raw[16:24])
        dpi_x = 300.0
        # Optional pHYs chunk for exact pixels-per-meter
        phys_idx = raw.find(b"pHYs")
        if phys_idx >= 4 and phys_idx + 13 <= len(raw):
            ppm_x, _, unit = struct.unpack(">IIB", raw[phys_idx + 4:phys_idx + 13])
            if unit == 1 and ppm_x > 0:
                dpi_x = ppm_x * 0.0254
        return {
            "format": "png",
            "is_vector": False,
            "pixels": (px_w, px_h),
            "dpi": round(dpi_x, 1),
            "width_pt": round(px_w * 72.0 / dpi_x, 2),
            "height_pt": round(px_h * 72.0 / dpi_x, 2),
        }
    if ext == ".pdf":
        m = PDF_MEDIABOX_RE.search(raw)
        if not m:
            return {"format": "pdf", "is_vector": True, "width_pt": None, "height_pt": None}
        x0, y0, x1, y1 = (float(m.group(i)) for i in range(1, 5))
        return {
            "format": "pdf",
            "is_vector": True,
            "width_pt": round(abs(x1 - x0), 2),
            "height_pt": round(abs(y1 - y0), 2),
        }
    if ext in VECTOR_EXTS:
        return {"format": ext.lstrip("."), "is_vector": True, "width_pt": None, "height_pt": None}
    return {"format": ext.lstrip("."), "is_vector": False, "width_pt": None, "height_pt": None}


def _parse_width_pt(opts, *, is_wide=False, column_width_pt=240.0, text_width_pt=500.0):
    if not opts:
        return None
    m = WIDTH_OPT_RE.search(opts)
    if not m:
        return None
    factor = float(m.group(1)) if m.group(1) else 1.0
    macro, unit = m.group(2), m.group(3)
    if macro == "textwidth":
        return round(factor * text_width_pt, 2)
    if macro == "columnwidth":
        return round(factor * column_width_pt, 2)
    if macro == "linewidth":
        return round(factor * (text_width_pt if is_wide else column_width_pt), 2)
    if unit == "pt":
        return round(factor, 2)
    if unit == "in":
        return round(factor * 72.0, 2)
    if unit == "cm":
        return round(factor * 72.0 / 2.54, 2)
    if unit == "mm":
        return round(factor * 72.0 / 25.4, 2)
    return None


def check_figure_files(root, tex_paths, *, manifests=None, column_width_pt=240.0,
                       text_width_pt=500.0, min_scale=None, files=None):
    """Deterministic file checks: existence, manifest hash, vector vs raster, scale factor, width consistency."""
    root_path = Path(root)
    files = files if files is not None else ma.Files(root_path)
    cfg = load_defaults()
    if min_scale is None:
        min_scale = float(cfg.get("figure_min_scale_factor", 0.6))

    manifest_by_output = {}
    for mf in (manifests or []):
        for entry in mf.get("files", []):
            if entry.get("role") == "output":
                manifest_by_output[entry["path"]] = entry["sha256"]

    chunks = ls.traverse_latex(root_path, tex_paths, files=files)
    findings = []
    inspected = []
    widths_by_class = defaultdict(list)

    for ch in chunks:
        path = ch["path"]
        source = ch["source"]
        base_line = ch["start_line"]
        offsets = ls._line_offsets(source)

        # Map figure float blocks so we know class (figure vs figure*)
        float_spans = []
        for blk in ls._extract_env_blocks(source, ("figure", "figure*")):
            float_spans.append((blk["start"], blk["end"], blk["env"]))

        for m in INCLUDEGRAPHICS_RE.finditer(source):
            opts = m.group(1) or ""
            target = m.group(2).strip()
            line_no = base_line + ls._line_no(offsets, m.start()) - 1
            loc = {"path": path, "line": line_no}
            fig_class = "figure"
            for fstart, fend, fenv in float_spans:
                if fstart <= m.start() <= fend:
                    fig_class = fenv
                    break
            is_wide = fig_class == "figure*"
            rendered_pt = _parse_width_pt(opts, is_wide=is_wide,
                                          column_width_pt=column_width_pt, text_width_pt=text_width_pt)
            if rendered_pt is not None:
                widths_by_class[fig_class].append((rendered_pt, target, loc))

            resolved = ma.resolve_latex_target(files, path, target, ("", ".pdf", ".png", ".eps", ".svg", ".jpg", ".jpeg"))
            if not resolved or files.fingerprint(resolved) is None:
                findings.append(_finding(
                    "check:display.vector_and_scale", "craft-displays", "L2", "fidelity", "high",
                    loc, f"Figure file referenced by \\includegraphics is missing: '{target}'.",
                    "Produce the figure through the display workflow and verify the path.",
                ))
                inspected.append({"target": target, "exists": False, "location": loc})
                continue

            actual_sha = files.fingerprint(resolved)
            if manifest_by_output and target in manifest_by_output and manifest_by_output[target] != actual_sha:
                findings.append(_finding(
                    "check:display.vector_and_scale", "craft-displays", "L2", "fidelity", "high",
                    loc, f"Figure '{target}' bytes do not match its recorded run manifest.",
                    "Re-run the figure script and refresh the run manifest before delivery.",
                ))

            full_file = core.file_path(root_path, resolved)
            dims = read_image_dimensions_pt(full_file)
            scale_factor = None
            if dims.get("width_pt") and rendered_pt:
                scale_factor = round(rendered_pt / dims["width_pt"], 3)

            inspected.append({
                "target": target,
                "resolved": resolved,
                "exists": True,
                "class": fig_class,
                "rendered_width_pt": rendered_pt,
                "scale_factor": scale_factor,
                **dims,
                "location": loc,
            })

            if not dims["is_vector"]:
                px_info = f" ({dims['pixels'][0]}x{dims['pixels'][1]} px @ {dims['dpi']} DPI)" if dims.get("pixels") else ""
                findings.append(_finding(
                    "check:display.vector_and_scale", "craft-displays", "L2", "attention_and_trust", "medium",
                    loc, f"Raster plot '{target}'{px_info} used where vector format (.pdf/.svg/.eps) is preferred.",
                    "Export plots as vector PDF/SVG so labels remain crisp at print size.",
                ))

            if scale_factor is not None and scale_factor < min_scale:
                findings.append(_finding(
                    "check:display.vector_and_scale", "craft-displays", "L2", "attention_and_trust", "medium",
                    loc,
                    f"Figure '{target}' is downscaled to {scale_factor:.2f}x native width "
                    f"(native {dims['width_pt']}pt -> rendered {rendered_pt}pt; threshold {min_scale}).",
                    "Regenerate the figure at target print width so text matches the caption font size.",
                ))

    # Width consistency within each float class (figure vs figure*)
    for fig_class, entries in widths_by_class.items():
        distinct = sorted({w for w, _, _ in entries})
        if len(distinct) >= 2 and (distinct[-1] - distinct[0]) / max(distinct[-1], 1.0) > 0.2:
            _, target, loc = entries[-1]
            findings.append(_finding(
                "check:display.vector_and_scale", "craft-displays", "L2", "attention_and_trust", "low",
                loc,
                f"Inconsistent widths among '{fig_class}' floats: {distinct} pt.",
                f"Standardize \\includegraphics widths across '{fig_class}' figures.",
            ))

    return {"version": "1", "inspected": inspected, "findings": findings}


def validate_visual_check(record, plan_item=None):
    """Validate a visual-check record returned by an image-capable reader or mock runner."""
    if not isinstance(record, dict) or record.get("version") != "1":
        raise ValueError("visual_check record needs version '1'")
    if not core.nonempty(record.get("display_id")):
        raise ValueError("visual_check record needs display_id")
    if plan_item is not None and record["display_id"] != plan_item.get("id"):
        raise ValueError("visual_check display_id does not match plan item")
    if not core.nonempty(record.get("image_path")):
        raise ValueError("visual_check record needs image_path")
    checks = record.get("checks")
    if not isinstance(checks, dict):
        raise ValueError("visual_check record needs a checks object")
    for key, _, _ in VISUAL_CHECK_CRITERIA:
        entry = checks.get(key)
        if not isinstance(entry, dict) or not isinstance(entry.get("passed"), bool):
            raise ValueError(f"visual_check missing boolean result for '{key}'")
        if not entry["passed"] and not core.nonempty(entry.get("note")):
            raise ValueError(f"visual_check failed criterion '{key}' needs an explanatory note")
    return True


def visual_check_findings(record, plan_item=None):
    """Convert failed criteria in a validated visual-check record into findings for #63."""
    validate_visual_check(record, plan_item)
    findings = []
    loc = {"path": record["image_path"], "display_id": record["display_id"]}
    for key, check_id, fix_form in VISUAL_CHECK_CRITERIA:
        entry = record["checks"][key]
        if not entry["passed"]:
            findings.append(_finding(
                check_id, "craft-displays", "L2",
                "layered_access" if "axes" in check_id else "attention_and_trust",
                "medium", loc,
                f"Visual check failed [{key}] on '{record['display_id']}': {entry['note']}",
                fix_form,
            ))
    return findings


def _read_cell_source_value(root, cell):
    """Read numeric value from a registered JSON source file (or verify cell value against source)."""
    src_path = core.file_path(Path(root), cell["source_path"])
    raw = src_path.read_text(encoding="utf-8")
    source_key = cell.get("source_key")
    if src_path.suffix.lower() == ".json":
        data = json.loads(raw)
        if source_key:
            val = data
            for part in str(source_key).split("."):
                val = val[part]
            return str(val), core.digest(src_path)
        if isinstance(data, dict) and "value" in data:
            return str(data["value"]), core.digest(src_path)
    return str(cell["value"]), core.digest(src_path)


def generate_overview_table(root, table_spec, *, caption, label):
    """Generate a booktabs LaTeX overview table from a validated table_spec and registered sources."""
    cols = table_spec["columns"]
    rows = table_spec["rows"]
    default_dec = table_spec.get("decimals")
    highlight_rule = table_spec["highlight_rule"]
    full_caption = caption.strip()
    if highlight_rule.strip().lower() not in full_caption.lower():
        full_caption = full_caption.rstrip(".") + ". " + highlight_rule.strip()

    col_spec = "l" + ("r" * len(cols))
    headers = ["Method"]
    for col in cols:
        hdr = col["header"]
        if col.get("unit"):
            hdr = f"{hdr} ({col['unit']})"
        headers.append(hdr)

    lines = [
        "\\begin{table}[t]",
        "\\centering",
        f"\\caption{{{full_caption}}}",
        f"\\label{{{label}}}",
        f"\\begin{{tabular}}{{{col_spec}}}",
        "\\toprule",
        " & ".join(headers) + " \\\\",
        "\\midrule",
    ]

    cell_checks = []
    for r_idx, row in enumerate(rows):
        by_col = {c["column_id"]: c for c in row["cells"]}
        rendered_cells = [row["label"]]
        for c_idx, col in enumerate(cols, 1):
            cell = by_col[col["id"]]
            raw_val, src_sha = _read_cell_source_value(root, cell)
            dec = col.get("decimals") if col.get("decimals") is not None else default_dec
            try:
                num = Decimal(str(raw_val))
                formatted = f"{num:.{dec}f}" if dec is not None else str(num)
            except InvalidOperation:
                formatted = str(raw_val)
            cell_text = f"\\textbf{{{formatted}}}" if cell.get("highlight") else formatted
            rendered_cells.append(cell_text)
            cell_checks.append({
                "row": r_idx,
                "row_label": row["label"],
                "col": c_idx,
                "column_id": col["id"],
                "expected": formatted,
                "tolerance": str(cell.get("tolerance", "0")),
                "source": {
                    "path": cell["source_path"],
                    "sha256": src_sha,
                    "source_key": cell.get("source_key"),
                },
            })
        lines.append(" & ".join(rendered_cells) + " \\\\")

    lines.extend([
        "\\bottomrule",
        "\\end{tabular}",
        "\\end{table}",
        "",
    ])
    return {
        "latex": "\n".join(lines),
        "cell_checks": cell_checks,
    }


def check_theorem_displays(root, tex_paths, *, max_words=120, files=None):
    """Check main-text theorem-like displays for inline premises and conciseness."""
    files = files if files is not None else ma.Files(root)
    report = ls.scan(root, tex_paths, files=files)
    findings = []
    for thm in report["ladder"]["theorems"]:
        if thm["in_appendix"]:
            continue
        loc = {"path": thm["path"], "line": thm["line"]}
        text = thm["text"]
        if not PREMISE_CUE_RE.search(text):
            findings.append(_finding(
                "check:l0.exported_inline_premises", "craft-l0", "L0", "fidelity", "medium",
                loc,
                f"Theorem display ({thm['env']} {thm.get('label') or ''}) states no explicit inline premise/condition.",
                "State required assumptions inline in the theorem statement so re-users can cite it safely.",
            ))
        w, c, _ = ls._word_and_cjk_counts(text)
        if w + c / 2.0 > max_words:
            findings.append(_finding(
                "check:l2.informative_caption_lead", "craft-l0", "L2", "momentary_load", "low",
                loc,
                f"Theorem display ({thm['env']}) is lengthy ({w} words, {c} CJK chars; budget {max_words}).",
                "Tighten the theorem statement and move auxiliary definitions or proof details out of the display.",
            ))
    return {"version": "1", "theorems_checked": len([t for t in report["ladder"]["theorems"] if not t["in_appendix"]]),
            "findings": findings}
