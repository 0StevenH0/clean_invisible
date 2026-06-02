#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fnmatch
import os
import subprocess
from pathlib import Path
from collections import Counter

# Invisible / dangerous formatting chars that are usually accidental in code.
REMOVE_CHARS = {
    "\u200B": "ZERO WIDTH SPACE",
    "\u200C": "ZERO WIDTH NON-JOINER",
    "\u200D": "ZERO WIDTH JOINER",
    "\u2060": "WORD JOINER",
    "\uFEFF": "ZERO WIDTH NO-BREAK SPACE / BOM",
    "\u00AD": "SOFT HYPHEN",
    "\u034F": "COMBINING GRAPHEME JOINER",
    "\u061C": "ARABIC LETTER MARK",
    "\u180E": "MONGOLIAN VOWEL SEPARATOR",

    # Direction / bidi controls. These can be dangerous in source code.
    "\u200E": "LEFT-TO-RIGHT MARK",
    "\u200F": "RIGHT-TO-LEFT MARK",
    "\u202A": "LEFT-TO-RIGHT EMBEDDING",
    "\u202B": "RIGHT-TO-LEFT EMBEDDING",
    "\u202C": "POP DIRECTIONAL FORMATTING",
    "\u202D": "LEFT-TO-RIGHT OVERRIDE",
    "\u202E": "RIGHT-TO-LEFT OVERRIDE",
    "\u2066": "LEFT-TO-RIGHT ISOLATE",
    "\u2067": "RIGHT-TO-LEFT ISOLATE",
    "\u2068": "FIRST STRONG ISOLATE",
    "\u2069": "POP DIRECTIONAL ISOLATE",
}

# Replace these with normal spaces instead of deleting.
REPLACE_WITH_SPACE = {
    "\u00A0": "NO-BREAK SPACE",
    "\u202F": "NARROW NO-BREAK SPACE",
    "\u2007": "FIGURE SPACE",
}

SKIP_DIRS = {
    ".git", ".hg", ".svn",
    "node_modules", "bower_components",
    ".dart_tool", ".gradle", ".idea", ".vscode",
    "build", "dist", "out", "target", "coverage",
    "Pods", ".next", ".nuxt", ".svelte-kit",
    "__pycache__", ".pytest_cache",
    ".openapi-generator",
    "generated", "__generated__",
}

SKIP_EXTS = {
    # Images / media
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff",
    ".mp3", ".wav", ".ogg", ".mp4", ".mov", ".avi",

    # Fonts
    ".ttf", ".otf", ".woff", ".woff2", ".eot",

    # Archives / binaries
    ".zip", ".rar", ".7z", ".tar", ".gz", ".xz",
    ".exe", ".dll", ".so", ".dylib", ".class", ".jar",
    ".a", ".o", ".obj", ".wasm",

    # Generated / sensitive-ish
    ".lock", ".map", ".snap",

    # SVG can use exact spacing/path data; skip by default.
    ".svg",
}

SKIP_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    "pubspec.lock",
    "Cargo.lock",
    "Gemfile.lock",
    "go.sum",
    "composer.lock",
}

SKIP_GLOBS = [
    "*.min.js",
    "*.min.css",
    "*.bundle.js",
    "*.bundle.css",
    "*.g.dart",
    "*.freezed.dart",
    "*.gen.dart",
    "*.generated.*",
    "*.pb.dart",
    "*.pbenum.dart",
    "*.pbjson.dart",
    "*.pbgrpc.dart",
    "*.mocks.dart",
]

ALLOW_EXTS = {
    ".rs", ".toml",
    ".dart",
    ".java", ".kt", ".kts", ".gradle",
    ".swift", ".m", ".mm", ".h",
    ".c", ".cc", ".cpp", ".hpp",
    ".cs", ".go", ".py", ".rb", ".php",
    ".js", ".jsx", ".ts", ".tsx",
    ".vue", ".svelte",
    ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".json", ".jsonc",
    ".yaml", ".yml",
    ".xml",
    ".sql",
    ".sh", ".bash", ".zsh", ".fish",
    ".ps1", ".bat", ".cmd",
    ".md", ".txt",
    ".ini", ".cfg", ".conf", ".properties",
    ".proto", ".graphql", ".gql",
}

