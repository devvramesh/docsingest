import os

from docsingest.tree_generator import (
    _is_skipped_dir,
    _is_skipped_file,
    generate_document_tree,
)


def _write(path, content=""):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def test_generate_tree_lists_files_and_dirs(tmp_path):
    root = tmp_path / "project"
    (root / "sub").mkdir(parents=True)
    _write(str(root / "readme.txt"), "hi")
    _write(str(root / "sub" / "nested.md"), "nested")

    tree = generate_document_tree(str(root))

    assert "project/" in tree
    assert "- readme.txt" in tree
    assert "sub/" in tree
    assert "- nested.md" in tree


def test_generate_tree_skips_noise_dirs_and_files(tmp_path):
    root = tmp_path / "project"
    (root / "__pycache__").mkdir(parents=True)
    (root / "node_modules").mkdir()
    _write(str(root / "keep.txt"), "keep")
    _write(str(root / ".DS_Store"), "junk")
    _write(str(root / "__pycache__" / "cached.pyc"), "x")
    _write(str(root / "node_modules" / "dep.js"), "x")

    tree = generate_document_tree(str(root))

    assert "keep.txt" in tree
    assert ".DS_Store" not in tree
    assert "cached.pyc" not in tree
    assert "dep.js" not in tree
    assert "node_modules" not in tree


def test_generate_tree_empty_dir(tmp_path):
    tree = generate_document_tree(str(tmp_path))
    # Root directory itself is always listed.
    assert tree.strip().endswith("/")


def test_is_skipped_dir():
    assert _is_skipped_dir("/x/.git")
    assert _is_skipped_dir("/x/node_modules")
    assert _is_skipped_dir("/x/__pycache__")
    assert not _is_skipped_dir("/x/src")


def test_is_skipped_file_extra_cases():
    assert _is_skipped_file("/x/backup.tmp")
    assert not _is_skipped_file("/x/report.pdf")
