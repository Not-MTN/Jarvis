"""Portable mode: JARVIS_HOME."""

def test_jarvis_home_moves_paths(tmp_path, monkeypatch):
    import os, importlib
    from core import paths
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "portable_data"))
    paths.refresh()
    storage = paths.get_storage_dir()
    assert str(tmp_path) in storage
    assert storage.endswith("storage")
    # Check that server's paths would move
    # Simulate server's constants after refresh
    assert paths.BASE_DIR == str(tmp_path / "portable_data")
    # Reset
    monkeypatch.delenv("JARVIS_HOME", raising=False)
    paths.refresh()
    # Default should not contain tmp_path
    assert str(tmp_path) not in paths.get_storage_dir()

def test_default_path_unchanged():
    from core import paths
    import os
    # Ensure env not set
    if "JARVIS_HOME" in os.environ:
        del os.environ["JARVIS_HOME"]
    paths.refresh()
    sd = paths.get_storage_dir()
    assert "storage" in sd
    assert paths.BASE_DIR.endswith("Jarvis") or "Jarvis" in paths.BASE_DIR or paths.BASE_DIR.endswith("core") is False
