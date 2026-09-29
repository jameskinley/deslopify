import pytest

from deslopify.syntax import SYNTAX

PYTHON = '''\
import os

# Loop over the users
# and email them
for user in users:
    send(user)  # send it

s = "# not a comment"
t = f"{s} # nor this"
x = 1  # noqa: E501
'''

JAVA = '''\
class A {
    // Loop over the users
    // and email them
    void run() {
        send(user); // send it
        String s = "// not a comment";
        String t = """
            /* nor this */
            """;
        int x = 1; // NOSONAR
    }
}
'''

LANGUAGES = {
    "python": ("a.py", PYTHON, {"block": (3, 4, 5), "trailing": 6}),
    "java": ("A.java", JAVA, {"block": (2, 3, 4), "trailing": 5}),
}


@pytest.fixture(params=LANGUAGES, ids=list(LANGUAGES))
def language(request):
    path, source, lines = LANGUAGES[request.param]
    return request.param, path, source, lines


def test_supports_only_known_extensions():
    assert SYNTAX.supports("src/a.py")
    assert SYNTAX.supports("src/A.java")
    assert not SYNTAX.supports("README.md")


def test_finds_blocks_and_trailing_comments_but_not_strings_or_directives(language):
    name, path, source, lines = language
    block, trailing = SYNTAX.comments(path, source)

    assert (block.language, block.text) == (name, "Loop over the users and email them")
    assert (block.start_line, block.end_line, block.target_line) == lines["block"]
    assert not block.trailing

    assert trailing.text == "send it"
    assert trailing.trailing
    assert trailing.start_line == trailing.target_line == lines["trailing"]


def test_removing_a_block_deletes_its_lines(language):
    _, path, source, lines = language
    block, _ = SYNTAX.comments(path, source)
    start, end, _ = lines["block"]

    cleaned = SYNTAX.without(source, [block])

    expected = source.splitlines(keepends=True)
    del expected[start - 1:end]
    assert cleaned == "".join(expected)
    assert SYNTAX.is_valid(path, cleaned)


def test_removing_a_trailing_comment_keeps_the_code(language):
    _, path, source, lines = language
    _, trailing = SYNTAX.comments(path, source)

    cleaned = SYNTAX.without(source, [trailing])

    line = cleaned.splitlines()[lines["trailing"] - 1]
    assert line.endswith("send(user)" if path.endswith(".py") else "send(user);")
    assert SYNTAX.is_valid(path, cleaned)


def test_removing_everything_leaves_directives(language):
    _, path, source, _ = language
    cleaned = SYNTAX.without(source, SYNTAX.comments(path, source))

    assert "noqa" in cleaned or "NOSONAR" in cleaned
    assert SYNTAX.comments(path, cleaned) == []


def test_python_skips_shebang_and_encoding():
    source = "#!/usr/bin/env python\n# -*- coding: utf-8 -*-\nx = 1\n"
    assert SYNTAX.comments("a.py", source) == []


def test_java_judges_javadoc_and_block_comments():
    source = "class A {\n    /**\n     * The name.\n     * @return the name\n     */\n    String name() { return name; }\n    /* Cached for the session */\n    int id;\n}\n"
    javadoc, block = SYNTAX.comments("A.java", source)
    assert (javadoc.text, javadoc.start_line, javadoc.end_line, javadoc.target_line) == ("The name. @return the name", 2, 5, 6)
    assert (block.text, block.target_line) == ("Cached for the session", 8)
    assert SYNTAX.without(source, [javadoc]).startswith("class A {\n    String name()")


def test_multiline_block_comment_text_drops_the_stars():
    source = "class A {\n    /*\n     * Kept in sync with\n     * the billing service\n     */\n    int id;\n}\n"
    (comment,) = SYNTAX.comments("A.java", source)
    assert comment.text == "Kept in sync with the billing service"
    assert (comment.start_line, comment.end_line) == (2, 5)


def test_removal_is_correct_after_non_ascii_text():
    source = 'label = "£"  # the currency symbol\n'
    (comment,) = SYNTAX.comments("a.py", source)
    assert SYNTAX.without(source, [comment]) == 'label = "£"\n'


def test_is_valid_detects_broken_source():
    assert SYNTAX.is_valid("a.py", "x = 1\n")
    assert not SYNTAX.is_valid("a.py", "def (:\n")


JAVADOC = '''\
class A {
    /**
     * Opens the pool lazily; call start() first.
     *
     * This method returns the pool.
     *
     * @return the pool
     */
    Pool pool() { return pool; }
}
'''


def test_javadoc_paragraphs_are_judged_separately():
    first, second, tags = SYNTAX.comments("A.java", JAVADOC)

    assert [c.text for c in (first, second, tags)] == [
        "Opens the pool lazily; call start() first.", "This method returns the pool.", "@return the pool"]
    assert [(c.start_line, c.end_line, c.target_line) for c in (first, second, tags)] == [(3, 3, 9), (5, 5, 9), (7, 7, 9)]


def test_removing_some_paragraphs_keeps_the_rest_of_the_javadoc_tidy():
    _, second, tags = SYNTAX.comments("A.java", JAVADOC)

    assert SYNTAX.without(JAVADOC, [second, tags]) == JAVADOC.replace(
        "     *\n     * This method returns the pool.\n     *\n     * @return the pool\n", "")


def test_removing_a_middle_paragraph_keeps_one_blank_line_between_the_others():
    _, second, _ = SYNTAX.comments("A.java", JAVADOC)

    assert SYNTAX.without(JAVADOC, [second]) == JAVADOC.replace("     * This method returns the pool.\n     *\n", "")


def test_removing_every_paragraph_removes_the_whole_javadoc():
    cleaned = SYNTAX.without(JAVADOC, SYNTAX.comments("A.java", JAVADOC))

    assert cleaned == "class A {\n    Pool pool() { return pool; }\n}\n"


def test_javadoc_with_text_on_its_opening_line_is_judged_whole():
    source = "class A {\n    /** Opens the pool.\n     *\n     * @return the pool\n     */\n    Pool pool() { return pool; }\n}\n"

    (comment,) = SYNTAX.comments("A.java", source)
    assert comment.text == "Opens the pool. @return the pool"


def test_thousands_of_comments_do_not_crash():
    import gc

    python = "".join(f"# Set value {i}\nx{i} = {i}  # assign x{i}\n" for i in range(2000))
    java = "class Big {\n" + "".join(f"    /**\n     * Value {i}.\n     *\n     * @return {i}\n     */\n    int v{i}() {{ return {i}; }} // it\n" for i in range(500)) + "}\n"
    for path, source in (("big.py", python), ("Big.java", java)):
        comments = SYNTAX.comments(path, source)
        assert SYNTAX.comments(path, SYNTAX.without(source, comments)) == []
    gc.collect()
