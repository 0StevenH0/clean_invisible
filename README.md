# Invisible Character Cleaner

A safe & simple utility tool for repo-wide script for detecting and removing accidental invisible Unicode characters from source files.

This is useful when AI-generated text or copied snippets accidentally contain characters like:

- zero-width space
- zero-width joiner
- soft hyphen
- BOM
- bidi direction controls
- non-breaking spaces

By default, the script only performs a **dry run**. It will not modify files unless `--apply` is passed.

---

## Usage

From the root of your codebase:

```bash
python clean_invisibles.py
