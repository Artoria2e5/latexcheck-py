from __future__ import annotations

import argparse
import difflib
import os
import re
import sys
import textwrap
from typing import List, Optional

from gitignore_parser import parse_gitignore_str

from .diagnostics import Diagnostic
from .embedded import (
    collect_diagnostics_embedded,
    load_formats,
    load_jsonc,
    perform_checks_embedded,
    resolve_format,
)
from .fixes import fix_source
from .helpers import SupportedLanguages, error_descriptions
from .tex import collect_diagnostics, perform_checks


def html_to_console(html_text, rich_text=True, width=80):
    formats = {
        "red": "\033[91m",
        "green": "\033[92m",
        "blue": "\033[94m",
        "bold": "\033[1m",
        "italics": "\033[3m",
        "underline": "\033[4m",
        "end": "\033[0m",
    }
    if not rich_text:
        formats = {k: "" for k in formats}

    html_entities = {
        "&nbsp;": " ",
        "&thinsp;": "\u2009",
        "&amp;": "&",
        "&mdash;": "—",
        "&ndash;": "–",
        "&hellip;": "…",
        "&laquo;": "«",
        "&raquo;": "»",
        "&lt;": "<",
        "&gt;": ">",
    }

    text = html_text
    for entity, char in html_entities.items():
        text = text.replace(entity, char)

    wrapper = textwrap.TextWrapper(width=width)
    text = wrapper.fill(text)

    text = re.sub(r"<em>([^\n<]*(?:<(?!/em>)[^\n<]*)*)</em>", f"{formats['italics']}\\1{formats['end']}", text)
    text = re.sub(r"<strong>([^\n<]*(?:<(?!/strong>)[^\n<]*)*)</strong>", f"{formats['bold']}\\1{formats['end']}", text)
    text = re.sub(r"<code>([^\n<]*(?:<(?!/code>)[^\n<]*)*)</code>", f"{formats['green']}\\1{formats['end']}", text)
    text = re.sub(r'<a\s+href="([^"]*)"[^>]*>([^\n<]*(?:<(?!/a>)[^\n<]*)*)</a>', f"[{formats['underline']}\\2{formats['end']}](\\1)", text)

    return text


def parse_excludes(values):
    excluded = set()
    for value in values or []:
        for code in value.split(","):
            code = code.strip().upper()
            if code:
                excluded.add(code)
    return excluded


def filter_errors(errors, excluded):
    if not excluded:
        return errors
    return {code: positions for code, positions in errors.items() if code not in excluded}


def line_column(source: str, position: int):
    line = source.count("\n", 0, position) + 1
    line_start = source.rfind("\n", 0, position) + 1
    return line, position - line_start + 1


def format_location(source: str, diagnostic: Diagnostic) -> Optional[str]:
    if diagnostic.start is None:
        return None
    start = diagnostic.start
    end = diagnostic.end
    if end is not None:
        while start < end and source[start].isspace():
            start += 1
        while end > start and source[end - 1].isspace():
            end -= 1
    line, column = line_column(source, start)
    if end is not None and end > start:
        end_line, end_column = line_column(source, end - 1)
        if end_line == line:
            return f"{line}:{column}-{end_column}"
    return f"{line}:{column}"


def diagnostic_sort_key(source: str, diagnostic: Diagnostic):
    if diagnostic.start is None:
        return (float("inf"), 0, diagnostic.code, 0)
    line, column = line_column(source, diagnostic.start)
    return (line, column, diagnostic.code, diagnostic.end or 0)


def _make_ignore_matcher(patterns, root):
    if not patterns:
        return lambda path: False
    return parse_gitignore_str("\n".join(patterns), base_dir=os.path.abspath(root))


def collect_files(paths, recursive, ignore_patterns):
    files = []
    seen = set()

    def add(filename):
        key = os.path.normcase(os.path.abspath(filename))
        if key not in seen:
            seen.add(key)
            files.append(os.path.normpath(filename))

    for path in paths:
        if os.path.isdir(path):
            if not recursive:
                print(f"{path!r} is a directory; use -R/--recursive", file=sys.stderr)
                continue
            ignored = _make_ignore_matcher(ignore_patterns, path)
            for root, dirs, names in os.walk(path):
                dirs[:] = sorted(
                    directory
                    for directory in dirs
                    if not ignored(os.path.abspath(os.path.join(root, directory)))
                )
                for name in sorted(names):
                    filename = os.path.join(root, name)
                    if not ignored(os.path.abspath(filename)):
                        add(filename)
        elif os.path.isfile(path):
            add(path)
        else:
            print(f"{path!r}: no such file or directory", file=sys.stderr)
    return files