ALLOW_NAMES = {
    "Dockerfile",
    "Makefile",
    "CMakeLists.txt",
    ".gitignore",
    ".dockerignore",
}


def is_git_repo(root: Path) -> bool:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False


def is_git_ignored(root: Path, path: Path) -> bool:
    try:
        rel = path.relative_to(root)
        result = subprocess.run(
            ["git", "check-ignore", "--quiet", "--", str(rel)],
            cwd=root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0
    except Exception:
        return False


def should_skip_path(path: Path) -> bool:
    name = path.name

    if name in SKIP_NAMES:
        return True

    if path.suffix.lower() in SKIP_EXTS:
        return True

    if name.startswith(".env"):
        # Avoid silently mutating secrets/tokens.
        return True

    for pattern in SKIP_GLOBS:
        if fnmatch.fnmatch(name, pattern):
            return True

    parts = set(path.parts)
    if parts & SKIP_DIRS:
        return True

    return False


def is_allowed_text_file(path: Path) -> bool:
    if path.name in ALLOW_NAMES:
        return True
    return path.suffix.lower() in ALLOW_EXTS


def probably_binary(path: Path) -> bool:
    try:
        chunk = path.read_bytes()[:4096]
    except OSError:
        return True

    if b"\x00" in chunk:
        return True

    return False


def clean_text(text: str) -> tuple[str, Counter]:
    counts = Counter()

    out = []
    for ch in text:
        if ch in REMOVE_CHARS:
            counts[REMOVE_CHARS[ch]] += 1
            continue

        if ch in REPLACE_WITH_SPACE:
            counts[REPLACE_WITH_SPACE[ch]] += 1
            out.append(" ")
            continue

        out.append(ch)

    return "".join(out), counts


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Remove accidental invisible Unicode characters from source files."
    )
    parser.add_argument(
        "root",
        nargs="?",
        default=".",
        help="Repo/root directory. Default: current directory.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually rewrite files. Without this, only reports what would change.",
    )
    parser.add_argument(
        "--no-gitignore",
        action="store_true",
        help="Do not respect .gitignore.",
    )
    parser.add_argument(
        "--max-size",
        type=int,
        default=2_000_000,
        help="Skip files larger than this many bytes. Default: 2000000.",
    )

    args = parser.parse_args()

    root = Path(args.root).resolve()
    use_gitignore = not args.no_gitignore and is_git_repo(root)

    changed_files = 0
    total_counts = Counter()

    for dirpath, dirnames, filenames in os.walk(root):
        current_dir = Path(dirpath)

        # Prune ignored directories early.
        dirnames[:] = [
            d for d in dirnames
            if d not in SKIP_DIRS and not should_skip_path(current_dir / d)
        ]

        for filename in filenames:
            path = current_dir / filename

            if should_skip_path(path):
                continue

            if use_gitignore and is_git_ignored(root, path):
                continue

            if not is_allowed_text_file(path):
                continue

            try:
                size = path.stat().st_size
            except OSError:
                continue

            if size > args.max_size:
                continue

            if probably_binary(path):
                continue

            try:
                original = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            except OSError:
                continue

            cleaned, counts = clean_text(original)

            if cleaned == original:
                continue

            changed_files += 1
            total_counts.update(counts)

            rel = path.relative_to(root)
            action = "cleaned" if args.apply else "would clean"
            details = ", ".join(f"{k}: {v}" for k, v in counts.items())
            print(f"[{action}] {rel} ({details})")

            if args.apply:
                path.write_text(cleaned, encoding="utf-8", newline="")

    print()
    if args.apply:
        print(f"Done. Cleaned {changed_files} file(s).")
    else:
        print(f"Dry run. {changed_files} file(s) would be cleaned.")
        print("Run again with --apply to rewrite files.")

    if total_counts:
        print("Total removed/replaced:")
        for name, count in total_counts.most_common():
            print(f"  {name}: {count}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
