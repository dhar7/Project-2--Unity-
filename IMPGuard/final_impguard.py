from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from imps_catalog import catalog as imp_catalog


CAPABILITY_PATTERNS: Sequence[Tuple[str, str, str]] = [
    ("P_fw", r"\bFile\.Write(?:AllText|AllBytes|Text|Bytes)?\s*\(", "file write API"),
    ("P_fw", r"\bFile\.Delete\s*\(", "file deletion API"),
    ("P_fw", r"\bDirectory\.Delete\s*\(", "directory deletion API"),
    ("P_fw", r"\bFileAccess\.open\s*\([^,\n]+,\s*FileAccess\.(?:WRITE|READ_WRITE)\b", "Godot write-mode file open"),
    ("P_fw", r"\bDirAccess\.(?:remove|remove_absolute|rename)\s*\(", "Godot file mutation API"),
    ("P_fw", r"\bstd::ofstream\b", "C++ output stream"),
    ("P_fw", r"\bfopen\s*\([^,\n]+,\s*\"[wa]\+?b?\"\s*\)", "C file open in write mode"),
    ("P_fw", r"\bFFileHelper::(?:SaveStringToFile|SaveArrayToFile)\s*\(", "Unreal file write API"),
    ("P_fw", r"\bIFileManager::Get\s*\(\)\.(?:Move|Delete|Copy|MakeDirectory)\b", "Unreal file mutation API"),
    ("P_ps", r"\b(?:System\.Diagnostics\.)?Process\.Start\s*\(", ".NET process spawn"),
    ("P_ps", r"\bFPlatformProcess::(?:CreateProc|ExecProcess)\b", "Unreal process execution API"),
    ("P_ps", r"\bsystem\s*\(", "system shell dispatch"),
    ("P_ps", r"\bWinExec\s*\(", "WinExec process execution"),
    ("P_ps", r"\bOS\.(?:execute|create_process)\s*\(", "Godot process execution API"),
    ("P_ps", r"\bsubprocess\.(?:run|Popen|call)\s*\(", "Python subprocess API"),
    ("P_net", r"\bUnityWebRequest\b", "Unity network API"),
    ("P_net", r"\bHttpClient\b", ".NET HTTP client"),
    ("P_net", r"\bWebClient\b", ".NET web client"),
    ("P_net", r"\bIHttpRequest\b", "Unreal HTTP request API"),
    ("P_net", r"\bFHttpModule\b", "Unreal HTTP module"),
    ("P_net", r"\bHTTPClient\b", "Godot HTTP client"),
    ("P_net", r"\bHTTPRequest\b", "Godot HTTP request"),
    ("P_net", r"\b(?:TcpClient|UdpClient|Socket|FWebSocketsModule)\b", "socket or WebSocket API"),
    ("P_net", r"\brequests\.(?:get|post|put|delete|request)\s*\(", "Python outbound HTTP"),
    ("P_dl", r"\bAssembly\.Load(?:From|File)?\s*\(", ".NET assembly loading"),
    ("P_dl", r"\bType\.GetType\s*\(", ".NET runtime type lookup"),
    ("P_dl", r"\bActivator\.CreateInstance\s*\(", ".NET reflective activation"),
    ("P_dl", r"\bLoadLibrary(?:A|W)?\s*\(", "native library loading"),
    ("P_dl", r"\bdlopen\s*\(", "POSIX dynamic loading"),
    ("P_dl", r"\bFModuleManager::LoadModule(?:Checked)?\b", "Unreal module loading"),
    ("P_dl", r"\bResourceLoader\.load\s*\(", "Godot resource loading"),
    ("P_dl", r"\bGD\.load\s*\(", "Godot dynamic resource loading"),
    ("P_dl", r"(?<![\w.])load\s*\(", "Godot runtime resource loading"),
    ("P_dl", r"\bMarshalls\.base64_to_raw\s*\(", "Godot payload decoding"),
    ("P_am", r"\bAssetDatabase\.(?:ImportAsset|Refresh|CreateAsset|DeleteAsset|MoveAsset|SaveAssets|RenameAsset)\b", "Unity asset database mutation"),
    ("P_am", r"\b(?:OnPostprocessAllAssets|OnPreprocessBuild|OnPostprocessBuild)\s*\(", "Unity import or build callback"),
    ("P_am", r"\bfunc\s+_(?:import|export_begin)\s*\(", "Godot import or export callback"),
    ("P_am", r"\bResourceSaver\.save\s*\(", "Godot resource save"),
    ("P_am", r"\badd_(?:export|import)_plugin\s*\(", "Godot editor plugin registration"),
    ("P_am", r"\bFEditorDelegates::OnAsset(?:PreImport|PostImport|ReImport|PostLODImport)\b", "Unreal asset import delegate"),
    ("P_am", r"\bPreBuildSteps\b", "Unreal build step configuration"),
    ("P_am", r"\bIAssetRegistry::(?:AssetCreated|AssetDeleted|AssetRenamed|AssetUpdated)\b", "Unreal asset registry mutation"),
    ("P_am", r"\bAssetTools\.(?:CreateAsset|RenameAssets|DeleteAssets)\b", "Unreal asset mutation API"),
]

