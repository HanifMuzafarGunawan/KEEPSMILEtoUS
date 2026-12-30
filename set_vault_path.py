#!/usr/bin/env python3
"""Atur folder target dan/atau nama marker pico-vault.

Contoh (jalankan dari drive Pico / folder ini):

    python3 set_vault_path.py "%USERPROFILE%\\PicoVault"
    python3 set_vault_path.py --marker .vault-rahasia
    python3 set_vault_path.py "%USERPROFILE%\\PicoVault" --marker .vault-rahasia

Path target dan nama marker diubah di `payload.dd` (LOCK) dan
`vault_unlock.dd` (UNLOCK), supaya kedua payload selalu konsisten.
"""

import argparse
import os
import re
import sys
from pathlib import Path


def find_root() -> Path:
    here = Path(__file__).resolve().parent
    if (here / "payload.dd").exists():
        return here
    if (here.parent / "payload.dd").exists():
        return here.parent
    print("error: cannot find payload.dd near this script", file=sys.stderr)
    raise SystemExit(1)


def validate(path: str) -> str:
    path = path.strip()
    if not path:
        raise ValueError("path must not be empty")
    for ch in ("'", '"', "\n", "\r", "$"):
        if ch in path:
            raise ValueError(f"path must not contain {ch!r}")
    if re.match(r"^[A-Za-z]:[\\/]$", path):
        raise ValueError("refusing a drive root (use a folder such as D:\\Vault)")
    if not (
        re.match(r"^[A-Za-z]:[\\/]", path)
        or path.startswith("\\\\")
        or re.match(r"^%[^%]+%[\\/]", path)
    ):
        raise ValueError(
            r"use an absolute Windows path (C:\... or \\server\share\...), "
            r"or an environment path (%USERPROFILE%\PicoVault)"
        )
    return path


def validate_marker(name: str) -> str:
    name = name.strip()
    if not name or name in (".", ".."):
        raise ValueError("marker name must not be empty")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise ValueError(
            "marker name may only contain letters, digits, dot, dash, underscore"
        )
    return name


def set_var(path: Path, name: str, value: str) -> bool:
    if not path.exists():
        print(f"skip (missing): {path}", file=sys.stderr)
        return False
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print(f"error reading {path}: {exc}", file=sys.stderr)
        return False

    new_text, count = re.subn(
        r"(?m)^VAR \$%s = .*$" % re.escape(name),
        lambda _m: f"VAR ${name} = {value}",
        text,
    )
    if count == 0:
        print(f"skip (no $%s line): {path}" % name, file=sys.stderr)
        return False

    # Atomic write: jangan tinggalkan payload setengah jadi kalau Pico dicabut
    # atau proses terhenti saat menyimpan.
    tmp = path.with_name(path.name + ".tmp")
    try:
        if tmp.exists():
            tmp.unlink()
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(new_text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except OSError as exc:
        print(f"error writing {path}: {exc}", file=sys.stderr)
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        return False

    print(f"updated {path}: $%s = %s" % (name, value))
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Set vault target path and/or marker name."
    )
    parser.add_argument(
        "path",
        nargs="?",
        help=r"e.g. C:\Users\Public\PicoVault or %%USERPROFILE%%\PicoVault",
    )
    parser.add_argument(
        "--marker",
        help="nama file penanda di folder target (default .pico-vault)",
    )
    args = parser.parse_args()

    if not args.path and not args.marker:
        parser.error("berikan path target dan/atau --marker")

    try:
        target = validate(args.path) if args.path else None
        marker = validate_marker(args.marker) if args.marker else None
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    root = find_root()

    jobs = []
    if target:
        jobs += [
            (root / "payload.dd", "TARGET", target),
            (root / "vault_unlock.dd", "TARGET", target),
        ]
    if marker:
        jobs += [
            (root / "payload.dd", "MARKER", marker),
            (root / "vault_unlock.dd", "MARKER", marker),
        ]

    # Preflight: pastikan semua file yang akan diubah ada dan berisi baris
    # yang benar, supaya tidak terjadi update setengah jalan.
    for path, name, _value in jobs:
        if not path.exists():
            print(f"error: missing {path}", file=sys.stderr)
            return 1
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            print(f"error reading {path}: {exc}", file=sys.stderr)
            return 1
        if not re.search(r"(?m)^VAR \$%s = .*$" % re.escape(name), text):
            print(f"error: {path} has no $%s line" % name, file=sys.stderr)
            return 1

    changed = 0
    for path, name, value in jobs:
        if set_var(path, name, value):
            changed += 1

    print()
    if target:
        print(f"Vault target : {target}")
        if not target.rstrip("\\/").lower().endswith("picovault"):
            print(
                "note: folder bukan 'PicoVault', jadi harus berisi file penanda "
                f"'{marker or '.pico-vault'}' sebelum LOCK jalan."
            )
    if marker:
        print(f"Marker       : {marker}")

    expected = (2 if target else 0) + (2 if marker else 0)
    if changed != expected:
        print(
            f"error: only {changed}/{expected} file update(s) applied",
            file=sys.stderr,
        )
        return 1

    print(f"Updated {changed} file(s). Cabut-colok ulang Pico untuk menerapkan.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
