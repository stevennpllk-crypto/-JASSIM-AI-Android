#!/usr/bin/env python3
"""Validate the JASSIM curated GLB catalog without requiring Unity."""
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{64}$")
MAX_BYTES = 100 * 1024 * 1024


def validate(catalog_path: Path, model_root: Path) -> int:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(catalog, dict) or catalog.get("schemaVersion") != 1:
        raise ValueError("catalog schemaVersion must be 1")
    assets = catalog.get("assets")
    if not isinstance(assets, list):
        raise ValueError("catalog assets must be an array")

    seen_ids, seen_paths = set(), set()
    root = model_root.resolve()
    for index, entry in enumerate(assets):
        if not isinstance(entry, dict):
            raise ValueError(f"asset {index} must be an object")
        asset_id = entry.get("id")
        category = entry.get("category")
        relative = entry.get("file")
        if not isinstance(asset_id, str) or not ID_RE.fullmatch(asset_id) or asset_id.lower() in seen_ids:
            raise ValueError(f"asset {index} has an invalid or duplicate id")
        seen_ids.add(asset_id.lower())
        if not isinstance(category, str) or not ID_RE.fullmatch(category):
            raise ValueError(f"{asset_id}: invalid category")
        if not isinstance(entry.get("license"), str) or not entry["license"].strip():
            raise ValueError(f"{asset_id}: license is required")
        if not isinstance(entry.get("attribution"), str) or not entry["attribution"].strip():
            raise ValueError(f"{asset_id}: attribution is required")
        if not isinstance(relative, str) or not relative.lower().endswith(".glb"):
            raise ValueError(f"{asset_id}: file must be a relative .glb path")
        rel = Path(relative)
        if rel.is_absolute() or ".." in rel.parts or ":" in relative:
            raise ValueError(f"{asset_id}: unsafe model path")
        normalized = rel.as_posix().lower()
        if normalized in seen_paths:
            raise ValueError(f"{asset_id}: duplicate model path")
        seen_paths.add(normalized)
        model = (root / rel).resolve()
        if root not in model.parents:
            raise ValueError(f"{asset_id}: model path escapes catalog root")
        if not model.is_file():
            raise ValueError(f"{asset_id}: model file is missing")
        size = model.stat().st_size
        if size < 20 or size > MAX_BYTES:
            raise ValueError(f"{asset_id}: model size outside 20 bytes..100 MiB")
        with model.open("rb") as stream:
            header = stream.read(12)
        if len(header) != 12:
            raise ValueError(f"{asset_id}: truncated GLB header")
        magic, version, declared_length = struct.unpack("<III", header)
        if magic != 0x46546C67 or version != 2 or declared_length != size:
            raise ValueError(f"{asset_id}: invalid GLB 2.0 header/length")
        digest = entry.get("sha256", "")
        if digest:
            if not isinstance(digest, str) or not SHA_RE.fullmatch(digest):
                raise ValueError(f"{asset_id}: sha256 must be 64 hex characters")
            actual = hashlib.sha256(model.read_bytes()).hexdigest()
            if actual.lower() != digest.lower():
                raise ValueError(f"{asset_id}: sha256 mismatch")
    return len(assets)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("unity/JASSIMUnityEngine/Assets/JASSIM/AssetCatalog/catalog.json"))
    parser.add_argument("--models", type=Path, default=Path("unity/JASSIMUnityEngine/Assets/JASSIM/AssetCatalog/Models"))
    args = parser.parse_args()
    count = validate(args.catalog, args.models)
    print(f"JASSIM_GLB_CATALOG_OK: {count} asset(s) validated")


if __name__ == "__main__":
    main()
