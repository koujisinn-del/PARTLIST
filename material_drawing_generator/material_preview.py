"""Small UI previews rendered from the same editable blocks used by CAD.

Only this dialog thumbnail is rasterized.  The symbol factory and all exported
CAD text, circles and lines remain unchanged.
"""
from __future__ import annotations

from functools import lru_cache
from io import BytesIO
import math

import ezdxf
from ezdxf import bbox
from ezdxf.addons import text2path
from ezdxf.fonts import fonts
from ezdxf.npshapes import NumpyPath2d, to_matplotlib_path
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Arc, Circle, PathPatch

from .material_drawing import SymbolFactory
from .materials import SymbolRule


@lru_cache(maxsize=4)
def _factory(font_filename: str) -> SymbolFactory:
    return SymbolFactory(font_filename)


def symbol_preview_png(
    rule: SymbolRule,
    font_filename: str,
    height_px: int = 32,
    max_width_px: int = 160,
) -> bytes:
    """Return a black-on-white PNG, preserving CAD symbol proportions.

    Standard circle and square symbols share one drawing-unit-to-pixel scale.
    Larger custom symbols are reduced only when needed to fit the thumbnail.
    Cache by appearance instead of material name, so equal symbols share one
    rendering even when they belong to different materials or dialog openings.
    Unmarked materials return a blank image; the UI should display its own
    localized "none" text instead.
    """
    if not isinstance(rule, SymbolRule):
        raise TypeError("rule must be a SymbolRule")
    if not isinstance(font_filename, str) or not font_filename.strip():
        raise ValueError("font_filename must be a nonempty string")
    for name, value in (("height_px", height_px), ("max_width_px", max_width_px)):
        if type(value) is not int or not 8 <= value <= 4096:
            raise ValueError(f"{name} must be an integer between 8 and 4096")
    return _render_cached(rule.prefix, rule.inner, rule.shape, rule.geometry, rule.geometry_bounds,
        rule.baseline_text_index, rule.symbol_anchor_x, font_filename, height_px, max_width_px)


@lru_cache(maxsize=256)
def _render_cached(
    prefix: str,
    inner: str,
    shape: str,
    geometry: tuple,
    geometry_bounds: tuple,
    baseline_text_index: int | None,
    symbol_anchor_x: float | None,
    font_filename: str,
    height_px: int,
    max_width_px: int,
) -> bytes:
    rule = SymbolRule("PREVIEW", prefix=prefix, inner=inner, shape=shape,
        geometry=geometry, geometry_bounds=geometry_bounds,
        baseline_text_index=baseline_text_index, symbol_anchor_x=symbol_anchor_x)
    block = None
    if not rule.is_unmarked:
        document = ezdxf.new("R2007")
        document.styles.new("PREVIEW", dxfattribs={"font": font_filename})
        factory = _factory(font_filename)
        block_name = factory.ensure_block(document, rule, "PREVIEW")
        block = document.blocks.get(block_name)
    return _render_block_png(block, height_px, max_width_px)


def symbol_section_preview_png(
    rule: SymbolRule, font_filename: str, height_px: int = 120,
    max_width_px: int = 520, section: str = "H-300X150X6.5X9",
) -> bytes:
    """Render the symbol and section at one shared scale and TEXT height 1.

    Fit the entire scene once: fitting two independent thumbnails would hide
    the very difference in letter sizes that this comparison must show.
    """
    if not isinstance(rule, SymbolRule):
        raise TypeError("rule must be a SymbolRule")
    if not isinstance(font_filename, str) or not font_filename.strip():
        raise ValueError("font_filename must be a nonempty string")
    if not isinstance(section, str) or not section.strip():
        raise ValueError("section must be nonempty text")
    for value in (height_px, max_width_px):
        if type(value) is not int or not 8 <= value <= 4096:
            raise ValueError("preview dimensions must be integers between 8 and 4096")
    document = ezdxf.new("R2007")
    document.styles.new("PREVIEW", dxfattribs={"font": font_filename})
    factory = _factory(font_filename)
    scene = document.blocks.new("COMPARISON")
    width = factory.geometry(rule).width
    baseline_anchored = not rule.geometry or rule.baseline_text_index is not None
    if not rule.is_unmarked:
        name = factory.ensure_block(document, rule, "PREVIEW")
        for entity in document.blocks.get(name):
            copied = entity.copy()
            scene.add_entity(copied)
    section_x = width + (0.4 if not rule.is_unmarked else 0)
    text = scene.add_text(section, dxfattribs={
        "style": "PREVIEW", "height": 1, "insert": (section_x, 0),
    })
    section_baseline_y = 0.0
    text.dxf.insert = (section_x, section_baseline_y)
    if baseline_anchored and not rule.is_unmarked:
        for entity in scene:
            if entity is not text:
                entity.translate(0, section_baseline_y, 0)
    bounds = bbox.extents(scene)
    offset = -bounds.center.y
    for entity in scene:
        entity.translate(0, offset, 0)
    return _render_block_png(scene, height_px, max_width_px)


