from __future__ import annotations

import copy
import errno
import json
import os
import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from .drawing import (
    DrawingMetadata,
    convert_dxf_to_dwg,
    render_cad_pdf,
    render_dxf,
    render_pdf,
    safe_filename,
    _cjk_font_filename,
)
from .excel_marker import apply_submission_highlighting
from .models import WorkbookData
from .template import SiteTemplate
from .xlsx_reader import read_workbook
from .app_logging import get_logger, log_directory
from .text_pdf import TextPdfBook
from .sheet_print import add_drawing_list_page
from .runtime_paths import dwg_tools_available
from .cad_output_scale import DEFAULT_CAD_OUTPUT_SCALE, scale_document, validate_cad_output_scale
from .table_layout_policy import DEFAULT_ROW_HEIGHT, DEFAULT_TEXT_HEIGHT, validate_auto_text_shrink_steps


logger = get_logger()


def _path_key(path: str | Path) -> str:
    return str(Path(path).resolve()).casefold()


def _preflight_output_targets(
    excel_path: str | Path,
    output_directory: str | Path,
    template: SiteTemplate,
    requested: set[str],
    workbook: WorkbookData,
    write_report: bool = False,
) -> list[Path]:
    """Reject colliding CAD names and destinations that would replace inputs."""
    output_root = Path(output_directory).resolve()
    cad_requested = bool({"dxf", "dwg"}.intersection(requested))
    destinations = [output_root / "生成报告.json"] if write_report else []
    if "pdf" in requested:
        destinations.append(output_root / f"{safe_filename(Path(excel_path).stem)}_图纸.pdf")
    names: dict[str, str] = {}
    if cad_requested:
        for sheet in workbook.sheets:
            base_name = safe_filename(sheet.name)
            if "dxf" in requested:
                destinations.append(output_root / f"{base_name}.dxf")
            if "dwg" in requested:
                destinations.append(output_root / f"{base_name}.dwg")
            key = base_name.casefold()
            previous = names.get(key)
            if previous is not None:
                raise ValueError(
                    f"工作表名称“{previous}”和“{sheet.name}”会生成同名 CAD 文件“{base_name}”；"
                    "请先修改工作表名称，未创建输出或修改 Excel。"
                )
            names[key] = sheet.name

    excel_key = _path_key(excel_path)
    frame_path = template.frame_dwg_path
    frame_key = _path_key(frame_path) if cad_requested and frame_path is not None else None
    for target in destinations:
        target_key = _path_key(target)
        if target_key == excel_key:
            raise ValueError(
                f"输出目标“{target}”与输入 Excel“{Path(excel_path).resolve()}”相同；"
                "为保护原文件，未创建输出或修改 Excel。"
            )
        if frame_key is not None and target_key == frame_key:
            raise ValueError(
                f"CAD 输出目标“{target}”与输入图框“{frame_path}”相同；"
                "为保护原图框，未创建输出或修改 Excel。"
            )
    return destinations


class OutputOverwriteRequired(ValueError):
    def __init__(self, paths: list[Path]):
        self.paths = paths
        super().__init__("输出文件已存在，需要确认覆盖：\n" + "\n".join(path.name for path in paths))


def existing_output_files(excel_path, output_directory, template, formats, workbook, *, write_report=False) -> list[Path]:
    """List the exact batch targets before the GUI asks for overwrite consent."""
    targets = _preflight_output_targets(excel_path, output_directory, template, set(formats), workbook, write_report)
    return [path for path in targets if path.exists()]


def _check_output_approval(targets, approved_paths) -> None:
    approved = {_path_key(path) for path in approved_paths}
    blocked = []
    for target in targets:
        if target.exists():
            if not target.is_file():
                raise ValueError(f"输出目标不是文件：{target}")
            if _path_key(target) not in approved:
                blocked.append(target)
    if blocked:
        raise OutputOverwriteRequired(blocked)


