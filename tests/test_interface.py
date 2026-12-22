import threading

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox, QComboBox, QSpinBox

from skydock.ai.model_manager import ModelManager
from skydock.app import SkydockApp
from skydock.config import Settings
from skydock.core.engine import Engine
from skydock.core.orchestrator import Orchestrator
from skydock.core.states import TaskStatus
from skydock.interface.main_window import PAGES, MainWindow
from skydock.interface.onboarding import OnboardingWizard
from skydock.interface.settings import SECTIONS
from skydock.memory.conversation_manager import ConversationManager
from skydock.security.api_key_storage import ApiKeyStorage
from tests import fake_servers as fs
from tests.helpers import wait_until
from tests.test_orchestrator import vision_answers
from tests.test_computer_use import FakeInput, raw


@pytest.fixture
def env(qapp, tmp_path):
    H, _ = fs.make_ollama(color_answers=vision_answers); srv, url = fs.start(H)
    s = Settings(); s.ai.ollama_url = url; s.island.animations_enabled = False; s.first_run_done = True
    from skydock.vision.screen_capture import ScreenCapture
    orch = Orchestrator(s, Engine(), ModelManager(s, ApiKeyStorage(tmp_path / "k.json", lambda b: b[::-1], lambda b: b[::-1])),
                        ConversationManager(), backend_factory=FakeInput,
                        screen_capture=ScreenCapture(1280, 1, lambda _i: raw(640, 360)), autostart_fn=lambda v: True)
    app = SkydockApp(qapp, s, orch.engine, orch)
    yield app, orch, s, url
    srv.shutdown(); app._cleanup()


def test_main_window_has_all_required_sections_and_14_settings(qapp, env):
    app, orch, s, _ = env
    app.start(show_window=False); app.open_main(); qapp.processEvents()
    w = app.main_window
    assert [lbl for _k, lbl in PAGES] == ["Accueil", "Assistant", "Tâches", "Modèles IA", "Paramètres", "Historique"]
    for key in w.pages:
        w.show_page(key); qapp.processEvents()
        assert w.stack.currentWidget() is w.pages[key] and w.buttons[key].isChecked()
    st = w.pages["settings"]
    assert [st.nav.item(i).text() for i in range(st.nav.count())] == SECTIONS and len(SECTIONS) == 14
    for i in range(14):
        st.nav.setCurrentRow(i); qapp.processEvents()


def test_closing_window_keeps_engine_island_and_task_running_and_reopen_restores(qapp, env):
    app, orch, s, _ = env
    app.start(show_window=False)
    gate = threading.Event(); orch.engine.set_runner(lambda c: (gate.wait(10), "ok")[1], "m")
    orch.submit("longue tâche")
    app.open_main("assistant"); qapp.processEvents()
    w = app.main_window; assert w.pages["assistant"].btn_stop.isEnabled()
    w.close(); qapp.processEvents(); qapp.sendPostedEvents(None, 0x10)         # DeferredDelete
    assert wait_until(qapp, lambda: app.main_window is None, 3)
    assert orch.engine.busy and app.island_ctl.island.isVisible()               # la croix n'arrête rien
    app.open_main("assistant"); qapp.processEvents()                            # restauration de l'interface
    assert app.main_window.pages["assistant"].btn_stop.isEnabled() and "longue tâche" in app.main_window.pages["assistant"].view.toPlainText()
    gate.set(); wait_until(qapp, lambda: not orch.engine.busy)


def test_dashboard_reflects_real_state(qapp, env):
    app, orch, s, _ = env
    s.ai.ollama_model = ""
    d = __import__("skydock.interface.dashboard", fromlist=["x"]).DashboardPage(orch); d.refresh()
    assert "Configuration requise" in d.banner_pill.text() and "modèle" in d.banner_text.text().lower()
    assert d.c_model[1].text() == "Aucun modèle sélectionné" and d.c_conn[1].text() == "Non testé"


