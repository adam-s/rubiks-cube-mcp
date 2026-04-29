from observe import env


def test_fingerprint_shape():
    fp = env.fingerprint()
    assert set(fp.keys()) == {
        "harness_git_sha",
        "models_yaml_sha",
        "mcp_server_version",
        "python_version",
        "platform",
    }
    for v in fp.values():
        assert isinstance(v, str)
        assert v


def test_models_yaml_sha_stable():
    a = env._models_yaml_sha()
    b = env._models_yaml_sha()
    assert a == b
    assert len(a) == 64 or a == "unknown"


def test_git_sha_is_hex_or_unknown():
    sha = env._git_sha()
    if sha != "unknown":
        assert len(sha) == 40
        int(sha, 16)


def test_python_version_format():
    fp = env.fingerprint()
    parts = fp["python_version"].split(".")
    assert len(parts) >= 2
    assert all(p.isdigit() for p in parts[:2])


def test_models_yaml_sha_invalidates_on_edit(tmp_path, monkeypatch):
    """Mid-process edits to models.yaml must produce a fresh sha (finding #10)."""
    fake = tmp_path / "models.yaml"
    fake.write_text("a: 1\n", encoding="utf-8")
    monkeypatch.setattr(env, "_MODELS_YAML", fake)
    monkeypatch.setattr(env, "_MODELS_YAML_CACHE", None)

    sha1 = env._models_yaml_sha()
    # Bump mtime so the cache key changes even if write happens in same nanosecond.
    import os

    fake.write_text("a: 2\n", encoding="utf-8")
    new_mt = fake.stat().st_mtime + 1
    os.utime(fake, (new_mt, new_mt))
    sha2 = env._models_yaml_sha()
    assert sha1 != sha2
    assert len(sha1) == 64 and len(sha2) == 64
