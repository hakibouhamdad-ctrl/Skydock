from skydock.logging_setup import redact
from skydock.security.api_key_storage import ApiKeyStorage

FAKE_ENC = lambda b: b[::-1]          # chiffrement factice : uniquement pour tester la plomberie
FAKE_DEC = lambda b: b[::-1]


def test_key_storage_never_plaintext(tmp_path):
    st = ApiKeyStorage(tmp_path / "secrets.json", FAKE_ENC, FAKE_DEC)
    assert st.set_key("openai", "sk-SECRETVALUE123456")
    raw = (tmp_path / "secrets.json").read_text()
    assert "SECRETVALUE" not in raw
    assert st.get_key("openai") == "sk-SECRETVALUE123456"
    assert st.has_key("openai")
    st.delete_key("openai")
    assert st.get_key("openai") is None


def test_storage_refuses_when_encryption_unavailable(tmp_path):
    def boom(_b):
        raise OSError("pas de DPAPI")
    st = ApiKeyStorage(tmp_path / "s.json", boom, boom)
    assert st.set_key("x", "sk-abcdefghijklmnop") is False
    assert not (tmp_path / "s.json").exists()


def test_mask():
    assert ApiKeyStorage.mask("sk-1234567890abcd").endswith("abcd")
    assert "1234567890" not in ApiKeyStorage.mask("sk-1234567890abcd")


def test_redaction_in_logs():
    for line in ("clé sk-abcdefghijklmnopqrstuvwx", "api_key=ABCDEF123456789", "Authorization: Bearer abcdefghijkl123456"):
        out = redact(line)
        assert "abcdefghijklmnop" not in out and "ABCDEF123456789" not in out and "abcdefghijkl123456" not in out
        assert "masqué" in out