def test_models_page_detects_and_labels_vision_honestly_then_selects(qapp, env):
    app, orch, s, url = env
    from skydock.interface.models_page import ModelsPage
    p = ModelsPage(orch); p.ollama.btn_refresh.click()
    assert wait_until(qapp, lambda: orch.models.status.connected is True and not orch.models.status.busy)
    rows = {p.ollama.table.item(r, 0).data(Qt.ItemDataRole.UserRole): p.ollama.table.item(r, 2).text() for r in range(p.ollama.table.rowCount())}
    assert "Vision" in rows["llava:7b"] and "Texte uniquement" in rows["llama3.2:3b"]
    for r in range(p.ollama.table.rowCount()):
        if p.ollama.table.item(r, 0).data(Qt.ItemDataRole.UserRole) == "llama3.2:3b":
            p.ollama.table.selectRow(r)
    p.ollama.btn_use.click()
    assert s.ai.ollama_model == "llama3.2:3b" and "ne pourra pas piloter" in p.ollama.warn.text() and not orch.readiness()[0]
    assert p.ready.text() == "Pas encore prêt"
    for r in range(p.ollama.table.rowCount()):
        if p.ollama.table.item(r, 0).data(Qt.ItemDataRole.UserRole) == "llava:7b":
            p.ollama.table.selectRow(r)
    p.ollama.btn_use.click(); qapp.processEvents()
    assert orch.readiness()[0] and p.ready.text() == "Prêt"
    assert s.__class__.load().ai.ollama_model == "llava:7b"                      # persistant


def test_api_panel_key_storage_masking_and_consent(qapp, env):
    app, orch, s, url = env
    from skydock.interface.model_panels import ApiPanel
    p = ApiPanel(orch)
    p.provider.setCurrentIndex(p.provider.findData("custom")); p._provider_changed()
    p.key.setText("sk-SECRET-ABCDEFGH1234"); p.btn_save_key.click()
    assert "ABCDEFGH" not in p.key_state.text() and p.key_state.text().endswith("1234") and p.key.text() == ""
    assert "SECRET" not in open(orch.models.keys._path).read()
    p.consent.setChecked(True); assert s.privacy.api_screenshot_consent and s.__class__.load().privacy.api_screenshot_consent
    p.btn_del_key.click(); assert not orch.models.keys.has_key("custom")


def test_assistant_send_shows_honest_error_without_model(qapp, env):
    app, orch, s, _ = env
    from skydock.interface.assistant import AssistantPage
    a = AssistantPage(orch); a.input.setText("fais ceci"); a.btn_send.click(); qapp.processEvents()
    txt = a.view.toPlainText()
    assert "fais ceci" in txt and "modèle" in txt.lower() and orch.engine.tasks.list()[0].status is TaskStatus.FAILED


def test_assistant_confirmation_banner_answers_engine(qapp, env):
    app, orch, s, _ = env
    from skydock.interface.assistant import AssistantPage
    a = AssistantPage(orch); res = []
    def runner(ctx): res.append(ctx.confirm("Supprimer le fichier ?")); return "ok"
    orch.engine.set_runner(runner, "m"); orch.submit("x")
    assert wait_until(qapp, lambda: not a.confirm_card.isHidden(), 3)
    assert "Supprimer" in a.confirm_text.text()
    a.btn_deny.click(); assert wait_until(qapp, lambda: not orch.engine.busy, 3) and res == [False]


def test_tasks_page_lists_filters_details_and_retries(qapp, env):
    app, orch, s, _ = env
    from skydock.interface.tasks import TasksPage
    orch.engine.set_runner(lambda c: (c.log_action("Clic en (1, 1)"), "fini")[1], "m")
    orch.submit("première"); wait_until(qapp, lambda: not orch.engine.busy)
    orch.engine.set_runner(None, "", "pas de modèle"); orch.submit("deuxième")
    tp = TasksPage(orch); tp.refresh()
    assert tp.table.rowCount() == 2
    tp.filter.setCurrentIndex(3); assert tp.table.rowCount() == 1                # Terminées
    tp.table.selectRow(0); assert "Clic en (1, 1)" in tp.detail.toPlainText() and "fini" in tp.detail.toPlainText()
    tp.filter.setCurrentIndex(4); tp.table.selectRow(0)
    assert tp.btn_retry.isEnabled(); n = len(orch.engine.tasks.list()); tp.btn_retry.click()
    assert len(orch.engine.tasks.list()) == n + 1