def _sheet_metadata(sheet, workbook, version, drawing_date, revision_dates):
    record = workbook.drawing_list.record_for_sheet(sheet.name) if workbook.drawing_list is not None else None
    if workbook.drawing_list is not None and record is None:
        raise ValueError(f"图纸列表中找不到与工作表“{sheet.name}”对应的图纸名称。")
    resolved_date = record.earliest_date if record and record.version_dates else drawing_date or date.today().isoformat()
    return DrawingMetadata(
        drawing_number=record.drawing_number if record else "",
        version=record.latest_version if record and record.latest_version else version,
        drawing_date=resolved_date,
        revision_dates=record.revision_dates if record and record.revision_dates else revision_dates or [resolved_date],
    )


@dataclass(slots=True)
class SheetSummary:
    name: str
    rows: int
    groups: int
    categories: dict[str, int]
    group_sizes: list[int]


@dataclass(slots=True)
class GeneratedSheet:
    name: str
    input_rows: int
    output_rows: int
    drawing_number: str = ""
    version: str = ""
    drawing_date: str = ""
    files: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    pdf_page: int | None = None
    table_layout: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class GenerationResult:
    source_excel: str
    template: str
    sheets: list[GeneratedSheet]
    report_path: str
    skipped_sheets: list[str]
    pdf_path: str = ""


def summarize(workbook: WorkbookData) -> list[SheetSummary]:
    summaries: list[SheetSummary] = []
    for sheet in workbook.sheets:
        categories: dict[str, int] = {}
        for row in sheet.source_rows:
            categories[row.category] = categories.get(row.category, 0) + 1
        summaries.append(
            SheetSummary(
                name=sheet.name,
                rows=sheet.source_row_count,
                groups=len(sheet.groups),
                categories=categories,
                group_sizes=[len(group.rows) for group in sheet.groups],
            )
        )
    return summaries


def preview_excel(
    excel_path: str | Path,
    template: SiteTemplate,
    descending: bool = False,
) -> tuple[WorkbookData, list[SheetSummary]]:
    logger.info("读取 Excel：%s", Path(excel_path).resolve())
    workbook = read_workbook(excel_path, template, descending=descending)
    logger.info("Excel 读取完成：%d 张部材表图纸", len(workbook.sheets))
    return workbook, summarize(workbook)


