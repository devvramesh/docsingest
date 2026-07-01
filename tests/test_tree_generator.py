"""Tests for the directory tree generator."""

from docsingest.tree_generator import (
    _is_skipped_dir,
    _is_skipped_file,
    generate_document_tree,
)


def test_generate_tree_lists_files_and_dirs(tmp_path):
    (tmp_path / "root.txt").write_text("x", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "nested.txt").write_text("y", encoding="utf-8")

    tree = generate_document_tree(str(tmp_path))
    assert "root.txt" in tree
    assert "sub/" in tree
    assert "nested.txt" in tree


def test_generate_tree_skips_ignored_dirs(tmp_path):
    (tmp_path / "keep.txt").write_text("x", encoding="utf-8")
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "config").write_text("secret", encoding="utf-8")

    tree = generate_document_tree(str(tmp_path))
    assert "keep.txt" in tree
    assert "config" not in tree


def test_generate_tree_skips_ignored_files(tmp_path):
    (tmp_path / "keep.txt").write_text("x", encoding="utf-8")
    (tmp_path / ".DS_Store").write_text("junk", encoding="utf-8")

    tree = generate_document_tree(str(tmp_path))
    assert "keep.txt" in tree
    assert ".DS_Store" not in tree


def test_generate_tree_empty_directory(tmp_path):
    tree = generate_document_tree(str(tmp_path))
    # Only the root directory line is present.
    assert tree.strip().endswith("/")


def test_is_skipped_dir():
    assert _is_skipped_dir("/project/.git")
    assert _is_skipped_dir("/project/node_modules")
    assert _is_skipped_dir("/project/__pycache__")
    assert not _is_skipped_dir("/project/src")


def test_is_skipped_file():
    assert _is_skipped_file("/project/.DS_Store")
    assert _is_skipped_file("/project/file.tmp")
    assert not _is_skipped_file("/project/main.py")