def test_history_page_conversations_delete(qapp, env):
    app, orch, s, _ = env
    from skydock.interface.history import HistoryPage
    orch.engine.set_runner(None, "", "x"); orch.submit("bonjour historique")
    h = HistoryPage(orch); h.refresh()
    assert h.list.count() == 1 and "bonjour historique" in h.view.toPlainText()
    h.btn_del.click(); assert h.list.count() == 0 and orch.conversations.conversations() == []


def test_settings_controls_apply_and_persist(qapp, env):
    app, orch, s, _ = env
    app.start(show_window=False); app.open_main("settings"); qapp.processEvents()
    st = app.main_window.pages["settings"]
    def find(section, cls, text=None):
        w = st.stack.widget(SECTIONS.index(section)).widget()
        return [c for c in w.findChildren(cls) if text is None or (hasattr(c, "text") and text in c.text())]
    cb = find("Computer Use", QCheckBox, "CHAQUE")[0]; cb.setChecked(True)
    assert s.computer_use.confirm_all and s.__class__.load().computer_use.confirm_all
    sp = find("Computer Use", QSpinBox)[0]; sp.setValue(7); assert s.computer_use.max_steps == 7
    mode = find("Vision et capture d'écran", QComboBox)[0]; mode.setCurrentIndex(mode.findData("continuous")); mode.activated.emit(mode.currentIndex())
    assert s.vision.observation_mode == "continuous" and orch.monitor.active                 # appliqué réellement
    mode.setCurrentIndex(mode.findData("task")); mode.activated.emit(mode.currentIndex()); assert not orch.monitor.active
    n = find("Notifications", QCheckBox, "Erreur")[0]; n.setChecked(False); assert not s.notifications.error
    iw = find("Dynamic Island", QCheckBox, "Toujours visible")[0]; iw.setChecked(False)
    assert not app.island_ctl.island.config.always_visible and not s.island.always_visible
    st._preset("expanded"); assert app.island_ctl.island.config.preset == "expanded" and s.island.expanded_width == 700
    st._reset_island(); assert s.island.preset == "classic" and s.island.always_visible


def test_notifications_respect_settings(qapp, env):
    app, orch, s, _ = env
    notes = []; orch.notify.connect(lambda t, m, c: notes.append((t, c)))
    orch.engine.set_runner(lambda c: "ok", "m"); orch.submit("a"); wait_until(qapp, lambda: not orch.engine.busy); qapp.processEvents()
    assert len(notes) >= 2                                                       # commencée + terminée
    notes.clear(); s.notifications.task_started = s.notifications.task_finished = False
    orch.submit("b"); wait_until(qapp, lambda: not orch.engine.busy); qapp.processEvents()
    assert notes == []


def test_onboarding_flow_applies_choices(qapp, env):
    app, orch, s, _ = env
    s.first_run_done = False
    w = OnboardingWizard(orch, app.island_ctl)
    assert w.stack.count() == 7 and w.title.text() == "Bienvenue dans Skydock"
    w.go(1); w.r_api.setChecked(True); w._next(); assert s.ai.mode == "api"
    w.go(3); w.obs.setCurrentIndex(w.obs.findData("demand")); w.c_consent.setChecked(True); w.c_confirm.setChecked(False); w._next()
    assert s.vision.observation_mode == "demand" and s.privacy.api_screenshot_consent and not s.computer_use.confirm_sensitive
    w.go(5)
    w.styles.buttons()[3].click(); assert s.island.preset == "expanded"
    w.go(6); assert w.btn_next.text() == "Terminer"; w._next()
    assert s.first_run_done and Settings.load().first_run_done


def test_tray_menu_complete(qapp, env):
    app, *_ = env
    labels = [a.text() for a in app.tray.menu.actions() if not a.isSeparator()]
    assert labels == ["Ouvrir Skydock", "Masquer la Dynamic Island", "Pause de l'agent", "Paramètres", "Personnalisation de l'Island…", "Quitter complètement"]
    app.tray.menu.actions()[0].trigger(); qapp.processEvents()
    assert app.main_window is not None
