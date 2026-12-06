import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

from latexcheck import main
from latexcheck.cli import load_config
from latexcheck.embedded import load_formats


def write_jsonc(path, text):
    with open(path, "w", encoding="utf-8") as outfile:
        outfile.write(text)


class ConfigTests(unittest.TestCase):
    def run_main(self, argv):
        old_argv = sys.argv
        out = io.StringIO()
        try:
            sys.argv = ["latexcheck"] + argv
            with contextlib.redirect_stdout(out):
                status = main()
        finally:
            sys.argv = old_argv
        return out.getvalue(), status

    def test_jsonc_comments_and_trailing_commas(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = os.path.join(tmp, "config.jsonc")
            write_jsonc(
                config,
                "{\n"
                "  // Paths may be a single string or a list.\n"
                '  "paths": ["one.tex",],\n'
                '  "format": "tex",\n'
                "}\n",
            )
            formats, options = load_config(config)
            self.assertEqual(formats, {})
            self.assertEqual(options["paths"], ["one.tex"])
            self.assertEqual(options["format"], "tex")

    def test_config_paths_are_used_when_cli_has_none(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            config = os.path.join(tmp, "config.json")
            write_jsonc(
                config,
                "{\n"
                "  // Run this file with no arguments.\n"
                f'  "paths": {json.dumps([sample])},\n'
                '  "format": "tex",\n'
                '  "rich": false,\n'
                "}\n",
            )
            output, status = self.run_main(["--config", config])
            self.assertIn("BACKSLASH_NEEDED", output)
            self.assertNotIn("\x1b[", output)
            self.assertEqual(status, 1)

    def test_cli_flag_overrides_config(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            config = os.path.join(tmp, "config.json")
            write_jsonc(
                config,
                "{\n"
                f'  "paths": {json.dumps([sample])},\n'
                '  "format": "tex",\n'
                '  "grouped": false,\n'
                "}\n",
            )
            output, _ = self.run_main(["--config", config, "--grouped"])
            self.assertIn("BACKSLASH_NEEDED:", output)

    def test_config_recursive_and_ignore(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            skipped = os.path.join(tmp, "skip")
            os.mkdir(skipped)
            for directory in (tmp, skipped):
                with open(os.path.join(directory, "sample.tex"), "w", encoding="utf-8", newline="") as outfile:
                    outfile.write(source)
            config = os.path.join(tmp, "config.json")
            write_jsonc(
                config,
                "{\n"
                f'  "paths": {json.dumps([tmp])},\n'
                '  "format": "tex",\n'
                '  "recursive": true,\n'
                '  "ignore": ["skip",],\n'
                "}\n",
            )
            output, _ = self.run_main(["--config", config])
            self.assertIn(os.path.join(tmp, "sample.tex"), output)
            self.assertNotIn(os.path.join(skipped, "sample.tex"), output)

    def test_jsonc_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = os.path.join(tmp, "formats.jsonc")
            write_jsonc(
                config,
                "{\n"
                '  "formats": [\n'
                "    {\n"
                '      "name": "custom",\n'
                '      "extensions": [".md",],\n'
                '      "rules": [{"prefix": "\\f$", "suffix": "\\f$", "mode": "inline",},],\n'
                "    },\n"
                "  ],\n"
                "}\n",
            )
            formats = load_formats(config)
            self.assertIn("custom", formats)
            self.assertEqual(formats["custom"].extensions, [".md"])

    def test_output_option_writes_results(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            output_path = os.path.join(tmp, "hits.txt")
            stdout, status = self.run_main(["--output", output_path, sample])
            self.assertEqual(stdout, "")
            self.assertEqual(status, 1)
            with open(output_path, "r", encoding="utf-8") as hits:
                self.assertIn("BACKSLASH_NEEDED", hits.read())

    def test_output_cannot_overwrite_an_input(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                stdout, status = self.run_main(["--output", sample, sample])
            self.assertEqual(status, 1)
            self.assertEqual(stdout, "")
            self.assertIn("also an input file", err.getvalue())
            with open(sample, "r", encoding="utf-8", newline="") as infile:
                self.assertEqual(infile.read(), source)

    def test_config_can_set_output(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            output_path = os.path.join(tmp, "hits.txt")
            config = os.path.join(tmp, "config.json")
            write_jsonc(
                config,
                "{\n"
                f'  "paths": {json.dumps([sample])},\n'
                '  "output": ' + json.dumps(output_path) + ',\n'
                '  "format": "tex",\n'
                "}\n",
            )
            stdout, status = self.run_main(["--config", config])
            self.assertEqual(stdout, "")
            self.assertEqual(status, 1)
            with open(output_path, "r", encoding="utf-8") as hits:
                self.assertIn("BACKSLASH_NEEDED", hits.read())

    def test_short_format_and_grouped_flags(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            stdout, status = self.run_main(["-t", "tex", "-g", sample])
            self.assertIn("BACKSLASH_NEEDED:", stdout)
            self.assertEqual(status, 1)

    def test_short_exclude_flag(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            stdout, status = self.run_main(["-x", "BACKSLASH_NEEDED", sample])
            self.assertEqual(stdout, "")
            self.assertEqual(status, 0)

    def test_short_fix_flag(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            stdout, status = self.run_main(["-f", sample])
            self.assertIn("+\\[ V \\leftarrow \\max(R,G,B) \\]", stdout)
            self.assertEqual(status, 0)

    def test_short_config_and_output_flags(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            output_path = os.path.join(tmp, "hits.txt")
            config = os.path.join(tmp, "config.json")
            write_jsonc(
                config,
                "{\n"
                f'  "paths": {json.dumps([sample])},\n'
                '  "format": "tex",\n'
                "}\n",
            )
            stdout, status = self.run_main(["-c", config, "-o", output_path])
            self.assertEqual(stdout, "")
            self.assertEqual(status, 1)
            with open(output_path, "r", encoding="utf-8") as hits:
                self.assertIn("BACKSLASH_NEEDED", hits.read())

    def test_short_write_flag(self):
        source = r"\[ V \leftarrow max(R,G,B) \]" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.tex")
            with open(sample, "w", encoding="utf-8", newline="") as outfile:
                outfile.write(source)
            stdout, status = self.run_main(["-w", sample])
            self.assertIn("Applied 1 fix(es)", stdout)
            self.assertEqual(status, 0)
            with open(sample, "r", encoding="utf-8", newline="") as infile:
                self.assertIn("\\max", infile.read())

    def test_unknown_config_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = os.path.join(tmp, "config.json")
            write_jsonc(config, '{"unknown": true}\n')
            with self.assertRaises(ValueError):
                load_config(config)


if __name__ == "__main__":
    unittest.main()
