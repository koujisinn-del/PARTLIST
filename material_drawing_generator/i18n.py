from __future__ import annotations

import re


TEXT = {
    "zh": {
        "app_title": "部材表图纸生成器",
        "language": "界面语言",
        "language_zh": "中文",
        "language_ja": "日本語",
        "subtitle": "读取 Excel，按每个可见 Sheet 生成 A3 部材表图纸。",
        "excel_file": "Excel 文件",
        "output_folder": "输出文件夹",
        "site_template": "现场模板",
        "load_template": "读取",
        "save_template": "保存",
        "template_loaded": "已读取现场模板：{name}",
        "template_saved": "已保存现场模板：{name}",
        "template_missing_name": "请输入或选择现场模板名称。",
        "template_not_found": "找不到现场模板“{name}”。",
        "template_overwrite_title": "更新现场模板",
        "template_overwrite": "现场模板“{name}”已存在，是否用当前设置覆盖更新？",
        "frame_dwg": "图框 DWG/DXF（可选）",
        "select": "选择…",
        "drawing_settings": "图纸设置",
        "sort": "部件排序",
        "ascending": "升序",
        "descending": "降序",
        "formats": "输出格式",
        "cad_output_scale": "CAD输出倍率",
        "cad_output_scale_note": "仅放大部材表模型空间；PDF仍按A3输出",
        "invalid_cad_output_scale": "CAD 输出倍率只能选择 150、200、250 或 300。",
        "auto_open": "完成后打开",
        "auto_open_none": "不打开",
        "auto_open_pdf": "PDF",
        "auto_open_dwg": "DWG（全部图纸）",
        "auto_open_both": "PDF 和 DWG（全部图纸）",
        "auto_open_failed": "图纸已生成，但以下文件无法自动打开，可在输出文件夹手动打开：\n{details}",
        "overwrite_title": "确认覆盖同名文件",
        "overwrite_message": "以下文件已存在：\n\n{files}\n\n是否覆盖这些文件？选择“否”将取消本次生成。",
        "auto_text_shrink_steps": "整表字号策略",
        "auto_text_shrink_0": "0 - 保持原字号",
        "auto_text_shrink_1": "1 - 空间不足时最低 90%",
        "auto_text_shrink_2": "2 - 空间不足时最低 80%",
        "auto_text_shrink_3": "3 - 空间不足时最低 75%",
        "invalid_auto_text_shrink_steps": "整表字号策略只能选择 0 至 3。",
        "generated_with_text_shrink": "空间不足，以下图纸已统一调整字号和行高：{details}（PDF仍为A3）。",
        "use_material_symbols": "按材质库生成符号",
        "material_library": "材质符号库",
        "material_library_note": "基础规则与自定义规则合并显示。从 Excel 材质列读取全称，将记号放在断面前；材质名严格区分大小写。",
        "material_import_symbol": "追加自定义材质符号…",
        "material_import_title": "追加自定义材质符号",
        "material_import_name": "材质全称",
        "material_import_aliases": "可选别名（逗号分隔）",
        "material_import_file": "CAD 符号文件",
        "material_import_scale": "标准化方式",
        "material_import_text_mode": "按文字字号匹配断面（推荐）",
        "material_import_base_text": "基准文字",
        "material_import_text_option": "文字 {index}：{text}，字高 {height}，位置 ({x}, {y})",
        "material_import_section_preview": "符号＋断面示例（同一比例显示）",
        "material_import_text_note": "所选基准文字与断面使用相同字号和文字基线；其他文字保持原相对大小，外框和线条整体等比缩放。",
        "material_import_no_text": "图形没有普通 TEXT 文字，不能按字号缩放。请改用整体高度或基准圆；轮廓线组成的字母不作为文字识别。",
        "material_import_select_text": "图形含不同字号的文字，请明确选择基准文字；其他文字保持原相对大小。",
        "material_import_invalid_text_height": "基准文字字高必须为大于零的有限数值。",
        "material_import_invalid_text_reference": "请选择有效的基准文字。",
        "material_import_reference_rotation": "所选基准文字必须水平旋转 0 度，才能与断面文字基线对齐。",
        "material_import_circle_mode": "按基准圆直径",
        "material_import_height_mode": "按整体高度",
        "material_import_base_circle": "基准圆",
        "material_import_circle_option": "圆 {index}：直径 {diameter}，中心 ({x}, {y})",
        "material_import_standard": "标准圆（直径 1.7）",
        "material_import_preview": "归一化预览",
        "material_import_hint": "选择 DXF/DWG 后读取并检查图元，预览确认后才写入自定义材质库。",
        "material_import_name_required": "请填写材质全称。",
        "material_import_no_circle": "当前图形没有可选圆，请选择整体高度缩放。",
        "material_import_select_circle": "图形含多个圆，请在基准圆列表中明确选择。",
        "material_import_ready": "预览范围：宽 {width}、高 {height}（标准单位）。",
        "material_import_preview_button": "读取并预览",
        "material_import_preview_first": "请先读取并查看符号预览。",
        "material_import_save": "确认并保存",
        "material_import_confirm_title": "保存自定义符号",
        "material_import_confirm": "确认将此材质规则追加到自定义符号库？保存后会用于后续出图。",
        "material_material": "材质全称",
        "material_symbol": "材质符号",
        "material_unmarked": "无",
        "material_prefix": "前置文字",
        "material_shape": "外框",
        "material_inner": "框内文字",
        "shape_none": "无记号",
        "shape_circle": "圆",
        "shape_square": "方框",
        "shape_triangle": "三角",
        "shape_diamond": "菱形",
        "shape_pentagon": "五边形",
        "shape_hexagon": "六边形",
        "shape_star": "星形",
        "preview": "读取并预览 Excel",
        "generate": "生成图纸",
        "open_logs": "打开日志文件夹",
        "preview_title": "Excel 预览（只读）",
        "sheet": "工作表",
        "choose_excel": "选择部材表 Excel",
        "choose_output": "选择图纸输出文件夹",
        "choose_dwg": "选择现场图框 DWG/DXF",
        "ready": "请选择 Excel 文件。",
        "selected": "已选择 Excel，可以读取预览。",
        "reading": "正在读取 Excel…",
        "reading_categories": "正在读取种类并计算表格数量…",
        "generating": "正在生成 A3 图纸…",
        "confirm_tables_title": "确认表格划分",
        "confirm_tables_message": "将根据 Excel 的“种类”自动创建表格：\n\n{details}\n\n全部图纸合计 {total} 个种类；内容较多时会在同页续表。是否继续生成？",
        "confirm_tables_sheet": "{sheet}：{count} 个（{categories}）",
        "generation_cancelled": "已取消生成图纸。",
        "complete": "操作完成。",
        "failed": "操作失败，请查看提示和日志。",
        "preview_loaded": "读取成功：{sheets} 个可见 Sheet，{drawings} 张部材表图纸。",
        "generated": "生成完成：{count} 张图纸\n输出文件夹：{output}\n日志文件夹：{logs}",
        "missing_excel": "请先选择 Excel 文件。",
        "missing_output": "请选择输出文件夹。",
        "missing_format": "请至少选择一种输出格式。",
        "error_title": "无法完成",
        "success_title": "生成完成",
        "rows_limited": "预览显示前 {rows} 行、前 {columns} 列。",
        "drawing_list_pending": "本次提出日期单元格尚未配置，暂不执行 Excel 标红。",
    },
    "ja": {
        "app_title": "部材表図面生成ツール",
        "language": "表示言語",
        "language_zh": "中文",
        "language_ja": "日本語",
        "subtitle": "Excelを読み込み、表示中の各シートからA3部材表図面を作成します。",
        "excel_file": "Excelファイル",
        "output_folder": "出力フォルダー",
        "site_template": "現場テンプレート",
        "load_template": "読込",
        "save_template": "保存",
        "template_loaded": "現場テンプレートを読み込みました：{name}",
        "template_saved": "現場テンプレートを保存しました：{name}",
        "template_missing_name": "現場テンプレート名を入力または選択してください。",
        "template_not_found": "現場テンプレート「{name}」が見つかりません。",
        "template_overwrite_title": "現場テンプレートを更新",
        "template_overwrite": "現場テンプレート「{name}」は既に存在します。現在の設定で上書き更新しますか？",
        "frame_dwg": "図枠DWG/DXF（任意）",
        "select": "選択…",
        "drawing_settings": "図面設定",
        "sort": "部材の並び順",
        "ascending": "昇順",
        "descending": "降順",
        "formats": "出力形式",
        "cad_output_scale": "CAD出力倍率",
        "cad_output_scale_note": "部材表モデル空間のみ拡大。PDFはA3のまま出力",
        "invalid_cad_output_scale": "CAD出力倍率は 150、200、250、300 のいずれかを選択してください。",
        "auto_open": "完了後に開く",
        "auto_open_none": "開かない",
        "auto_open_pdf": "PDF",
        "auto_open_dwg": "DWG（全図面）",
        "auto_open_both": "PDF と DWG（全図面）",
        "auto_open_failed": "図面の出力は完了しましたが、次のファイルを自動で開けませんでした。出力先から開いてください：\n{details}",
        "overwrite_title": "同名ファイルの上書き確認",
        "overwrite_message": "次のファイルは既に存在します：\n\n{files}\n\n上書きしますか？「いいえ」を選ぶと今回の出力を中止します。",
        "auto_text_shrink_steps": "表全体の文字サイズ",
        "auto_text_shrink_0": "0 - 元の文字サイズを維持",
        "auto_text_shrink_1": "1 - 空間不足時は90%まで",
        "auto_text_shrink_2": "2 - 空間不足時は80%まで",
        "auto_text_shrink_3": "3 - 空間不足時は75%まで",
        "invalid_auto_text_shrink_steps": "文字サイズの方針は 0～3 から選択してください。",
        "generated_with_text_shrink": "スペース不足のため、以下の図面は文字と行高を一括調整しました：{details}（PDFはA3のまま）。",
        "use_material_symbols": "材質記号を適用",
        "material_library": "材質記号一覧",
        "material_library_note": "基本ルールと追加ルールを表示します。Excel の材質列から正式名称を読み、断面の前に記号を配置します。材質名は大文字と小文字を区別します。",
        "material_import_symbol": "材質記号を追加…",
        "material_import_title": "カスタム材質記号を追加",
        "material_import_name": "材質名",
        "material_import_aliases": "別名（任意、カンマ区切り）",
        "material_import_file": "CAD記号ファイル",
        "material_import_scale": "標準化方法",
        "material_import_text_mode": "文字サイズを断面に合わせる（推奨）",
        "material_import_base_text": "基準文字",
        "material_import_text_option": "文字 {index}：{text}、高さ {height}、位置 ({x}, {y})",
        "material_import_section_preview": "記号＋断面の例（共通の縮尺）",
        "material_import_text_note": "基準文字と断面は同じ文字サイズと文字ベースラインです。他の文字との比率を保ち、外枠と線を一括して等比拡縮します。",
        "material_import_no_text": "通常の TEXT 文字がないため、文字サイズで拡縮できません。全体高さまたは基準円を選択してください。輪郭線の文字は自動認識しません。",
        "material_import_select_text": "異なる高さの文字があります。基準文字を選択してください。他の文字は元の大きさの比率を保ちます。",
        "material_import_invalid_text_height": "基準文字の高さは、0より大きい有限の値にしてください。",
        "material_import_invalid_text_reference": "有効な基準文字を選択してください。",
        "material_import_reference_rotation": "断面の文字ベースラインに合わせるため、基準文字の回転角度は 0 度にしてください。",
        "material_import_circle_mode": "基準円の直径に合わせる",
        "material_import_height_mode": "全体の高さに合わせる",
        "material_import_base_circle": "基準円",
        "material_import_circle_option": "円 {index}：直径 {diameter}、中心 ({x}, {y})",
        "material_import_standard": "標準円（直径 1.7）",
        "material_import_preview": "正規化プレビュー",
        "material_import_hint": "DXF/DWGを読み込んで図形を確認します。プレビュー確認後にカスタム材質ライブラリへ保存します。",
        "material_import_name_required": "材質名を入力してください。",
        "material_import_no_circle": "選択できる円がありません。全体高さに合わせる方法を選択してください。",
        "material_import_select_circle": "円が複数あります。基準円の一覧から1つを選択してください。",
        "material_import_ready": "プレビュー範囲：幅 {width}、高さ {height}（標準単位）。",
        "material_import_preview_button": "読み込んでプレビュー",
        "material_import_preview_first": "先に読み込み、記号をプレビューしてください。",
        "material_import_save": "確認して保存",
        "material_import_confirm_title": "カスタム記号を保存",
        "material_import_confirm": "この材質ルールをカスタム記号ライブラリに追加しますか？保存後、次回の図面作成から使用します。",
        "material_material": "材質名",
        "material_symbol": "材質記号",
        "material_unmarked": "無",
        "material_prefix": "前置文字",
        "material_shape": "外枠",
        "material_inner": "枠内文字",
        "shape_none": "無印",
        "shape_circle": "丸",
        "shape_square": "四角",
        "shape_triangle": "三角",
        "shape_diamond": "ひし形",
        "shape_pentagon": "五角形",
        "shape_hexagon": "六角形",
        "shape_star": "星形",
        "preview": "Excelを読み込んでプレビュー",
        "generate": "図面を作成",
        "open_logs": "ログフォルダーを開く",
        "preview_title": "Excelプレビュー（読み取り専用）",
        "sheet": "シート",
        "choose_excel": "部材表Excelを選択",
        "choose_output": "図面の出力フォルダーを選択",
        "choose_dwg": "現場の図枠DWG/DXFを選択",
        "ready": "Excelファイルを選択してください。",
        "selected": "Excelを選択しました。プレビューを読み込めます。",
        "reading": "Excelを読み込んでいます…",
        "reading_categories": "種類を読み込み、表数を確認しています…",
        "generating": "A3図面を作成しています…",
        "confirm_tables_title": "表の分割を確認",
        "confirm_tables_message": "Excel の「種類」に基づいて表を自動作成します。\n\n{details}\n\n全図面の合計は {total} 種類です。行数が多い場合は同じページに続けて配置します。作成を続けますか？",
        "confirm_tables_sheet": "{sheet}：{count} 表（{categories}）",
        "generation_cancelled": "図面作成をキャンセルしました。",
        "complete": "処理が完了しました。",
        "failed": "処理に失敗しました。メッセージとログを確認してください。",
        "preview_loaded": "読み込み完了：表示シート {sheets} 件、部材表図面 {drawings} 件。",
        "generated": "作成完了：{count} 枚\n出力先：{output}\nログ：{logs}",
        "missing_excel": "Excelファイルを選択してください。",
        "missing_output": "出力フォルダーを選択してください。",
        "missing_format": "出力形式を1つ以上選択してください。",
        "error_title": "処理できません",
        "error_summary": "処理を完了できませんでした。入力データ、テンプレート、出力先をご確認ください。",
        "error_details": "元の診断内容（ログにも記録されています）",
        "error_excel_headers": "Excelの必須見出しを識別できません。部材名と種類の列見出し、およびテンプレートの別名設定をご確認ください。",
        "error_section_header": "断面列を識別できません。Excelの断面見出しまたは現場テンプレートの列名別名をご確認ください。",
        "error_empty_category": "部材データの種類列が空です。梁などの種類を入力してください。",
        "error_empty_material": "材質が空です。材質記号を使用する場合は、Excelに材質を明示してください。",
        "error_unknown_material": "材質ライブラリに未登録の材質があります。表記と大文字・小文字を確認し、必要なルールを登録してください。",
        "error_frame_marker": "現場図枠の位置合わせ文字が不足または重複しています。図枠の文字マーカー設定をご確認ください。",
        "error_table_fit": "表の内容を図面領域に配置できません。現場テンプレートの表領域、行高、列幅をご確認ください。",
        "error_overwrite": "同名の出力ファイルがあります。上書き確認を行ってください。",
        "error_sheet_collision": "複数のワークシート名が同じCAD出力ファイル名になります。シート名を変更してください。",
        "error_dwg_stage": "DWG変換の{stage}段階で失敗しました。診断フォルダー：{path}",
        "success_title": "作成完了",
        "rows_limited": "プレビューは先頭 {rows} 行、{columns} 列まで表示します。",
        "drawing_list_pending": "今回提出日のセルが未設定のため、Excelの赤色表示は保留しています。",
    },
}


