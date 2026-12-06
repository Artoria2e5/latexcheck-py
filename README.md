# LaTeXcheck — a linter for LaTeX documents

This is a console script version of a similarly designed [online LaTeX linter](https://www.dainiak.com/latexcheck/). The kind of errors that the program checks for are in the vein of [ChkTeX](https://ctan.org/pkg/chktex).

It is assumed that syntactic errors that lead to $\LaTeX$ compilation failures (like unbalanced parentheses) have been eliminated prior to running the tool.

Please note that the checker’s output may easily contain false positives. This is unlikely to be possible to completely eliminate due to $\LaTeX$ complexity and flexibility.

Installation:
```bash
pip install latexcheck-2e5
```

This fork is published as `latexcheck-2e5`; the console command is still `latexcheck`.

Usage:
```bash
latexcheck somefile.tex
```

Each finding is printed on one line as `path:line:column: CODE`, or `path:line:start_column-end_column: CODE` for a range. Pass `--grouped` for the older per-code output with snippets and explanations.

TeX math is often embedded in Markdown or other markup instead of living in a standalone `.tex` file. Use `--format` to lint the formulas in place:

```bash
latexcheck --format doxygen doc.md
```

Built-in formats:
- `tex` (default): the whole file is LaTeX.
- `markdown`: `$...$` and `$$...$$`.
- `doxygen`: `\f$...\f$` and `\f[...\f]` (used by OpenCV's docs).

Doxygen rules set `infer_line_prefix`: the comment marker before the opening delimiter (`*`, `///`, or `//!`) is reused for continuation lines. A rule may also set `line_prefix` to an explicit regex.

For other delimiters, pass a JSON config. A format with `extensions` is selected automatically when `--format` is omitted:

```json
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

To silence a check that does not apply, use `--exclude` (repeatable, comma-separated):

```bash
latexcheck --exclude MULTIPLICATION_SIGN doc.md
```

Some checks have a mechanical fix. `--fix` prints a unified diff and leaves the file alone; `--write` applies the fixes in place:

```bash
latexcheck --format doxygen --fix doc.md
latexcheck --format doxygen --write doc.md
```

The fixer covers bare operator names (`max`), multiplication signs, Greek names, `\mbox`, low-level font commands, `\textit`, `>=`/`<=`, `\not =`/`\not \in`, ellipses, and inline math spans that only contain a single markup entity. It deliberately leaves prose and report-only checks alone; a diff is the safe way to review the rest.

Help:
```bash
latexcheck --help
```