COMPILED_CAPABILITIES = [
    (capability, re.compile(pattern, re.IGNORECASE | re.MULTILINE), reason)
    for capability, pattern, reason in CAPABILITY_PATTERNS
]
TEXT_EXTENSIONS = {
    ".cs", ".cpp", ".cc", ".cxx", ".c", ".h", ".hpp", ".gd", ".gdscript",
    ".py", ".js", ".ts", ".java", ".xml", ".json", ".uplugin", ".uproject",
    ".ini", ".toml", ".yaml", ".yml", ".sh", ".bat", ".ps1", ".build.cs",
    ".target.cs", ".gdextension",
}
CAPABILITY_NAMES = {
    "P_fw": "file-write",
    "P_ps": "process-spawn",
    "P_net": "network",
    "P_dl": "dynamic-loading",
    "P_am": "asset-mutation",
}


@dataclass(frozen=True)
class SourceFile:
    path: str
    text: str
    extension: str
    truncated: bool


@dataclass(frozen=True)
class Scope:
    start: int
    end: int
    kind: str
    label: str


def read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fields: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def archive_extension(url: str) -> str:
    lower = url.lower().split("?", 1)[0].split("#", 1)[0]
    if lower.endswith((".tar.gz", ".tgz", ".tar")) or "tarball" in lower:
        return ".tgz"
    return ".zip"


def locate_archive(engine: str, url: str, cache_dirs: Sequence[Path]) -> Optional[Path]:
    if not url:
        return None
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
    names = {engine.lower(), "godot" if engine.lower() == "godot" else engine.lower()}
    extensions = (".zip", ".tgz", ".tar.gz", ".tar")
    candidates: List[Path] = []
    for cache_dir in cache_dirs:
        for name in names:
            for extension in extensions:
                candidates.append(cache_dir / f"{name}_{digest}{extension}")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    for cache_dir in cache_dirs:
        for name in names:
            matches = sorted(cache_dir.glob(f"{name}_{digest}*")) if cache_dir.exists() else []
            for candidate in matches:
                if candidate.is_file():
                    return candidate
    return None


