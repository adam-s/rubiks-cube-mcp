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
