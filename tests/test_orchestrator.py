import threading

from skydock.ai.model_manager import ModelManager
from skydock.ai.vision_capabilities import verify_key
from skydock.config import Settings
from skydock.core.engine import Engine
from skydock.core.orchestrator import Orchestrator
from skydock.core.states import TaskStatus
from skydock.memory.conversation_manager import ConversationManager
from skydock.security.api_key_storage import ApiKeyStorage
from skydock.vision.screen_capture import ScreenCapture
from tests import fake_servers as fs
from tests.helpers import wait_until
from tests.test_computer_use import FakeInput, raw


def vision_answers(body, has_img):
    import base64
    from PyQt6.QtGui import QImage
    msgs = body["messages"]
    if not has_img:
        return "no image"
    last = msgs[-1]["content"]
    if "What is the main color" in last:
        c = QImage.fromData(base64.b64decode(msgs[-1]["images"][0])).pixelColor(50, 50)
        palette = {"red": (220, 30, 30), "blue": (30, 60, 220), "green": (30, 170, 60), "yellow": (240, 220, 20)}
        return min(palette, key=lambda n: sum((a - b) ** 2 for a, b in zip(palette[n], (c.red(), c.green(), c.blue()))))
    if "VERIFICATION" in last:
        return '{"achieved": true, "evidence": "bonjour visible"}'
    if "Décris" in last or "Describe" in last:
        return "Un bureau Windows avec le Bloc-notes ouvert."
    n = sum(1 for m in msgs if m["role"] == "assistant")
    steps = ['{"plan":"clic","action":{"type":"click","x":50,"y":50}}',
             '{"plan":"saisie","action":{"type":"type","text":"bonjour"}}',
             '{"plan":"fini","action":{"type":"finish","success":true,"summary":"Texte saisi","evidence":"bonjour visible"}}']
    return steps[min(n, 2)]


def make(qapp, tmp_path):
    H, seen = fs.make_ollama(color_answers=vision_answers, vision_models=("llava:7b",), text_models=("llama3.2:3b",))
    srv, url = fs.start(H)
    s = Settings(); s.ai.ollama_url = url; s.ai.ollama_model = "llava:7b"; s.computer_use.step_delay_ms = 100
    s.island.animations_enabled = False
    eng = Engine(); fi = FakeInput()
    orch = Orchestrator(s, eng, ModelManager(s, ApiKeyStorage(tmp_path / "k.json")), ConversationManager(),
                        backend_factory=lambda: fi, screen_capture=ScreenCapture(1280, 1, lambda _i: raw(640, 360)),
                        autostart_fn=lambda v: True)
    notes = []; orch.notify.connect(lambda t, m, c: notes.append((t, m, c)))
    return orch, eng, s, srv, fi, notes


def test_end_to_end_with_real_provider_http_and_fake_desktop(qapp, tmp_path):
    orch, eng, s, srv, fi, notes = make(qapp, tmp_path)
    try:
        orch.start()
        assert wait_until(qapp, lambda: orch.models.status.connected is True and not orch.models.status.busy)
        assert eng.has_runner and orch.readiness()[0]
        task = orch.submit("écris bonjour dans le bloc-notes")
        assert wait_until(qapp, lambda: not eng.busy, 15)
        qapp.processEvents()
        t = eng.tasks.get(task.id)
        assert t.status is TaskStatus.DONE and t.verified, t.errors
        assert [c[0] for c in fi.calls] == ["click", "type"]
        assert orch.screens[task.id] and any("Vérification" in c for c, _ in orch.screens[task.id])
        msgs = orch.conversations.messages(orch.conversations.current_id)
        assert msgs[0].role == "user" and any(m.role == "assistant" and "Texte saisi" in m.text for m in msgs)
        titles = [n[0] for n in notes]
        assert "Skydock" in titles and any("terminée" in n[1] and "vérifiée" in n[1] for n in notes)
    finally:
        srv.shutdown(); orch.shutdown()


def test_text_only_model_is_refused_with_explicit_reason(qapp, tmp_path):
    orch, eng, s, srv, fi, notes = make(qapp, tmp_path)
    try:
        s.ai.ollama_model = "llama3.2:3b"
        orch.start(); assert wait_until(qapp, lambda: orch.models.status.connected is True and not orch.models.status.busy)
        assert not eng.has_runner
        task = orch.submit("fais quelque chose")
        assert task.status is TaskStatus.FAILED and "texte" in task.errors[-1].lower() and fi.calls == []
        assert any("texte" in m.text.lower() for m in orch.conversations.messages(orch.conversations.current_id) if m.role == "assistant")
    finally:
        srv.shutdown(); orch.shutdown()


