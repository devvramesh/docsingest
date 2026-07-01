from docsingest.tree_generator import (
    _is_skipped_dir,
    _is_skipped_file,
    generate_document_tree,
)


def test_generate_document_tree_basic(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.txt").write_text("y")

    tree = generate_document_tree(str(tmp_path))

    assert "- a.txt" in tree
    assert "- b.txt" in tree
    assert "sub/" in tree


def test_generate_document_tree_skips_noise_dirs(tmp_path):
    (tmp_path / "keep.txt").write_text("x")
    noise = tmp_path / "__pycache__"
    noise.mkdir()
    (noise / "junk.pyc").write_text("y")
    git = tmp_path / ".git"
    git.mkdir()
    (git / "config").write_text("z")

    tree = generate_document_tree(str(tmp_path))

    assert "keep.txt" in tree
    assert "__pycache__" not in tree
    assert "junk.pyc" not in tree
    assert "config" not in tree


def test_generate_document_tree_skips_noise_files(tmp_path):
    (tmp_path / "real.txt").write_text("x")
    (tmp_path / ".DS_Store").write_text("y")
    (tmp_path / "scratch.tmp").write_text("z")

    tree = generate_document_tree(str(tmp_path))

    assert "real.txt" in tree
    assert ".DS_Store" not in tree
    assert "scratch.tmp" not in tree


def test_generate_document_tree_empty(tmp_path):
    tree = generate_document_tree(str(tmp_path))
    # Only the root directory line is present.
    assert tree.strip().endswith("/")


def test_is_skipped_dir():
    assert _is_skipped_dir("/x/.git")
    assert _is_skipped_dir("/x/node_modules")
    assert _is_skipped_dir("/x/__pycache__")
    assert not _is_skipped_dir("/x/src")


def test_is_skipped_file():
    assert _is_skipped_file("/x/.DS_Store")
    assert _is_skipped_file("/x/file.tmp")
    assert not _is_skipped_file("/x/report.txt")