def translator(language: str):
    selected = TEXT.get(language, TEXT["zh"])

    def tr(key: str, **values) -> str:
        template = selected.get(key, TEXT["zh"].get(key, key))
        return template.format(**values) if values else template

    return tr


def rgb_diagnostic(objects: list[dict], language: str) -> str:
    ja = language == "ja"
    lines = [
        (f"RGB 指定のオブジェクトが {len(objects)} 件あります。R2000 形式では色を保持できないため、DWG 変換を停止しました。"
         if ja else f"发现 {len(objects)} 个 RGB 真彩色对象。R2000 无法保留原色，已停止 DWG 转换。"),
        ("ハンドルは診断用 source.dxf のものです。" if ja else "以下句柄对应诊断文件 source.dxf。"),
    ]
    for item in objects[:8]:
        parts = [item["type"], ("ハンドル " if ja else "句柄 ") + str(item["handle"])]
        if item["layer"]:
            parts.append(("画層 " if ja else "图层 ") + item["layer"])
        if item["block"] and item["block"].lower() != "*model_space":
            parts.append(("ブロック " if ja else "块 ") + item["block"])
        parts.append("RGB(" + ", ".join(map(str, item["rgb"])) + ")")
        lines.append("  ·  ".join(parts))
    if len(objects) > 8:
        lines.append("全件は diagnostics.json の rgb_objects を参照してください。" if ja
                     else "完整清单见 diagnostics.json 中的 rgb_objects。")
    lines.append("図枠のコピーで該当箇所の色を確認してください。原色を維持する場合は DXF を使用してください。" if ja
                 else "请在图框副本中核对上述对象。需要保留原色时可单独导出 DXF。")
    return "\n".join(lines)


