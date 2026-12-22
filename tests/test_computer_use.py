import pytest

from skydock.computer_use.action_executor import ActionExecutor, describe_action
from skydock.computer_use.input_backend import WindowsInput, parse_keys
from skydock.config import ComputerUseConfig
from skydock.security.action_guard import ActionGuard
from skydock.vision.screen_analyzer import changed_fraction, screen_changed
from skydock.vision.screen_capture import RawShot, ScreenCapture


class FakeInput:
    def __init__(self):
        self.calls = []; self.pos = (0, 0)

    def move(self, x, y): self.calls.append(("move", x, y)); self.pos = (x, y)
    def click(self, x, y, button="left", count=1): self.calls.append(("click", x, y, button, count)); self.pos = (x, y)
    def type_text(self, text): self.calls.append(("type", text))
    def press(self, vks): self.calls.append(("press", vks))
    def scroll(self, x, y, n): self.calls.append(("scroll", x, y, n)); self.pos = (x, y)
    def cursor_pos(self): return self.pos


def raw(w=2560, h=1440, color=(30, 30, 30), left=0, top=0, patch=None):
    px = bytearray(bytes((color[2], color[1], color[0], 255)) * (w * h))
    if patch:
        x0, y0, x1, y1, c = patch
        for y in range(y0, y1):
            for x in range(x0, x1):
                i = (y * w + x) * 4; px[i:i + 4] = bytes((c[2], c[1], c[0], 255))
    return RawShot(bytes(px), w, h, left, top)


def cap_of(shot, max_dim=1280):
    return ScreenCapture(max_dim, 1, lambda _i: shot).capture()


def test_capture_scales_down_and_keeps_geometry():
    c = cap_of(raw(2560, 1440, left=-1920, top=0))
    assert (c.width, c.height) == (1280, 720) and c.scale == 2.0 and c.origin_x == -1920
    assert c.png[:8] == b"\x89PNG\r\n\x1a\n" and len(c.thumb) == 64 * 36


def test_capture_not_scaled_when_small():
    c = cap_of(raw(800, 600)); assert c.scale == 1.0 and (c.width, c.height) == (800, 600)


def test_change_detection():
    a = cap_of(raw(1280, 720)); b = cap_of(raw(1280, 720))
    assert changed_fraction(a, b) == 0 and not screen_changed(a, b)
    d = cap_of(raw(1280, 720, patch=(100, 100, 500, 400, (250, 250, 250))))
    assert screen_changed(a, d) and changed_fraction(a, d) > 0.05


def test_parse_keys():
    assert parse_keys("ctrl+shift+s") == [0x11, 0x10, ord("S")]
    assert parse_keys("F5") == [0x74] and parse_keys("Enter") == [0x0D]
    for bad in ("ctrl+", "ctrl+zzz", "", "f13"):
        with pytest.raises(ValueError):
            parse_keys(bad)


def test_executor_maps_coordinates_scale_and_origin():
    fi = FakeInput(); ex = ActionExecutor(fi)
    cap = cap_of(raw(2560, 1440, left=-1920, top=100))
    assert ex.execute({"type": "click", "x": 640, "y": 360}, cap).ok
    assert fi.calls[-1] == ("click", -1920 + 1280, 100 + 720, "left", 1)
    ex.execute({"type": "double_click", "x": 0, "y": 0}, cap); assert fi.calls[-1][-1] == 2
    ex.execute({"type": "right_click", "x": 1, "y": 1}, cap); assert fi.calls[-1][3] == "right"
    assert ex.expected_cursor == (-1920 + 2, 102)


def test_executor_rejects_out_of_bounds_and_garbage_without_acting():
    fi = FakeInput(); ex = ActionExecutor(fi); cap = cap_of(raw(1280, 720))
    for bad in ({"type": "click", "x": 5000, "y": 5}, {"type": "click", "x": -1, "y": 5}, {"type": "click"},
                {"type": "click", "x": "a", "y": 1}, {"type": "type", "text": ""}, {"type": "type", "text": "x" * 5000},
                {"type": "key", "keys": "ctrl+nope"}, {"type": "scroll", "amount": 0}, {"type": "teleport"}):
        r = ex.execute(bad, cap); assert not r.ok, bad
    assert fi.calls == []                                           # aucune action réelle n'a eu lieu


def test_executor_type_key_scroll_wait_open():
    fi = FakeInput(); slept = []; opened = []
    ex = ActionExecutor(fi, sleep=slept.append, launcher=lambda n: opened.append(n) or "x")
    cap = cap_of(raw(1280, 720))
    assert ex.execute({"type": "type", "text": "bonjour é€"}, cap).ok and fi.calls[-1] == ("type", "bonjour é€")
    assert ex.execute({"type": "key", "keys": "ctrl+s"}, cap).ok and fi.calls[-1] == ("press", [0x11, ord("S")])
    ex.execute({"type": "scroll", "amount": 3, "x": 10, "y": 20}, cap); assert fi.calls[-1] == ("scroll", 10, 20, -3)
    ex.execute({"type": "wait", "seconds": 99}, cap); assert slept == [10.0]
    ex.execute({"type": "open_app", "name": "bloc-notes"}, cap); assert opened == ["bloc-notes"]
    r = ex.execute({"type": "open_app", "name": "inexistant"}, cap) if False else None


def test_open_unknown_app_reports_error():
    ex = ActionExecutor(FakeInput()); cap = cap_of(raw(800, 600))
    r = ex.execute({"type": "open_app", "name": "programme-qui-nexiste-pas-xyz"}, cap)
    assert not r.ok and "introuvable" in r.detail


def test_typed_text_never_logged_in_description():
    assert "secret" not in describe_action({"type": "type", "text": "mon secret"})


def test_windows_input_unavailable_off_windows():
    import sys
    if not sys.platform.startswith("win"):
        with pytest.raises(OSError):
            WindowsInput()


def G(**kw): return ActionGuard(ComputerUseConfig(**kw))


def test_guard_denies_ctrl_alt_del_even_when_confirmations_off():
    assert G(confirm_sensitive=False).assess({"type": "key", "keys": "Ctrl+Alt+Delete"}).level == "deny"


def test_guard_confirms_sensitive_things():
    g = G()
    assert g.assess({"type": "key", "keys": "alt+f4"}).level == "confirm"
    assert g.assess({"type": "type", "text": "abc"}, "Connexion - Banque X").level == "confirm"
    assert g.assess({"type": "type", "text": "4111 1111 1111 1111"}, "Bloc-notes").level == "confirm"
    assert g.assess({"type": "click", "x": 1, "y": 1, "risk": "high", "risk_reason": "supprime un fichier"}).level == "confirm"
    assert g.assess({"type": "open_app", "name": "cmd"}).level == "confirm"
    assert g.assess({"type": "open_app", "name": "bloc-notes"}).level == "allow"
    assert g.assess({"type": "type", "text": "bonjour"}, "Bloc-notes").level == "allow"
    assert g.assess({"type": "click", "x": 1, "y": 1}).level == "allow"


def test_guard_confirm_all_and_disabled():
    assert G(confirm_all=True).assess({"type": "click", "x": 1, "y": 1}).level == "confirm"
    assert G(confirm_sensitive=False).assess({"type": "key", "keys": "alt+f4"}).level == "allow"
