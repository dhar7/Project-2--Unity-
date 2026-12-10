from __future__ import annotations

import argparse
import csv
import hashlib
import os
import re
import sys
import tarfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote, urlparse

import requests
from tqdm import tqdm

csv.field_size_limit(sys.maxsize)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Old"))

from imps_catalog import catalog as imp_catalog

MAX_SOURCE_FILE_BYTES = 2_000_000
CAPABILITY_PATTERNS = {
    "unity": {
        "Cfw": [r"\b(?:File\.(?:WriteAllText|WriteAllBytes|AppendAllText|AppendAllBytes|Delete|Move|Copy)|Directory\.(?:CreateDirectory|Delete|Move)|FileStream)\b"],
        "Cps": [r"\bProcess\.Start\s*\("],
        "Cnet": [r"\b(?:HttpClient|WebClient|UnityWebRequest|Socket|TcpClient|UdpClient|WebRequest)\b"],
        "Cdl": [r"\b(?:Assembly\.(?:Load|LoadFrom|LoadFile)|Type\.GetType|Activator\.CreateInstance|AssemblyLoadContext\.)"],
        "Cam": [r"\b(?:AssetDatabase\.(?:ImportAsset|Refresh|CreateAsset|DeleteAsset|MoveAsset|CopyAsset|SaveAssets)|SaveAndReimport|EditorUtility\.SetDirty)\b"],
    },
    "ue5": {
        "Cfw": [r"\b(?:FFileHelper::Save\w*|IFileManager::Get\(\)\.(?:CreateFileWriter|Delete|Move)|CreateFileW?|std::ofstream|FArchive)\b"],
        "Cps": [r"\b(?:FPlatformProcess::(?:CreateProc|ExecProcess)|system\s*\(|WinExec\s*\(|ShellExecute\w*\s*\()"],
        "Cnet": [r"\b(?:IHttpRequest|FHttpModule|FSocket|FUdpSocketBuilder|FTcpSocketBuilder)\b"],
        "Cdl": [r"\b(?:FModuleManager::LoadModule\w*|StaticLoadClass|StaticLoadObject|LoadClass\s*<|LoadObject\s*<|ProcessEvent\s*\()"],
        "Cam": [r"\b(?:FAssetToolsModule|IAssetTools|AssetCreated\s*\(|PostEditChange\s*\(|SavePackage\s*\(|UFactory)\b"],
    },
    "godot": {
        "Cfw": [r"\b(?:FileAccess\.open\s*\([^\n]*\b(?:WRITE|READ_WRITE|APPEND)\b|DirAccess\.(?:make_dir|remove|rename))"],
        "Cps": [r"\bOS\.(?:execute|create_process)\s*\("],
        "Cnet": [r"\b(?:HTTPClient|HTTPRequest|TCPServer|StreamPeerTCP|StreamPeerUDP|WebSocketPeer)\b"],
        "Cdl": [r"\b(?:load\s*\(|ResourceLoader\.load\s*\(|ClassDB\.instantiate\s*\(|GDExtension)"],
        "Cam": [r"\b(?:EditorFileSystem|ResourceSaver\.save|ResourceImporter|scan_sources\s*\(|EditorInterface\.get_resource_filesystem)\b"],
    },
}


def _sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def _is_github_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == "github.com" or host.endswith(".github.com")


def _normalize_archive_member(name: str) -> str:
    normalized = name
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    return normalized.split("/", 1)[1] if "/" in normalized else normalized


