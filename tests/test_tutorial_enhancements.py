"""Comprehensive tests for responsive tutorial highlights, isolated Demo Vault, and mascot app icon."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pyotp
import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.authentication_service import AuthenticationService
from core.demo_vault import DemoVaultManager, create_demo_vault_entries
from core.keepass_manager import KeePassManager
from ui.assets.icons import APP_ICON_FILENAME, get_app_icon_path, load_app_icon
from ui.qt.main_window import MainWindow, create_application
from ui.qt.startup_splash import QtStartupSplash
from ui.qt.tutorial_content import TutorialStep, get_tutorial_for_page
from ui.qt.tutorial_manager import TutorialManager
from ui.qt.tutorial_overlay import TutorialOverlay


class _MemoryConfig:
    def __init__(self, values=None):
        self._data = {
            "confirm_on_exit": False,
            "auto_lock_minutes": 0,
            "auto_clear_clipboard_seconds": 0,
            "sound_effects_enabled": False,
            "interactive_tutorials_enabled": True,
            "qt_visual_style": "forticore_sentinel",
            "theme": "w7_dark",
        }
        if values:
            self._data.update(values)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _make_real_services(tmp_path: Path, password: str = "RealVault!Pass99"):
    auth = AuthenticationService(str(tmp_path))
    secret = auth.get_or_create_totp_secret()
    auth.configure_vault("Real Test Vault", password, password, pyotp.TOTP(secret).now())

    def creds():
        if not auth.verify_totp(pyotp.TOTP(secret).now(), activate_session=False):
            return None
        if not auth.verify_master_password(password):
            return None
        auth.session_active = True
        return password

    with patch("core.keepass_manager.get_pasta_cofre", return_value=str(tmp_path)):
        km = KeePassManager(
            config_manager=_MemoryConfig(),
            credential_provider=creds,
            notification_handler=lambda *_args: None,
            session_closer=auth.close_session,
        )
    assert km.create_database()
    assert km.add_entry(
        title="Real Personal Secret",
        username="real.owner@private.local",
        password="RealTopSecretPassword!1",
        url="https://real.private.local",
        notes="Strictly real personal data",
        custom_properties={"entry_type": "login"},
    )
    km.close_database()
    return km, auth


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _expected_overlay_rect(overlay: TutorialOverlay, widget: QWidget) -> QRect:
    local = widget.rect()
    tl = overlay.mapFromGlobal(widget.mapToGlobal(local.topLeft()))
    return QRect(tl, local.size())


def test_highlight_tracks_resize_maximize_and_restore(qapp, tmp_path):
    km, auth = _make_real_services(tmp_path)
    cfg = _MemoryConfig({"interactive_tutorials_enabled": False})
    TutorialManager._instance = None
    win = MainWindow(
        config_manager=cfg,
        keepass_manager=km,
        authentication_service=auth,
    )
    win.resize(1100, 720)
    win.show()
    qapp.processEvents()

    win.start_vault_tutorial()
    qapp.processEvents()
    overlay = win._active_tutorial_overlay
    assert overlay is not None
    # Step 1 targets category_panel (index 1)
    overlay.next_step()
    qapp.processEvents()

    target = overlay._target_widget
    assert target is win.vault_page.category_panel
    expected = _expected_overlay_rect(overlay, target)
    assert overlay._target_rect == expected

    # Resize smaller
    win.resize(800, 540)
    qapp.processEvents()
    QTest.qWait(20)
    assert overlay._target_rect == _expected_overlay_rect(overlay, target)
    assert overlay.rect().contains(overlay.card.geometry())

    # Maximize and restore
    win.showMaximized()
    qapp.processEvents()
    QTest.qWait(20)
    assert overlay._target_rect == _expected_overlay_rect(overlay, target)
    assert overlay.rect().contains(overlay.card.geometry())

    win.showNormal()
    win.resize(960, 640)
    qapp.processEvents()
    QTest.qWait(20)
    assert overlay._target_rect == _expected_overlay_rect(overlay, target)
    assert overlay.rect().contains(overlay.card.geometry())

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_highlight_handles_scroll_area_and_clips_to_viewport(qapp):
    cfg = _MemoryConfig()
    tm = TutorialManager(config_manager=cfg)

    container = QWidget()
    container.resize(500, 300)
    outer_layout = QVBoxLayout(container)
    scroll = QScrollArea(container)
    scroll.setWidgetResizable(True)
    inner = QWidget()
    inner_layout = QVBoxLayout(inner)
    top_btn = QPushButton("Topo")
    top_btn.setFixedHeight(40)
    inner_layout.addWidget(top_btn)
    spacer = QWidget()
    spacer.setFixedHeight(600)
    inner_layout.addWidget(spacer)
    bottom_btn = QPushButton("Abaixo da dobra")
    bottom_btn.setFixedHeight(44)
    inner_layout.addWidget(bottom_btn)
    scroll.setWidget(inner)
    outer_layout.addWidget(scroll)

    container.top_btn = top_btn
    container.bottom_btn = bottom_btn
    container.show()
    qapp.processEvents()

    steps = [
        TutorialStep("s1", "Topo", "Item no topo", target_attr="top_btn"),
        TutorialStep("s2", "Fundo", "Item abaixo da dobra", target_attr="bottom_btn"),
    ]
    overlay = TutorialOverlay(container, steps, page_key="scroll_test", tutorial_manager=tm, parent=container)
    overlay.show()
    qapp.processEvents()

    # Step 2 brings bottom_btn into view automatically via ensureWidgetVisible
    overlay.next_step()
    qapp.processEvents()
    QTest.qWait(20)

    assert overlay._target_widget is bottom_btn
    assert overlay._target_rect is not None
    viewport_tl = overlay.mapFromGlobal(scroll.viewport().mapToGlobal(scroll.viewport().rect().topLeft()))
    viewport_rect = QRect(viewport_tl, scroll.viewport().rect().size())
    assert viewport_rect.intersects(overlay._target_rect)
    assert overlay._target_rect.bottom() <= viewport_rect.bottom()

    # If user scrolls away so bottom_btn is completely outside viewport, highlight disappears
    scroll.verticalScrollBar().setValue(0)
    qapp.processEvents()
    assert overlay._target_rect is None

    overlay.close_without_recording()
    container.close()


def test_hidden_or_unavailable_component_never_draws_wrong_highlight(qapp):
    cfg = _MemoryConfig()
    tm = TutorialManager(config_manager=cfg)

    page = QWidget()
    page.resize(640, 480)
    layout = QVBoxLayout(page)
    hidden_btn = QPushButton("Oculto")
    hidden_btn.setVisible(False)
    layout.addWidget(hidden_btn)
    page.hidden_btn = hidden_btn
    page.show()
    qapp.processEvents()

    steps = [
        TutorialStep(
            "hidden_step",
            "Botão Oculto",
            "Orientação",
            target_attr="hidden_btn",
            fallback_text="Mostrado somente quando disponível.",
        )
    ]
    overlay = TutorialOverlay(page, steps, page_key="vault", tutorial_manager=tm, parent=page)
    overlay.show()
    qapp.processEvents()

    assert overlay._target_widget is None
    assert overlay._target_rect is None
    assert "Elemento alternativo" in overlay.card.content_label.text()
    assert overlay.rect().contains(overlay.card.geometry())

    # Also test switching an inactive QTabWidget tab into view when available
    tabs = QTabWidget(page)
    t1 = QWidget()
    t2 = QWidget()
    t2_layout = QVBoxLayout(t2)
    tab2_btn = QPushButton("Na Aba 2")
    t2_layout.addWidget(tab2_btn)
    tabs.addTab(t1, "Aba 1")
    tabs.addTab(t2, "Aba 2")
    layout.addWidget(tabs)
    tabs.setCurrentIndex(0)
    page.tab2_btn = tab2_btn
    qapp.processEvents()

    overlay.close_without_recording()
    steps2 = [TutorialStep("tab_step", "Aba 2", "Traz até a aba 2", target_attr="tab2_btn")]
    overlay2 = TutorialOverlay(page, steps2, page_key="vault", tutorial_manager=tm, parent=page)
    overlay2.show()
    qapp.processEvents()
    assert tabs.currentIndex() == 1
    assert overlay2._target_widget is tab2_btn
    assert overlay2._target_rect is not None

    overlay2.close_without_recording()
    page.close()


def test_all_vault_tutorial_steps_resolve_real_widgets_in_demo_mode(qapp, tmp_path):
    km, auth = _make_real_services(tmp_path)
    cfg = _MemoryConfig({"interactive_tutorials_enabled": False})
    TutorialManager._instance = None
    win = MainWindow(
        config_manager=cfg,
        keepass_manager=km,
        authentication_service=auth,
    )
    win.resize(1280, 800)
    win.show()
    qapp.processEvents()

    win.start_vault_tutorial()
    qapp.processEvents()
    overlay = win._active_tutorial_overlay
    assert overlay is not None
    steps = get_tutorial_for_page("vault")
    assert len(steps) >= 8

    for idx, step in enumerate(steps):
        assert overlay.current_index == idx
        assert overlay._target_widget is not None, f"Step {step.step_id} missing target widget"
        assert overlay._target_rect is not None, f"Step {step.step_id} has no highlight rect"
        assert overlay.rect().contains(overlay.card.geometry()), f"Card clipped on {step.step_id}"
        if idx < len(steps) - 1:
            overlay.next_step()
            qapp.processEvents()

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_demo_vault_is_completely_isolated_when_real_vault_locked(qapp, tmp_path):
    km, auth = _make_real_services(tmp_path)
    db_path = Path(km.db_path)
    hmac_path = Path(f"{km.db_path}.hmac")
    assert db_path.is_file()
    initial_db_hash = _sha256_file(db_path)
    initial_hmac_hash = _sha256_file(hmac_path) if hmac_path.is_file() else None

    cfg = _MemoryConfig({"interactive_tutorials_enabled": False})
    TutorialManager._instance = None
    win = MainWindow(
        config_manager=cfg,
        keepass_manager=km,
        authentication_service=auth,
    )
    win.show()
    qapp.processEvents()

    # Ensure starting locked and never prompting master password
    assert km.is_database_locked()
    assert not auth.session_active

    with patch.object(km, "open_database", side_effect=AssertionError("Must not open real KDBX")):
        with patch.object(win, "_request_credentials", side_effect=AssertionError("Must not prompt master password")):
            win.start_vault_tutorial()
            qapp.processEvents()

            assert win.vault_page.is_demo_mode()
            assert win.vault_page.demo_banner.isVisible()
            assert win.vault_page.table.rowCount() == len(create_demo_vault_entries())
            assert km.is_database_locked()
            assert not auth.session_active

            # Simulated search in demo vault
            win.vault_page.search_entry.setText("Aurora")
            win.vault_page.refresh()
            assert win.vault_page.table.rowCount() == 1
            assert "Aurora" in win.vault_page.table.item(0, 1).text()
            win.vault_page.search_entry.clear()
            win.vault_page.refresh()

            # Simulated in-memory add, edit, delete, backup, restore
            demo_mgr = win.vault_page._demo_manager
            assert isinstance(demo_mgr, DemoVaultManager)
            assert demo_mgr.add_entry(title="Teste Simulado", username="u@demo.invalid", password="p")
            assert demo_mgr.count_entries() == 7

            with patch.object(QMessageBox, "information", return_value=QMessageBox.StandardButton.Ok) as info_mock:
                win.vault_page.backup()
                win.vault_page.restore()
                assert info_mock.call_count == 2

            # Complete tutorial -> demo data discarded & real locked state restored
            overlay = win._active_tutorial_overlay
            overlay.finish_tutorial()
            qapp.processEvents()

    assert not win.vault_page.is_demo_mode()
    assert not win.vault_page.demo_banner.isVisible()
    assert win.vault_page.manager is km
    assert win.vault_page.table.rowCount() == 0
    assert km.is_database_locked()
    assert not auth.session_active
    assert not demo_mgr.is_active
    assert demo_mgr.count_entries() == 0
    assert _sha256_file(db_path) == initial_db_hash
    if initial_hmac_hash is not None:
        assert _sha256_file(hmac_path) == initial_hmac_hash

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_demo_vault_hides_and_restores_real_unlocked_data_without_mixing(qapp, tmp_path):
    km, auth = _make_real_services(tmp_path)
    assert km.open_database()
    db_path = Path(km.db_path)
    initial_db_hash = _sha256_file(db_path)

    cfg = _MemoryConfig({"interactive_tutorials_enabled": False})
    TutorialManager._instance = None
    win = MainWindow(
        config_manager=cfg,
        keepass_manager=km,
        authentication_service=auth,
    )
    win.show()
    qapp.processEvents()

    # Before tutorial: real entry is shown
    assert win.vault_page.table.rowCount() == 1
    assert win.vault_page.table.item(0, 1).text() == "Real Personal Secret"

    # Launch tutorial -> demo entries shown, zero real entries mixed
    win.start_vault_tutorial()
    qapp.processEvents()
    titles_during_demo = [
        win.vault_page.table.item(r, 1).text()
        for r in range(win.vault_page.table.rowCount())
    ]
    assert "Real Personal Secret" not in titles_during_demo
    assert any("Exemplo Fictício" in t or "Demonstração" in t for t in titles_during_demo)

    # Simulated delete in demo must NOT delete real entry
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        win.vault_page.table.selectRow(0)
        win.vault_page.delete_entry()
        qapp.processEvents()

    # Skip tutorial -> real unlocked data restored, demo data gone
    win._active_tutorial_overlay.skip_tutorial()
    qapp.processEvents()

    assert not win.vault_page.is_demo_mode()
    assert not km.is_database_locked()
    assert win.vault_page.table.rowCount() == 1
    assert win.vault_page.table.item(0, 1).text() == "Real Personal Secret"
    assert _sha256_file(db_path) == initial_db_hash

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_tutorial_reactivation_from_settings_preserves_user_config(qapp, tmp_path):
    km, auth = _make_real_services(tmp_path)
    cfg = _MemoryConfig(
        {
            "interactive_tutorials_enabled": True,
            "sound_volume": 77,
            "theme": "w7_dark",
        }
    )
    TutorialManager._instance = None
    win = MainWindow(
        config_manager=cfg,
        keepass_manager=km,
        authentication_service=auth,
    )
    win.show()
    qapp.processEvents()

    tm = TutorialManager.get_instance(cfg)
    tm.mark_completed("vault")
    assert tm.is_completed("vault")
    assert not tm.should_show_tutorial("vault")

    # Switch to Settings and reactivate via button
    win.show_page(5, auto_tutorial=False)
    qapp.processEvents()
    win.settings_page.reset_tutorials_button.click()
    assert not tm.is_completed("vault")
    assert tm.should_show_tutorial("vault")
    assert cfg.get("sound_volume") == 77
    assert cfg.get("theme") == "w7_dark"

    # Launch vault tutorial directly from Settings button
    win.settings_page.launch_vault_tutorial_button.click()
    qapp.processEvents()
    assert win.pages.currentIndex() == 0
    assert win._active_tutorial_overlay is not None
    assert win.vault_page.is_demo_mode()

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_demo_vault_manager_blocks_real_persistence_methods():
    demo = DemoVaultManager()
    for method in (
        "open_database",
        "save_database",
        "create_database",
        "backup_database",
        "restore_database",
    ):
        with pytest.raises(RuntimeError):
            getattr(demo, method)()
    demo.discard()
    assert demo.is_database_locked()
    assert demo.get_all_entries() == []


def test_mascot_app_icon_loaded_across_resolutions(qapp, tmp_path):
    icon_path = get_app_icon_path()
    assert icon_path is not None
    assert icon_path.name == APP_ICON_FILENAME
    assert icon_path.is_file()
    # Legacy icon preserved
    assert (icon_path.parent / "logo.ico").is_file()

    app = create_application([])
    icon = load_app_icon()
    assert not icon.isNull()
    assert not app.windowIcon().isNull()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = icon.pixmap(size, size)
        assert not pm.isNull()
        assert pm.width() > 0 and pm.height() > 0

    km, auth = _make_real_services(tmp_path)
    cfg = _MemoryConfig({"interactive_tutorials_enabled": False})
    splash = QtStartupSplash(cfg, km, auth)
    assert not splash.windowIcon().isNull()
    splash.exec()
    splash.wait_for_checks()
    splash.close()

    TutorialManager._instance = None
    win = MainWindow(config_manager=cfg, keepass_manager=km, authentication_service=auth)
    assert not win.windowIcon().isNull()
    win.close()
    win.deleteLater()
    qapp.processEvents()


@pytest.mark.parametrize("scale_factor", ["1.5", "2.0"])
def test_dpi_scale_factor_highlight_positioning(scale_factor):
    """Verifies highlight geometry and card placement under non-100% Qt DPI scaling."""
    import textwrap

    script = textwrap.dedent(
        """
        from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QPushButton
        from PySide6.QtCore import QRect
        from ui.qt.tutorial_overlay import TutorialOverlay
        from ui.qt.tutorial_content import TutorialStep
        from ui.qt.tutorial_manager import TutorialManager
        from ui.assets.icons import load_app_icon

        class Cfg:
            def __init__(self):
                self.d = {}
            def get(self, k, v=None):
                return self.d.get(k, v)
            def set(self, k, v):
                self.d[k] = v

        app = QApplication([])
        page = QWidget()
        page.resize(900, 620)
        lay = QVBoxLayout(page)
        btn = QPushButton("Alvo DPI")
        lay.addWidget(btn)
        page.btn = btn
        page.show()
        app.processEvents()

        ov = TutorialOverlay(
            page,
            [TutorialStep("s1", "T", "Texto explicativo", target_attr="btn")],
            "vault",
            TutorialManager(Cfg()),
            page,
        )
        ov.show()
        app.processEvents()

        tl = ov.mapFromGlobal(btn.mapToGlobal(btn.rect().topLeft()))
        expected = QRect(tl, btn.rect().size())
        assert ov._target_rect == expected, f"{ov._target_rect} != {expected}"
        assert ov.rect().contains(ov.card.geometry()), f"card clipped {ov.card.geometry()}"
        ic = load_app_icon()
        assert not ic.isNull() and not ic.pixmap(32, 32).isNull()
        ov.close_without_recording()
        page.close()
        """
    )
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=scale_factor)
    res = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert res.returncode == 0, res.stderr or res.stdout


def test_all_pages_tutorial_targets_resolve_without_broken_refs(qapp, tmp_path):
    km, auth = _make_real_services(tmp_path)
    cfg = _MemoryConfig({"interactive_tutorials_enabled": False})
    TutorialManager._instance = None
    win = MainWindow(config_manager=cfg, keepass_manager=km, authentication_service=auth)
    win.resize(1100, 720)
    win.show()
    qapp.processEvents()

    for idx, page_key in ((1, "images"), (2, "password"), (3, "contacts")):
        win.show_page(idx, auto_tutorial=False)
        qapp.processEvents()
        win._launch_page_tutorial(page_key, force=True)
        qapp.processEvents()
        overlay = win._active_tutorial_overlay
        assert overlay is not None
        steps = get_tutorial_for_page(page_key)
        for step_idx, step in enumerate(steps):
            assert overlay._target_widget is not None, f"{page_key}:{step.step_id} target not found"
            assert overlay._target_rect is not None, f"{page_key}:{step.step_id} rect empty"
            assert overlay.rect().contains(overlay.card.geometry()), f"{page_key}:{step.step_id} card clipped"
            if step_idx < len(steps) - 1:
                overlay.next_step()
                qapp.processEvents()
        overlay.close_without_recording()
        qapp.processEvents()

    win.close()
    win.deleteLater()
    qapp.processEvents()
