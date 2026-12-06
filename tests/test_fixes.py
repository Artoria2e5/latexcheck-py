import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from latexcheck import collect_diagnostics, main
from latexcheck.embedded import BUILTIN_FORMATS, collect_diagnostics_embedded
from latexcheck.fixes import Fix, apply_fixes, fix_source


class FixTests(unittest.TestCase):
    def fix(self, source, fmt="tex"):
        if fmt == "tex":
            diagnostics = collect_diagnostics(source)
        else:
            diagnostics = collect_diagnostics_embedded(source, BUILTIN_FORMATS[fmt].rules)
        return fix_source(source, diagnostics, fmt)[0]

    def test_operator(self):
        self.assertEqual(self.fix(r"\[ max(a,b) \]"), r"\[ \max(a,b) \]")

    def test_multiplication_sign(self):
        self.assertEqual(self.fix(r"\[ a * b \]"), r"\[ a \cdot b \]")

    def test_text_in_math_mode(self):
        self.assertEqual(self.fix(r"\[ foobar \]"), r"\[ \mathit{foobar} \]")

    def test_greek_name_becomes_command(self):
        self.assertEqual(self.fix(r"\[ delta \]"), r"\[ \delta \]")

    def test_upper_greek_name_becomes_command(self):
        self.assertEqual(self.fix(r"\[ Delta \]"), r"\[ \Delta \]")
        self.assertEqual(self.fix(r"\[ Omega \]"), r"\[ \Omega \]")

    def test_prose_word_is_left_alone(self):
        source = r"\[ otherwise \]"
        self.assertEqual(self.fix(source), source)

    def test_multiplication_before_letter_gets_separator(self):
        self.assertEqual(self.fix(r"\[ 116*Y \]"), r"\[ 116\cdot Y \]")

    def test_text_command_contents_are_not_wrapped(self):
        source = r"\[ \text{foobar} \]"
        codes = [diagnostic.code for diagnostic in collect_diagnostics(source)]
        self.assertNotIn("TEXT_IN_MATH_MODE", codes)
        self.assertEqual(self.fix(source), source)

    def test_mbox_becomes_text(self):
        self.assertEqual(self.fix(r"\[ \mbox{foobar} \]"), r"\[ \text{foobar} \]")

    def test_low_level_font(self):
        self.assertEqual(self.fix(r"\[ \bf x \]"), r"\[ \mathbf x \]")

    def test_textit_becomes_emph(self):
        self.assertEqual(self.fix(r"\textit{foo}"), r"\emph{foo}")

    def test_le_as_command(self):
        self.assertEqual(self.fix(r"\[ a >= b \]"), r"\[ a \ge b \]")

    def test_incorporate_not(self):
        self.assertEqual(self.fix(r"\[ a \not = b \]"), r"\[ a \ne b \]")
        self.assertEqual(self.fix(r"\[ a \not \in b \]"), r"\[ a \notin b \]")

    def test_ellipsis(self):
        self.assertEqual(self.fix(r"\[ a ... b \]"), r"\[ a \ldots b \]")

    def test_embedded_markdown(self):
        source = r"$\leftrightarrow$ and $max(R,G,B)$"
        self.assertEqual(self.fix(source, "markdown"), r"&harr; and $\max(R,G,B)$")

    def test_greek_markup_entity_is_derived(self):
        self.assertEqual(self.fix(r"$\alpha$", "markdown"), "&alpha;")
        self.assertEqual(self.fix(r"$\Gamma$", "markdown"), "&Gamma;")
        self.assertEqual(self.fix(r"$\varepsilon$", "markdown"), "&varepsilon;")

    def test_embedded_doxygen(self):
        source = r"* \f[V \leftarrow max(R,G,B)\f]"
        self.assertEqual(self.fix(source, "doxygen"), r"* \f[V \leftarrow \max(R,G,B)\f]")

    def test_apply_fixes_skips_overlaps(self):
        fixed, chosen, skipped = apply_fixes(
            "abcdef", [Fix(0, 3, "X", "TEST"), Fix(2, 5, "Y", "TEST")]
        )
        self.assertEqual(fixed, "Xdef")
        self.assertEqual(len(chosen), 1)
        self.assertEqual(len(skipped), 1)

    def test_apply_fixes_prefers_priority(self):
        fixed, chosen, _ = apply_fixes(
            "abc", [Fix(0, 3, "low", "TEST", 1), Fix(0, 3, "high", "TEST", 2)]
        )
        self.assertEqual(fixed, "high")
        self.assertEqual(chosen[0].replacement, "high")


