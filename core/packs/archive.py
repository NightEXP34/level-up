"""Deterministic zip export and validated import for campaign cartridges."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from core.schemas.campaign import CAMPAIGN_YAML, CampaignSpec
from core.schemas.validator import validate_campaign

MANIFEST_FILENAME = "MANIFEST.json"
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024

EXCLUDED_NAMES = {"__pycache__", ".DS_Store", ".aiexclude", ".git", "state"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


class PackArchiveError(RuntimeError):
    pass


@dataclass
class PackExportResult:
    slug: str
    version: str
    archive_path: Path
    file_count: int
    total_bytes: int


@dataclass
class PackImportResult:
    slug: str
    version: str
    target_dir: Path
    file_count: int
    overwritten: bool


def _is_excluded(rel_path: Path) -> bool:
    for part in rel_path.parts:
        if part in EXCLUDED_NAMES:
            return True
    return rel_path.suffix in EXCLUDED_SUFFIXES


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def export_campaign(
    campaign_dir: Path,
    output_path: Path | None = None,
    skip_validate: bool = False,
) -> PackExportResult:
    campaign_dir = Path(campaign_dir).resolve()
    if not campaign_dir.is_dir():
        raise PackArchiveError(f"Campaign directory not found: {campaign_dir}")

    if not skip_validate:
        result = validate_campaign(campaign_dir, run_starter_check=False)
        if not result.ok:
            summary = "; ".join(f"{i.path}: {i.message}" for i in result.errors)
            raise PackArchiveError(f"Campaign validation failed: {summary}")

    spec = CampaignSpec.model_validate(
        yaml.safe_load((campaign_dir / CAMPAIGN_YAML).read_text(encoding="utf-8"))
    )

    if output_path is None:
        output_path = Path.cwd() / f"{spec.slug}-{spec.version}.zip"
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    files: dict[str, Path] = {}
    for path in sorted(campaign_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(campaign_dir)
        if _is_excluded(rel):
            continue
        files[rel.as_posix()] = path

    file_count = 0
    total_bytes = 0
    manifest_files: dict[str, str] = {}

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_str, path in files.items():
            arcname = f"{spec.slug}/{rel_str}"
            zf.write(path, arcname)
            file_count += 1
            total_bytes += path.stat().st_size
            manifest_files[rel_str] = _sha256(path)

        manifest = {
            "slug": spec.slug,
            "version": spec.version,
            "domain": spec.domain,
            "grounding_tier": spec.grounding_tier,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "files": manifest_files,
        }
        zf.writestr(MANIFEST_FILENAME, json.dumps(manifest, indent=2, sort_keys=True))

    return PackExportResult(
        slug=spec.slug,
        version=spec.version,
        archive_path=output_path,
        file_count=file_count,
        total_bytes=total_bytes,
    )


def _check_member_safety(name: str) -> None:
    p = Path(name)
    if p.is_absolute() or name.startswith("/") or (len(name) > 1 and name[1] == ":"):
        raise PackArchiveError(f"Archive contains absolute path: {name}")
    if ".." in p.parts:
        raise PackArchiveError(f"Archive contains path traversal: {name}")


def import_campaign(
    archive_path: Path,
    campaigns_dir: Path,
    force: bool = False,
) -> PackImportResult:
    archive_path = Path(archive_path)
    if not archive_path.is_file():
        raise PackArchiveError(f"Archive not found: {archive_path}")

    if not zipfile.is_zipfile(archive_path):
        raise PackArchiveError(f"Not a valid zip archive: {archive_path}")

    with zipfile.ZipFile(archive_path) as zf:
        members = zf.infolist()
        total_size = sum(m.file_size for m in members)
        if total_size > MAX_ARCHIVE_BYTES:
            raise PackArchiveError(
                f"Archive uncompressed size {total_size} exceeds limit {MAX_ARCHIVE_BYTES}"
            )

        for m in members:
            _check_member_safety(m.filename)
            if (m.external_attr >> 16) & 0o170000 == 0o120000:
                raise PackArchiveError(f"Archive contains symlink: {m.filename}")

        staging = Path(tempfile.mkdtemp(prefix="pack-import-"))
        try:
            zf.extractall(staging)

            candidates = [d for d in staging.iterdir() if d.is_dir() and (d / CAMPAIGN_YAML).is_file()]
            if not candidates and (staging / CAMPAIGN_YAML).is_file():
                candidates = [staging]
            if len(candidates) != 1:
                raise PackArchiveError(
                    "Archive must contain exactly one campaign root with campaign.yaml"
                )
            staged_dir = candidates[0]

            validation = validate_campaign(staged_dir, run_starter_check=False)
            if not validation.ok:
                summary = "; ".join(f"{i.path}: {i.message}" for i in validation.errors)
                raise PackArchiveError(f"Imported campaign failed validation: {summary}")

            spec = CampaignSpec.model_validate(
                yaml.safe_load((staged_dir / CAMPAIGN_YAML).read_text(encoding="utf-8"))
            )

            target_dir = Path(campaigns_dir) / spec.slug
            overwritten = target_dir.exists()
            if overwritten and not force:
                raise PackArchiveError(
                    f"Campaign '{spec.slug}' already exists. Use --force to overwrite."
                )

            campaigns_dir.mkdir(parents=True, exist_ok=True)
            if overwritten:
                shutil.rmtree(target_dir)
            shutil.copytree(staged_dir, target_dir)

            file_count = sum(1 for p in target_dir.rglob("*") if p.is_file())
            return PackImportResult(
                slug=spec.slug,
                version=spec.version,
                target_dir=target_dir,
                file_count=file_count,
                overwritten=overwritten,
            )
        finally:
            shutil.rmtree(staging, ignore_errors=True)