CONFIG_KEYS = {
    "formats",
    "paths",
    "format",
    "language",
    "output",
    "rich",
    "exclude",
    "ignore",
    "recursive",
    "grouped",
}


def _string_list(value, name):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ValueError(f"{name} must be a string or a list of non-empty strings")
    return value


def load_config(path):
    data = load_jsonc(path)
    if isinstance(data, list):
        return load_formats(path), {}
    if not isinstance(data, dict):
        raise ValueError("config must be a JSON with Comments object or list")

    unknown = sorted(set(data) - CONFIG_KEYS)
    if unknown:
        raise ValueError("unknown config key(s): " + ", ".join(unknown))

    options = {}
    if "paths" in data:
        options["paths"] = _string_list(data["paths"], "paths")
    for key in ("format", "language", "output"):
        if key in data:
            if not isinstance(data[key], str) or not data[key]:
                raise ValueError(f"{key} must be a non-empty string")
            options[key] = data[key]
    if "rich" in data:
        value = data["rich"]
        if isinstance(value, bool):
            options["rich"] = value
        elif isinstance(value, str) and value.upper() in ("Y", "N"):
            options["rich"] = value.upper() == "Y"
        else:
            raise ValueError("rich must be a boolean or Y/N")
    for key in ("recursive", "grouped"):
        if key in data:
            if not isinstance(data[key], bool):
                raise ValueError(f"{key} must be a boolean")
            options[key] = data[key]
    for key in ("exclude", "ignore"):
        if key in data:
            options[key] = _string_list(data[key], key)

    return (load_formats(path) if "formats" in data else {}), options


