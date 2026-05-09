"""Unit tests for ``atlassiancli.infrastructure.yaml_codec``."""

from __future__ import annotations

import unittest

from atlassiancli.infrastructure.yaml_codec import (
    YamlParseError,
    safe_dump,
    safe_load,
)


class EmptyInputTests(unittest.TestCase):
    def test_empty_input_returns_none(self) -> None:
        self.assertIsNone(safe_load(""))
        self.assertIsNone(safe_load("\n\n   \n"))


class SimpleMappingTests(unittest.TestCase):
    def test_simple_mapping(self) -> None:
        data = safe_load("a: 1\nb: two\nc: 3.5\n")
        self.assertEqual(data, {"a": 1, "b": "two", "c": 3.5})


class NestedMappingTests(unittest.TestCase):
    def test_nested_mapping(self) -> None:
        text = "outer:\n  inner:\n    leaf: hello\n  sibling: 42\n"
        self.assertEqual(
            safe_load(text),
            {"outer": {"inner": {"leaf": "hello"}, "sibling": 42}},
        )


class BlockSequenceTests(unittest.TestCase):
    def test_block_sequence(self) -> None:
        text = "items:\n  - a\n  - b\n  - 3\n"
        self.assertEqual(safe_load(text), {"items": ["a", "b", 3]})


class CompactMappingInSequenceTests(unittest.TestCase):
    def test_compact_mapping_in_sequence(self) -> None:
        text = "tasks:\n  - id: 1\n    name: first\n  - id: 2\n    name: second\n"
        self.assertEqual(
            safe_load(text),
            {"tasks": [{"id": 1, "name": "first"}, {"id": 2, "name": "second"}]},
        )


class FlowSequenceTests(unittest.TestCase):
    def test_flow_sequence_simple(self) -> None:
        self.assertEqual(safe_load("vals: [a, b, c]\n"), {"vals": ["a", "b", "c"]})

    def test_flow_sequence_quoted(self) -> None:
        # Quoted entries protect commas + spaces inside.
        self.assertEqual(
            safe_load('vals: ["foo, bar", \'baz\']\n'),
            {"vals": ["foo, bar", "baz"]},
        )

    def test_empty_flow_sequence(self) -> None:
        self.assertEqual(safe_load("vals: []\n"), {"vals": []})


class NullScalarTests(unittest.TestCase):
    def test_null_scalars(self) -> None:
        self.assertEqual(
            safe_load("a: null\nb: ~\nc:\n"),
            {"a": None, "b": None, "c": None},
        )


class BoolScalarTests(unittest.TestCase):
    def test_bool_scalars(self) -> None:
        text = "a: true\nb: false\nc: yes\nd: no\ne: on\nf: off\n"
        self.assertEqual(
            safe_load(text),
            {"a": True, "b": False, "c": True, "d": False, "e": True, "f": False},
        )


class NumericScalarTests(unittest.TestCase):
    def test_int_and_float_scalars(self) -> None:
        text = "i: 42\nneg: -7\nzero: 0\nf: 3.14\nexp: 1e3\nhex: 0x10\noct: 0o17\n"
        self.assertEqual(
            safe_load(text),
            {"i": 42, "neg": -7, "zero": 0, "f": 3.14, "exp": 1000.0, "hex": 16, "oct": 15},
        )


class QuotedStringTests(unittest.TestCase):
    def test_double_quoted_with_escapes(self) -> None:
        text = 'k: "line\\none\\ttwo"\n'
        self.assertEqual(safe_load(text), {"k": "line\none\ttwo"})

    def test_single_quoted_literal(self) -> None:
        # Backslashes inside single quotes are literal.
        text = "k: 'no\\nescape'\n"
        self.assertEqual(safe_load(text), {"k": "no\\nescape"})

    def test_single_quoted_doubled_quote(self) -> None:
        # ``''`` is the standard escape for a literal apostrophe.
        text = "k: 'It''s fine'\n"
        self.assertEqual(safe_load(text), {"k": "It's fine"})


class BlockLiteralTests(unittest.TestCase):
    def test_block_literal_clip(self) -> None:
        text = "key: |\n  line one\n  line two\n"
        self.assertEqual(safe_load(text), {"key": "line one\nline two\n"})

    def test_block_literal_strip(self) -> None:
        text = "key: |-\n  text\n"
        self.assertEqual(safe_load(text), {"key": "text"})

    def test_block_literal_keep_preserves_trailing_newlines(self) -> None:
        text = "key: |+\n  hello\n\n\n"
        self.assertEqual(safe_load(text), {"key": "hello\n\n\n"})