def strip_comments(text: str, extension: str) -> str:
    hash_comments = extension.lower() in {".gd", ".gdscript", ".py", ".yaml", ".yml", ".toml", ".sh", ".ps1"}
    output: List[str] = []
    index = 0
    state = "code"
    quote = ""
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""
        if state == "line":
            if char == "\n":
                output.append(char)
                state = "code"
            else:
                output.append(" ")
            index += 1
            continue
        if state == "block":
            if char == "*" and next_char == "/":
                output.extend((" ", " "))
                index += 2
                state = "code"
            else:
                output.append("\n" if char == "\n" else " ")
                index += 1
            continue
        if state == "string":
            output.append(char)
            if char == "\\" and index + 1 < len(text):
                output.append(text[index + 1])
                index += 2
                continue
            if char == quote:
                if quote == '"' and next_char == '"' and index > 0 and text[index - 1] == "@":
                    output.append(next_char)
                    index += 2
                    continue
                state = "code"
            index += 1
            continue
        if char in {'"', "'"}:
            quote = char
            state = "string"
            output.append(char)
            index += 1
            continue
        if char == "/" and next_char == "/":
            output.extend((" ", " "))
            index += 2
            state = "line"
            continue
        if char == "/" and next_char == "*":
            output.extend((" ", " "))
            index += 2
            state = "block"
            continue
        if hash_comments and char == "#":
            output.append(" ")
            index += 1
            state = "line"
            continue
        output.append(char)
        index += 1
    return "".join(output)


def is_text_path(path: str) -> bool:
    lower = path.lower()
    return any(lower.endswith(extension) for extension in TEXT_EXTENSIONS)


def read_archive(archive: Path, max_file_bytes: int, max_total_bytes: int) -> Tuple[List[SourceFile], int, int, List[str]]:
    files: List[SourceFile] = []
    total_bytes = 0
    truncated_count = 0
    errors: List[str] = []

    def consume(name: str, size: int, reader: Any) -> bool:
        nonlocal total_bytes, truncated_count
        if not is_text_path(name) or total_bytes >= max_total_bytes:
            return total_bytes < max_total_bytes
        truncated = size > max_file_bytes
        amount = min(size, max_file_bytes, max_total_bytes - total_bytes)
        try:
            data = reader(amount)
        except Exception as error:
            errors.append(f"read_error:{name}:{error}")
            return True
        total_bytes += len(data)
        if truncated or amount < size:
            truncated_count += 1
        text = data.decode("utf-8", errors="ignore")
        files.append(SourceFile(name, strip_comments(text, Path(name).suffix.lower()), Path(name).suffix.lower(), truncated or amount < size))
        return total_bytes < max_total_bytes

    try:
        if zipfile.is_zipfile(archive):
            with zipfile.ZipFile(archive) as zipped:
                for item in zipped.infolist():
                    if item.is_dir():
                        continue
                    with zipped.open(item) as stream:
                        keep_going = consume(item.filename, item.file_size, stream.read)
                    if not keep_going:
                        break
        elif tarfile.is_tarfile(archive):
            with tarfile.open(archive, "r:*") as tarred:
                for item in tarred:
                    if not item.isfile():
                        continue
                    stream = tarred.extractfile(item)
                    if stream is None:
                        continue
                    with stream:
                        keep_going = consume(item.name, item.size, stream.read)
                    if not keep_going:
                        break
        else:
            errors.append("unsupported_archive")
    except Exception as error:
        errors.append(f"archive_error:{error}")
    return files, total_bytes, truncated_count, errors


def entry_matches(entry: Dict[str, Any], source: SourceFile) -> bool:
    name_lower = source.path.lower()
    extensions = [str(ext).lower() for ext in entry.get("file_extensions", [])]
    if extensions and not any(name_lower.endswith(ext) for ext in extensions):
        return False
    text = source.text
    if any(str(required) not in text for required in entry.get("required_all", [])):
        return False
    required_any = entry.get("required_any", [])
    if required_any and not any(str(required) in text for required in required_any):
        return False
    compiled = [re.compile(pattern, re.MULTILINE) for pattern in entry.get("regexes", [])]
    results = [pattern.search(text) is not None for pattern in compiled]
    if not results:
        return False
    return all(results) if entry.get("regex_mode") == "all" else any(results)


