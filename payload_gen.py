#!/usr/bin/env python3


from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional


OutputType = Literal["text", "html"]


@dataclass
class GenConfig:
    size_mb: float
    out_type: OutputType
    out_dir: Path
    filename_prefix: str = "payload"
    html_tag: str = "p"
    encoding: str = "utf-8"


def _read_float(prompt: str, default: Optional[float] = None) -> float:
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            val = float(raw)
            if val <= 0:
                print("Please enter a positive number.")
                continue
            return val
        except ValueError:
            print("Invalid number, try again (examples: 1, 5, 20, 50, 0.5).")


def _read_choice(prompt: str, choices: dict[str, str], default_key: str) -> str:
    keys = "/".join(choices.keys())
    while True:
        raw = input(f"{prompt} [{keys}] (default: {default_key}): ").strip().lower()
        if raw == "":
            return default_key
        if raw in choices:
            return raw
        print(f"Invalid choice. Allowed: {', '.join(choices.keys())}")


def _mkdir_p(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _format_bytes(n: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    v = float(n)
    i = 0
    while v >= 1024 and i < len(units) - 1:
        v /= 1024
        i += 1
    if i == 0:
        return f"{n} {units[i]}"
    return f"{v:.2f} {units[i]}"


def _write_exact_bytes_text(path: Path, target_bytes: int, encoding: str = "utf-8") -> int:
    chunk = ("A" * 8192)
    chunk_b = chunk.encode(encoding)

    written = 0
    with open(path, "wb") as f:
        while written + len(chunk_b) <= target_bytes:
            f.write(chunk_b)
            written += len(chunk_b)

        # remainder
        rem = target_bytes - written
        if rem > 0:
            f.write(b"A" * rem)
            written += rem

    return written


def _write_exact_bytes_html(path: Path, target_bytes: int, tag: str = "p", encoding: str = "utf-8") -> int:
    header = "<!doctype html>\n<html><head><meta charset=\"utf-8\"></head><body>\n"
    footer = "\n</body></html>\n"

    header_b = header.encode(encoding)
    footer_b = footer.encode(encoding)

    if len(header_b) + len(footer_b) >= target_bytes:
        raise ValueError("Target size too small for HTML wrapper. Increase size.")


    base_line = f"<{tag}>" + ("A" * 1000) + f"</{tag}>\n"
    base_line_b = base_line.encode(encoding)

    written = 0
    with open(path, "wb") as f:
        f.write(header_b)
        written += len(header_b)


        available = target_bytes - len(footer_b)

        while written + len(base_line_b) <= available:
            f.write(base_line_b)
            written += len(base_line_b)

        # remainder before footer
        rem = available - written
        if rem > 0:
            prefix = f"<{tag}>".encode(encoding)
            suffix = f"</{tag}>\n".encode(encoding)

            if len(prefix) + len(suffix) > rem:
                f.write(b"A" * rem)
                written += rem
            else:
                a_count = rem - (len(prefix) + len(suffix))
                f.write(prefix + (b"A" * a_count) + suffix)
                written += rem

        f.write(footer_b)
        written += len(footer_b)

    return written


def generate_payload(cfg: GenConfig) -> Path:
    _mkdir_p(cfg.out_dir)

    target_bytes = int(cfg.size_mb * 1024 * 1024)

    ts = time.strftime("%Y%m%d-%H%M%S")
    ext = "txt" if cfg.out_type == "text" else "html"
    out_path = cfg.out_dir / f"{cfg.filename_prefix}_{cfg.size_mb:g}MB_{cfg.out_type}_{ts}.{ext}"

    if cfg.out_type == "text":
        actual = _write_exact_bytes_text(out_path, target_bytes, cfg.encoding)
    else:
        actual = _write_exact_bytes_html(out_path, target_bytes, cfg.html_tag, cfg.encoding)

    stat = out_path.stat()
    if stat.st_size != actual:
        print(f"Warning: computed bytes {actual}, file size {stat.st_size}")

    return out_path


def main() -> int:
    print("\n==============================\ Payload Generator (FT sandbox testing) ==============================\n")

    out_type_key = _read_choice(
        "Choose output type",
        choices={"t": "text", "h": "html"},
        default_key="t",
    )
    out_type: OutputType = "text" if out_type_key == "t" else "html"

    size_mb = _read_float("Enter payload size in MB (e.g., 1, 5, 20, 50): ")

    out_dir = Path.cwd() / "payloads"
    cfg = GenConfig(size_mb=size_mb, out_type=out_type, out_dir=out_dir)

    try:
        out_path = generate_payload(cfg)
    except Exception as e:
        print(f"\nERROR: {e}\n")
        return 1

    size_bytes = out_path.stat().st_size
    print("\n Generated payload:")
    print(f" - File: {out_path}")
    print(f" - Size: {size_bytes} bytes ({_format_bytes(size_bytes)})")
    print("\nCopy helpers:")
    if sys.platform == "darwin":
        print(f" - Copy to clipboard (macOS): pbcopy < '{out_path}'") # must think of a better way to do this 
    else:
        print(f" error ")
    print(f" - Open in VS Code: code '{out_path}'")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
