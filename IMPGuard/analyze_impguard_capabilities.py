#!/usr/bin/env python3
"""
Deep capability-class analysis for IMPGuard flagged candidates.

Scans source archives for all flagged packages and maps observed behavior to:
  - P_fw: file-write
  - P_ps: process-spawn
  - P_net: network
  - P_dl: dynamic-loading
  - P_am: asset-mutation
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import tarfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class CapabilityPattern:
    capability: str  # P_fw | P_ps | P_net | P_dl | P_am
    regex: str
    reason: str


PATTERNS: Sequence[CapabilityPattern] = [
    # P_fw (file-write / local file mutation)
    CapabilityPattern("P_fw", r"\bFile\.Write(?:AllText|AllBytes|Text|Bytes)?\s*\(", "C# file write API"),
    CapabilityPattern("P_fw", r"\bFile\.Delete\s*\(", "C# file deletion API"),
    CapabilityPattern("P_fw", r"\bDirectory\.Delete\s*\(", "C# directory deletion API"),
    CapabilityPattern("P_fw", r"\bFileAccess\.open\s*\([^,\n]+,\s*FileAccess\.(?:WRITE|READ_WRITE)\b", "Godot write-mode file open"),
    CapabilityPattern("P_fw", r"\bDirAccess\.(?:remove|remove_absolute|rename)\s*\(", "Godot file/directory mutation API"),
    CapabilityPattern("P_fw", r"\bstd::ofstream\b", "C++ file output stream"),
    CapabilityPattern("P_fw", r"\bfopen\s*\([^,\n]+,\s*\"[wa]\+?b?\"\s*\)", "C fopen write mode"),
    # P_ps (process spawn / shell dispatch)
    CapabilityPattern("P_ps", r"\bSystem\.Diagnostics\.Process\.Start\s*\(", ".NET process spawn"),
    CapabilityPattern("P_ps", r"\bProcess\.Start\s*\(", ".NET process spawn"),
    CapabilityPattern("P_ps", r"\bFPlatformProcess::(?:CreateProc|ExecProcess)\b", "UE process execution API"),
    CapabilityPattern("P_ps", r"\bsystem\s*\(", "system() shell dispatch"),
    CapabilityPattern("P_ps", r"\bWinExec\s*\(", "WinExec process execution"),
    CapabilityPattern("P_ps", r"\bOS\.(?:execute|create_process)\s*\(", "Godot process execution API"),
    CapabilityPattern("P_ps", r"\bsubprocess\.(?:run|Popen|call)\s*\(", "Python subprocess API"),
    # P_net (network / outbound communication)
    CapabilityPattern("P_net", r"\bUnityWebRequest\b", "Unity HTTP client API"),
    CapabilityPattern("P_net", r"\bHttpClient\b", ".NET HTTP client API"),
    CapabilityPattern("P_net", r"\bWebClient\b", ".NET WebClient API"),
    CapabilityPattern("P_net", r"\bIHttpRequest\b", "UE HTTP request API"),
    CapabilityPattern("P_net", r"\bFHttpModule\b", "UE HTTP module"),
    CapabilityPattern("P_net", r"\bHTTPClient\b", "Godot HTTP client"),
    CapabilityPattern("P_net", r"\bHTTPRequest\b", "Godot HTTP request"),
    CapabilityPattern("P_net", r"\b(?:TcpClient|UdpClient|Socket)\b", "Socket-level networking API"),
    CapabilityPattern("P_net", r"\brequests\.(?:get|post|put|delete|request)\s*\(", "Python requests outbound HTTP"),
    # P_dl (dynamic loading / runtime activation)
    CapabilityPattern("P_dl", r"\bAssembly\.Load(?:From|File)?\s*\(", ".NET runtime assembly loading"),
    CapabilityPattern("P_dl", r"\bType\.GetType\s*\(", ".NET runtime type lookup"),
    CapabilityPattern("P_dl", r"\bActivator\.CreateInstance\s*\(", ".NET reflective object creation"),
    CapabilityPattern("P_dl", r"\bLoadLibrary(?:A|W)?\s*\(", "Native dynamic library load"),
    CapabilityPattern("P_dl", r"\bdlopen\s*\(", "POSIX dynamic library load"),
    CapabilityPattern("P_dl", r"\bFModuleManager::LoadModule(?:Checked)?\b", "UE module runtime load"),
    CapabilityPattern("P_dl", r"\bResourceLoader\.load\s*\(", "Godot runtime resource load"),
    CapabilityPattern("P_dl", r"\bGD\.load\s*\(", "Godot runtime resource load"),
    # P_am (asset-mutation: import/refresh/register/rewrite asset state)
    CapabilityPattern("P_am", r"\bAssetDatabase\.(?:ImportAsset|Refresh|CreateAsset|DeleteAsset|MoveAsset|SaveAssets|RenameAsset)\b", "Unity asset database mutation API"),
    CapabilityPattern("P_am", r"\bOnPostprocessAllAssets\s*\(", "Unity asset import callback"),
    CapabilityPattern("P_am", r"\bOnPreprocessBuild\s*\(", "Unity pre-build callback"),
    CapabilityPattern("P_am", r"\bOnPostprocessBuild\s*\(", "Unity post-build callback"),
    CapabilityPattern("P_am", r"\bfunc\s+_import\s*\(", "Godot importer callback"),
    CapabilityPattern("P_am", r"\bfunc\s+_export_begin\s*\(", "Godot export callback"),
    CapabilityPattern("P_am", r"\bResourceSaver\.save\s*\(", "Godot asset/resource save API"),
    CapabilityPattern("P_am", r"\badd_export_plugin\s*\(", "Godot export plugin registration"),
    CapabilityPattern("P_am", r"\badd_import_plugin\s*\(", "Godot import plugin registration"),
    CapabilityPattern("P_am", r"\bFEditorDelegates::OnAsset(?:PreImport|PostImport|ReImport|PostLODImport)\b", "UE asset import delegate"),
    CapabilityPattern("P_am", r"\bPreBuildSteps\b", "UE build step mutation surface"),
]

COMPILED_PATTERNS = [
    (p, re.compile(p.regex, re.IGNORECASE | re.MULTILINE)) for p in PATTERNS
]

TEXT_EXTENSIONS = {
    ".cs",
    ".cpp",
    ".cc",
    ".cxx",
    ".c",
    ".h",
    ".hpp",
    ".gd",
    ".gdscript",
    ".py",
    ".js",
    ".ts",
    ".java",
    ".xml",
    ".json",
    ".uplugin",
    ".uproject",
    ".ini",
    ".toml",
    ".yaml",
    ".yml",
    ".sh",
    ".bat",
    ".ps1",
}

CAPABILITY_LABEL = {
    "P_fw": "file-write",
    "P_ps": "process-spawn",
    "P_net": "network",
    "P_dl": "dynamic-loading",
    "P_am": "asset-mutation",
}

CAPABILITY_REASON = {
    "P_fw": "writes/deletes local files or directories",
    "P_ps": "spawns external processes or dispatches shell commands",
    "P_net": "uses outbound networking APIs (HTTP/socket clients)",
    "P_dl": "activates code/resources dynamically at runtime",
    "P_am": "modifies or hooks project asset/build state",
}


def _safe_mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write_csv(path: Path, rows: Sequence[Dict[str, Any]], fields: Sequence[str]) -> None:
    _safe_mkdir(path.parent)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(fields))
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def _archive_ext(url: str) -> str:
    u = url.lower()
    if u.endswith(".zip") or "zipball" in u:
        return ".zip"
    if u.endswith(".tar") or u.endswith(".tgz") or ".tar.gz" in u or "tarball" in u:
        return ".tgz"
    return ".zip"


def _archive_path(engine: str, url: str, cache_dir: Path, godot_cache_dir: Path) -> Path:
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()
    ext = _archive_ext(url)
    if engine == "godot":
        p = godot_cache_dir / f"godot_{h}{ext}"
        if p.exists():
            return p
        return cache_dir / f"godot_{h}{ext}"
    return cache_dir / f"{engine}_{h}{ext}"


def _remove_c_like_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.DOTALL)
    out: List[str] = []
    for line in text.splitlines():
        idx = line.find("//")
        if idx >= 0:
            line = line[:idx]
        out.append(line)
    return "\n".join(out)


def _remove_hash_comments(text: str) -> str:
    out: List[str] = []
    for line in text.splitlines():
        in_single = False
        in_double = False
        escaped = False
        cut = None
        for i, ch in enumerate(line):
            if escaped:
                escaped = False
                continue
            if ch == "\\":
                escaped = True
                continue
            if ch == "'" and not in_double:
                in_single = not in_single
                continue
            if ch == '"' and not in_single:
                in_double = not in_double
                continue
            if ch == "#" and not in_single and not in_double:
                cut = i
                break
        out.append(line[:cut] if cut is not None else line)
    return "\n".join(out)


def _strip_comments(text: str, ext: str) -> str:
    ext = ext.lower()
    if ext in {".cs", ".cpp", ".cc", ".cxx", ".c", ".h", ".hpp", ".java", ".js", ".ts", ".gd", ".gdscript"}:
        text = _remove_c_like_comments(text)
    if ext in {".gd", ".gdscript", ".py", ".yaml", ".yml", ".toml"}:
        text = _remove_hash_comments(text)
    return text


def _iter_archive_files(
    archive_path: Path,
    max_file_bytes: int,
    max_total_bytes: int,
) -> Iterator[Tuple[str, str, bool]]:
    # yields: (path, text, truncated)
    total = 0
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                ext = Path(info.filename).suffix.lower()
                if ext not in TEXT_EXTENSIONS:
                    continue
                if total >= max_total_bytes:
                    break
                truncated = info.file_size > max_file_bytes
                read_size = max_file_bytes if truncated else info.file_size
                try:
                    with zf.open(info, "r") as f:
                        data = f.read(read_size)
                except Exception:
                    continue
                total += len(data)
                yield info.filename, data.decode("utf-8", errors="ignore"), truncated
        return

    if tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path, "r:*") as tf:
            for m in tf.getmembers():
                if not m.isfile():
                    continue
                ext = Path(m.name).suffix.lower()
                if ext not in TEXT_EXTENSIONS:
                    continue
                if total >= max_total_bytes:
                    break
                truncated = m.size > max_file_bytes
                read_size = max_file_bytes if truncated else m.size
                try:
                    fp = tf.extractfile(m)
                    if fp is None:
                        continue
                    data = fp.read(read_size)
                except Exception:
                    continue
                total += len(data)
                yield m.name, data.decode("utf-8", errors="ignore"), truncated
        return


def _scan_package_archive(
    archive_path: Path,
    max_file_bytes: int,
    max_total_bytes: int,
    stop_when_all_found: bool,
) -> Dict[str, Any]:
    capability_hits: Dict[str, int] = {k: 0 for k in CAPABILITY_LABEL.keys()}
    capability_files: Dict[str, set] = {k: set() for k in CAPABILITY_LABEL.keys()}
    capability_evidence: Dict[str, List[Dict[str, Any]]] = {k: [] for k in CAPABILITY_LABEL.keys()}
    files_scanned = 0
    bytes_scanned = 0
    truncated_files = 0
    errors: List[str] = []

    if not archive_path.exists():
        return {
            "capability_hits": capability_hits,
            "capability_files": capability_files,
            "capability_evidence": capability_evidence,
            "files_scanned": 0,
            "bytes_scanned": 0,
            "truncated_files": 0,
            "errors": [f"archive_missing:{archive_path}"],
        }

    try:
        for rel, text, truncated in _iter_archive_files(archive_path, max_file_bytes, max_total_bytes):
            files_scanned += 1
            bytes_scanned += len(text.encode("utf-8", errors="ignore"))
            if truncated:
                truncated_files += 1
            ext = Path(rel).suffix.lower()
            cleaned = _strip_comments(text, ext)
            raw_lines = text.splitlines()

            for pat, rx in COMPILED_PATTERNS:
                for m in rx.finditer(cleaned):
                    cap = pat.capability
                    capability_hits[cap] += 1
                    capability_files[cap].add(rel)
                    if len(capability_evidence[cap]) < 8:
                        line_no = cleaned.count("\n", 0, m.start()) + 1
                        line_txt = raw_lines[line_no - 1].strip() if 0 < line_no <= len(raw_lines) else ""
                        capability_evidence[cap].append(
                            {
                                "file": rel,
                                "line": line_no,
                                "token": m.group(0),
                                "reason": pat.reason,
                                "line_text": line_txt[:220],
                            }
                        )
            if stop_when_all_found and all(len(capability_files[c]) > 0 for c in CAPABILITY_LABEL.keys()):
                break
    except Exception as e:
        errors.append(f"scan_error:{e}")

    return {
        "capability_hits": capability_hits,
        "capability_files": capability_files,
        "capability_evidence": capability_evidence,
        "files_scanned": files_scanned,
        "bytes_scanned": bytes_scanned,
        "truncated_files": truncated_files,
        "errors": errors,
    }


def _scan_one(
    row: Dict[str, str],
    package_idx: Dict[Tuple[str, str], Dict[str, str]],
    cache_dir: Path,
    godot_cache_dir: Path,
    max_file_bytes: int,
    max_total_bytes: int,
    stop_when_all_found: bool,
) -> Dict[str, Any]:
    engine = row.get("engine", "")
    pkg_id = row.get("pkg_id", "")
    pkg = package_idx.get((engine, pkg_id), {})
    download_url = pkg.get("download_url", "")
    archive = _archive_path(engine, download_url, cache_dir, godot_cache_dir) if download_url else None

    if not download_url:
        return {
            **row,
            "download_url": "",
            "scan_errors": "missing_download_url",
            "files_scanned": 0,
            "bytes_scanned": 0,
            "truncated_files": 0,
            **{k: 0 for k in CAPABILITY_LABEL.keys()},
            "capability_reason_summary": "",
            "capability_evidence_json": "{}",
        }

    scanned = _scan_package_archive(
        archive_path=archive,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
        stop_when_all_found=stop_when_all_found,
    )

    capability_bool = {
        cap: 1 if len(scanned["capability_files"][cap]) > 0 else 0
        for cap in CAPABILITY_LABEL.keys()
    }
    reason_summary = [
        f"{cap}({CAPABILITY_LABEL[cap]}): {CAPABILITY_REASON[cap]}"
        for cap in CAPABILITY_LABEL.keys()
        if capability_bool[cap] == 1
    ]
    evidence_json = {
        cap: scanned["capability_evidence"][cap]
        for cap in CAPABILITY_LABEL.keys()
        if scanned["capability_evidence"][cap]
    }

    return {
        **row,
        "download_url": download_url,
        "scan_errors": ";".join(scanned["errors"]),
        "files_scanned": scanned["files_scanned"],
        "bytes_scanned": scanned["bytes_scanned"],
        "truncated_files": scanned["truncated_files"],
        **capability_bool,
        "capability_reason_summary": " | ".join(reason_summary),
        "capability_evidence_json": json.dumps(evidence_json, ensure_ascii=False),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", type=str, default="outputs_unified/suspicious_candidates.csv")
    ap.add_argument("--packages", type=str, default="outputs_unified/packages_scanned.csv")
    ap.add_argument("--out-dir", type=str, default="outputs_unified_capability")
    ap.add_argument("--cache-dir", type=str, default=".cache_archives")
    ap.add_argument("--godot-cache-dir", type=str, default=".cache_archives_godot")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-file-bytes", type=int, default=4_000_000)
    ap.add_argument("--max-total-bytes", type=int, default=90_000_000)
    ap.add_argument("--stop-when-all-found", action="store_true")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    cache_dir = Path(args.cache_dir).resolve()
    godot_cache_dir = Path(args.godot_cache_dir).resolve()

    candidates = _read_csv(Path(args.candidates))
    packages = _read_csv(Path(args.packages))
    package_idx = {(r.get("engine", ""), r.get("pkg_id", "")): r for r in packages}

    rows: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [
            ex.submit(
                _scan_one,
                row,
                package_idx,
                cache_dir,
                godot_cache_dir,
                args.max_file_bytes,
                args.max_total_bytes,
                args.stop_when_all_found,
            )
            for row in candidates
        ]
        for fut in as_completed(futs):
            rows.append(fut.result())

    rows.sort(key=lambda r: (r.get("engine", ""), r.get("pkg_id", "")))

    matrix_fields = [
        "engine",
        "pkg_id",
        "name",
        "source_url",
        "imps",
        "suspicious_files",
        "download_url",
        "P_fw",
        "P_ps",
        "P_net",
        "P_dl",
        "P_am",
        "capability_reason_summary",
        "files_scanned",
        "bytes_scanned",
        "truncated_files",
        "scan_errors",
        "capability_evidence_json",
    ]
    _write_csv(out_dir / "package_capability_matrix.csv", rows, matrix_fields)

    total = len(rows)
    summary_rows: List[Dict[str, Any]] = []
    for cap in ["P_fw", "P_ps", "P_net", "P_dl", "P_am"]:
        hit_rows = [r for r in rows if int(r.get(cap, 0)) == 1]
        count = len(hit_rows)
        percent = (100.0 * count / total) if total else 0.0

        # Sample IMPs and packages for concrete reasoning.
        imp_counter: Dict[str, int] = {}
        for r in hit_rows:
            for imp in [x for x in r.get("imps", "").split(";") if x.strip()]:
                imp_counter[imp] = imp_counter.get(imp, 0) + 1
        top_imps = sorted(imp_counter.items(), key=lambda x: (-x[1], x[0]))[:5]
        top_imps_str = "; ".join([f"{imp} ({n})" for imp, n in top_imps])

        sample_pkgs = [f"{r.get('engine')}:{r.get('pkg_id')}" for r in hit_rows[:6]]
        summary_rows.append(
            {
                "capability_class": cap,
                "capability_name": CAPABILITY_LABEL[cap],
                "packages_flagged": count,
                "percent_of_60": f"{percent:.2f}",
                "reason_flagged": CAPABILITY_REASON[cap],
                "common_imps_in_flagged_packages": top_imps_str,
                "sample_packages": "; ".join(sample_pkgs),
            }
        )

    _write_csv(
        out_dir / "capability_summary.csv",
        summary_rows,
        [
            "capability_class",
            "capability_name",
            "packages_flagged",
            "percent_of_60",
            "reason_flagged",
            "common_imps_in_flagged_packages",
            "sample_packages",
        ],
    )

    md_lines: List[str] = []
    md_lines.append("# IMPGuard Capability-Class Summary (Flagged 60 Packages)")
    md_lines.append("")
    md_lines.append(f"- Total flagged packages analyzed: **{total}**")
    md_lines.append(
        f"- Scan settings: `max_file_bytes={args.max_file_bytes}`, `max_total_bytes={args.max_total_bytes}`, `workers={max(1,args.workers)}`"
    )
    md_lines.append("")
    md_lines.append("| Class | Name | Packages | Percent | Why Flagged |")
    md_lines.append("|---|---|---:|---:|---|")
    for r in summary_rows:
        md_lines.append(
            f"| {r['capability_class']} | {r['capability_name']} | {r['packages_flagged']} | {r['percent_of_60']}% | {r['reason_flagged']} |"
        )
    md_lines.append("")
    md_lines.append("## Data Files")
    md_lines.append(f"- package matrix: `{out_dir / 'package_capability_matrix.csv'}`")
    md_lines.append(f"- capability summary: `{out_dir / 'capability_summary.csv'}`")
    (out_dir / "capability_report.md").write_text("\n".join(md_lines), encoding="utf-8")

    print("Wrote:")
    print(f"  - {out_dir / 'package_capability_matrix.csv'}")
    print(f"  - {out_dir / 'capability_summary.csv'}")
    print(f"  - {out_dir / 'capability_report.md'}")
    print(f"Flagged packages analyzed: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