def main():
    parser = argparse.ArgumentParser(description="Perform checks on LaTeX files.")
    parser.add_argument("paths", nargs="*", metavar="PATH", help="Files or directories; defaults to config paths")
    parser.add_argument("-R", "--recursive", action="store_true", default=None, help="Recurse into directories")
    parser.add_argument(
        "-I",
        "--ignore",
        action="append",
        metavar="PATTERN",
        help="Ignore paths matching PATTERN during recursion (repeatable; gitignore-style)",
    )
    parser.add_argument(
        "-l", "--language", choices=["EN", "RU"], default=None, help="Language for error descriptions (EN or RU)"
    )
    parser.add_argument("-r", "--rich", choices=["Y", "N"], default=None, help="Enable rich text in console output")
    parser.add_argument(
        "-t",
        "--format",
        help="Input format: tex (default), markdown, doxygen, or a name defined in --config",
    )
    parser.add_argument("-c", "--config", help="JSON with Comments file defining formats and CLI defaults")
    parser.add_argument("-o", "--output", metavar="FILE", help="Write results to FILE instead of stdout")
    parser.add_argument(
        "-x",
        "--exclude",
        action="append",
        metavar="CODE",
        help="Skip a check code (repeatable; comma-separated)",
    )
    fix_group = parser.add_mutually_exclusive_group()
    fix_group.add_argument(
        "-f",
        "--fix",
        action="store_true",
        help="Print a unified diff of the fixes suggested by the checks",
    )
    fix_group.add_argument(
        "-w",
        "--write",
        action="store_true",
        help="Apply the suggested fixes to the files in place",
    )
    parser.add_argument(
        "-g",
        "--grouped",
        action="store_true",
        default=None,
        help="Group results by check code with snippets and explanations",
    )
    args = parser.parse_args()

    config_formats = {}
    options = {}
    if args.config:
        try:
            config_formats, options = load_config(args.config)
        except (OSError, ValueError) as e:
            print(f"Could not read config {args.config}: {e}")
            return 1

    paths = args.paths or options.get("paths", [])
    if not paths:
        parser.error("the following arguments are required: PATH")
    recursive = args.recursive if args.recursive is not None else options.get("recursive", False)
    ignore = list(options.get("ignore", [])) + list(args.ignore or [])
    if ignore and not recursive:
        parser.error("--ignore requires --recursive")
    requested_format = args.format or options.get("format")
    language_name = (args.language or options.get("language", "EN")).upper()
    if language_name not in ("EN", "RU"):
        parser.error("language must be EN or RU")
    rich_name = args.rich if args.rich is not None else ("Y" if options.get("rich", True) else "N")
    grouped = args.grouped if args.grouped is not None else options.get("grouped", False)
    exclude_values = list(options.get("exclude", [])) + list(args.exclude or [])

    if requested_format:
        try:
            resolve_format("", requested_format, config_formats)
        except ValueError as e:
            print(str(e))
            return 1

    files = collect_files(paths, recursive, ignore)
    if not files:
        return

    output_path = args.output or options.get("output")
    output_file = None
    saved_stdout = sys.stdout
    if output_path:
        output_abs = os.path.normcase(os.path.abspath(output_path))
        if any(os.path.normcase(os.path.abspath(name)) == output_abs for name in files):
            print(f"{output_path!r} is also an input file; choose another --output", file=sys.stderr)
            return 1
        try:
            output_file = open(output_path, "w", encoding="utf-8", newline="")
        except OSError as error:
            print(f"Could not write {output_path}: {error}", file=sys.stderr)
            return 1
        sys.stdout = output_file
    try:
        language = SupportedLanguages.EN if language_name == "EN" else SupportedLanguages.RU
        rich = rich_name == "Y"
        excluded = parse_excludes(exclude_values)
        total_chosen = 0
        total_skipped = 0
        had_findings = False

        for filename in files:
            try:
                format_name, rules = resolve_format(filename, requested_format, config_formats)
            except ValueError as e:
                print(f"{filename}: {e}")
                continue

            try:
                with open(filename, mode="r", encoding="utf-8", newline="") as infile:
                    source = infile.read()
            except UnicodeDecodeError:
                continue
            except OSError as e:
                print(f"Could not read {filename}: {e}", file=sys.stderr)
                continue

            if args.fix or args.write:
                if rules is None:
                    diagnostics = collect_diagnostics(source, language=language, debug_mode=False)
                else:
                    diagnostics = collect_diagnostics_embedded(source, rules, language=language)
                diagnostics = [diagnostic for diagnostic in diagnostics if diagnostic.code not in excluded]
                fixed, chosen, skipped = fix_source(source, diagnostics, format_name)
                total_chosen += len(chosen)
                total_skipped += len(skipped)

                if args.write:
                    if fixed != source:
                        with open(filename, mode="w", encoding="utf-8", newline="") as outfile:
                            outfile.write(fixed)
                else:
                    diff = difflib.unified_diff(
                        source.splitlines(keepends=True),
                        fixed.splitlines(keepends=True),
                        fromfile=filename,
                        tofile=filename,
                    )
                    sys.stdout.writelines(diff)
                continue

            if grouped:
                if len(files) > 1:
                    print(f"{filename}:")
                if rules is None:
                    errors = perform_checks(source, language=language, debug_mode=False)
                else:
                    errors = perform_checks_embedded(source, rules, language=language)
                errors = filter_errors(errors, excluded)
                had_findings = had_findings or bool(errors)

                for key, value in errors.items():
                    print(f"{key}:")
                    print("\n    ".join(repr(source[max(0, t - 10) : t + 20]) for t in value))
                    if explanation := error_descriptions[language][key]:
                        print(f'\nExplanation:  {html_to_console(explanation["msg"], rich_text=rich)}\n')
                continue

            if rules is None:
                diagnostics = collect_diagnostics(source, language=language, debug_mode=False)
            else:
                diagnostics = collect_diagnostics_embedded(source, rules, language=language)
            diagnostics = [diagnostic for diagnostic in diagnostics if diagnostic.code not in excluded]
            diagnostics.sort(key=lambda diagnostic: diagnostic_sort_key(source, diagnostic))

            seen = set()
            for diagnostic in diagnostics:
                key = (diagnostic.code, diagnostic.start, diagnostic.end)
                if key in seen:
                    continue
                seen.add(key)
                location = format_location(source, diagnostic)
                if location is None:
                    print(f"{filename}: {diagnostic.code}")
                else:
                    print(f"{filename}:{location}: {diagnostic.code}")
                had_findings = True

        if args.fix and not total_chosen:
            print("No fixes suggested.")
        if args.write:
            print(f"Applied {total_chosen} fix(es); skipped {total_skipped} overlapping fix(es).")
        if args.fix or args.write:
            return 0
        return 1 if had_findings else 0
    finally:
        if output_file is not None:
            sys.stdout = saved_stdout
            output_file.close()


if __name__ == "__main__":
    sys.exit(main())