def matching_ranges(text: str, engine: str, method: str) -> List[Scope]:
    scopes: List[Scope] = []
    if engine == "godot":
        pattern = re.compile(rf"(?m)^(?P<indent>[ \t]*)func\s+{re.escape(method)}\s*\([^\n]*\)[^\n]*:\s*(?:\n|$)")
        matches = list(pattern.finditer(text))
        for match in matches:
            indent = len(match.group("indent").expandtabs(4))
            end = len(text)
            for line_match in re.finditer(r"(?m)^(?P<indent>[ \t]*)(?P<body>\S.*)?$", text[match.end():]):
                line = text[match.end() + line_match.start():match.end() + line_match.end()]
                if not line.strip():
                    continue
                line_indent = len(line_match.group("indent").expandtabs(4))
                if line_indent <= indent:
                    end = match.end() + line_match.start()
                    break
            scopes.append(Scope(match.start(), end, "method", method))
        return scopes

    pattern = re.compile(
        rf"\b{re.escape(method)}\s*\([^;{{}}]*\)\s*(?:(?:const|override|final|noexcept|async|sealed)\s*)*\{{",
        re.MULTILINE,
    )
    for match in pattern.finditer(text):
        open_brace = text.find("{", match.start(), match.end())
        close_brace = matching_brace(text, open_brace)
        if close_brace is not None:
            scopes.append(Scope(match.start(), close_brace + 1, "method", method))
    return scopes


def matching_brace(text: str, opening: int) -> Optional[int]:
    depth = 0
    quote = ""
    escaped = False
    for index in range(opening, len(text)):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            continue
        if char in {'"', "'"}:
            quote = char
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    return None


def all_function_ranges(text: str) -> List[Scope]:
    function = re.compile(
        r"(?m)^[ \t]*(?:[\w:<>,*&~\[\].]+\s+)*(?:[A-Za-z_]\w*\s*::\s*)*(?P<name>[A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:(?:const|override|final|noexcept|async|sealed)\s*)*\{"
    )
    ranges: List[Scope] = []
    for match in function.finditer(text):
        opening = text.find("{", match.start(), match.end())
        closing = matching_brace(text, opening)
        if closing is not None:
            ranges.append(Scope(match.start(), closing + 1, "method", match.group("name")))
    return ranges


def resolve_scopes(entry: Dict[str, Any], source: SourceFile, all_files: Sequence[SourceFile], engine: str) -> List[Tuple[SourceFile, Scope]]:
    imp = str(entry.get("imp", ""))
    method = imp.rsplit(".", 1)[-1]
    direct = matching_ranges(source.text, engine, method)
    if direct:
        return [(source, scope) for scope in direct]

    if imp == "GDExtension.entry_symbol":
        scopes = []
        for match in re.finditer(r"\bentry_symbol\b", source.text):
            line_start = source.text.rfind("\n", 0, match.start()) + 1
            line_end = source.text.find("\n", match.end())
            line_end = len(source.text) if line_end < 0 else line_end
            scopes.append((source, Scope(line_start, line_end, "configuration", "entry_symbol")))
        return scopes

    if imp == "UBT.PreBuildSteps":
        scopes = []
        for match in re.finditer(r"\bPreBuildSteps\b", source.text):
            line_start = source.text.rfind("\n", 0, match.start()) + 1
            line_end = source.text.find("\n", match.end())
            line_end = len(source.text) if line_end < 0 else line_end
            scopes.append((source, Scope(line_start, line_end, "configuration", "PreBuildSteps")))
        return scopes

    if engine == "ue5":
        ranges = all_function_ranges(source.text)
        output: List[Tuple[SourceFile, Scope]] = []
        for imp_match in re.finditer(rf"\b{re.escape(method)}\b", source.text):
            containing = [scope for scope in ranges if scope.start <= imp_match.start() < scope.end]
            if containing:
                smallest = min(containing, key=lambda scope: scope.end - scope.start)
                output.append((source, smallest))
            nearby = source.text[max(0, imp_match.start() - 120):min(len(source.text), imp_match.end() + 640)]
            handlers = set(re.findall(r"&\s*(?:[A-Za-z_][\w:]*::)?([A-Za-z_]\w*)\s*[,)]", nearby))
            for handler in handlers:
                for other in all_files:
                    for handler_scope in matching_ranges(other.text, engine, handler):
                        output.append((other, handler_scope))
        unique: Dict[Tuple[str, int, int], Tuple[SourceFile, Scope]] = {}
        for file, scope in output:
            unique[(file.path, scope.start, scope.end)] = (file, scope)
        return list(unique.values())

    return []


