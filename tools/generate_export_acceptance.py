"""Create a fictional Excel/frame and real PDF/DXF/DWG for export review."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import ezdxf

from test_generation_input_guards import write_xlsx
from material_drawing_generator.materials import MaterialLibrary
from material_drawing_generator.service import generate_drawings
from material_drawing_generator.template import SiteTemplate, default_template_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output/pdf/export_acceptance_20261202")
    parser.add_argument("--formats", default="pdf,dxf,dwg")
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists():
        raise SystemExit(f"Use a new output folder: {out}")
    out.mkdir(parents=True)
    source = out / "fictional_inputs"
    source.mkdir()
    frame = ezdxf.readfile(ROOT / "docs/frame_template_example/frame_template_example_150x.dxf")
    candidates = [e for e in frame.modelspace().query("TEXT") if e.dxf.text in {"作成日", "20xx/xx/xx"}]
    if len(candidates) != 1:
        raise ValueError("Historical fictional frame must have exactly one creation marker")
    marker = candidates[0]
    marker.dxf.text = "20YY/MM/DD"
    label = marker.copy()
    label.dxf.text = "作成日"
    label.translate(0, 1500, 0)
    frame.modelspace().add_entity(label)
    frame_path = source / "frame_20YY.dxf"
    frame.saveas(frame_path)

    columns = ["部材名", "種類", "部位", "断面", "材質", "継手", "備考"]
    rows = [columns]
    for index, rule in enumerate(MaterialLibrary.load().rules):
        rows.append([
            ("Gb" if index % 2 else "GB") + str(index + 1),
            "小梁" if index % 2 else "大梁", "全断面",
            ("H-300X150X6.5X9", "H-900X300X16X28", "L-65X65X6")[index % 3], rule.material, "J1", "確認用",
        ])
    workbook = source / "fictional_materials.xlsx"
    write_xlsx(workbook, [
        ("図面リスト", [["図面名称", "図面番号", "0", "1", "2"],
                        ["2Fリスト", "QA-2", "2025-12-01", "2026-06-01", "2026-12-02"]]),
        ("2Fリスト", rows),
    ])
    template = SiteTemplate.load(default_template_path("ja")).with_frame_dwg(frame_path)
    result = generate_drawings(workbook, out, template, set(args.formats.split(",")), cad_output_scale=150, write_report=True)
    print(result.pdf_path)
    print(result.report_path)
    for sheet in result.sheets:
        print(sheet.name, sheet.drawing_date, sheet.version, sheet.files)


if __name__ == "__main__":
    main()
