\
#!/usr/bin/env python3
"""
RT3DE IMP Measurement Study

This script scans >=1000 third‑party packages per engine (Unity/UE5/Godot) and detects
usage of the paper's extracted IMPs (Tables 1/2/6/7). It also flags packages for
manual review if conservative "suspicious sink" patterns appear in the same files as IMPs.

Sources used (code-visible):
- Unity: OpenUPM registry (package tarballs)
- Godot: Godot Asset Library API (downloadable zips)
- UE5: GitHub search for .uplugin repos (download zipballs)

Outputs:
- packages_scanned.csv
- imps_frequency.csv
- suspicious_candidates.csv

Note: This is a measurement tool, not a malware detector.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
import yaml
from tqdm import tqdm

from imps_catalog import catalog as imp_catalog, SUSPICIOUS_PATTERNS


# -----------------------
# Small utilities
# -----------------------

def _sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()

def _safe_mkdir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)

def _http_get(url: str, *, headers: Optional[Dict[str, str]] = None, timeout: int = 40, retries: int = 3) -> requests.Response:
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
            r.raise_for_status()
            return r
        except Exception as e:
            last = e
            time.sleep(1.0 + 0.5 * i)
    raise RuntimeError(f"GET failed after {retries} retries: {url} ({last})")

def _http_get_json(url: str, *, headers: Optional[Dict[str, str]] = None, timeout: int = 40, retries: int = 3) -> Any:
    r = _http_get(url, headers=headers, timeout=timeout, retries=retries)
    return r.json()

def _download(url: str, dest: Path, *, headers: Optional[Dict[str, str]] = None, timeout: int = 60) -> None:
    # streaming download (handles bigger files)
    with requests.get(url, headers=headers, timeout=timeout, stream=True, allow_redirects=True) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)

def _read_text(path: Path, max_bytes: int = 2_000_000) -> str:
    try:
        b = path.read_bytes()
        if len(b) > max_bytes:
            b = b[:max_bytes]
        return b.decode("utf-8", errors="ignore")
    except Exception:
        return ""


# -----------------------
# Data models
# -----------------------

@dataclass
class PackageRef:
    engine: str               # unity | ue5 | godot
    pkg_id: str               # unique id in its source (name/repo/id)
    name: str                 # display name
    source: str               # openupm | godot_assetlib | github
    source_url: str           # landing URL
    download_url: str         # archive URL (tarball/zipball)
    popularity: Dict[str, Any]  # arbitrary metrics (stars, downloads, rating, etc.)


# -----------------------
# Package collectors
# -----------------------

def collect_openupm_unity(limit: int) -> List[PackageRef]:
    """
    Collect Unity packages from the OpenUPM registry via the npm search API.
    Registry base: https://package.openupm.com

    We use:
      GET /-/v1/search?text=com.&size=250&from=0

    Then for each package name:
      GET /{name}  (npm metadata JSON)
    """
    base = "https://package.openupm.com"
    size = 250
    pkgs: List[PackageRef] = []
    offset = 0

    while len(pkgs) < limit:
        url = f"{base}/-/v1/search?text=com.&size={size}&from={offset}"
        data = _http_get_json(url)
        objects = data.get("objects", [])
        if not objects:
            break

        for obj in objects:
            pkg = obj.get("package", {})
            name = pkg.get("name")
            if not name:
                continue

            # Fetch detailed metadata to get tarball URL
            meta = _http_get_json(f"{base}/{name}")
            dist_tags = meta.get("dist-tags", {})
            latest = dist_tags.get("latest")
            versions = meta.get("versions", {})
            if latest and latest in versions:
                ver_obj = versions[latest]
            else:
                # fallback: pick any version
                ver_obj = next(iter(versions.values()), {})

            dist = ver_obj.get("dist", {}) if isinstance(ver_obj, dict) else {}
            tarball = dist.get("tarball") or ""
            if not tarball:
                continue

            repo_url = ""
            links = pkg.get("links", {}) if isinstance(pkg, dict) else {}
            repo_url = links.get("repository", "") or ""
            # sometimes repository is under ver_obj["repository"]
            if not repo_url:
                repo = ver_obj.get("repository", {}) if isinstance(ver_obj, dict) else {}
                if isinstance(repo, dict):
                    repo_url = repo.get("url", "") or ""
                elif isinstance(repo, str):
                    repo_url = repo

            pkgs.append(PackageRef(
                engine="unity",
                pkg_id=name,
                name=name,
                source="openupm",
                source_url=f"https://openupm.com/packages/{name}/",
                download_url=tarball,
                popularity={
                    "version": ver_obj.get("version"),
                    "repository": repo_url,
                    "score": obj.get("score", {}),
                }
            ))
            if len(pkgs) >= limit:
                break

        offset += size

    return pkgs[:limit]


def collect_godot_asset_library(limit: int) -> List[PackageRef]:
    """
    Collect Godot assets from the official Asset Library API.
    API docs: https://github.com/godotengine/godot-asset-library/blob/master/API.md

    Endpoint (stable):
      https://godotengine.org/asset-library/api/asset?page=1&page_length=500
    """
    api = "https://godotengine.org/asset-library/api/asset"
    page_len = 500
    page = 1
    pkgs: List[PackageRef] = []

    while len(pkgs) < limit:
        url = f"{api}?page={page}&page_length={page_len}"
        data = _http_get_json(url)
        results = data.get("result", [])
        if not results:
            break

        for a in results:
            aid = str(a.get("asset_id") or a.get("id") or "")
            title = str(a.get("title") or a.get("name") or f"asset_{aid}")
            download_url = str(a.get("download_url") or "")
            if not download_url:
                # some API responses include download_url without scheme
                continue
            # download_url can be relative; normalize
            if download_url.startswith("/"):
                download_url = "https://godotengine.org" + download_url

            browse_url = str(a.get("browse_url") or a.get("source_url") or "")
            if browse_url.startswith("/"):
                browse_url = "https://godotengine.org" + browse_url

            pkgs.append(PackageRef(
                engine="godot",
                pkg_id=aid or title,
                name=title,
                source="godot_assetlib",
                source_url=browse_url or f"https://godotengine.org/asset-library/asset/{aid}",
                download_url=download_url,
                popularity={
                    "download_count": a.get("download_count"),
                    "rating": a.get("rating"),
                    "author": a.get("author"),
                    "license": a.get("license"),
                }
            ))
            if len(pkgs) >= limit:
                break

        page += 1

    return pkgs[:limit]


def collect_ue5_github_uplugin(limit: int, github_token: Optional[str]) -> List[PackageRef]:
    """
    Collect UE plugins from GitHub by searching for `.uplugin` files.

    Uses GitHub Search API (code search):
      https://api.github.com/search/code?q=extension:uplugin&per_page=100&page=1

    NOTE: GitHub caps search results at 1000. We collect up to `limit` unique repos from that.
    """
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if github_token:
        headers["Authorization"] = f"token {github_token}"

    query = "extension:uplugin"
    per_page = 100
    page = 1
    repos: Dict[str, Dict[str, Any]] = {}

    while len(repos) < limit and page <= 10:  # 10*100 = 1000 max for search
        url = f"https://api.github.com/search/code?q={query}&per_page={per_page}&page={page}"
        try:
            data = _http_get_json(url, headers=headers)
        except RuntimeError as e:
            msg = str(e)
            if "403" in msg:
                token_hint = "" if github_token else " Set GITHUB_TOKEN (or pass --github-token) for higher GitHub API limits."
                print(
                    f"WARNING: GitHub code search was rate-limited/forbidden on page {page}. "
                    f"Continuing with {len(repos)} UE repos collected so far.{token_hint}",
                    file=sys.stderr,
                )
                break
            print(
                f"WARNING: GitHub code search failed on page {page}. "
                f"Continuing with {len(repos)} UE repos collected so far. ({msg})",
                file=sys.stderr,
            )
            break
        items = data.get("items", [])
        if not items:
            break

        for it in items:
            repo = it.get("repository", {})
            full = repo.get("full_name")
            if not full:
                continue
            if full not in repos:
                repos[full] = repo
            if len(repos) >= limit:
                break

        page += 1

    out: List[PackageRef] = []
    for full, repo in list(repos.items())[:limit]:
        html_url = repo.get("html_url") or f"https://github.com/{full}"
        # zipball via API (resolves default branch)
        zip_url = f"https://api.github.com/repos/{full}/zipball"
        out.append(PackageRef(
            engine="ue5",
            pkg_id=full,
            name=full,
            source="github",
            source_url=html_url,
            download_url=zip_url,
            popularity={
                "stargazers_count": repo.get("stargazers_count"),
                "forks_count": repo.get("forks_count"),
                "updated_at": repo.get("updated_at"),
            }
        ))
    return out


# -----------------------
# Archive fetch + extract
# -----------------------

def fetch_and_extract(pkg: PackageRef, cache_dir: Path, work_dir: Path, github_token: Optional[str]) -> Path:
    """
    Download the package archive (tarball/zipball) into cache, extract into work_dir/pkg_id/,
    return the extracted root path.
    """
    _safe_mkdir(cache_dir)
    _safe_mkdir(work_dir)

    # Choose filename based on URL hash (safe for any source)
    cache_key = _sha1(pkg.download_url)
    # heuristic extension
    ext = ".zip"
    if pkg.download_url.endswith(".tgz") or "tgz" in pkg.download_url or "tarball" in pkg.download_url:
        ext = ".tgz"
    cache_file = cache_dir / f"{pkg.engine}_{cache_key}{ext}"

    headers = {}
    if pkg.source == "github" and github_token:
        headers["Authorization"] = f"token {github_token}"

    if not cache_file.exists():
        _download(pkg.download_url, cache_file, headers=headers)

    dest = work_dir / f"{pkg.engine}_{_sha1(pkg.pkg_id)}"
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    _safe_mkdir(dest)

    # Extract
    if cache_file.suffix == ".zip":
        with zipfile.ZipFile(cache_file, "r") as z:
            z.extractall(dest)
    else:
        # tar.gz / tgz
        with tarfile.open(cache_file, "r:*") as tf:
            tf.extractall(dest)

    # Many archives create a single top-level folder; normalize to that if exists
    children = [p for p in dest.iterdir() if p.is_dir()]
    if len(children) == 1:
        return children[0]
    return dest


# -----------------------
# Scanner
# -----------------------

@dataclass
class ScanResult:
    pkg: PackageRef
    imp_hits: Dict[str, List[str]]          # imp -> evidence file paths (relative)
    suspicious_files: Dict[str, List[str]]  # file -> matched suspicious patterns
    errors: List[str]

def scan_tree(root: Path, engine: str, max_file_bytes: int = 2_000_000) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    """
    Scan extracted directory for IMP patterns (for the given engine) and suspicious sinks.

    Returns:
      (imp_hits, suspicious_files)
    """
    imps = [e for e in imp_catalog() if e["engine"] == engine]

    # Precompile regex
    for e in imps:
        e["_compiled"] = [re.compile(rx, re.MULTILINE) for rx in e["regexes"]]

    susp_rxs = [re.compile(rx, re.MULTILINE) for rx in SUSPICIOUS_PATTERNS.get(engine, [])]

    imp_hits: Dict[str, List[str]] = {}
    suspicious_files: Dict[str, List[str]] = {}

    # group by extension for speed
    by_ext: Dict[str, List[Dict[str, Any]]] = {}
    for e in imps:
        for ext in e["file_extensions"]:
            by_ext.setdefault(ext, []).append(e)

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext not in by_ext and ext not in [".gdextension"]:
            # skip irrelevant extensions early
            continue

        text = _read_text(path, max_bytes=max_file_bytes)
        if not text:
            continue

        rel = str(path.relative_to(root))

        # suspicious sinks
        matches: List[str] = []
        for rx in susp_rxs:
            if rx.search(text):
                matches.append(rx.pattern)
        if matches:
            suspicious_files[rel] = matches

        # IMPs
        for e in by_ext.get(ext, []):
            # required_all
            if any(s not in text for s in e["required_all"]):
                continue
            # required_any
            if e["required_any"]:
                if not any(s in text for s in e["required_any"]):
                    continue

            if e["regex_mode"] == "all":
                ok = all(rx.search(text) for rx in e["_compiled"])
            else:
                ok = any(rx.search(text) for rx in e["_compiled"])

            if ok:
                imp_hits.setdefault(e["imp"], []).append(rel)

    return imp_hits, suspicious_files


def scan_package(pkg: PackageRef, cache_dir: Path, work_dir: Path, github_token: Optional[str]) -> ScanResult:
    errors: List[str] = []
    try:
        extracted = fetch_and_extract(pkg, cache_dir, work_dir, github_token)
    except Exception as e:
        return ScanResult(pkg=pkg, imp_hits={}, suspicious_files={}, errors=[f"download/extract failed: {e}"])

    try:
        imp_hits, suspicious_files = scan_tree(extracted, pkg.engine)
    except Exception as e:
        errors.append(f"scan failed: {e}")
        imp_hits, suspicious_files = {}, {}

    # cleanup extracted to save disk
    try:
        shutil.rmtree(extracted.parent, ignore_errors=True)
    except Exception:
        pass

    return ScanResult(pkg=pkg, imp_hits=imp_hits, suspicious_files=suspicious_files, errors=errors)


# -----------------------
# Output
# -----------------------

def write_outputs(results: List[ScanResult], out_dir: Path) -> None:
    _safe_mkdir(out_dir)

    # packages_scanned.csv
    packages_csv = out_dir / "packages_scanned.csv"
    fields = [
        "engine","source","pkg_id","name","source_url","download_url",
        "popularity_json",
        "imp_count","imps","evidence_files",
        "suspicious","suspicious_files",
        "errors",
    ]
    with packages_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in results:
            imps = sorted(r.imp_hits.keys())
            evidence_files = sorted({p for ps in r.imp_hits.values() for p in ps})
            suspicious_in_imp_files = sorted({p for p in evidence_files if p in r.suspicious_files})

            w.writerow({
                "engine": r.pkg.engine,
                "source": r.pkg.source,
                "pkg_id": r.pkg.pkg_id,
                "name": r.pkg.name,
                "source_url": r.pkg.source_url,
                "download_url": r.pkg.download_url,
                "popularity_json": json.dumps(r.pkg.popularity, ensure_ascii=False),
                "imp_count": len(imps),
                "imps": ";".join(imps),
                "evidence_files": ";".join(evidence_files),
                "suspicious": "1" if suspicious_in_imp_files else "0",
                "suspicious_files": ";".join(suspicious_in_imp_files),
                "errors": ";".join(r.errors),
            })

    # imps_frequency.csv
    freq: Dict[Tuple[str, str], int] = {}
    for r in results:
        for imp in r.imp_hits.keys():
            freq[(r.pkg.engine, imp)] = freq.get((r.pkg.engine, imp), 0) + 1

    freq_csv = out_dir / "imps_frequency.csv"
    with freq_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["engine","imp","packages_with_imp"])
        w.writeheader()
        for (engine, imp), c in sorted(freq.items(), key=lambda x: (x[0][0], -x[1], x[0][1])):
            w.writerow({"engine": engine, "imp": imp, "packages_with_imp": c})

    # suspicious_candidates.csv (subset)
    sus_csv = out_dir / "suspicious_candidates.csv"
    with sus_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["engine","pkg_id","name","source_url","imps","suspicious_files","popularity_json"])
        w.writeheader()
        for r in results:
            imps = sorted(r.imp_hits.keys())
            if not imps:
                continue
            evidence_files = sorted({p for ps in r.imp_hits.values() for p in ps})
            suspicious_in_imp_files = sorted({p for p in evidence_files if p in r.suspicious_files})
            if not suspicious_in_imp_files:
                continue
            w.writerow({
                "engine": r.pkg.engine,
                "pkg_id": r.pkg.pkg_id,
                "name": r.pkg.name,
                "source_url": r.pkg.source_url,
                "imps": ";".join(imps),
                "suspicious_files": ";".join(suspicious_in_imp_files),
                "popularity_json": json.dumps(r.pkg.popularity, ensure_ascii=False),
            })

    print("\nWrote outputs:")
    print(f"  - {packages_csv}")
    print(f"  - {freq_csv}")
    print(f"  - {sus_csv}")


# -----------------------
# Main
# -----------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unity", type=int, default=1000, help="Number of Unity (OpenUPM) packages to scan (default 1000)")
    ap.add_argument("--ue", type=int, default=1000, help="Number of UE5 (GitHub .uplugin repos) packages to scan (default 1000)")
    ap.add_argument("--godot", type=int, default=1000, help="Number of Godot Asset Library packages to scan (default 1000)")
    ap.add_argument("--out", type=str, default="outputs", help="Output directory (default: outputs)")
    ap.add_argument("--workers", type=int, default=8, help="Parallel workers (default 8)")
    ap.add_argument("--cache", type=str, default=".cache_archives", help="Archive cache directory")
    ap.add_argument("--work", type=str, default=".work_extract", help="Extraction work directory (temporary)")
    ap.add_argument("--github-token", type=str, default=os.environ.get("GITHUB_TOKEN",""), help="GitHub token (or set env GITHUB_TOKEN)")
    args = ap.parse_args()

    out_dir = Path(args.out).resolve()
    cache_dir = Path(args.cache).resolve()
    work_dir = Path(args.work).resolve()

    github_token = args.github_token.strip() or None

    # Collect package lists
    print("Collecting package lists...")
    try:
        unity_pkgs = collect_openupm_unity(args.unity) if args.unity > 0 else []
    except Exception as e:
        unity_pkgs = []
        print(f"WARNING: Unity package collection failed; continuing without Unity packages. ({e})", file=sys.stderr)

    try:
        godot_pkgs = collect_godot_asset_library(args.godot) if args.godot > 0 else []
    except Exception as e:
        godot_pkgs = []
        print(f"WARNING: Godot package collection failed; continuing without Godot packages. ({e})", file=sys.stderr)

    try:
        ue_pkgs = collect_ue5_github_uplugin(args.ue, github_token) if args.ue > 0 else []
    except Exception as e:
        ue_pkgs = []
        print(f"WARNING: UE5 package collection failed; continuing without UE5 packages. ({e})", file=sys.stderr)

    all_pkgs = unity_pkgs + ue_pkgs + godot_pkgs
    print(f"  Unity packages: {len(unity_pkgs)}")
    print(f"  UE5 packages:   {len(ue_pkgs)}")
    print(f"  Godot packages: {len(godot_pkgs)}")
    print(f"  TOTAL:          {len(all_pkgs)}")

    results: List[ScanResult] = []
    if not all_pkgs:
        print("No packages to scan. Exiting.")
        return 0

    # Scan packages (parallel)
    print("\nScanning packages (this can take a while for 3000+ archives)...")
    _safe_mkdir(cache_dir)
    _safe_mkdir(work_dir)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(scan_package, p, cache_dir, work_dir, github_token) for p in all_pkgs]
        for fut in tqdm(as_completed(futs), total=len(futs)):
            try:
                results.append(fut.result())
            except Exception as e:
                # should be rare because scan_package catches most errors
                print(f"ERROR: worker crashed: {e}", file=sys.stderr)

    write_outputs(results, out_dir)

    # cleanup work dir (optional)
    try:
        shutil.rmtree(work_dir, ignore_errors=True)
    except Exception:
        pass

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
