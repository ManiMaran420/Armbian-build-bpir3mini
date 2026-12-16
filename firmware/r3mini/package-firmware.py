#!/usr/bin/env python3
"""Collect exactly one Armbian R3 Mini disk image and its matching raw BL2/FIP."""
import argparse
import hashlib
import lzma
import os
from pathlib import Path
import shutil
import subprocess


def raw_boot_file(source: Path, destination: Path, name: str) -> Path:
    raw = source / name
    compressed = source / (name + ".xz")
    out = destination / name
    if raw.is_file() and compressed.is_file():
        raise ValueError(f"Ambiguous bootloader files: {raw}, {compressed}")
    if raw.is_file():
        shutil.copyfile(raw, out)
    elif compressed.is_file():
        with lzma.open(compressed, "rb") as src, out.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    else:
        raise ValueError(f"Missing bootloader: {name} (or .xz)")
    if out.stat().st_size == 0:
        raise ValueError(f"Empty bootloader: {name}")
    return out


def package(source: Path, destination: Path) -> None:
    images = sorted(p for p in source.glob("*.img.xz")
                    if not p.name.endswith(".bl2.img.xz") and p.is_file())
    if len(images) != 1:
        raise ValueError(f"Expected one OS disk image, found {len(images)}: {images}")
    image = images[0]
    prefix = image.name.removesuffix(".img.xz")
    subprocess.run(["xz", "--test", "--", str(image)], check=True)
    with lzma.open(image, "rb") as stream:
        header = stream.read(1024)
    if header[512:520] != b"EFI PART":
        raise ValueError(f"Missing GPT header in disk image: {image.name}")

    if destination.exists():
        raise ValueError(f"Release destination already exists: {destination}")
    try:
        destination.mkdir(parents=True)
        bl2 = raw_boot_file(source, destination, prefix + ".bl2.img")
        fip = raw_boot_file(source, destination, prefix + ".fip.bin")
        with fip.open("rb") as stream:
            if stream.read(4) != bytes.fromhex("010064aa"):
                raise ValueError(f"Invalid ARM Trusted Firmware FIP header: {fip.name}")
        output_image = destination / image.name
        try:
            os.link(image, output_image)
        except OSError:
            shutil.copyfile(image, output_image)
        with (destination / "SHA256SUMS").open("x", encoding="ascii") as manifest:
            for file in (output_image, bl2, fip):
                with file.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                manifest.write(f"{digest}  {file.name}\n")
        print(f"Verified compressed GPT image and raw BL2/FIP: {destination}")
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        package(args.source, args.destination)
    except (OSError, ValueError, lzma.LZMAError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Firmware packaging: {exc}\n")


if __name__ == "__main__":
    main()