class CliFixTests(unittest.TestCase):
    def run_main(self, argv):
        old_argv = sys.argv
        out = io.StringIO()
        try:
            sys.argv = ["latexcheck"] + argv
            with contextlib.redirect_stdout(out):
                main()
        finally:
            sys.argv = old_argv
        return out.getvalue()

    def test_fix_preview_does_not_write(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample.tex")
            with open(path, "w", encoding="utf-8", newline="") as sample:
                sample.write(source)
            output = self.run_main(["--fix", path])
            self.assertIn(r"+\[ V \leftarrow \max(R,G,B) \]", output)
            with open(path, "r", encoding="utf-8", newline="") as sample:
                self.assertEqual(sample.read(), source)

    def test_default_output_is_line_based(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample.tex")
            with open(path, "w", encoding="utf-8", newline="") as sample:
                sample.write(source)
            output = self.run_main([path])
            self.assertIn(f"{path}:1:17-26: BACKSLASH_NEEDED", output)

    def test_grouped_output_is_still_available(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample.tex")
            with open(path, "w", encoding="utf-8", newline="") as sample:
                sample.write(source)
            output = self.run_main(["--grouped", path])
            self.assertIn("BACKSLASH_NEEDED:", output)

    def test_write_applies_fixes(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample.tex")
            with open(path, "w", encoding="utf-8", newline="") as sample:
                sample.write(source)
            output = self.run_main(["--write", path])
            self.assertIn("Applied 1 fix(es)", output)
            with open(path, "r", encoding="utf-8", newline="") as sample:
                self.assertEqual(sample.read(), r"\[ V \leftarrow \max(R,G,B) \]" + "\n")

    def test_multiple_paths(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            first = os.path.join(tmp, "first.tex")
            second = os.path.join(tmp, "second.tex")
            for path in (first, second):
                with open(path, "w", encoding="utf-8", newline="") as sample:
                    sample.write(source)
            output = self.run_main([first, second])
            self.assertIn("first.tex:1:17-26: BACKSLASH_NEEDED", output)
            self.assertIn("second.tex:1:17-26: BACKSLASH_NEEDED", output)

    def test_recursive_with_ignore(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            skipped = os.path.join(tmp, "skip")
            os.makedirs(skipped)
            for path in (os.path.join(tmp, "kept.tex"), os.path.join(skipped, "ignored.tex")):
                with open(path, "w", encoding="utf-8", newline="") as sample:
                    sample.write(source)
            output = self.run_main(["-R", "-I", "skip", tmp])
            self.assertIn("kept.tex:1:17-26: BACKSLASH_NEEDED", output)
            self.assertNotIn("ignored.tex", output)

    def test_ignore_leading_slash_anchors_at_root(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            nested = os.path.join(tmp, "nested", "skip")
            os.makedirs(nested)
            for path in (os.path.join(tmp, "skip", "root.tex"), os.path.join(nested, "nested.tex")):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="") as sample:
                    sample.write(source)
            output = self.run_main(["-R", "-I", "/skip", tmp])
            self.assertNotIn("root.tex", output)
            self.assertIn("nested.tex:1:17-26: BACKSLASH_NEEDED", output)

    def test_ignore_bare_name_matches_any_depth(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            ignored = os.path.join(tmp, "nested", "3rdparty")
            os.makedirs(ignored)
            with open(os.path.join(ignored, "ignored.tex"), "w", encoding="utf-8", newline="") as sample:
                sample.write(source)
            output = self.run_main(["-R", "-I", "3rdparty", tmp])
            self.assertNotIn("ignored.tex", output)


if __name__ == "__main__":
    unittest.main()