def test_ollama_offline_gives_actionable_error_and_no_fake_run(qapp, tmp_path):
    orch, eng, s, srv, fi, notes = make(qapp, tmp_path)
    srv.shutdown(); srv.server_close()
    try:
        orch.start(); assert wait_until(qapp, lambda: orch.models.status.connected is False and not orch.models.status.busy, 10)
        assert not eng.has_runner
        task = orch.submit("x"); assert task.status is TaskStatus.FAILED and "Ollama" in task.errors[-1]
    finally:
        orch.shutdown()


def test_unverified_api_vision_is_blocked_until_verified_and_consented(qapp, tmp_path):
    H, seen = fs.make_openai(answer=lambda b: "red")
    srv, url = fs.start(H)
    s = Settings(); s.ai.mode = "api"; s.ai.api_provider = "custom"; s.ai.api_base_url = url; s.ai.api_model = "gpt-vision"
    keys = ApiKeyStorage(tmp_path / "k.json", lambda b: b[::-1], lambda b: b[::-1]); keys.set_key("custom", "sk-test-123456789012")
    orch = Orchestrator(s, Engine(), ModelManager(s, keys), ConversationManager(), backend_factory=FakeInput,
                        autostart_fn=lambda v: True)
    try:
        orch.rebuild_runner(); assert not orch.engine.has_runner
        s.ai.vision_verified[verify_key("api", "custom", "gpt-vision")] = True
        orch.rebuild_runner(); assert not orch.engine.has_runner and "captures" in orch.engine.unavailable_reason
        s.privacy.api_screenshot_consent = True
        orch.rebuild_runner(); assert orch.engine.has_runner
        assert seen == []                                      # aucune requête (donc aucune capture) n'est partie sans action
    finally:
        srv.shutdown(); orch.shutdown()


def test_analyze_screen_on_demand_and_refusal_when_not_ready(qapp, tmp_path):
    orch, eng, s, srv, fi, notes = make(qapp, tmp_path)
    try:
        got = []; orch.analysis_done.connect(lambda t, ok: got.append((t, ok)))
        orch.start(); wait_until(qapp, lambda: orch.models.status.connected is True and not orch.models.status.busy)
        flags = []; eng.observing_changed.connect(flags.append)
        orch.analyze_screen(); assert wait_until(qapp, lambda: bool(got), 10)
        assert got[0] == ("Un bureau Windows avec le Bloc-notes ouvert.", True) and flags[0] is True and flags[-1] is False
        s.ai.ollama_model = "llama3.2:3b"; got.clear(); orch.analyze_screen()
        assert got and got[0][1] is False
    finally:
        srv.shutdown(); orch.shutdown()


def test_apply_settings_continuous_monitor_and_autostart_and_persistence(qapp, tmp_path):
    orch, eng, s, srv, fi, notes = make(qapp, tmp_path)
    calls = []; orch._autostart = lambda v: calls.append(v) or True
    try:
        s.vision.observation_mode = "continuous"; s.launch_on_startup = True
        flags = []; orch.observing_changed.connect(flags.append)
        orch.apply_settings()
        assert orch.monitor.active and calls == [True] and flags and flags[-1] is True     # indicateur d'observation actif
        s.vision.observation_mode = "task"; orch.apply_settings()
        assert not orch.monitor.active and flags[-1] is False
        assert Settings.load().launch_on_startup is True
    finally:
        srv.shutdown(); orch.shutdown()


def test_clear_history_and_retention(qapp, tmp_path):
    orch, eng, s, srv, fi, notes = make(qapp, tmp_path)
    try:
        eng.set_runner(None, "", "x"); orch.submit("a"); assert orch.conversations.conversations()
        orch.clear_history()
        assert not orch.conversations.conversations() and not eng.tasks.list() and not orch.screens
    finally:
        srv.shutdown(); orch.shutdown()


def test_panic_hotkey_stops_running_task(qapp):
    from skydock.core.background_service import BackgroundService
    eng = Engine(); s = Settings(); flag = {"p": False}; gate = threading.Event()
    bg = BackgroundService(eng, s, lambda: flag["p"]); fired = []; bg.panic_triggered.connect(lambda: fired.append(1))
    def runner(ctx):
        while True:
            ctx.checkpoint(); gate.wait(0.01)
    eng.set_runner(runner, "m"); task = eng.submit("x")
    assert wait_until(qapp, lambda: bg._timer.isActive(), 3)
    flag["p"] = True
    assert wait_until(qapp, lambda: not eng.busy, 5) and fired
    assert eng.tasks.get(task.id).status is TaskStatus.CANCELLED
    assert wait_until(qapp, lambda: not bg._timer.isActive(), 3)               # plus de sondage au repos
