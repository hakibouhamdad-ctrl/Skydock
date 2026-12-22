import pytest

from skydock.ai.api_provider import ApiProvider
from skydock.ai.base import Msg, ProviderError
from skydock.ai.model_manager import ModelManager
from skydock.ai.ollama_provider import OllamaProvider, _vision_from_show
from skydock.ai.vision_capabilities import VisionState, verify_vision
from skydock.config import Settings
from skydock.security.api_key_storage import ApiKeyStorage
from tests import fake_servers as fs
from tests.helpers import wait_until


def color_aware(body, has_img):
    """Faux modèle vision : lit la couleur dominante du PNG reçu ; modèle texte : ne voit rien."""
    if not has_img:
        return "I cannot see any image"
    import base64
    from PyQt6.QtGui import QImage
    raw = base64.b64decode([m for m in body["messages"] if m.get("images")][0]["images"][0])
    img = QImage.fromData(raw); c = img.pixelColor(50, 50)
    palette = {"red": (220, 30, 30), "blue": (30, 60, 220), "green": (30, 170, 60), "yellow": (240, 220, 20)}
    return min(palette, key=lambda n: sum((a - b) ** 2 for a, b in zip(palette[n], (c.red(), c.green(), c.blue()))))


def color_answers_for(models_with_vision):
    def f(body, has_img):
        return color_aware(body, has_img) if body["model"] in models_with_vision else "I cannot see any image"
    return f


def test_ollama_detects_models_and_real_vision_capabilities():
    H, _ = fs.make_ollama()
    srv, url = fs.start(H)
    try:
        p = OllamaProvider(url)
        assert p.check().ok
        models = {m.name: m for m in p.list_models()}
        assert models["llava:7b"].vision is True and models["llava:7b"].vision_source == "metadata"
        assert models["llama3.2:3b"].vision is False            # jamais présenté comme capable de voir
        assert models["llava:7b"].loaded is True and models["llama3.2:3b"].loaded is False
    finally:
        srv.shutdown()


def test_ollama_offline_message_is_actionable():
    st = OllamaProvider("http://127.0.0.1:9").check()
    assert not st.ok and "Ollama" in st.message


def test_ollama_unknown_model_error():
    H, _ = fs.make_ollama(); srv, url = fs.start(H)
    try:
        with pytest.raises(ProviderError) as e:
            OllamaProvider(url).chat("inconnu:1b", [Msg("user", "hi")])
        assert e.value.kind == "model" and "pas installé" in str(e.value)
    finally:
        srv.shutdown()


def test_old_ollama_show_without_capabilities_is_heuristic_or_unknown():
    assert _vision_from_show({"projector_info": {"x": 1}}) == (True, "heuristic")
    assert _vision_from_show({"model_info": {"llama.vision.block_count": 4}}) == (True, "heuristic")
    assert _vision_from_show({"model_info": {}})[0] is None       # indéterminé ≠ texte seul


def test_verify_vision_real_test_distinguishes_models():
    H, _ = fs.make_ollama(color_answers=color_answers_for({"llava:7b"})); srv, url = fs.start(H)
    try:
        p = OllamaProvider(url)
        assert verify_vision(p, "llava:7b", 10)[0] is True
        ok, msg = verify_vision(p, "llama3.2:3b", 10)
        assert ok is False and "couleur" in msg
    finally:
        srv.shutdown()


def test_openai_provider_images_and_auth():
    H, seen = fs.make_openai(answer=lambda b: "red"); srv, url = fs.start(H)
    try:
        good = ApiProvider("custom", url, lambda: "sk-test-123456789012")
        assert good.check().ok
        out = good.chat("gpt-vision", [Msg("user", "couleur ?", [b"\x89PNG\r\n\x1a\nxx"])], json_mode=True)
        assert out == "red"
        part = seen[-1]["messages"][0]["content"]
        assert part[1]["type"] == "image_url" and part[1]["image_url"]["url"].startswith("data:image/png;base64,")
        bad = ApiProvider("custom", url, lambda: "mauvaise")
        st = bad.check(); assert not st.ok and "refusée" in st.message
        assert not ApiProvider("custom", url, lambda: None).check().ok
    finally:
        srv.shutdown()


def test_anthropic_provider_format():
    H, seen = fs.make_anthropic(answer=lambda b: "ok"); srv, url = fs.start(H)
    try:
        p = ApiProvider("anthropic", url, lambda: "sk-ant-test-123456789")
        assert p.check().ok
        p.chat("claude-x", [Msg("system", "sys"), Msg("user", "hi", [b"\xff\xd8\xffjpeg"])])
        b = seen[-1]
        assert b["system"] == "sys" and b["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"
    finally:
        srv.shutdown()


def test_model_manager_vision_states_and_readiness(qapp, tmp_path):
    H, _ = fs.make_ollama(color_answers=color_answers_for({"llava:7b"})); srv, url = fs.start(H)
    try:
        s = Settings(); s.ai.ollama_url = url
        mm = ModelManager(s, ApiKeyStorage(tmp_path / "k.json"))
        assert not mm.readiness()[0]                                 # rien de choisi
        mm.refresh(); assert wait_until(qapp, lambda: mm.status.connected is True and not mm.status.busy)
        mm.select_model("llama3.2:3b")
        assert mm.vision_state() is VisionState.TEXT_ONLY
        ok, why = mm.readiness(); assert not ok and "texte" in why.lower()
        mm.select_model("llava:7b")
        assert mm.vision_state() is VisionState.DECLARED and mm.readiness()[0]
        got = []; mm.vision_checked.connect(lambda n, o, m: got.append((n, o)))
        mm.verify_vision_async(); assert wait_until(qapp, lambda: bool(got), 10)
        assert got[0][1] is True and mm.vision_state() is VisionState.VERIFIED
        # le test réel d'un modèle texte le fait passer en FAILED (même si ses métadonnées étaient ambiguës)
        got.clear(); mm.select_model("llama3.2:3b"); mm.verify_vision_async()
        assert wait_until(qapp, lambda: bool(got), 10) and mm.vision_state() is VisionState.FAILED
    finally:
        srv.shutdown()


def test_api_mode_needs_key_vision_check_and_consent(qapp, tmp_path):
    H, _ = fs.make_openai(answer=lambda b: "red"); srv, url = fs.start(H)
    try:
        s = Settings(); s.ai.mode = "api"; s.ai.api_provider = "custom"; s.ai.api_base_url = url; s.ai.api_model = "gpt-vision"
        keys = ApiKeyStorage(tmp_path / "k.json", lambda b: b[::-1], lambda b: b[::-1])
        mm = ModelManager(s, keys)
        assert "clé" in mm.readiness()[1].lower()
        keys.set_key("custom", "sk-test-123456789012")
        assert "vision" in mm.readiness()[1].lower() or "modèle" in mm.readiness()[1].lower()   # vision inconnue
        assert mm.vision_state() is VisionState.UNKNOWN
        s.ai.vision_verified["api:custom:gpt-vision"] = True
        assert "captures" in mm.readiness()[1]                       # consentement d'envoi d'écran requis
        s.privacy.api_screenshot_consent = True
        assert mm.readiness()[0]
    finally:
        srv.shutdown()
