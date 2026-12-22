import json
import threading
import time

from PyQt6.QtCore import QByteArray

from skydock.ai.base import Msg, Provider, ProviderError, ProviderStatus
from skydock.computer_use.action_executor import ActionExecutor
from skydock.config import Settings
from skydock.core.agent import Agent, parse_plan
from skydock.core.engine import Engine
from skydock.core.states import AgentState, TaskStatus
from skydock.security.action_guard import ActionGuard
from skydock.vision.screen_capture import RawShot, ScreenCapture
from tests.helpers import wait_until
from tests.test_computer_use import FakeInput, raw


class ScriptedProvider(Provider):
    key = "fake"; label = "fake"

    def __init__(self, replies):
        self.replies = list(replies); self.calls = []

    def check(self): return ProviderStatus(True, "ok")
    def list_models(self): return []

    def chat(self, model, messages, *, json_mode=False, timeout=1, max_tokens=1):
        self.calls.append(messages)
        r = self.replies.pop(0) if self.replies else self.replies_default
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, str) else json.dumps(r)

    replies_default = '{"action":{"type":"finish","success":false,"summary":"plus de réponses"}}'


def act(a, plan="étape"): return {"observation": "obs", "last_action_check": "worked", "plan": plan, "action": a}


class Screen:
    """Écran simulé : change quand l'agent « agit » (clic/saisie) si `reacts` est vrai."""
    def __init__(self): self.n = 0; self.reacts = True
    def grab(self, _i):
        return raw(640, 360, patch=(10, 10, 10 + 40 * min(self.n, 10), 100, (240, 240, 240)))


def build(replies, *, settings=None, screen=None, title="Bloc-notes", cursor=None):
    s = settings or Settings(); s.computer_use.step_delay_ms = 100; s.computer_use.max_steps = 8
    screen = screen or Screen(); fi = FakeInput()
    class Ex(ActionExecutor):
        def execute(self, a, cap):
            r = super().execute(a, cap)
            if r.ok and a["type"] in ("click", "type", "key", "open_app") and screen.reacts:
                screen.n += 1
            return r
    ex = Ex(fi, sleep=lambda _s: None, launcher=lambda n: n)
    ex.windows.foreground_title = lambda: title
    prov = ScriptedProvider(replies)
    agent = Agent(prov, "m", s, ScreenCapture(1280, 1, screen.grab), ex, ActionGuard(s.computer_use),
                  cursor_fn=cursor, sleep=lambda _s: None)
    return agent, prov, fi, s, screen


def run_agent(qapp, agent, instruction="écris bonjour", confirm_answer=None):
    eng = Engine(); eng.set_runner(agent.run, "m")
    msgs, shots, confirms, states = [], [], [], []
    eng.message_added.connect(lambda t, r, x: msgs.append(x)); eng.screenshot_taken.connect(lambda t, p, c: shots.append(c))
    eng.state_changed.connect(lambda s, d: states.append(s))
    def on_conf(cid, text):
        confirms.append(text)
        if confirm_answer is not None:
            eng.answer_confirmation(cid, confirm_answer)
    eng.confirmation_requested.connect(on_conf)
    task = eng.submit(instruction)
    assert wait_until(qapp, lambda: not eng.busy, 10)
    qapp.processEvents()
    return eng, eng.tasks.get(task.id), msgs, shots, confirms, states


def test_parse_plan_tolerates_noise():
    assert parse_plan('Voici:\n```json\n{"a": {"b": "}"}, "c": 1}\n``` fin')["c"] == 1
    for bad in ("", "pas de json", "{cassé"):
        try:
            parse_plan(bad); assert False
        except ValueError:
            pass


def test_full_loop_observe_act_verify_success(qapp):
    agent, prov, fi, s, screen = build([
        act({"type": "click", "x": 100, "y": 50}),
        act({"type": "type", "text": "bonjour"}),
        act({"type": "finish", "success": True, "summary": "Texte saisi", "evidence": "le mot bonjour est visible"}),
        {"achieved": True, "evidence": "Le Bloc-notes affiche bonjour"}])
    eng, task, msgs, shots, confirms, states = run_agent(qapp, agent)
    assert task.status is TaskStatus.DONE and task.verified is True and "bonjour" in task.result
    assert [c[0] for c in fi.calls] == ["click", "type"]
    assert any("Vérification finale" == c for c in shots) and any(c.startswith("Après l'étape") for c in shots)
    # chaque appel suivant contient la capture ET le résultat de l'action précédente (boucle fermée)
    assert "Screen changed: yes" in prov.calls[1][-1].text and prov.calls[1][-1].images
    assert states[-1] == "success"