def _download_candidate_archive(
    row: Dict[str, str],
    cache_dir: Path,
    github_token: Optional[str],
) -> Path:
    engine = (row.get("engine") or "").strip()
    full_name = (row.get("full_name") or row.get("pkg_id") or row.get("name") or "").strip()
    branch = (row.get("default_branch") or "").strip() or "HEAD"
    download_url = (row.get("download_url") or "").strip()

    if download_url and not row.get("full_name"):
        url = download_url
        cache_key = _sha1(download_url)
    elif full_name:
        url = f"https://codeload.github.com/{full_name}/zip/refs/heads/{quote(branch, safe='')}"
        cache_key = _sha1(f"{full_name}@{branch}")
    else:
        raise ValueError("Row is missing both download_url and full_name/pkg_id")

    ext = ".tgz" if (url.endswith(".tgz") or url.endswith(".tar.gz") or "tgz" in url or "tarball" in url) else ".zip"

    # Reuse existing cached archives from either IMPGuard or legacy archive caches.
    candidate_paths = [
        cache_dir / f"{cache_key}{ext}",
        cache_dir / f"{cache_key}.zip",
        cache_dir / f"{engine}_{cache_key}{ext}",
    ]
    if engine == "godot":
        candidate_paths.append(cache_dir.parent / ".cache_archives_godot" / f"{engine}_{cache_key}{ext}")
    for existing in candidate_paths:
        if existing.exists():
            return existing

    cache_path = cache_dir / f"{cache_key}{ext}"
    cache_dir.mkdir(parents=True, exist_ok=True)

    headers: Dict[str, str] = {}
    if _is_github_url(url):
        headers["Accept"] = "application/vnd.github+json"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
        if github_token:
            headers["Authorization"] = f"Bearer {github_token}"

    response = requests.get(url, headers=headers or None, timeout=90, stream=True, allow_redirects=True)
    response.raise_for_status()
    partial_path = cache_path.with_suffix(cache_path.suffix + ".part")
    try:
        with partial_path.open("wb") as stream:
            for chunk in response.iter_content(chunk_size=1024 * 256):
                if chunk:
                    stream.write(chunk)
        partial_path.replace(cache_path)
    finally:
        response.close()
        if partial_path.exists():
            partial_path.unlink()
    return cache_path


def _iter_matching_archive_texts(
    archive_path: Path,
    allowed_extensions: set[str],
) -> Iterable[Tuple[str, str, str]]:
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as archive:
            for archive_name in archive.namelist():
                if not archive_name or archive_name.endswith("/"):
                    continue
                script = _normalize_archive_member(archive_name)
                extension = Path(script).suffix.lower()
                if extension not in allowed_extensions:
                    continue
                try:
                    text = archive.read(archive_name)[:MAX_SOURCE_FILE_BYTES].decode("utf-8", errors="ignore")
                except Exception:
                    continue
                if text:
                    yield script, extension, text
    else:
        with tarfile.open(archive_path, "r:*") as archive:
            for member in archive:
                if not member.isfile():
                    continue
                script = _normalize_archive_member(member.name)
                extension = Path(script).suffix.lower()
                if extension not in allowed_extensions:
                    continue
                try:
                    extracted = archive.extractfile(member)
                    if extracted is None:
                        continue
                    with extracted:
                        text = extracted.read(MAX_SOURCE_FILE_BYTES).decode("utf-8", errors="ignore")
                except Exception:
                    continue
                if text:
                    yield script, extension, text


_BRACE_BODY_EXTENSIONS = {".cs", ".h", ".hpp", ".cpp", ".cc", ".cxx", ".target.cs", ".build.cs"}
_INDENT_BODY_EXTENSIONS = {".gd", ".gdscript"}


def _entry_method_name(entry: Dict[str, Any]) -> str:
    tail = entry["imp"].rsplit(".", 1)[-1]
    return tail[:-2] if tail.endswith("()") else tail


def _body_anchor_index(entry: Dict[str, Any]) -> Optional[int]:
    method_name = _entry_method_name(entry)
    if not method_name:
        return None
    for index, pattern in enumerate(entry["regexes"]):
        if method_name in pattern:
            return index
    return None


def _compile_engine_rules() -> Tuple[
    Dict[str, Dict[str, List[Tuple[Dict[str, Any], List[re.Pattern[str]], Optional[int]]]]],
    Dict[str, Dict[str, List[re.Pattern[str]]]],
]:
    signatures_by_engine: Dict[str, Dict[str, List[Tuple[Dict[str, Any], List[re.Pattern[str]], Optional[int]]]]] = {}
    for entry in imp_catalog():
        engine = entry["engine"]
        compiled = [re.compile(pattern, re.MULTILINE) for pattern in entry["regexes"]]
        anchor_index = _body_anchor_index(entry)
        ext_map = signatures_by_engine.setdefault(engine, {})
        for extension in entry["file_extensions"]:
            ext_map.setdefault(extension.lower(), []).append((entry, compiled, anchor_index))

    capabilities_by_engine: Dict[str, Dict[str, List[re.Pattern[str]]]] = {
        engine: {
            capability: [re.compile(pattern, re.MULTILINE) for pattern in patterns]
            for capability, patterns in caps.items()
        }
        for engine, caps in CAPABILITY_PATTERNS.items()
    }
    return signatures_by_engine, capabilities_by_engine


