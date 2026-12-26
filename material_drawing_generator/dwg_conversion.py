"""Strict DWG conversion with persistent, staged diagnostics on failure."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

from .app_logging import get_logger, log_directory


STAGE_LABELS = {
    "prepare": "兼容数据", "encode": "编码", "readback": "回读",
    "objects": "对象引用", "integrity": "完整性对账", "warnings": "转换警告核对",
    "publish": "发布",
}


def _decode(value) -> tuple[str, str]:
    if value is None:
        return "", ""
    if isinstance(value, str):
        return value, "text"
    for encoding in ("utf-8", "cp932"):
        try:
            return value.decode(encoding), encoding
        except UnicodeDecodeError:
            pass
    return value.decode("utf-8", errors="replace"), "utf-8/replace"


def diagnostic_messages(text: str) -> tuple[list[str], list[str]]:
    """Recognize diagnostic lines, not file names or explicit zero-count summaries."""
    errors, warnings = [], []
    for original in text.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", original).strip()
        remainder = re.sub(
            r"\b(?:0\s+(?:errors?|warnings?)|(?:errors?|warnings?)\s*[:=]\s*0)\b",
            "", line, flags=re.I,
        )
        if not remainder.strip(" ,;:.!()[]"):
            continue
        match = re.search(r"\b(errors?|fatal|warnings?|warn)\s*:", remainder, re.I)
        match = match or re.match(r"\[?(errors?|fatal|warnings?|warn)\]?(?:\s|$)", remainder.strip(), re.I)
        count = re.search(r"\b[1-9]\d*\s+(errors?|warnings?)\b", remainder, re.I)
        match = match or count
        match = match or re.search(r"\b(errors?|fatal|warnings?|warn)\b(?![./\\])", remainder, re.I)
        if match:
            target = errors if match.group(1).lower().startswith(("error", "fatal")) else warnings
            target.append(original)
    return errors, warnings


class _StageFailure(Exception):
    def __init__(self, stage: str, detail: str):
        self.stage, self.detail = stage, detail
        super().__init__(detail)


def _rgb_objects(document) -> list[dict]:
    """Identify exact objects in the retained source.dxf, before handle remapping."""
    from ezdxf.colors import int2rgb

    objects = []
    for entity in document.entitydb.values():
        if not entity.is_alive or not entity.dxf.hasattr("true_color"):
            continue
        kind = entity.dxftype()
        # The inactive SUN is lighting metadata omitted by the R2000 writer.
        if kind == "SUN" and entity.dxf.status == 0:
            continue
        owner = document.entitydb.get(entity.dxf.owner)
        block = owner.dxf.name if owner is not None and owner.dxftype() == "BLOCK_RECORD" else ""
        objects.append({
            "type": kind, "handle": entity.dxf.handle,
            "layer": entity.dxf.name if kind == "LAYER" else getattr(entity.dxf, "layer", ""),
            "block": block, "rgb": list(int2rgb(entity.dxf.true_color)),
        })
    return objects


def _save_failure(preferred: Path | None, state: dict, files: dict[str, Path]) -> Path:
    roots = [preferred] if preferred is not None else []
    try:
        fallback = log_directory() / "DWG_diagnostics"
        if fallback not in roots:
            roots.append(fallback)
    except OSError:
        if not roots:
            raise
    last_error = None
    for root in roots:
        try:
            destination = root / (datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid4().hex[:8])
            destination.mkdir(parents=True, exist_ok=False)
            copied = []
            for name, source in files.items():
                if source.is_file():
                    shutil.copy2(source, destination / name)
                    copied.append(name)
            state["retained_files"] = copied
            for index, call in enumerate(state["calls"], 1):
                for stream in ("stdout", "stderr"):
                    data = call.get("_raw_" + stream)
                    if data:
                        (destination / f"{index:02d}_{call['stage']}.{stream}.bin").write_bytes(data)
            serializable = {**state, "calls": [
                {key: value for key, value in call.items() if not key.startswith("_raw_")}
                for call in state["calls"]
            ]}
            (destination / "diagnostics.json").write_text(
                json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8",
            )
            (destination / "conversion.log").write_text(
                "\n\n".join(
                    f"[{call['stage']}] returncode={call.get('returncode')}\n"
                    f"COMMAND: {call['command']}\nSTDOUT:\n{call['stdout']}\nSTDERR:\n{call['stderr']}"
                    for call in state["calls"]
                ) + f"\n\nFAILURE [{state['stage']}]: {state['failure']}\n",
                encoding="utf-8",
            )
            return destination
        except OSError as exc:
            last_error = exc
    raise OSError(f"无法保存 DWG 诊断资料：{last_error}") from last_error


def convert(dxf_path: Path, dwg_path: Path, converter_root: Path, compatibility_writer,
            error_type, diagnostics_directory: Path | None = None) -> list[str]:
    dxf_path, dwg_path = Path(dxf_path), Path(dwg_path)
    preferred = Path(diagnostics_directory) if diagnostics_directory is not None else None
    state = {"source_dxf": str(dxf_path.resolve()), "target_dwg": str(dwg_path.resolve()),
             "converter_directory": str(converter_root.resolve()), "python": sys.version,
             "stage": "prepare", "failure": "", "calls": [], "warnings": []}
    state["components"] = {}

    def run(stage, command):
        state["stage"] = stage
        call = {"stage": stage, "command": [str(item) for item in command],
                "stdout": "", "stderr": "", "returncode": None}
        state["calls"].append(call)
        try:
            result = subprocess.run(command, capture_output=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            for stream, value in (("stdout", exc.stdout), ("stderr", exc.stderr)):
                call[stream], call[stream + "_encoding"] = _decode(value)
                call["_raw_" + stream] = value if isinstance(value, bytes) else b""
            raise _StageFailure(stage, f"转换组件运行超时（60秒）：{exc}") from exc
        except OSError as exc:
            raise _StageFailure(stage, f"无法运行转换组件：{exc}") from exc
        call["returncode"] = result.returncode
        for stream in ("stdout", "stderr"):
            value = getattr(result, stream)
            call[stream], call[stream + "_encoding"] = _decode(value)
            call["_raw_" + stream] = value if isinstance(value, bytes) else b""
        details = call["stdout"] + "\n" + call["stderr"]
        get_logger().info("DWG %s检查：returncode=%s\n%s", STAGE_LABELS[stage], result.returncode, details)
        errors, warnings = diagnostic_messages(details)
        state["warnings"].extend({"stage": stage, "message": value} for value in warnings)
        if result.returncode or errors:
            raise _StageFailure(stage, f"returncode={result.returncode}\n{details.strip()}")
        return result

    try:
        dwg_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="._dwg_check_", dir=dwg_path.parent) as temporary:
            staging = Path(temporary)
            compatibility = staging / "input.dxf"
            candidate = staging / "candidate.dwg"
            roundtrip = staging / "roundtrip.dxf"
            objects = staging / "objects.json"
            files = {"source.dxf": dxf_path, "compatibility.dxf": compatibility,
                     "candidate_unverified.dwg": candidate, "roundtrip.dxf": roundtrip,
                     "objects.json": objects}
            try:
                state["components"] = {
                    path.name: path.stat().st_size for path in converter_root.iterdir()
                    if path.is_file() and path.suffix.lower() in {".exe", ".dll"}
                } if converter_root.is_dir() else {}
                if not all((converter_root / name).is_file() for name in ("dwgwrite.exe", "dwg2dxf.exe", "dwgread.exe")):
                    raise _StageFailure("prepare", "DWG 转换组件不完整，需要 dwgwrite.exe、dwg2dxf.exe、dwgread.exe。")
                # The bundled writer supports only R2000. Its DXF serializer
                # drops RGB true colors before readback can detect the loss.
                import ezdxf
                source_document = ezdxf.readfile(dxf_path)
                rgb_objects = _rgb_objects(source_document)
                if rgb_objects:
                    from .i18n import rgb_diagnostic
                    state["rgb_objects"] = rgb_objects
                    raise _StageFailure("prepare", rgb_diagnostic(rgb_objects, "zh"))
                compatibility_writer(dxf_path, compatibility)
                run("encode", [str(converter_root / "dwgwrite.exe"), "-y", "--as", "r2000", "-I", "DXF",
                               "-o", str(candidate), str(compatibility)])
                if not candidate.is_file() or candidate.stat().st_size < 1000:
                    raise _StageFailure("encode", "转换器没有生成有效大小的候选 DWG。")
                run("readback", [str(converter_root / "dwg2dxf.exe"), "-y", "-o", str(roundtrip), str(candidate)])
                if not roundtrip.is_file():
                    raise _StageFailure("readback", "转换器没有生成回读 DXF。")
                state["stage"] = "integrity"
                from .cad_integrity import validate_roundtrip, validate_dwg_resources
                checked = validate_roundtrip(compatibility, roundtrip)
                run("objects", [str(converter_root / "dwgread.exe"), "-O", "JSON", "-o", str(objects), str(candidate)])
                state["stage"] = "integrity"
                checked.update(validate_dwg_resources(objects))
                if state["warnings"]:
                    # Unknown converter warnings are never silently whitelisted.
                    detail = "\n".join(f"[{item['stage']}] {item['message']}" for item in state["warnings"])
                    raise _StageFailure("warnings", "回读已完成，但以下转换警告尚未核定无害，未交付 DWG：\n" + detail)
                get_logger().info("DWG 文字/对象回读对账通过：%s", checked)
                state["stage"] = "publish"
                candidate.replace(dwg_path)
                return []
            except Exception as exc:
                stage = exc.stage if isinstance(exc, _StageFailure) else state["stage"]
                state.update(stage=stage, failure=str(exc))
                diagnostic_path = None
                try:
                    diagnostic_path = _save_failure(preferred, state, files)
                    diagnostic_note = f"诊断 DXF 与完整日志：{diagnostic_path}"
                except OSError as save_error:
                    diagnostic_note = str(save_error)
                error = error_type(f"DWG 转换未通过检查（阶段：{STAGE_LABELS[stage]}）。\n{exc}\n{diagnostic_note}")
                error.code = "dwg_conversion"
                error.stage = stage
                error.detail = str(exc)
                if "rgb_objects" in state:
                    error.rgb_objects = state["rgb_objects"]
                error.diagnostics_directory = diagnostic_path
                raise error from exc
    except error_type:
        raise
    except OSError as exc:
        error = error_type(f"DWG 转换未通过检查（准备输出目录）：{exc}")
        error.code, error.stage, error.detail, error.diagnostics_directory = "dwg_conversion", "prepare", str(exc), None
        raise error from exc
