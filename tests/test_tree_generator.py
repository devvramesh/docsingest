"""Tests for the directory tree generator."""

from docsingest.tree_generator import (
    _is_skipped_dir,
    _is_skipped_file,
    generate_document_tree,
)


def test_generate_tree_lists_files_and_dirs(tmp_path):
    (tmp_path / "root.txt").write_text("x")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "child.md").write_text("y")

    tree = generate_document_tree(str(tmp_path))
    assert "root.txt" in tree
    assert "child.md" in tree
    assert "sub/" in tree


def test_generate_tree_skips_ignored_dirs(tmp_path):
    keep = tmp_path / "keep.txt"
    keep.write_text("x")
    for skipped in ("__pycache__", ".git", "node_modules", ".venv"):
        d = tmp_path / skipped
        d.mkdir()
        (d / "junk.txt").write_text("junk")

    tree = generate_document_tree(str(tmp_path))
    assert "keep.txt" in tree
    assert "__pycache__" not in tree
    assert "node_modules" not in tree


def test_generate_tree_skips_ignored_files(tmp_path):
    (tmp_path / "real.txt").write_text("x")
    (tmp_path / ".DS_Store").write_text("junk")
    (tmp_path / "temp.tmp").write_text("junk")

    tree = generate_document_tree(str(tmp_path))
    assert "real.txt" in tree
    assert ".DS_Store" not in tree
    assert "temp.tmp" not in tree


def test_is_skipped_dir():
    assert _is_skipped_dir("/some/path/.git") is True
    assert _is_skipped_dir("/some/path/node_modules") is True
    assert _is_skipped_dir("/some/path/__pycache__") is True
    assert _is_skipped_dir("/some/path/src") is False


def test_is_skipped_file_basename_and_path():
    assert _is_skipped_file("/a/b/.DS_Store") is True
    assert _is_skipped_file("/a/.git/config") is True
    assert _is_skipped_file("/a/b/normal.txt") is False
