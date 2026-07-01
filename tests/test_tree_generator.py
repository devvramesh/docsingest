"""Tests for docsingest.tree_generator."""

import os

from docsingest.tree_generator import (
    generate_document_tree,
    _is_skipped_dir,
    _is_skipped_file,
)


def test_generate_tree_lists_files(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / "b.md").write_text("y")
    tree = generate_document_tree(str(tmp_path))
    assert "- a.txt" in tree
    assert "- b.md" in tree


def test_generate_tree_nested(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "nested.txt").write_text("x")
    tree = generate_document_tree(str(tmp_path))
    assert "sub/" in tree
    assert "- nested.txt" in tree


def test_generate_tree_skips_junk_dirs_and_files(tmp_path):
    (tmp_path / "keep.txt").write_text("x")
    (tmp_path / ".DS_Store").write_text("junk")
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "module.pyc").write_text("bytecode")

    tree = generate_document_tree(str(tmp_path))
    assert "keep.txt" in tree
    assert ".DS_Store" not in tree
    assert "__pycache__" not in tree


def test_generate_tree_empty_dir(tmp_path):
    tree = generate_document_tree(str(tmp_path))
    # Only the root directory entry should be present.
    assert tree.strip().endswith("/")


def test_is_skipped_dir():
    assert _is_skipped_dir("/project/.git")
    assert _is_skipped_dir("/project/node_modules")
    assert _is_skipped_dir("/project/__pycache__")
    assert not _is_skipped_dir("/project/src")


def test_is_skipped_file():
    assert _is_skipped_file("/a/.DS_Store")
    assert _is_skipped_file("/a/~$temp.docx")
    assert _is_skipped_file("/a/file.tmp")
    assert not _is_skipped_file("/a/document.txt")