def _find_matching_brace(text: str, open_index: int) -> int:
    depth = 0
    index = open_index
    in_string: Optional[str] = None
    length = len(text)
    while index < length:
        char = text[index]
        if in_string:
            if char == "\\":
                index += 2
                continue
            if char == in_string:
                in_string = None
            index += 1
            continue
        if char in "\"'":
            in_string = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return -1


def _enclosing_brace_span(text: str, pos: int) -> Optional[Tuple[int, int]]:
    depth = 0
    index = pos - 1
    open_index = -1
    while index >= 0:
        char = text[index]
        if char == "}":
            depth += 1
        elif char == "{":
            if depth == 0:
                open_index = index
                break
            depth -= 1
        index -= 1
    if open_index < 0:
        return None
    close_index = _find_matching_brace(text, open_index)
    if close_index < 0:
        return None
    return open_index, close_index + 1


def _brace_body_span(text: str, match_end: int) -> Optional[Tuple[int, int]]:
    window_end = min(len(text), match_end + 500)
    window = text[match_end:window_end]
    brace_pos = window.find("{")
    semicolon_pos = window.find(";")
    if brace_pos != -1 and (semicolon_pos == -1 or brace_pos < semicolon_pos):
        open_index = match_end + brace_pos
        close_index = _find_matching_brace(text, open_index)
        if close_index != -1:
            return open_index, close_index + 1
    return _enclosing_brace_span(text, match_end)


def _gdscript_body_span(text: str, match_start: int) -> Tuple[int, int]:
    line_start = text.rfind("\n", 0, match_start) + 1
    header_prefix = text[line_start:match_start]
    indent = len(header_prefix) - len(header_prefix.lstrip())
    header_line_end = text.find("\n", match_start)
    if header_line_end == -1:
        return line_start, len(text)
    pos = header_line_end + 1
    length = len(text)
    while pos <= length:
        line_end = text.find("\n", pos)
        at_eof = line_end == -1
        if at_eof:
            line_end = length
        line = text[pos:line_end]
        stripped = line.strip()
        if stripped:
            line_indent = len(line) - len(line.lstrip())
            if line_indent <= indent:
                return line_start, pos
        if at_eof:
            return line_start, length
        pos = line_end + 1
    return line_start, length


_ENGINE_SOURCE_ROOTS = {
    "ue5": ("Engine/Source/", "Engine/Plugins/", "Engine/Build/"),
}


def _is_engine_source_script(engine: str, script: str) -> bool:
    roots = _ENGINE_SOURCE_ROOTS.get(engine)
    if not roots:
        return False
    normalized = script.replace("\\", "/")
    return any(normalized == root.rstrip("/") or normalized.startswith(root) or f"/{root}" in normalized for root in roots)


def _capability_scope_span(extension: str, text: str, anchor_match: Optional["re.Match[str]"]) -> Optional[Tuple[int, int]]:
    if anchor_match is None:
        return None
    if extension in _INDENT_BODY_EXTENSIONS:
        return _gdscript_body_span(text, anchor_match.start())
    if extension in _BRACE_BODY_EXTENSIONS:
        return _brace_body_span(text, anchor_match.end())
    return None