def _render_block_png(block, height_px: int, max_width_px: int) -> bytes:
    """Draw all supported editable primitives using one world-to-pixel scale."""
    stroke_pt = 0.8
    stroke_radius_px = stroke_pt / 72 * 100 / 2
    padding_px = min(max(3.0, stroke_radius_px + 1.5), height_px / 4, max_width_px / 4)
    scale = (height_px - 2 * padding_px) / 1.7
    width_px = min(8, max_width_px)
    center_x = center_y = 0.0
    if block is not None:
        bounds = bbox.extents(block)
        x0, y0, x1, y1 = bounds.extmin.x, bounds.extmin.y, bounds.extmax.x, bounds.extmax.y
        for entity in block:
            if entity.dxftype() != "TEXT":
                continue
            glyph_path = text2path.make_path_from_entity(entity)
            parts = [NumpyPath2d(part) for part in glyph_path.sub_paths()]
            if not parts:
                continue
            glyph_bounds = to_matplotlib_path(
                parts, detect_holes=False,
            ).get_extents()
            values = (glyph_bounds.x0, glyph_bounds.y0, glyph_bounds.x1, glyph_bounds.y1)
            if not all(math.isfinite(float(value)) for value in values):
                raise ValueError("Material symbol has invalid visible glyph bounds")
            x0, y0 = min(x0, glyph_bounds.x0), min(y0, glyph_bounds.y0)
            x1, y1 = max(x1, glyph_bounds.x1), max(y1, glyph_bounds.y1)
        width, height = x1 - x0, y1 - y0
        if not all(math.isfinite(value) and value > 0 for value in (width, height)):
            raise ValueError("Material symbol has invalid or empty bounds")
        scale = min(
            scale,
            (height_px - 2 * padding_px) / height,
            (max_width_px - 2 * padding_px) / width,
        )
        width_px = min(max_width_px, max(8, math.ceil(width * scale + 2 * padding_px)))
        center_x, center_y = (x0 + x1) / 2, (y0 + y1) / 2

    # Do not use pyplot or switch matplotlib's process-wide backend: rendering
    # this thumbnail must not interfere with the GUI or a parallel PDF export.
    supersample = 4
    dpi = 100 * supersample
    figure = Figure(figsize=(width_px / 100, height_px / 100), dpi=dpi, facecolor="white")
    canvas = FigureCanvasAgg(figure)
    axes = figure.add_axes((0, 0, 1, 1))
    axes.set_axis_off()
    axes.set_aspect("equal", adjustable="box")
    axes.set_xlim(center_x - width_px / (2 * scale), center_x + width_px / (2 * scale))
    axes.set_ylim(center_y - height_px / (2 * scale), center_y + height_px / (2 * scale))

    try:
        if block is not None:
            for entity in block:
                kind = entity.dxftype()
                if kind == "TEXT":
                    text_path = text2path.make_path_from_entity(entity)
                    paths = [NumpyPath2d(part) for part in text_path.sub_paths()]
                    font = fonts.make_font(entity.font_name(), entity.dxf.height)
                    stroke_font = font.font_render_type == fonts.FontRenderType.STROKE
                    path = to_matplotlib_path(paths, detect_holes=not stroke_font)
                    axes.add_patch(PathPatch(
                        path,
                        facecolor="none" if stroke_font else "black",
                        edgecolor="black" if stroke_font else "none",
                        linewidth=stroke_pt if stroke_font else 0,
                    ))
                elif kind == "LINE":
                    start, end = entity.dxf.start, entity.dxf.end
                    axes.plot(
                        (start.x, end.x), (start.y, end.y),
                        color="black", linewidth=stroke_pt, solid_capstyle="butt",
                    )
                elif kind == "CIRCLE":
                    center = entity.dxf.center
                    axes.add_patch(Circle(
                        (center.x, center.y), entity.dxf.radius,
                        facecolor="none", edgecolor="black", linewidth=stroke_pt,
                    ))
                elif kind == "ARC":
                    center = entity.dxf.center
                    diameter = 2 * entity.dxf.radius
                    axes.add_patch(Arc((center.x, center.y), diameter, diameter,
                        theta1=entity.dxf.start_angle, theta2=entity.dxf.end_angle,
                        color="black", linewidth=stroke_pt))
                else:
                    raise ValueError(f"Unsupported material symbol entity: {kind}")
        output = BytesIO()
        canvas.print_png(output)
        from PIL import Image
        output.seek(0)
        image = Image.open(output).convert("RGB")
        return_bytes = BytesIO()
        image.resize((width_px, height_px), Image.Resampling.LANCZOS).save(return_bytes, format="PNG")
        return return_bytes.getvalue()
    finally:
        figure.clear()
