from docsingest.tree_generator import (
    generate_document_tree,
    _is_skipped_dir,
    _is_skipped_file,
)


def test_generate_tree_basic(tmp_path):
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.txt").write_text("y", encoding="utf-8")

    tree = generate_document_tree(str(tmp_path))

    assert "a.txt" in tree
    assert "b.txt" in tree
    assert "sub/" in tree


def test_generate_tree_skips_noise_dirs(tmp_path):
    (tmp_path / "keep.txt").write_text("x", encoding="utf-8")
    noise = tmp_path / "node_modules"
    noise.mkdir()
    (noise / "pkg.js").write_text("y", encoding="utf-8")

    tree = generate_document_tree(str(tmp_path))

    assert "keep.txt" in tree
    assert "node_modules" not in tree
    assert "pkg.js" not in tree


def test_generate_tree_skips_noise_files(tmp_path):
    (tmp_path / "real.txt").write_text("x", encoding="utf-8")
    (tmp_path / ".DS_Store").write_text("junk", encoding="utf-8")

    tree = generate_document_tree(str(tmp_path))

    assert "real.txt" in tree
    assert ".DS_Store" not in tree


def test_generate_tree_nonexistent_path_returns_empty():
    assert generate_document_tree("/no/such/path/here") == ""


def test_is_skipped_dir():
    assert _is_skipped_dir("/a/b/.git")
    assert _is_skipped_dir("/a/node_modules")
    assert not _is_skipped_dir("/a/b/normal")


def test_is_skipped_file():
    assert _is_skipped_file("/a/b/.DS_Store")
    assert not _is_skipped_file("/a/b/report.txt")
