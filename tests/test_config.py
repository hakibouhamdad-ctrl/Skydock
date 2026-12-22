import json

from skydock.config import PRESETS, STATES, IslandConfig, Settings, apply_preset


def test_defaults_valid():
    c = IslandConfig().validate()
    assert c.compact_width < c.expanded_width and c.compact_height < c.expanded_height
    assert set(c.state_styles) == set(STATES)


def test_validate_clamps_and_repairs():
    c = IslandConfig(compact_width=-5, expanded_width=10, corner_radius=999, layout="nope",
                     state_styles={"working": {"animation": "inexistante", "show_text": "oui"}}).validate()
    assert 100 <= c.compact_width <= 600
    assert c.expanded_width >= c.compact_width + 40
    assert c.corner_radius == 100 and c.layout == "icon_left"
    assert c.state_styles["working"]["animation"] == "spinner"      # valeur invalide → défaut


def test_garbage_types_do_not_raise():
    IslandConfig(offset_x="abc", icon_size=None, state_styles="x").validate()


def test_all_presets_apply_and_stay_valid():
    base = IslandConfig(offset_x=123, offset_y=45)
    for name in PRESETS:
        out = apply_preset(base, name)
        assert out.preset == name
        assert (out.offset_x, out.offset_y) == (123, 45)            # la position est conservée
        assert out.compact_width < out.expanded_width


def test_settings_roundtrip(tmp_path):
    s = Settings()
    s.island = apply_preset(s.island, "expanded")
    s.island.offset_x = -77
    s.island.state_styles["listening"]["animation"] = "bars"
    s.launch_on_startup = True
    path = s.save(tmp_path / "settings.json")
    loaded = Settings.load(path)
    assert loaded.island.preset == "expanded" and loaded.island.offset_x == -77
    assert loaded.island.state_styles["listening"]["animation"] == "bars"
    assert loaded.launch_on_startup is True


def test_corrupt_file_falls_back_and_is_preserved(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{pas du json", encoding="utf-8")
    s = Settings.load(p)
    assert s.island.preset == "classic"
    assert (tmp_path / "settings.corrupt.json").exists()


def test_unknown_keys_ignored(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"island": {"compact_width": 222, "zzz": 1}, "autre": 2}), encoding="utf-8")
    assert Settings.load(p).island.compact_width == 222
