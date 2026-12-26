from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from material_drawing_generator.gui import run_gui
from material_drawing_generator.service import generate_drawings, preview_excel, existing_output_files
from material_drawing_generator.xlsx_reader import read_workbook
from material_drawing_generator.template import SiteTemplate, default_template_path
from material_drawing_generator.runtime_paths import dwg_tools_available
from material_drawing_generator.cad_output_scale import CAD_OUTPUT_SCALES
from material_drawing_generator.table_layout_policy import AUTO_TEXT_SHRINK_STEPS
from material_drawing_generator.settings import UserSettings


def build_parser(default_language: str = "zh") -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Excel 部材表 → A3 PDF/DXF/DWG 图纸")
    parser.add_argument("--input", help="输入 .xlsx/.xlsm 文件")
    parser.add_argument("--output", help="输出文件夹")
    parser.add_argument("--lang", choices=("zh", "ja"), default=None, help="界面语言")
    parser.add_argument("--template", default="", help="现场模板 JSON")
    parser.add_argument("--formats", default="pdf,dxf,dwg" if dwg_tools_available() else "pdf,dxf", help="pdf,dxf,dwg")
    parser.add_argument("--version", default="", help="图纸版本号")
    parser.add_argument("--date", default=date.today().isoformat(), help="无图纸履历时使用的作成日；有履历则取最早日期")
    parser.add_argument("--descending", action="store_true", help="部件名称降序")
    parser.add_argument("--preview", action="store_true", help="只读取并显示统计，不生成")
    parser.add_argument("--material-symbols", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--overwrite", action="store_true", help="明确允许覆盖本次输出的已有同名文件；不指定时拒绝覆盖")
    parser.add_argument("--report", action="store_true", help="额外生成开发诊断用生成报告；默认不生成")
    parser.add_argument(
        "--cad-output-scale", type=int, choices=CAD_OUTPUT_SCALES,
        default=None,
        help="CAD 模型空间整体放大倍率：150、200、250 或 300；默认跟随现场模板（未设置时150），PDF保持A3",
    )
    parser.add_argument(
        "--auto-text-shrink-steps", type=int, choices=AUTO_TEXT_SHRINK_STEPS,
        default=None,
        help="空间不足时整表统一字号/行高降档：0保持，1最低90%，2最低80%，3最低75%。默认跟随现场模板",
    )
    return parser


def main(default_language: str | None = None):
    if default_language is None:
        config = Path(__file__).with_name("distribution.json")
        default_language = json.loads(config.read_text(encoding="utf-8"))["language"] if config.exists() else "zh"
    parser = build_parser(default_language)
    args = parser.parse_args()
    selected_language = args.lang or UserSettings.load().language or default_language
    selected_language = selected_language if selected_language in {"zh", "ja"} else default_language
    if not args.input:
        run_gui(selected_language)
        return
    template_path = args.template or str(default_template_path(selected_language))
    template = SiteTemplate.load(template_path)
    template.data.setdefault("material_symbols", {})["enabled"] = True
    if args.preview:
        _, summaries = preview_excel(args.input, template, descending=args.descending)
        for summary in summaries:
            print(
                f"{summary.name}: {summary.rows} rows, {summary.groups} members, "
                f"group sizes={summary.group_sizes}"
            )
        return
    if not args.output:
        parser.error("使用命令行生成时必须指定 --output")
    overwrite_paths = set()
    if args.overwrite:
        workbook = read_workbook(args.input, template, descending=args.descending)
        overwrite_paths = set(existing_output_files(
            args.input, args.output, template,
            {item.strip() for item in args.formats.split(",") if item.strip()}, workbook,
            write_report=args.report,
        ))
    result = generate_drawings(
        args.input,
        args.output,
        template,
        formats={item.strip() for item in args.formats.split(",") if item.strip()},
        version=args.version,
        drawing_date=args.date,
        descending=args.descending,
        cad_output_scale=args.cad_output_scale,
        auto_text_shrink_steps=args.auto_text_shrink_steps,
        overwrite_paths=overwrite_paths,
        write_report=args.report,
    )
    print(f"Generated {len(result.sheets)} drawings in {Path(args.output).resolve()}")
    if result.report_path:
        print(result.report_path)


if __name__ == "__main__":
    main()
