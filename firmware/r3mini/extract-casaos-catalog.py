#!/usr/bin/env python3
"""Extract the pinned upstream CasaOS AppStore sysroot's default catalog only."""
import argparse
from pathlib import Path, PurePosixPath
import shutil
import stat
import zipfile

PREFIX = PurePosixPath("build/sysroot/var/lib/casaos/appstore/default.new")
METADATA = ("category-list.json", "featured-apps.json", "recommend-list.json")


def validate_catalog(path: Path) -> None:
    for name in METADATA:
        if not (path / name).is_file() or (path / name).stat().st_size == 0:
            raise ValueError(f"Missing AppStore metadata: {name}")
    if not any((path / "Apps").glob("*/docker-compose.yml")):
        raise ValueError("Catalog contains no app docker-compose.yml files")


def extract_catalog(source: Path, destination: Path) -> None:
    if destination.exists():
        raise ValueError(f"Catalog destination already exists: {destination}")
    try:
        destination.mkdir(parents=True)
        with zipfile.ZipFile(source) as archive:
            for info in archive.infolist():
                entry = PurePosixPath(info.filename)
                if entry.is_absolute() or ".." in entry.parts:
                    raise ValueError(f"Unsafe AppStore archive path: {info.filename}")
                if not entry.is_relative_to(PREFIX):
                    continue
                relative = entry.relative_to(PREFIX)
                target = destination.joinpath(*relative.parts)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise ValueError(f"AppStore archive contains symlink: {info.filename}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
        validate_catalog(destination)
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        extract_catalog(args.archive, args.destination)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"CasaOS catalog: {exc}\n")


if __name__ == "__main__":
    main()