def generate_drawings(
    excel_path: str | Path,
    output_directory: str | Path,
    template: SiteTemplate,
    formats: set[str],
    version: str = "",
    drawing_date: str | None = None,
    revision_dates: list[str] | None = None,
    descending: bool = False,
    cad_output_scale: int | None = None,
    auto_text_shrink_steps: int | None = None,
    overwrite_paths: set[str | Path] | None = None,
    write_report: bool = False,
) -> GenerationResult:
    configured_cad_scale = template.data.get("cad_output_scale", DEFAULT_CAD_OUTPUT_SCALE)
    selected_cad_scale = validate_cad_output_scale(
        configured_cad_scale if cad_output_scale is None else cad_output_scale
    )
    configured_shrink_steps = template.data.get("dynamic_table_layout", {}).get("auto_text_shrink_steps", 0)
    selected_shrink_steps = validate_auto_text_shrink_steps(
        configured_shrink_steps if auto_text_shrink_steps is None else auto_text_shrink_steps
    )
    template = SiteTemplate(template.path, copy.deepcopy(template.data))
    template.data.setdefault("material_symbols", {})["enabled"] = True
    template.data.setdefault("dynamic_table_layout", {})["auto_text_shrink_steps"] = selected_shrink_steps
    logger.info(
        "开始生成图纸：Excel=%s，模板=%s，格式=%s",
        Path(excel_path).resolve(),
        template.name,
        ",".join(sorted(formats)),
    )
    requested = {fmt.lower() for fmt in formats}
    invalid = requested - {"pdf", "dxf", "dwg"}
    if invalid:
        raise ValueError(f"不支持的输出格式：{', '.join(sorted(invalid))}")
    if not requested:
        raise ValueError("请至少选择一种输出格式。")
    if "dwg" in requested and not dwg_tools_available():
        raise ValueError("当前程序目录缺少 DWG 转换组件，请补齐组件后生成 DWG；PDF/DXF 可独立使用。尚未开始生成或修改 Excel。")
    workbook = read_workbook(excel_path, template, descending=descending)
    output_root = Path(output_directory).resolve()
    targets = _preflight_output_targets(excel_path, output_root, template, requested, workbook, write_report)
    approved_paths = set(overwrite_paths or ())
    _check_output_approval(targets, approved_paths)
    for sheet in workbook.sheets:
        _sheet_metadata(sheet, workbook, version, drawing_date, revision_dates)
    material_plans = None
    from .drawing import _prepare_tables
    if template.material_symbols_enabled:
        from .material_drawing import prepare_material_job
        _library, material_plans = prepare_material_job(workbook, _cjk_font_filename())
    # Validate every sheet's fixed-grid layout before the Excel marker is
    # applied or output files are staged, whether symbols are enabled or not.
    table_layout_results = {}
    for sheet in workbook.sheets:
        plan = material_plans[sheet.name] if material_plans is not None else None
        prepared = _prepare_tables(sheet, template, plan)
        if prepared:
            table_layout_results[sheet.name] = {
                "requested_max_steps": selected_shrink_steps,
                "actual_steps": prepared[0][0]["text_shrink_steps"],
                "requested_text_height": prepared[0][0]["requested_text_height"],
                "actual_text_height": prepared[0][0]["actual_text_height"],
                "actual_row_height": prepared[0][0]["actual_row_height"],
                "factor": prepared[0][0]["text_shrink_factor"],
            }
        else:
            layout = template.data.get("dynamic_table_layout", {})
            table_layout_results[sheet.name] = {
                "requested_max_steps": selected_shrink_steps,
                "actual_steps": 0,
                "requested_text_height": float(layout.get("fixed_text_height", DEFAULT_TEXT_HEIGHT)),
                "actual_text_height": float(layout.get("fixed_text_height", DEFAULT_TEXT_HEIGHT)),
                "actual_row_height": float(layout.get("fixed_row_height", DEFAULT_ROW_HEIGHT)),
                "factor": 1.0,
            }
    output_root.mkdir(parents=True, exist_ok=True)
    highlight_result = apply_submission_highlighting(excel_path, workbook.drawing_list)
    logger.info("Excel 标红：%s", highlight_result.message)
    with tempfile.TemporaryDirectory(prefix="partlist_drawing_job_") as staging:
        return _generate_files(
            excel_path, output_root, template, requested, workbook, highlight_result,
            version, drawing_date, revision_dates, Path(staging), material_plans,
            selected_cad_scale, table_layout_results, approved_paths, write_report,
        )


