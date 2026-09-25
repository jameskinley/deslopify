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


def test_java_skips_javadoc_but_judges_block_comments():
    source = "class A {\n    /** The name. */\n    String name;\n    /* Cached for the session */\n    int id;\n}\n"
    (comment,) = SYNTAX.comments("A.java", source)
    assert (comment.text, comment.start_line, comment.target_line) == ("Cached for the session", 4, 5)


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
