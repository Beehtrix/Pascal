"""TDD for engine.git_path unquoting."""

from engine.git_path import unquote_git_path


def test_unquote_git_path_decodes_valid_octal_utf8():
    assert unquote_git_path('"b/\\303\\251.txt"') == "b/é.txt"
    assert unquote_git_path('"b/\\377.txt"') == "b/\ufffd.txt"


def test_unquote_git_path_out_of_range_octal_stays_total():
    """Regression #1936: octal escapes above \\377 are not bytes and
    must degrade to literal text instead of raising ValueError from
    bytearray.append."""
    assert unquote_git_path('"b/\\400.txt"') == "b/\\400.txt"
    assert unquote_git_path('"b/\\777.txt"') == "b/\\777.txt"
    assert unquote_git_path('"b/\\303\\251\\400.txt"') == "b/é\\400.txt"