def _impguard_package_evidence(
    row: Dict[str, str],
    cache_dir: Path,
    github_token: Optional[str],
    signatures_by_engine: Dict[str, Dict[str, List[Tuple[Dict[str, Any], List[re.Pattern[str]], Optional[int]]]]],
    capabilities_by_engine: Dict[str, Dict[str, List[re.Pattern[str]]]],
) -> Tuple[List[Dict[str, str]], str]:
    try:
        archive_path = _download_candidate_archive(row, cache_dir, github_token)
        engine = (row.get("engine") or "").strip()
        signatures_by_ext = signatures_by_engine.get(engine, {})
        if not signatures_by_ext:
            return [], ""
        capability_regexes = capabilities_by_engine.get(engine, {})
        allowed_extensions = set(signatures_by_ext.keys())

        evidence = set()
        for script, extension, text in _iter_matching_archive_texts(archive_path, allowed_extensions):
            if _is_engine_source_script(engine, script):
                continue
            for entry, compiled, anchor_index in signatures_by_ext[extension]:
                if any(value not in text for value in entry["required_all"]):
                    continue
                if entry["required_any"] and not any(value in text for value in entry["required_any"]):
                    continue
                match_results = [pattern.search(text) for pattern in compiled]
                is_matched = [result is not None for result in match_results]
                if not (all(is_matched) if entry["regex_mode"] == "all" else any(is_matched)):
                    continue
                anchor_match = match_results[anchor_index] if anchor_index is not None else None
                span = _capability_scope_span(extension, text, anchor_match)
                if span is None:
                    continue
                scoped_text = text[span[0]:span[1]]
                for capability, patterns in capability_regexes.items():
                    if any(pattern.search(scoped_text) for pattern in patterns):
                        evidence.add((script, entry["imp"], capability))
        pkg_name = (row.get("full_name") or row.get("pkg_id") or row.get("name") or "").strip()
        pkg_url = (row.get("html_url") or row.get("source_url") or "").strip()
        rows = [{
            "engine": engine,
            "full_name": pkg_name,
            "html_url": pkg_url,
            "script": script,
            "matched_override": imp,
            "capability_class": capability,
            "git_tree_sha": row.get("git_tree_sha", ""),
        } for script, imp, capability in sorted(evidence)]
        return rows, ""
    except Exception as error:
        return [], str(error)


def _load_package_rows(packages_path: Path) -> List[Dict[str, str]]:
    if packages_path.suffix.lower() != ".numbers":
        with packages_path.open("r", newline="", encoding="utf-8-sig") as stream:
            return list(csv.DictReader(stream))

    try:
        from numbers_parser import Document
    except ImportError as error:
        raise ValueError("Reading .numbers workbooks requires numbers-parser. Install it with: .venv/bin/python -m pip install numbers-parser") from error

    document = Document(str(packages_path))
    for sheet in document.sheets:
        for table in sheet.tables:
            values = table.rows(values_only=True)
            if not values:
                continue
            headers = [str(value).strip() if value is not None else "" for value in values[0]]
            if not {"engine", "source_url", "download_url"}.issubset(set(headers)):
                continue
            packages: List[Dict[str, str]] = []
            for values_row in values[1:]:
                row = {
                    header: "" if index >= len(values_row) or values_row[index] is None else str(values_row[index])
                    for index, header in enumerate(headers)
                    if header
                }
                if any(value.strip() for value in row.values()):
                    packages.append(row)
            return packages
    raise ValueError(f"No Numbers table with engine, source_url, and download_url columns found in: {packages_path}")


def run_impguard(
    packages_path: Path,
    cache_dir: Path,
    github_token: Optional[str],
    workers: int = 8,
    engine_filter: Optional[str] = None,
) -> Tuple[List[Dict[str, str]], int, int]:
    packages = _load_package_rows(packages_path)
    if engine_filter:
        target = engine_filter.strip().lower()
        packages = [row for row in packages if (row.get("engine") or "").strip().lower() == target]
    if not packages:
        raise ValueError(f"No packages to scan in: {packages_path}")

    signatures_by_engine, capabilities_by_engine = _compile_engine_rules()
    evidence_rows: List[Dict[str, str]] = []
    scan_errors = 0

    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures = [
            executor.submit(
                _impguard_package_evidence,
                row,
                cache_dir,
                github_token,
                signatures_by_engine,
                capabilities_by_engine,
            )
            for row in packages
        ]
        for future in tqdm(as_completed(futures), total=len(futures), desc="IMPGuard", unit="pkg"):
            package_rows, error = future.result()
            if error:
                scan_errors += 1
            evidence_rows.extend(package_rows)

    return evidence_rows, len(packages), scan_errors


