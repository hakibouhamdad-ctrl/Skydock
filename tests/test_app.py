import threading
import time

from PyQt6.QtWidgets import QWidget

from tests.helpers import wait_until
from skydock.app import SingleInstance, SkydockApp
from skydock.config import Settings
from skydock.core.engine import Engine
from skydock.core.states import AgentState
from skydock.island.island_customization import IslandCustomizationDialog


def test_closing_a_window_never_quits_and_engine_keeps_running(qapp):
    s = Settings(); s.island.animations_enabled = False
    app = SkydockApp(qapp, s)
    app.start()
    gate = threading.Event()
    app.engine.set_runner(lambda ctx: (gate.wait(5), "ok")[1])
    app.engine.submit("tâche longue")
    win = QWidget(); win.show(); win.close(); qapp.processEvents()     # équivalent du clic sur la croix
    assert not qapp.quitOnLastWindowClosed()
    assert app.engine.busy                                              # la tâche continue
    assert app.island_ctl.island.isVisible()                            # l'Island reste visible
    gate.set(); wait_until(qapp, lambda: not app.engine.busy)
    app.engine.shutdown()


def test_quit_completely_stops_engine_and_island(qapp):
    s = Settings(); s.island.animations_enabled = False
    app = SkydockApp(qapp, s); app.start()
    def runner(ctx):
        while True:
            ctx.checkpoint(); time.sleep(0.01)
    app.engine.set_runner(runner); app.engine.submit("x"); wait_until(qapp, lambda: app.engine.busy)
    app._cleanup()                                                       # ce que fait aboutToQuit
    assert not app.engine.busy and not app.island_ctl.island.isVisible()


def test_tray_toggle_hides_and_shows_island(qapp):
    s = Settings(); s.island.animations_enabled = False
    app = SkydockApp(qapp, s); app.start()
    app.toggle_island(); qapp.processEvents()
    assert not app.island_ctl.island.isVisible() and "Afficher" in app.tray.act_island.text()
    app.toggle_island(); qapp.processEvents()
    assert app.island_ctl.island.isVisible() and "Masquer" in app.tray.act_island.text()
    app._cleanup()


def test_tray_menu_has_required_entries(qapp):
    s = Settings(); app = SkydockApp(qapp, s)
    labels = [a.text() for a in app.tray.menu.actions() if not a.isSeparator()]
    assert "Quitter complètement" in labels and any("Island" in l for l in labels)
    assert any("Pause" in l for l in labels)


def test_single_instance_second_launch_detected_and_activates_first(qapp):
    name = "SkydockTest" + str(time.time_ns())
    first = SingleInstance(name); assert not first.already_running() and first.listen()
    hits = []; first.on_activate = lambda: hits.append(1)
    second = SingleInstance(name)
    import threading as th
    result = []
    t = th.Thread(target=lambda: result.append(second.already_running())); t.start()
    wait_until(qapp, lambda: bool(hits), 3); t.join(3)
    assert result == [True] and hits


def test_background_app_is_shown_when_second_instance_activates_it(qapp):
    s = Settings(); s.first_run_done = True; s.island.always_visible = False
    app = SkydockApp(qapp, s); app.start(show_window=False)
    name = "SkydockTest" + str(time.time_ns())
    first = SingleInstance(name); assert first.listen()
    first.on_activate = app.show_island
    second = SingleInstance(name)
    result = []
    t = threading.Thread(target=lambda: result.append(second.already_running()))
    try:
        t.start()
        assert wait_until(qapp, lambda: app.main_window is not None and app.main_window.isVisible(), 3)
        t.join(3)
        assert result == [True]
    finally:
        first._server.close()
        app._cleanup()


def test_customization_live_apply_save_and_cancel_restore(qapp):
    s = Settings(); s.island.animations_enabled = False
    app = SkydockApp(qapp, s)
    ctl = app.island_ctl
    dlg = IslandCustomizationDialog(ctl)
    dlg._w["compact_width"].setValue(300)
    assert ctl.island.config.compact_width == 300           # aperçu en direct
    dlg._w["corner_radius"].setValue(40)
    assert ctl.island.config.corner_radius == 40 and dlg._preset.currentData() == "custom"
    dlg.reject()
    assert ctl.island.config.compact_width != 300           # Annuler restaure
    dlg2 = IslandCustomizationDialog(ctl)
    dlg2._preset.setCurrentIndex(dlg2._preset.findData("productivity")); dlg2._on_preset(0)
    dlg2._anim_boxes["listening"].setCurrentIndex(dlg2._anim_boxes["listening"].findData("bars"))
    dlg2._set_state_style("listening", "animation", "bars")
    dlg2._accept()
    assert Settings.load().island.preset == "custom" or Settings.load().island.state_styles["listening"]["animation"] == "bars"
    assert Settings.load().island.state_styles["listening"]["animation"] == "bars"
    dlg3 = IslandCustomizationDialog(ctl); dlg3._reset(); dlg3._accept()
    assert Settings.load().island.preset == "classic" and Settings.load().island.state_styles["listening"]["animation"] == "pulse"
    app._cleanup()


def test_preview_state_does_not_touch_engine(qapp):
    s = Settings(); s.island.animations_enabled = False
    app = SkydockApp(qapp, s); app.start()
    app.island_ctl.begin_preview(AgentState.ERROR)
    assert app.island_ctl.island.display_state is AgentState.ERROR and app.engine.state is AgentState.IDLE
    app.island_ctl.begin_preview(None)
    assert app.island_ctl.island.display_state is AgentState.IDLE
    app._cleanup()


def test_self_test_mode_reports_ok(tmp_path):
    import subprocess, sys, os
    out = tmp_path / "r.txt"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "main.py", "--self-test", str(out)], env=env, timeout=40,
                       cwd=os.path.dirname(os.path.dirname(__file__)), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "RESULTAT: OK" in out.read_text(encoding="utf-8")