def localize_error(error: Exception, language: str) -> tuple[str, str]:
    """Return a user-facing summary and the untouched diagnostic text."""
    raw = str(error)
    if language != "ja":
        return raw, ""
    tr = translator(language)
    if getattr(error, "code", None) == "site_template_store_invalid":
        return "現場テンプレート庫を読み込めません。元ファイルは保持されています。バックアップから復元するか、ファイル名を変更してから再起動してください。", raw
    if getattr(error, "code", None) == "dwg_conversion":
        stage_value = str(getattr(error, "stage", "unknown"))
        stage_names = {
            "prepare": "準備",
            "encode": "変換",
            "readback": "再読み込み",
            "objects": "オブジェクト確認",
            "integrity": "完全性確認",
            "warnings": "警告確認",
            "publish": "出力確認",
        }
        stage = stage_names.get(stage_value, stage_value)
        diagnostic_path = getattr(error, "diagnostics_directory", None)
        path = str(diagnostic_path) if diagnostic_path else "未作成"
        summary = tr("error_dwg_stage", stage=stage, path=path)
        if getattr(error, "rgb_objects", None):
            return rgb_diagnostic(error.rgb_objects, language) + "\n\n" + summary, ""
        detail = getattr(error, "detail", None) or getattr(error, "rawerrors", None) or raw
        return summary, str(detail)
    checks = (
        ("无法识别部材表的必要表头", "error_excel_headers"),
        ("没有识别到断面列", "error_section_header"),
        ("数据行全部为空", "error_empty_category"),
        ("材质为空，请在 Excel 中填写明确材质", "error_empty_material"),
        ("未在基础库或自定义材质库中登记", "error_unknown_material"),
        ("现场图框缺少定位文字", "error_frame_marker"),
        ("多个候选定位文字同时存在", "error_frame_marker"),
        ("无法在续表中放入", "error_table_fit"),
        ("超过固定行高", "error_table_fit"),
        ("输出文件已存在，需要确认覆盖", "error_overwrite"),
        ("会生成同名 CAD 文件", "error_sheet_collision"),
    )
    for marker, key in checks:
        if marker in raw:
            return tr(key), raw
    return tr("error_summary"), raw