def find_latest_packages_csv(directory: Path) -> Path:
    candidates = (
        list(directory.glob("packages_scanned*.csv"))
        + list(directory.glob("package_scanned*.csv"))
        + list(Path.cwd().glob("packages_scanned*.csv"))
        + list(Path.cwd().glob("package_scanned*.csv"))
    )
    candidates = sorted(set(candidates), key=lambda path: path.stat().st_mtime, reverse=True)
    fallback = None
    for candidate in candidates:
        try:
            with candidate.open("r", newline="", encoding="utf-8-sig") as stream:
                fields = set(next(csv.reader(stream), []))
            if {"full_name", "git_tree_sha", "default_branch"}.issubset(fields):
                return candidate
            if fields and fallback is None:
                fallback = candidate
        except OSError:
            continue
    if fallback is not None:
        return fallback
    raise FileNotFoundError(f"No packages_scanned.csv was found in {directory}")


def find_next_evidence_csv(directory: Path) -> Path:
    index = 1
    while True:
        candidate = directory / f"impguard_evidence_{index}.csv"
        if not candidate.exists():
            return candidate
        index += 1


def write_evidence_csv(evidence_rows: List[Dict[str, str]], output_path: Path) -> None:
    fieldnames = ["engine", "full_name", "html_url", "script", "matched_override", "capability_class", "git_tree_sha"]
    with output_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for row in evidence_rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def print_impguard_results(evidence_rows: List[Dict[str, str]], total_scanned: int, scan_errors: int) -> None:
    grouped: Dict[Tuple[str, str, str], Dict[Tuple[str, str], List[str]]] = {}
    for row in evidence_rows:
        pkg_key = (row["engine"], row["full_name"], row["html_url"])
        hit_key = (row["script"], row["matched_override"])
        caps = grouped.setdefault(pkg_key, {}).setdefault(hit_key, [])
        if row["capability_class"] not in caps:
            caps.append(row["capability_class"])

    sorted_pkgs = sorted(grouped.keys(), key=lambda item: (item[0], item[1].lower()))

    if not sorted_pkgs:
        print("\nNo flagged packages found.", flush=True)
        return

    print("\nFlagged packages:", flush=True)
    for pkg_key in sorted_pkgs:
        engine, pkg_name, pkg_url = pkg_key
        header = f"[{engine}] {pkg_name}"
        if pkg_url:
            header += f" | {pkg_url}"
        print(header, flush=True)
        for (script, matched_override), caps in sorted(grouped[pkg_key].items()):
            print(f"   - {script} | {matched_override} | {', '.join(sorted(caps))}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Run IMPGuard static analysis on packages from CSV or Apple Numbers input.")
    ap.add_argument(
        "--packages-in",
        type=str,
        default="",
        help="Input package CSV or Apple Numbers workbook for IMPGuard; defaults to the newest packages_scanned*.csv",
    )
    ap.add_argument(
        "--cache",
        "--validation-cache",
        dest="cache",
        type=str,
        default=str(Path(__file__).resolve().parent / ".cache_validation"),
        help="Cache directory for downloaded package archives",
    )
    ap.add_argument(
        "--workers",
        "--impguard-workers",
        dest="workers",
        type=int,
        default=8,
        help="Parallel workers for IMPGuard scanning (default: 8)",
    )
    ap.add_argument(
        "--engine",
        type=str,
        default="",
        help="Optional engine filter (unity, ue5, or godot)",
    )
    ap.add_argument(
        "--github-token",
        type=str,
        default=os.environ.get("GITHUB_TOKEN", ""),
        help="GitHub token (or set env GITHUB_TOKEN)",
    )
    args = ap.parse_args()

    github_token = args.github_token.strip() or None
    try:
        packages_input = (
            Path(args.packages_in).resolve()
            if args.packages_in
            else find_latest_packages_csv(Path(__file__).resolve().parent)
        )
        print(f"IMPGuard started using {packages_input}", flush=True)
        evidence_rows, total_scanned, scan_errors = run_impguard(
            packages_input,
            Path(args.cache).resolve(),
            github_token,
            max(1, args.workers),
            engine_filter=args.engine.strip() or None,
        )
    except Exception as error:
        print(f"ERROR: IMPGuard analysis failed: {error}", file=sys.stderr)
        return 2

    print_impguard_results(evidence_rows, total_scanned, scan_errors)
    output_csv = find_next_evidence_csv(Path(__file__).resolve().parent)
    write_evidence_csv(evidence_rows, output_csv)
    print(f"\nWrote {len(evidence_rows)} evidence rows to {output_csv}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