def _generate_files(excel_path, output_root, template, requested, workbook, highlight_result,
                    version, drawing_date, revision_dates, staging, material_plans=None,
                    cad_output_scale=DEFAULT_CAD_OUTPUT_SCALE, table_layout_results=None,
                    approved_paths=(), write_report=False) -> GenerationResult:
    table_layout_results = table_layout_results or {}
    material_reports = {}
    pending_publication = []
    combined_path = output_root / f"{safe_filename(Path(excel_path).stem)}_图纸.pdf"
    book = None
    if "pdf" in requested:
        book = TextPdfBook(staging / "combined.pdf", float(template.paper["width"]), float(template.paper["height"]))
        if workbook.drawing_list is not None:
            add_drawing_list_page(
                book, Path(excel_path), workbook.drawing_list.sheet_name, _cjk_font_filename(),
                [column for _, column in workbook.drawing_list.version_columns],
                min((record.source_row for record in workbook.drawing_list.records), default=1),
            )
    generated: list[GeneratedSheet] = []
    for sheet in workbook.sheets:
        metadata = _sheet_metadata(sheet, workbook, version, drawing_date, revision_dates)
        base_name = safe_filename(sheet.name)
        sheet_result = GeneratedSheet(
            name=sheet.name,
            input_rows=sheet.source_row_count,
            output_rows=0,
            drawing_number=metadata.drawing_number,
            version=metadata.version,
            drawing_date=metadata.drawing_date,
            warnings=list(sheet.warnings),
            table_layout=copy.deepcopy(table_layout_results.get(sheet.name, {})),
        )
        actual_shrink_steps = int(sheet_result.table_layout.get("actual_steps", 0))
        if actual_shrink_steps:
            factor = float(sheet_result.table_layout.get("factor", 1.0))
            percentage = round(factor * 100)
            sheet_result.warnings.append(
                f"整表字号与行高统一缩小至原设置的 {percentage}%（第 {actual_shrink_steps} 档）。 / "
                f"表全体の文字と行高を元設定の {percentage}% に縮小しました（第 {actual_shrink_steps} 段階）。"
            )
        if highlight_result.message and not highlight_result.applied:
            sheet_result.warnings.append(highlight_result.message)
        paper_dxf = staging / f"{len(generated) + 1:04d}_{base_name}.paper.dxf"
        destination_dxf = output_root / f"{base_name}.dxf"
        plan = material_plans[sheet.name] if material_plans is not None else None
        cad_rows = render_dxf(paper_dxf, sheet, template, metadata, plan)
        from .drawing import _load_ezdxf
        paper_doc = _load_ezdxf().readfile(paper_dxf)
        paper_material_report = None
        if plan is not None:
            from .material_drawing import verify_material_cells
            paper_material_report = verify_material_cells(paper_doc, plan)
        if sheet_result.output_rows and cad_rows != sheet_result.output_rows:
            raise ValueError(f"工作表“{sheet.name}”PDF 与 CAD 输出行数不一致。")
        sheet_result.output_rows = cad_rows
        if book is not None:
            from .drawing import _safe_drawing_text
            expected_sections = [
                _safe_drawing_text(row.section)
                for row in sheet.source_rows if _safe_drawing_text(row.section)
            ]
            book.add_cad_page(
                paper_doc, sheet.name,
                expected_sections=expected_sections,
            )
            sheet_result.files["pdf"] = str(combined_path)
            sheet_result.pdf_page = len(book.page_names)

        if {"dxf", "dwg"}.intersection(requested):
            scaled_doc = scale_document(
                paper_doc, cad_output_scale,
                float(template.paper["width"]), float(template.paper["height"]),
            )
            scaled_dxf = staging / f"{len(generated) + 1:04d}_{base_name}.cad.dxf"
            scaled_doc.saveas(scaled_dxf)
            if plan is not None:
                from .material_drawing import SheetMaterials, verify_material_cells
                scaled_cells = []
                for cell in plan.cells:
                    scaled_cell = dict(cell)
                    scaled_cell["box"] = [float(value) * cad_output_scale for value in cell["box"]]
                    scaled_cells.append(scaled_cell)
                scaled_plan = SheetMaterials(
                    plan.name, plan.bindings, plan.library_hash, plan.factory, scaled_cells
                )
                scaled_report = verify_material_cells(scaled_doc, scaled_plan)
                material_reports[sheet.name] = {
                    **scaled_report,
                    "cad_output_scale": cad_output_scale,
                    "coordinate_space": "final CAD modelspace millimetres; A3 paper coordinates multiplied by cad_output_scale",
                    "paper_check": {
                        "verified_rows": paper_material_report["verified_rows"],
                        "coordinate_space": "A3 page millimetres before CAD scaling",
                    },
                }
            if "dxf" in requested:
                pending_publication.append((scaled_dxf, destination_dxf))
                sheet_result.files["dxf"] = str(destination_dxf)
            if "dwg" in requested:
                destination_dwg = output_root / f"{base_name}.dwg"
                staged_dwg = staging / f"{len(generated) + 1:04d}_{base_name}.cad.dwg"
                converter_messages = convert_dxf_to_dwg(
                    scaled_dxf, staged_dwg, diagnostics_directory=log_directory() / "DWG_diagnostics",
                )
                pending_publication.append((staged_dwg, destination_dwg))
                sheet_result.files["dwg"] = str(destination_dwg)
                if converter_messages:
                    sheet_result.warnings.append(
                        "DWG 转换器返回了兼容性提示；请查看转换日志。"
                    )
        elif paper_material_report is not None:
            material_reports[sheet.name] = {
                **paper_material_report,
                "cad_output_scale": cad_output_scale,
                "coordinate_space": "A3 page millimetres; no CAD modelspace output requested",
                "paper_check": {
                    "verified_rows": paper_material_report["verified_rows"],
                    "coordinate_space": "A3 page millimetres",
                },
            }
        if sheet_result.output_rows != sheet_result.input_rows:
            raise ValueError(
                f"工作表“{sheet.name}”最终对账失败：读取 {sheet_result.input_rows} 行，"
                f"输出 {sheet_result.output_rows} 行。"
            )
        generated.append(sheet_result)
        logger.info(
            "图纸完成：%s，读取=%d，绘制=%d，输出=%s",
            sheet.name,
            sheet_result.input_rows,
            sheet_result.output_rows,
            ",".join(sorted(sheet_result.files)),
        )
    report_path = output_root / "生成报告.json" if write_report else None
    if book is not None:
        book.save()
        pending_publication.append((book.path, combined_path))
    report_payload = {
        "source_excel": str(Path(excel_path).resolve()),
        "template": template.name,
        "version_source": "图纸列表" if workbook.drawing_list is not None else "软件输入",
        "excel_highlighting": asdict(highlight_result),
        "skipped_hidden_sheets": workbook.skipped_sheets,
        "sheets": [asdict(item) for item in generated],
        "pdf_path": str(combined_path) if book is not None else "",
        "pdf_pages": book.page_names if book is not None else [],
        "material_symbols": material_reports,
        "cad_output_scale": cad_output_scale,
        "table_layout_policy": {
            "requested_max_steps": int(template.data.get("dynamic_table_layout", {}).get("auto_text_shrink_steps", 0)),
            "sheets": table_layout_results,
        },
    } if write_report else None
    if write_report:
        staged_report = staging / "report.json"
        staged_report.write_text(
            json.dumps(report_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        pending_publication.append((staged_report, report_path))
    # Recheck the complete batch: files may have appeared since confirmation.
    _check_output_approval([destination for _, destination in pending_publication], approved_paths)
    # Publish directly on the same volume. For a network share or other drive,
    # stage a sibling copy so readers never see a partially written drawing.
    for staged, destination in pending_publication:
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            staged.replace(destination)
            continue
        except OSError as exc:
            if exc.errno != errno.EXDEV and getattr(exc, "winerror", None) != 17:
                raise
        fd, temporary_name = tempfile.mkstemp(prefix=".partlist-", suffix=".part", dir=destination.parent)
        os.close(fd)
        temporary_copy = Path(temporary_name)
        try:
            shutil.copyfile(staged, temporary_copy)
            _check_output_approval([destination], approved_paths)
            temporary_copy.replace(destination)
        finally:
            temporary_copy.unlink(missing_ok=True)
    logger.info("全部生成完成：%d 张，报告=%s", len(generated), report_path or "未启用")
    return GenerationResult(
        source_excel=str(Path(excel_path).resolve()),
        template=template.name,
        sheets=generated,
        report_path=str(report_path) if report_path is not None else "",
        skipped_sheets=workbook.skipped_sheets,
        pdf_path=str(combined_path) if book is not None else "",
    )