def test_done_is_never_trusted_without_verification(qapp):
    fin = act({"type": "finish", "success": True, "summary": "c'est fait", "evidence": "x"})
    agent, prov, fi, *_ = build([fin, {"achieved": False, "evidence": "écran vide"}, fin, {"achieved": False, "evidence": "toujours vide"}])
    eng, task, *_ = run_agent(qapp, agent)
    assert task.status is TaskStatus.FAILED and task.verified is False and "confirmer" in task.errors[-1]


def test_model_reports_impossible_task_is_failure_not_success(qapp):
    agent, *_ = build([act({"type": "finish", "success": False, "summary": "application absente"})])
    eng, task, *_ = run_agent(qapp, agent)
    assert task.status is TaskStatus.FAILED and "absente" in task.errors[-1] and not task.verified


def test_invalid_json_retried_once_then_fails(qapp):
    agent, prov, *_ = build(["blabla", "encore du blabla"])
    eng, task, *_ = run_agent(qapp, agent)
    assert task.status is TaskStatus.FAILED and "plan exploitable" in task.errors[-1] and len(prov.calls) == 2
    agent2, prov2, fi2, *_ = build(["pas json", act({"type": "finish", "success": False, "summary": "stop"})])
    eng2, task2, *_ = run_agent(qapp, agent2)
    assert "stop" in task2.errors[-1]          # la 2e tentative a bien été comprise


def test_provider_offline_becomes_clear_failure(qapp):
    agent, *_ = build([ProviderError("offline", "Connexion impossible")])
    eng, task, *_ = run_agent(qapp, agent)
    assert task.status is TaskStatus.FAILED and "Modèle indisponible" in task.errors[-1]


def test_bad_coordinates_are_reported_back_and_nothing_is_clicked(qapp):
    agent, prov, fi, *_ = build([act({"type": "click", "x": 99999, "y": 5}),
                                  act({"type": "finish", "success": False, "summary": "abandon"})])
    eng, task, *_ = run_agent(qapp, agent)
    assert fi.calls == [] and "FAILED" in prov.calls[1][-1].text and "hors de l'écran" in prov.calls[1][-1].text


def test_loop_detection_when_screen_never_reacts(qapp):
    screen = Screen(); screen.reacts = False
    same = act({"type": "click", "x": 10, "y": 10})
    agent, prov, fi, *_ = build([same] * 6, screen=screen)
    eng, task, *_ = run_agent(qapp, agent)
    assert task.status is TaskStatus.FAILED and "Boucle" in task.errors[-1] and len(fi.calls) == 3
    assert "NO" in prov.calls[1][-1].text                           # le modèle est averti que l'écran n'a pas réagi


def test_max_steps_enforced(qapp):
    seq = [act({"type": "type", "text": f"a{i}"}) for i in range(20)]
    agent, prov, fi, *_ = build(seq)
    eng, task, *_ = run_agent(qapp, agent)
    assert task.status is TaskStatus.FAILED and "maximal" in task.errors[-1] and len(fi.calls) == 8


def test_sensitive_action_requires_confirmation_and_denial_blocks_it(qapp):
    risky = act({"type": "key", "keys": "alt+f4"})
    agent, prov, fi, *_ = build([risky, act({"type": "finish", "success": False, "summary": "ok j'arrête"})])
    eng, task, msgs, shots, confirms, states = run_agent(qapp, agent, confirm_answer=False)
    assert confirms and "alt+f4" in confirms[0].lower() and fi.calls == []       # refusé → rien d'exécuté
    assert "DENIED" in prov.calls[1][-1].text


def test_confirmation_granted_executes(qapp):
    agent, prov, fi, *_ = build([act({"type": "key", "keys": "alt+f4"}),
                                  act({"type": "finish", "success": False, "summary": "fin"})])
    eng, task, msgs, shots, confirms, states = run_agent(qapp, agent, confirm_answer=True)
    assert fi.calls and fi.calls[0][0] == "press"


def test_ctrl_alt_del_denied_never_asks(qapp):
    agent, prov, fi, *_ = build([act({"type": "key", "keys": "ctrl+alt+delete"}), act({"type": "finish", "success": False, "summary": "fin"})])
    eng, task, msgs, shots, confirms, states = run_agent(qapp, agent, confirm_answer=True)
    assert fi.calls == [] and confirms == [] and "REFUSED" in prov.calls[1][-1].text


