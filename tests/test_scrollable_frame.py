from types import SimpleNamespace

import pytest
import ttkbootstrap as ttkb

from ui.components.scrollable_frame import ScrollableFrame
from ui.main_window import MainWindow
from ui.theme_manager import ThemeManager


@pytest.fixture(scope="session")
def tkinter_root():
    root = ttkb.Window(themename="litera")
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *_args: errors.append(_args)
    yield root, errors
    root.destroy()


def test_wheel_units_support_windows_and_x11_directions():
    assert ScrollableFrame._wheel_units(SimpleNamespace(delta=120, num=None)) == -1
    assert ScrollableFrame._wheel_units(SimpleNamespace(delta=-120, num=None)) == 1
    assert ScrollableFrame._wheel_units(SimpleNamespace(delta=30, num=None)) == -1
    assert ScrollableFrame._wheel_units(SimpleNamespace(delta=0, num=4)) == -1
    assert ScrollableFrame._wheel_units(SimpleNamespace(delta=0, num=5)) == 1
    assert ScrollableFrame._wheel_units(SimpleNamespace(delta=0, num=None)) == 0


def test_tk_hierarchy_scrollable_mapping_and_theme_walkers(tkinter_root):
    root, errors = tkinter_root
    outer = None
    try:
        outer = ScrollableFrame(root)
        outer.pack(fill="both", expand=True)
        branch = ttkb.Frame(outer.content)
        branch.pack(fill="x")
        inner = ScrollableFrame(branch)
        inner.pack(fill="both", expand=True)
        nested_child = ttkb.Label(inner.content, text="nested")
        nested_child.pack()
        root.update_idletasks()

        assert callable(outer._root)
        assert outer._root() is root
        assert {outer.canvas, outer.scrollbar}.issubset(set(outer.winfo_children()))
        assert branch in outer.content.winfo_children()
        assert outer.content.nametowidget(branch._w) is branch
        assert outer._content_distance(branch) == 1
        assert outer._content_distance(".stale-widget") is None
        assert outer._content_distance(nested_child) > inner._content_distance(
            nested_child
        )
        assert outer._is_innermost_container(nested_child) is False
        assert inner._is_innermost_container(nested_child) is True

        outer._on_widget_mapped(SimpleNamespace(widget=nested_child))
        outer._on_widget_mapped(SimpleNamespace(widget=".stale-widget"))
        themed_widgets = list(ThemeManager._walk_widgets(root))
        main_widgets = list(MainWindow._walk_widgets(root))
        assert set(themed_widgets) == set(main_widgets)
        assert {root, outer, outer.content, branch, inner, nested_child}.issubset(
            set(themed_widgets)
        )
        assert errors == []
    finally:
        if outer is not None:
            outer.destroy()


def test_main_window_initializes_with_a_locked_fake_vault(
    tkinter_root, monkeypatch, tmp_path
):
    root, errors = tkinter_root

    class FakeConfigManager:
        def __init__(self):
            self.values = {
                "theme": ThemeManager.THEME_LIGHT,
                "visual_style": "aero_glass",
                "font_size": "normal",
                "ui_density": "normal",
                "show_status_bar": True,
                "confirm_on_exit": True,
                "mask_passwords_by_default": True,
                "auto_backup": True,
                "auto_clear_clipboard_seconds": 30,
                "notify_actions": True,
                "start_minimized": False,
                "auto_lock_minutes": 15,
                "lock_on_minimize": False,
                "clear_search_on_close": True,
                "sound_effects_enabled": False,
                "sound_volume": 50,
                "aero_peek_enabled": False,
                "aero_snap_enabled": True,
                "aero_shake_enabled": True,
            }

        def get(self, key, default=None):
            return self.values.get(key, default)

        def update(self, values):
            self.values.update(values)

    class FakeKeePassManager:
        on_database_opened = None

        @staticmethod
        def is_database_locked():
            return True

        @staticmethod
        def get_database_path():
            return None

    config = FakeConfigManager()

    def get_config(_config_manager_class):
        assert _config_manager_class.__name__ == "ConfigManager"
        return config

    window_options = []

    def create_window(**kwargs):
        window_options.append(kwargs)
        return root

    managers = []

    def create_keepass(**kwargs):
        assert kwargs["config_manager"] is config
        manager = FakeKeePassManager()
        managers.append(manager)
        return manager

    splash_args = []

    def create_splash(*args, **_kwargs):
        assert not _kwargs
        splash_args.extend(args)
        return object()

    monkeypatch.setattr(
        "utils.config_manager.ConfigManager.get_instance",
        classmethod(get_config),
    )
    monkeypatch.setattr("ui.main_window.ttkb.Window", create_window)
    monkeypatch.setattr("ui.main_window.KeePassManager", create_keepass)
    monkeypatch.setattr("ui.main_window.StartupSplash", create_splash)
    monkeypatch.setattr(
        "ui.theme_manager.get_pasta_cofre", lambda: str(tmp_path)
    )

    app = MainWindow()

    assert app.window is root
    assert callable(app.window._root)
    assert len(app.notebook.tabs()) == 7
    assert app.window.winfo_children()
    assert window_options == [{"themename": "litera"}]
    assert managers[0].on_database_opened == app._on_database_opened
    assert splash_args == [root, config, managers[0], app._finish_startup]
    assert errors == []
