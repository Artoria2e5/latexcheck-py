# LaTeXcheck — a linter for LaTeX documents

This is a console script version of a similarly designed [online LaTeX linter](https://www.dainiak.com/latexcheck/). The kind of errors that the program checks for are in the vein of [ChkTeX](https://ctan.org/pkg/chktex).

It is assumed that syntactic errors that lead to $\LaTeX$ compilation failures (like unbalanced parentheses) have been eliminated prior to running the tool.

Please note that the checker’s output may easily contain false positives. This is unlikely to be possible to completely eliminate due to $\LaTeX$ complexity and flexibility.

## Installation
```bash
pip install latexcheck-2e5
```

This fork is published as `latexcheck-2e5`. The console command is still `latexcheck`.

## Usage
```bash
latexcheck somefile.tex
latexcheck first.tex second.tex
```

Directories need `-R`/`--recursive`. Use `-I`/`--ignore` to prune paths while recursing; the option is repeatable. Patterns follow `.gitignore`: a bare name matches at any depth, a pattern with `/` is relative to each root, a leading `/` anchors it, and a trailing `/` matches directories only:

```bash
latexcheck --format doxygen -R -I 3rdparty -I "*.min.js" doc/
```

Each finding takes one line: `path:line:column: CODE`, or `path:line:start_column-end_column: CODE` for a range. The command exits 1 when it reports findings. Pass `-g`/`--grouped` for the older output with snippets and explanations.

Use `--output FILE` (or `-o FILE`) to write results to a file instead of stdout. Errors still go to stderr.

## Configuration

`-c`/`--config` reads a JSON with Comments file; comments and trailing commas are allowed.
It can define formats and defaults for most options:

```jsonc
{
  // Used when no paths are given on the command line.
  "paths": ["doc/"],
  "format": "doxygen",
  "recursive": true,
  "ignore": ["3rdparty", "*.min.js"],
  "exclude": ["MULTIPLICATION_SIGN"],
  "language": "EN",
  "output": "hits.txt",
  "rich": true,
  "grouped": false
}
```

- `paths`: a path or an array of paths.
- `format`: `tex`, `markdown`, `doxygen`, or a name from `formats`.
- `formats`: custom embedded-math formats; see below.
- `recursive`: recurse into directories.
- `ignore`: gitignore-style patterns for `recursive`; accepts a string or an array.
- `exclude`: check codes to skip; accepts a string or an array.
- `language`: `EN` or `RU`.
- `output`: write results to this file instead of stdout.
- `rich`: rich terminal output; `true`/`false`.
- `grouped`: group findings by check code with snippets and explanations.

Command-line paths replace `paths`.
Explicit scalar flags override their config values.
`exclude` and `ignore` are combined with the command-line values.

### Formats

TeX math often sits inside Markdown or another markup file, not a standalone `.tex` file.
Use `-t`/`--format` to check the formulas where they are:

```bash
latexcheck --format doxygen doc.md
```

Built-in formats:
- `tex` (default): the whole file is LaTeX.
- `markdown`: `$...$` and `$$...$$`.
- `doxygen`: `\f$...\f$` and `\f[...\f]` (used by OpenCV's docs).

Doxygen rules set `infer_line_prefix`.
The comment marker before the opening delimiter (`*`, `///`, or `//!`) is reused on continuation lines.
A rule can also set `line_prefix` to an explicit regex.

For other delimiters, add a `formats` array to the config.
If you omit `-t`/`--format`, a format with a matching `extensions` entry is selected automatically:

```jsonc
{
  "formats": [
    {
      "name": "opencv",
      "extensions": [".md"],
      "rules": [
        {"prefix": "\\f$", "suffix": "\\f$", "mode": "inline"},
        {"prefix": "\\f[", "suffix": "\\f]", "mode": "display"}
      ]
    }
  ]
}
```

```bash
latexcheck --config formats.json doc.md
```

Use `-x`/`--exclude` to skip a check code. You can repeat the option or separate codes with commas:

```bash
latexcheck --exclude MULTIPLICATION_SIGN doc.md
```

Some checks have a mechanical fix. `-f`/`--fix` prints a unified diff and leaves the file alone. `-w`/`--write` applies the fixes in place:

```bash
latexcheck --format doxygen --fix doc.md
latexcheck --format doxygen --write doc.md
```

The fixer handles bare operator names (`max`), multiplication signs, Greek names, `\mbox`, low-level font commands, `\textit`, `>=`/`<=`, `\not =`/`\not \in`, ellipses, and inline math spans that contain only one markup entity. It leaves prose and report-only checks alone. Review the diff before using `-w`/`--write`.

Help:
```bash
latexcheck --help
```