def test_sensitive_window_title_triggers_confirmation(qapp):
    agent, prov, fi, *_ = build([act({"type": "type", "text": "hello"}), act({"type": "finish", "success": False, "summary": "fin"})],
                                 title="Connexion - Ma Banque")
    eng, task, msgs, shots, confirms, states = run_agent(qapp, agent, confirm_answer=False)
    assert confirms and fi.calls == []


def test_confirmation_timeout_means_refusal_and_stop_cancels(qapp):
    s = Settings()
    agent, prov, fi, *_ = build([act({"type": "key", "keys": "alt+f4"})], settings=s)
    eng = Engine(); eng.set_runner(agent.run, "m"); task = eng.submit("x")
    assert wait_until(qapp, lambda: eng.pending_confirmation is not None, 5)
    assert eng.state is AgentState.WORKING and "Confirmation" in eng.detail
    eng.stop()
    assert wait_until(qapp, lambda: not eng.busy, 5)
    assert eng.tasks.get(task.id).status is TaskStatus.CANCELLED and fi.calls == []


def test_manual_takeover_pauses_agent_until_resume(qapp):
    pos = {"p": (0, 0)}
    agent, prov, fi, *_ = build([act({"type": "click", "x": 100, "y": 100}),
                                  act({"type": "click", "x": 200, "y": 100}),
                                  act({"type": "finish", "success": False, "summary": "fin"})], cursor=lambda: pos["p"])
    eng = Engine(); eng.set_runner(agent.run, "m"); task = eng.submit("x")
    # la souris « réelle » est loin de l'endroit où l'agent l'a laissée → reprise manuelle
    pos["p"] = (5000, 5000)
    assert wait_until(qapp, lambda: eng.state is AgentState.PAUSED, 5)
    assert "souris" in eng.detail and len(fi.calls) == 1
    eng.resume()
    assert wait_until(qapp, lambda: not eng.busy, 5)


def test_demand_mode_asks_consent_for_observation(qapp):
    s = Settings(); s.vision.observation_mode = "demand"
    agent, prov, fi, *_ = build([act({"type": "finish", "success": False, "summary": "x"})], settings=s)
    eng, task, msgs, shots, confirms, states = run_agent(qapp, agent, confirm_answer=False)
    assert "observer" in confirms[0] and shots == [] and "refusée" in task.errors[-1]   # aucune capture sans accord


def test_observation_indicator_toggles_around_captures(qapp):
    agent, *_ = build([act({"type": "finish", "success": False, "summary": "x"})])
    eng = Engine(); eng.set_runner(agent.run, "m"); seen = []
    eng.observing_changed.connect(seen.append); eng.submit("x")
    wait_until(qapp, lambda: not eng.busy, 5); qapp.processEvents()
    assert seen[:2] == [True, False]


def test_pause_blocks_between_steps_and_stop_cancels(qapp):
    seq = [act({"type": "type", "text": f"{i}"}) for i in range(8)]
    agent, prov, fi, *_ = build(seq)
    gate = threading.Event(); orig = prov.chat
    def slow(*a, **k):
        gate.wait(0.05); return orig(*a, **k)
    prov.chat = slow
    eng = Engine(); eng.set_runner(agent.run, "m"); task = eng.submit("x")
    assert wait_until(qapp, lambda: len(fi.calls) >= 1, 5)
    eng.pause(); time.sleep(0.4); n = len(fi.calls); time.sleep(0.4)
    assert len(fi.calls) <= n + 1 and eng.state is AgentState.PAUSED
    eng.stop(); assert wait_until(qapp, lambda: not eng.busy, 5)
    assert eng.tasks.get(task.id).status is TaskStatus.CANCELLED


def test_qwen3_and_gemini_grid_coordinates_are_converted_to_pixels(qapp):
    agent, prov, fi, *_ = build([act({"type": "click", "x": 500, "y": 500}), act({"type": "finish", "success": False, "summary": "fin"})])
    agent.model = "qwen3.5:4b"
    run_agent(qapp, agent)
    assert fi.calls[0][1:3] == (320, 180)                      # centre d'un écran 640×360
    assert "0 to 1000" in prov.calls[0][-1].text


def test_gemini_grid_coordinates_are_converted_to_pixels(qapp):
    settings = Settings()
    settings.ai.mode = "api"; settings.ai.api_provider = "gemini"
    agent, prov, fi, *_ = build([act({"type": "click", "x": 500, "y": 500}),
                                 act({"type": "finish", "success": False, "summary": "fin"})],
                                settings=settings)
    agent.model = "gemini-2.5-flash"
    run_agent(qapp, agent)
    assert fi.calls[0][1:3] == (320, 180)
    assert "0 to 1000" in prov.calls[0][-1].text
