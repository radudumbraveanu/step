# generated-by: AI, model claude-sonnet-5-5
"""Tests for step_viewer.server.split_java. Run from the repo root:

    python -m unittest discover -s tests -t .
"""
import unittest

from step_viewer.server import split_java


def u16(text):
    return text.encode("utf-16-le")


def titles(src):
    return [s["title"] for s in split_java(src)]


class SplitJavaTest(unittest.TestCase):
    def assert_lossless(self, src):
        """Every step text is the exact slice of the file at its start (UTF-16 units)."""
        raw = u16(src)
        for s in split_java(src):
            n = len(u16(s["text"])) // 2
            self.assertEqual(raw[2 * s["start"]:2 * (s["start"] + n)].decode("utf-16-le"), s["text"], s["title"])

    def test_methods_and_intro(self):
        src = (
            "package p;\n\nimport java.util.List;\n\npublic class Foo {\n"
            "    private int x;\n\n"
            "    void a() {\n        x++;\n    }\n\n"
            "    String b(int n, String s) {\n        return s;\n    }\n}\n"
        )
        steps = split_java(src)
        self.assertEqual([s["title"] for s in steps], ["Intro", "a()", "b(int, String)"])
        self.assertEqual(steps[0]["start"], 0)
        self.assertEqual(steps[0]["text"], "package p;\n\nimport java.util.List;\n\npublic class Foo {\n    private int x;")
        self.assertEqual(steps[1]["text"], "void a() {\n        x++;\n    }")
        self.assert_lossless(src)

    def test_javadoc_and_annotations_belong_to_the_method(self):
        src = (
            "class Foo {\n"
            "    int x; // trailing note\n"
            "    /** Does a. */\n"
            "    @Override\n"
            "    @SuppressWarnings({\"a\", \"b\"})\n"
            "    public void a() {}\n}\n"
        )
        steps = split_java(src)
        self.assertEqual(steps[0]["text"], "class Foo {\n    int x; // trailing note")
        self.assertTrue(steps[1]["text"].startswith("/** Does a. */\n    @Override"))
        self.assertEqual(titles(src), ["Intro", "a()"])
        self.assert_lossless(src)

    def test_constructor_uses_class_name(self):
        self.assertEqual(titles("class Foo { Foo(int a) {} }"), ["Intro", "Foo(int)"])

    def test_nested_types_prefix_and_flat_list(self):
        src = (
            "class Outer {\n"
            "  void a() {}\n"
            "  static class Inner {\n    void run() {}\n"
            "    class Deep { void go() {} }\n  }\n"
            "  void z() {}\n}\n"
            "class Second { void s() {} }\n"
        )
        self.assertEqual(titles(src), ["Intro", "a()", "Inner.run()", "Inner.Deep.go()", "z()", "s()"])
        self.assert_lossless(src)

    def test_interface_declarations_without_body_are_steps(self):
        src = "interface I {\n  int X = 1;\n  int y = compute();\n  void run();\n  default void d() {}\n  int n(int a) throws Exception;\n}\n"
        self.assertEqual(titles(src), ["Intro", "run()", "d()", "n(int)"])

    def test_lambdas_and_anonymous_classes_stay_inside_their_method(self):
        src = (
            "class Foo {\n"
            "  Runnable r = new Runnable() { public void run() {} };\n"
            "  Runnable l = () -> { work(); };\n"
            "  void a() {\n    Runnable q = new Runnable() { public void run() {} };\n    list.forEach(x -> { use(x); });\n  }\n}\n"
        )
        self.assertEqual(titles(src), ["Intro", "a()"])
        self.assertIn("list.forEach", split_java(src)[1]["text"])

    def test_braces_in_literals_and_comments_are_ignored(self):
        src = (
            "class Foo {\n"
            "  // } not a brace\n"
            "  /* { also not */\n"
            "  void a() {\n    String s = \"}\";\n    char c = '{';\n    char q = '\\'';\n"
            "    String t = \"\"\"\n      } \\\"\"\" {\n      \"\"\";\n  }\n"
            "  void b() {}\n}\n"
        )
        self.assertEqual(titles(src), ["Intro", "a()", "b()"])
        self.assert_lossless(src)

    def test_fields_with_annotation_arguments_and_array_initializers(self):
        src = (
            "class Foo {\n"
            "  @Deprecated(since = \"1\") int x;\n"
            "  int[] a = {1, 2};\n"
            "  int[][] b = {{1}, {2}};\n"
            "  static { init(); }\n"
            "  { more(); }\n"
            "  @A(x = 1) void m() {}\n}\n"
        )
        self.assertEqual(titles(src), ["Intro", "m()"])

    def test_titles_with_generics_varargs_and_modifiers(self):
        src = (
            "class Foo {\n"
            "  <T> T first(List<T> l) { return null; }\n"
            "  void m(Map<String, List<Integer>> a, final int... n, @Nullable String s) {}\n"
            "  void arr(int a[], String[] b) {}\n"
            "}\n"
        )
        self.assertEqual(
            titles(src),
            ["Intro", "first(List<T>)", "m(Map<String, List<Integer>>, int..., String)", "arr(int[], String[])"],
        )

    def test_enum_constants_are_not_steps(self):
        src = "enum E {\n  A(1) { void f() {} },\n  B(2);\n  E(int n) {}\n  void m() {}\n}\n"
        self.assertEqual(titles(src), ["Intro", "E(int)", "m()"])

    def test_record_compact_constructor_and_methods(self):
        src = "record Point(int x, int y) {\n  Point {\n    check();\n  }\n  int sum() { return x + y; }\n}\n"
        self.assertEqual(titles(src), ["Intro", "Point(compact)", "sum()"])

    def test_method_named_like_a_type_keyword(self):
        self.assertEqual(titles("class Foo { void record(int x) throws E {} }"), ["Intro", "record(int)"])

    def test_no_methods_or_broken_source_gives_no_steps(self):
        self.assertEqual(split_java(""), [])
        self.assertEqual(split_java("class Foo { int x; }"), [])
        self.assertEqual(split_java("class Foo { void a() { }"), [])
        self.assertEqual(split_java("class Foo { void a() {} } }"), [])
        self.assertEqual(split_java("class Foo { /* never closed\n void a() {} }"), [])
        self.assertEqual(split_java('class Foo { String s = "open;\n void a() {} }'), [])

    def test_offsets_are_utf16_units(self):
        src = 'class Foo {\n  String s = "\U0001F600";\n  void a() {}\n  void b() { String t = "\U0001F600"; }\n}\n'
        self.assertEqual(titles(src), ["Intro", "a()", "b()"])
        self.assert_lossless(src)
        self.assertEqual(split_java(src)[1]["start"], len(u16(src[:src.index("void a")])) // 2)

    def test_crlf_is_preserved(self):
        src = "class Foo {\r\n  void a() {\r\n    x();\r\n  }\r\n}\r\n"
        steps = split_java(src)
        self.assertEqual(steps[1]["text"], "void a() {\r\n    x();\r\n  }")
        self.assert_lossless(src)


if __name__ == "__main__":
    unittest.main()