class CommentTests(unittest.TestCase):
    def test_comments_stripped(self) -> None:
        text = "# leading comment\nkey: value  # trailing\nother: x\n"
        self.assertEqual(safe_load(text), {"key": "value", "other": "x"})

    def test_comment_inside_quoted_string_preserved(self) -> None:
        text = 'key: "value # not a comment"\n'
        self.assertEqual(safe_load(text), {"key": "value # not a comment"})


class DocumentSeparatorTests(unittest.TestCase):
    def test_document_separator_ignored(self) -> None:
        text = "---\nkey: value\n...\n"
        self.assertEqual(safe_load(text), {"key": "value"})


class UnsupportedSyntaxTests(unittest.TestCase):
    def test_anchor_raises_parse_error(self) -> None:
        with self.assertRaises(YamlParseError):
            safe_load("a: &anchor 1\nb: *anchor\n")

    def test_alias_raises_parse_error(self) -> None:
        # An alias-only top-level value triggers the ``*`` rejection path.
        with self.assertRaises(YamlParseError):
            safe_load("- &id 1\n- *id\n")

    def test_tag_raises_parse_error(self) -> None:
        with self.assertRaises(YamlParseError):
            safe_load("!!str 12345\n")

    def test_flow_map_raises_parse_error(self) -> None:
        with self.assertRaises(YamlParseError):
            safe_load("data: {a: 1}\n")

    def test_folded_scalar_raises_parse_error(self) -> None:
        with self.assertRaises(YamlParseError):
            safe_load("k: >\n  text\n")


class WriterTests(unittest.TestCase):
    def test_safe_dump_simple_mapping(self) -> None:
        out = safe_dump({"a": 1, "b": "two"})
        self.assertIn("a: 1", out)
        self.assertIn("b: two", out)

    def test_safe_dump_emits_block_literal_for_multiline_string(self) -> None:
        out = safe_dump({"text": "line one\nline two"})
        self.assertIn("text: |-", out)
        self.assertIn("line one", out)
        self.assertIn("line two", out)

    def test_safe_dump_quotes_strings_with_special_chars(self) -> None:
        # Leading colon-like indicator + trailing colon-bearing text → must
        # be quoted to round-trip safely.
        out = safe_dump({"k": ": leading"})
        self.assertIn("k: ': leading'", out)

    def test_safe_dump_quotes_reserved_words(self) -> None:
        out = safe_dump({"k": "yes"})
        self.assertIn("k: 'yes'", out)

    def test_safe_dump_quotes_pure_numeric_strings(self) -> None:
        out = safe_dump({"k": "42"})
        self.assertIn("k: '42'", out)


class RoundTripTests(unittest.TestCase):
    def _roundtrip(self, data: object) -> object:
        rendered = safe_dump(data)
        return safe_load(rendered)

    def test_round_trip_scalars(self) -> None:
        cases: list[object] = [None, True, False, 0, 42, -3, 3.14, "hello"]
        for c in cases:
            with self.subTest(value=c):
                self.assertEqual(self._roundtrip({"k": c}), {"k": c})

    def test_round_trip_nested_mapping(self) -> None:
        original = {"outer": {"inner": {"leaf": "x"}, "sibling": 42}}
        self.assertEqual(self._roundtrip(original), original)

    def test_round_trip_block_sequence(self) -> None:
        original = {"items": ["a", "b", 3, True, None]}
        self.assertEqual(self._roundtrip(original), original)

    def test_round_trip_compact_mapping_in_sequence(self) -> None:
        original = {"tasks": [{"id": 1, "name": "first"}, {"id": 2, "name": "second"}]}
        self.assertEqual(self._roundtrip(original), original)

    def test_round_trip_multiline_string(self) -> None:
        original = {"description": "line one\nline two\nline three"}
        self.assertEqual(self._roundtrip(original), original)

    def test_round_trip_all_constructs_combined(self) -> None:
        original = {
            "product": {"id": "atlassiancli", "name": "AtlassianCLI"},
            "tags": ["one", "two", "three"],
            "tasks": [
                {"id": 1, "name": "first", "done": True},
                {"id": 2, "name": "second", "done": False},
            ],
            "notes": "first line\nsecond line",
            "config": {
                "enabled": True,
                "thresholds": {"warning": 80, "critical": 95},
                "ignored": None,
            },
            "numeric_string": "42",
        }
        self.assertEqual(self._roundtrip(original), original)


class WriterEmptyContainerTests(unittest.TestCase):
    def test_empty_dict_emitted_as_flow(self) -> None:
        self.assertEqual(safe_dump({}).strip(), "{}")

    def test_empty_list_emitted_as_flow(self) -> None:
        self.assertEqual(safe_dump([]).strip(), "[]")


class BytesInputTests(unittest.TestCase):
    def test_bytes_input_decoded_as_utf8(self) -> None:
        self.assertEqual(safe_load(b"k: v\n"), {"k": "v"})


if __name__ == "__main__":
    unittest.main()
