import time

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest

from tests.helpers import render_image, wait_until
from skydock.config import IslandConfig, Settings, apply_preset
from skydock.core.engine import Engine
from skydock.core.states import AgentState
from skydock.island.dynamic_island import DynamicIsland
from skydock.island.island_controller import IslandController


def make(qapp, **kw):
    cfg = IslandConfig(animations_enabled=False, **kw).validate()
    isl = DynamicIsland(cfg)
    isl._update_visibility(); qapp.processEvents()
    return isl


def opaque_pixels(isl):
    img = render_image(isl)
    out = []
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = QColor.fromRgba(img.pixel(x, y))
            if c.alpha() > 250:
                out.append((c.red(), c.green(), c.blue()))
    return out


def test_idle_background_is_pure_black(qapp):
    isl = make(qapp)
    img = render_image(isl)
    # coin extérieur transparent (vraie pilule arrondie), fond intérieur noir pur opaque
    assert QColor.fromRgba(img.pixel(0, 0)).alpha() == 0
    c = QColor.fromRgba(img.pixel(isl.width() // 2, 4))
    assert (c.red(), c.green(), c.blue(), c.alpha()) == (0, 0, 0, 255)


def test_expanded_background_stays_black_even_with_low_secondary_opacity(qapp):
    isl = make(qapp, secondary_opacity=20)
    isl.expand(focus=False); qapp.processEvents()
    assert isl.size().width() == isl.config.expanded_width
    # un pixel de fond (hors contenu) doit rester exactement noir
    img = render_image(isl)
    c = QColor.fromRgba(img.pixel(isl.width() - 60, isl.height() // 2 + 10))
    assert (c.red(), c.green(), c.blue(), c.alpha()) == (0, 0, 0, 255)


@pytest.mark.parametrize("state", list(AgentState))
def test_every_state_renders_and_is_distinct_from_idle(qapp, state):
    isl = make(qapp)
    isl.set_display_state(state, "")
    qapp.processEvents()
    px = opaque_pixels(isl)
    assert px, "rien rendu"
    if state is not AgentState.IDLE:
        assert any(max(p) > 120 for p in px), "icône/texte invisibles"


def test_compact_grows_for_long_text_but_not_beyond_expanded(qapp):
    isl = make(qapp)
    base = isl.width()
    isl.set_display_state(AgentState.WORKING, "x" * 40)
    qapp.processEvents()
    assert isl.width() > base and isl.width() <= isl.config.expanded_width - 40


def test_click_expands_and_escape_collapses(qapp):
    isl = make(qapp)
    QTest.mouseClick(isl, Qt.MouseButton.LeftButton, pos=QPoint(isl.width() // 2, isl.height() // 2))
    assert wait_until(qapp, lambda: isl.is_expanded)
    QTest.keyClick(isl, Qt.Key.Key_Escape)
    assert not isl.is_expanded


def test_expand_on_click_can_be_disabled(qapp):
    isl = make(qapp, expand_on_click=False)
    QTest.mouseClick(isl, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    assert not isl.is_expanded


def test_submit_emits_instruction(qapp):
    isl = make(qapp); got = []
    isl.submitted.connect(got.append)
    isl.expand(focus=False); qapp.processEvents()
    isl._input.setText("  ouvre le bloc-notes  "); isl._input.returnPressed.emit()
    assert got == ["ouvre le bloc-notes"] and isl._input.text() == ""


def test_hidden_when_idle_if_not_always_visible(qapp):
    isl = make(qapp, always_visible=False)
    assert not isl.isVisible()
    isl.set_display_state(AgentState.WORKING, "x"); qapp.processEvents()
    assert isl.isVisible()
    isl.set_display_state(AgentState.IDLE, ""); qapp.processEvents()
    assert not isl.isVisible()


def test_user_hide_overrides_everything(qapp):
    isl = make(qapp)
    isl.set_user_visible(False); qapp.processEvents()
    assert not isl.isVisible()
    isl.set_display_state(AgentState.ERROR, "x"); assert not isl.isVisible()
    isl.set_user_visible(True); assert isl.isVisible()


def test_drag_updates_offsets_and_persists(qapp, tmp_path):
    s = Settings(); s.island.animations_enabled = False
    ctl = IslandController(Engine(), s)
    isl = ctl.island; isl.show(); qapp.processEvents()
    moved = []
    isl.moved.connect(lambda x, y: moved.append((x, y)))
    start = QPoint(isl.width() // 2, isl.height() // 2)
    QTest.mousePress(isl, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(isl, start + QPoint(60, 40))
    QTest.mouseRelease(isl, Qt.MouseButton.LeftButton, pos=start + QPoint(60, 40))
    assert moved and s.island.anchor == "custom" and s.island.offset_x != 0
    assert not isl.is_expanded                       # un glisser n'est pas un clic


def test_not_draggable_when_disabled(qapp):
    isl = make(qapp, draggable=False); before = isl.pos()
    p = QPoint(isl.width() // 2, isl.height() // 2)
    QTest.mousePress(isl, Qt.MouseButton.LeftButton, pos=p)
    QTest.mouseMove(isl, p + QPoint(80, 50))
    QTest.mouseRelease(isl, Qt.MouseButton.LeftButton, pos=p + QPoint(80, 50))
    assert isl.pos() == before


def test_apply_preset_changes_geometry_live(qapp):
    isl = make(qapp)
    isl.apply_config(apply_preset(isl.config, "minimal")); qapp.processEvents()
    small = isl.width()
    isl.apply_config(apply_preset(isl.config, "expanded")); qapp.processEvents()
    assert isl.width() > small


def test_controller_busy_buttons_follow_engine(qapp):
    eng = Engine(); s = Settings(); s.island.animations_enabled = False
    ctl = IslandController(eng, s)
    assert not ctl.island._btn_stop.isEnabled() and not ctl.island._btn_pause.isEnabled()
    assert not ctl.island._btn_mic.isEnabled()        # micro non disponible : jamais un faux bouton actif
    gate = __import__("threading").Event()
    eng.set_runner(lambda c: (gate.wait(5), "ok")[1])
    eng.submit("x"); qapp.processEvents()
    assert ctl.island._btn_stop.isEnabled() and ctl.island._btn_pause.isEnabled()
    gate.set()
    assert wait_until(qapp, lambda: eng.state is AgentState.SUCCESS
                      and ctl.island.display_state is AgentState.SUCCESS)


def test_success_reverts_to_idle_after_notification_duration(qapp):
    eng = Engine(); s = Settings(); s.island.animations_enabled = False
    s.island.notification_duration_ms = 1000
    ctl = IslandController(eng, s)
    eng.set_runner(lambda c: "ok"); eng.submit("x")
    assert wait_until(qapp, lambda: ctl.island.display_state is AgentState.SUCCESS)
    assert wait_until(qapp, lambda: ctl.island.display_state is AgentState.IDLE, 4)


def test_instruction_from_island_reaches_engine_and_errors_honestly(qapp):
    eng = Engine(); s = Settings(); s.island.animations_enabled = False
    ctl = IslandController(eng, s)
    ctl.island.expand(focus=False); qapp.processEvents()
    ctl.island._input.setText("fais quelque chose"); ctl.island._input.returnPressed.emit()
    qapp.processEvents()
    assert ctl.island.display_state is AgentState.ERROR
    assert eng.tasks.list()[0].instruction == "fais quelque chose"


def test_animated_morph_reaches_target_and_shows_panel(qapp):
    cfg = IslandConfig(animations_enabled=True).validate()
    isl = DynamicIsland(cfg); isl._update_visibility()
    assert wait_until(qapp, lambda: isl.windowOpacity() >= 0.99, 2)          # fondu d'apparition
    isl.expand(focus=False)
    assert wait_until(qapp, lambda: isl._panel.isVisible() and isl.size().width() == cfg.expanded_width, 3)
    isl.collapse()
    assert wait_until(qapp, lambda: isl.size() == isl._compact_size() and not isl._panel.isVisible(), 3)


def test_animation_timer_only_runs_when_needed(qapp):
    cfg = IslandConfig(animations_enabled=True).validate()
    isl = DynamicIsland(cfg); isl._update_visibility(); qapp.processEvents()
    assert not isl._timer.isActive()                    # idle : aucun repaint inutile (RAM/CPU)
    isl.set_display_state(AgentState.WORKING, "x"); assert isl._timer.isActive()
    isl.set_display_state(AgentState.IDLE, ""); assert not isl._timer.isActive()


def test_rapid_hide_show_cycles_with_animations_never_crash(qapp):
    cfg = IslandConfig(animations_enabled=True).validate()
    isl = DynamicIsland(cfg); isl._update_visibility()
    for _ in range(6):
        isl.set_user_visible(False); isl.set_user_visible(True)
        isl.set_user_visible(False); qapp.processEvents(); isl.set_user_visible(True)
    assert wait_until(qapp, lambda: isl.isVisible() and isl.windowOpacity() > 0.99, 3)
    isl.set_user_visible(False)
    assert wait_until(qapp, lambda: not isl.isVisible(), 3)


def test_notch_mode_sticks_to_top_with_flat_black_edge(qapp):
    isl = make(qapp, notch_mode=True, offset_y=40)
    assert isl.y() == 0                                              # collée au bord, malgré le décalage
    img = render_image(isl)
    for x in (16, isl.width() // 2, isl.width() - 17):              # bord supérieur plat et noir (hors pointes évasées)
        assert QColor.fromRgba(img.pixel(x, 0)).alpha() > 200
    assert QColor.fromRgba(img.pixel(1, isl.height() - 1)).alpha() == 0   # bas arrondi
    isl.expand(focus=False); qapp.processEvents()
    assert isl.y() == 0


def test_collapses_when_cursor_leaves_but_not_while_typing(qapp, monkeypatch):
    from PyQt6.QtGui import QCursor
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: QPoint(5000, 5000)))
    isl = make(qapp); isl.expand(focus=False); qapp.processEvents()
    isl.set_input_text("un texte en cours"); isl._collapse_if_cursor_gone(); assert isl.is_expanded
    isl._input.clear(); isl._collapse_if_cursor_gone(); assert not isl.is_expanded
    isl.expand(focus=False); isl.show_confirmation("c", "ok ?"); isl._collapse_if_cursor_gone(); assert isl.is_expanded


def test_collapse_on_leave_can_be_disabled(qapp, monkeypatch):
    from PyQt6.QtGui import QCursor
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: QPoint(5000, 5000)))
    isl = make(qapp, collapse_on_leave=False); isl.expand(focus=False); isl._collapse_if_cursor_gone()
    assert isl.is_expanded


def test_hover_expands_without_focus_and_leaving_collapses(qapp, monkeypatch):
    from PyQt6.QtGui import QCursor
    pos = {"p": QPoint(5000, 5000)}
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: pos["p"]))
    isl = make(qapp, collapse_on_leave=False)
    pos["p"] = isl.geometry().center()
    isl._expand_if_still_hovered(); assert isl.is_expanded and isl._hover_opened
    pos["p"] = QPoint(5000, 5000); isl._collapse_if_cursor_gone()
    assert not isl.is_expanded                                   # ouverte au survol → se replie au départ


def test_hover_does_not_reopen_after_manual_collapse_and_can_be_disabled(qapp, monkeypatch):
    from PyQt6.QtGui import QCursor
    isl = make(qapp)
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: isl.geometry().center()))
    isl.expand(focus=False); isl.collapse()
    isl._expand_if_still_hovered(); assert not isl.is_expanded
    off = make(qapp, expand_on_hover=False)
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: off.geometry().center()))
    off._expand_if_still_hovered(); assert not off.is_expanded