def line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def analyze_package(row: Dict[str, str], archive: Optional[Path], max_file_bytes: int, max_total_bytes: int) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    engine = row.get("engine", "").lower()
    base = {
        "engine": engine,
        "pkg_id": row.get("pkg_id", ""),
        "name": row.get("name", ""),
        "source_url": row.get("source_url", ""),
        "download_url": row.get("download_url", ""),
    }
    if archive is None or not archive.is_file():
        return [], {**base, "archive": str(archive or ""), "files_scanned": 0, "bytes_scanned": 0, "truncated_files": 0, "matched_imps": 0, "unresolved_imps": "", "capability_count": 0, "capabilities": "", "scan_errors": "archive_missing"}

    files, bytes_scanned, truncated_files, errors = read_archive(archive, max_file_bytes, max_total_bytes)
    entries = [entry for entry in imp_catalog() if str(entry.get("engine", "")).lower() == engine]
    matched: List[Tuple[Dict[str, Any], SourceFile]] = []
    for source in files:
        for entry in entries:
            if entry_matches(entry, source):
                matched.append((entry, source))

    evidence: List[Dict[str, Any]] = []
    unresolved: set = set()
    for entry, source in matched:
        imp_name = str(entry.get("imp", ""))
        scopes = resolve_scopes(entry, source, files, engine)
        if not scopes:
            unresolved.add(f"{imp_name}@{source.path}")
            continue
        for scope_file, scope in scopes:
            scoped_text = scope_file.text[scope.start:scope.end]
            emitted: set = set()
            for capability, pattern, reason in COMPILED_CAPABILITIES:
                for capability_match in pattern.finditer(scoped_text):
                    absolute_offset = scope.start + capability_match.start()
                    line = line_number(scope_file.text, absolute_offset)
                    line_start = scope_file.text.rfind("\n", 0, absolute_offset) + 1
                    line_end = scope_file.text.find("\n", absolute_offset)
                    line_end = len(scope_file.text) if line_end < 0 else line_end
                    snippet = " ".join(scope_file.text[line_start:line_end].strip().split())[:300]
                    key = (scope_file.path, imp_name, capability, line, capability_match.group(0))
                    if key in emitted:
                        continue
                    emitted.add(key)
                    evidence.append({
                        **base,
                        "script": scope_file.path,
                        "imp": imp_name,
                        "capability_class": capability,
                        "capability_name": CAPABILITY_NAMES[capability],
                        "evidence_token": capability_match.group(0),
                        "reason": reason,
                        "line": line,
                        "scope_kind": scope.kind,
                        "scope_name": scope.label,
                        "evidence": snippet,
                        "archive": str(archive),
                    })
            if imp_name == "UBT.PreBuildSteps":
                match = re.search(r"\bPreBuildSteps\b", scoped_text)
                if match:
                    absolute_offset = scope.start + match.start()
                    line_start = scope_file.text.rfind("\n", 0, absolute_offset) + 1
                    line_end = scope_file.text.find("\n", absolute_offset)
                    line_end = len(scope_file.text) if line_end < 0 else line_end
                    evidence.append({
                        **base,
                        "script": scope_file.path,
                        "imp": imp_name,
                        "capability_class": "P_ps",
                        "capability_name": CAPABILITY_NAMES["P_ps"],
                        "evidence_token": "PreBuildSteps",
                        "reason": "Unreal build step configuration invokes an external command",
                        "line": line_number(scope_file.text, absolute_offset),
                        "scope_kind": scope.kind,
                        "scope_name": scope.label,
                        "evidence": " ".join(scope_file.text[line_start:line_end].strip().split())[:300],
                        "archive": str(archive),
                    })
            if imp_name == "GDExtension.entry_symbol" and not any(item["imp"] == imp_name and item["script"] == scope_file.path and item["capability_class"] == "P_dl" for item in evidence):
                match = re.search(r"\bentry_symbol\b", scoped_text)
                if match:
                    absolute_offset = scope.start + match.start()
                    line_start = scope_file.text.rfind("\n", 0, absolute_offset) + 1
                    line_end = scope_file.text.find("\n", absolute_offset)
                    line_end = len(scope_file.text) if line_end < 0 else line_end
                    evidence.append({
                        **base,
                        "script": scope_file.path,
                        "imp": imp_name,
                        "capability_class": "P_dl",
                        "capability_name": CAPABILITY_NAMES["P_dl"],
                        "evidence_token": "entry_symbol",
                        "reason": "GDExtension entry point activates native extension code",
                        "line": line_number(scope_file.text, absolute_offset),
                        "scope_kind": scope.kind,
                        "scope_name": scope.label,
                        "evidence": " ".join(scope_file.text[line_start:line_end].strip().split())[:300],
                        "archive": str(archive),
                    })

    capabilities = sorted({item["capability_class"] for item in evidence})
    summary = {
        **base,
        "archive": str(archive),
        "files_scanned": len(files),
        "bytes_scanned": bytes_scanned,
        "truncated_files": truncated_files,
        "matched_imps": len({str(entry.get("imp", "")) for entry, _ in matched}),
        "unresolved_imps": ";".join(sorted(unresolved)),
        "capability_count": len(capabilities),
        "capabilities": ";".join(capabilities),
        "scan_errors": ";".join(errors),
    }
    return evidence, summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages", default="outputs_unified/packages_scanned.csv")
    parser.add_argument("--cache-dir", default=".cache_archives")
    parser.add_argument("--godot-cache-dir", default=".cache_archives_godot")
    parser.add_argument("--out-dir", default="outputs_final_impguard")
    parser.add_argument("--max-file-bytes", type=int, default=4_000_000)
    parser.add_argument("--max-total-bytes", type=int, default=90_000_000)
    parser.add_argument("--engine", choices=("unity", "ue5", "godot"))
    args = parser.parse_args()

    package_path = Path(args.packages).resolve()
    if not package_path.is_file():
        raise SystemExit(f"Package CSV not found: {package_path}")
    rows = read_csv(package_path)
    if args.engine:
        rows = [row for row in rows if row.get("engine", "").lower() == args.engine]

    cache_dirs = [Path(args.cache_dir).resolve(), Path(args.godot_cache_dir).resolve()]
    evidence_rows: List[Dict[str, Any]] = []
    summary_rows: List[Dict[str, Any]] = []
    for row in rows:
        engine = row.get("engine", "").lower()
        archive = locate_archive(engine, row.get("download_url", ""), cache_dirs)
        evidence, summary = analyze_package(row, archive, args.max_file_bytes, args.max_total_bytes)
        evidence_rows.extend(evidence)
        summary_rows.append(summary)

    evidence_rows.sort(key=lambda item: (item["engine"], item["pkg_id"], item["script"], item["imp"], item["capability_class"], int(item["line"])))
    summary_rows.sort(key=lambda item: (item["engine"], item["pkg_id"]))
    out_dir = Path(args.out_dir).resolve()
    write_csv(
        out_dir / "impguard_evidence.csv",
        evidence_rows,
        ["engine", "pkg_id", "name", "source_url", "download_url", "script", "imp", "capability_class", "capability_name", "evidence_token", "reason", "line", "scope_kind", "scope_name", "evidence", "archive"],
    )
    write_csv(
        out_dir / "impguard_packages.csv",
        summary_rows,
        ["engine", "pkg_id", "name", "source_url", "download_url", "archive", "files_scanned", "bytes_scanned", "truncated_files", "matched_imps", "unresolved_imps", "capability_count", "capabilities", "scan_errors"],
    )
    print(f"Packages scanned: {len(summary_rows)}")
    print(f"IMP-scoped evidence rows: {len(evidence_rows)}")
    print(f"Evidence report: {out_dir / 'impguard_evidence.csv'}")
    print(f"Package summary: {out_dir / 'impguard_packages.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
