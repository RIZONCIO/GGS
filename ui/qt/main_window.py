"""Single-window Qt Widgets migration pilot."""

from pathlib import Path
import sys

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.authentication_service import AuthenticationService
from core.keepass_manager import KeePassManager
from ui.assets.icons import load_app_icon, phosphor_icon
from ui.qt.demo_environment import DemoEnvironmentManager
from ui.qt.image_gallery_page import ImageGalleryPage
from ui.qt.phone_catalog_page import PhoneCatalogPage
from ui.qt.password_generator_page import PasswordGeneratorPage
from ui.qt.security_page import SecurityPage
from ui.qt.settings_page import SettingsPage
from ui.qt.sound_manager import QtSoundManager
from ui.qt.startup_splash import QtStartupSplash
from ui.qt.theme_manager import QtThemeManager
from ui.qt.tutorial_content import get_tutorial_for_page
from ui.qt.tutorial_manager import TutorialManager
from ui.qt.tutorial_overlay import TutorialOverlay
from ui.qt.vault_page import VaultAuthenticationDialog, VaultPage
from ui.qt.about_page import AboutPage
from utils.translations import tr, translate_text, translate_widget_tree
from ui.theme.tokens import COLORS
from ui.widgets.animated import AnimatedButton, StatusIndicator
from utils.config_manager import ConfigManager


PAGE_DEFINITIONS = (
    ("vault", "Senhas"),
    ("images", "Fotos & Mídias"),
    ("password", "Gerador"),
    ("contacts", "Contatos"),
    ("security", "Segurança"),
    ("settings", "Configurações"),
    ("about", "Sobre"),
)

PAGE_ICONS = {
    "vault": "key",
    "images": "image",
    "password": "key",
    "contacts": "users",
    "security": "shield-check",
    "settings": "gear",
    "about": "info",
}

PAGE_TOOLTIPS = {
    "vault": "Senhas e cofre KeePass",
    "images": "Fotos e mídias armazenadas localmente",
    "password": "Gerador de senhas",
    "contacts": "Catálogo telefônico",
    "security": "Estado e verificações de segurança",
    "settings": "Configurações",
    "about": "Sobre o FortiCore Sentinel",
}


class MigrationPage(QWidget):
    def __init__(self, title: str, description: str, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        heading = QLabel(title)
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)
        notice = QFrame()
        notice.setObjectName("migrationNotice")
        notice_layout = QVBoxLayout(notice)
        notice_layout.addWidget(QLabel("Migração Qt em andamento"))
        detail = QLabel(description)
        detail.setWordWrap(True)
        notice_layout.addWidget(detail)
        layout.addWidget(notice)
        layout.addStretch(1)


class MainWindow(QMainWindow):
    def __init__(
        self,
        config_manager=None,
        theme_manager=None,
        keepass_manager=None,
        authentication_service=None,
    ):
        super().__init__()
        self.config_manager = config_manager or ConfigManager.get_instance()
        self.theme_manager = theme_manager or QtThemeManager(self.config_manager)
        self.sound_manager = QtSoundManager(self.config_manager, self)
        self.sound_manager.playback_error.connect(self._sound_playback_error)
        self.keepass_manager = keepass_manager or KeePassManager(
            config_manager=self.config_manager
        )
        self.authentication = authentication_service or AuthenticationService(
            self.keepass_manager.pasta_cofre
        )
        self.keepass_manager.credential_provider = self._request_credentials
        self.keepass_manager.notification_handler = self._notify
        self.keepass_manager.session_closer = self.authentication.close_session
        self.keepass_manager.on_database_opened = self._vault_opened
        self._owned_clipboard_text = None
        self._clipboard_timer = QTimer(self)
        self._clipboard_timer.setSingleShot(True)
        self._clipboard_timer.timeout.connect(self._clear_owned_clipboard)
        self._inactivity_timer = QTimer(self)
        self._inactivity_timer.setSingleShot(True)
        self._inactivity_timer.timeout.connect(self.lock_vault)
        self.tutorial_manager = TutorialManager.get_instance(self.config_manager)
        self.demo_environment = DemoEnvironmentManager()
        self._active_tutorial_overlay = None
        self._pending_tutorial_page = None
        self._tutorial_launch_timer = QTimer(self)
        self._tutorial_launch_timer.setSingleShot(True)
        self._tutorial_launch_timer.timeout.connect(self._launch_pending_tutorial)
        self.setWindowTitle("FortiCore Sentinel 1.0 Beta")
        app_icon = load_app_icon()
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)
            application = QApplication.instance()
            if application is not None and application.windowIcon().isNull():
                application.setWindowIcon(app_icon)
        self.setMinimumSize(760, 520)
        self.resize(
            self.config_manager.get("qt_window_width", 1320),
            self.config_manager.get("qt_window_height", 820),
        )
        self._build_ui()
        application = QApplication.instance()
        if application is not None:
            application.installEventFilter(self)
        self.apply_runtime_preferences()
        self.apply_language()
        QTimer.singleShot(500, self._prompt_environment_inspector)

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("appRoot")
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 8)
        root.setSpacing(10)

        header = QFrame()
        header.setObjectName("topBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 8, 14, 8)
        header_layout.setSpacing(10)
        logo = QLabel()
        if not self.windowIcon().isNull():
            logo.setPixmap(self.windowIcon().pixmap(32, 32))
        else:
            logo.setPixmap(
                phosphor_icon("shield-check", COLORS["primary"]).pixmap(26, 26)
            )
        header_layout.addWidget(logo)
        brand = QLabel("FortiCore Sentinel")
        brand.setObjectName("brandName")
        header_layout.addWidget(brand)
        version = QLabel("1.0 Beta")
        version.setObjectName("versionBadge")
        header_layout.addWidget(version)
        header_layout.addStretch(1)
        self.vault_indicator = StatusIndicator()
        header_layout.addWidget(self.vault_indicator)
        root.addWidget(header)

        self.navigation = QFrame()
        self.navigation.setObjectName("navigationPanel")
        navigation_layout = QHBoxLayout(self.navigation)
        navigation_layout.setContentsMargins(7, 5, 7, 5)
        navigation_layout.setSpacing(4)
        self.navigation_buttons = []
        for index, (_key, label) in enumerate(PAGE_DEFINITIONS):
            button = AnimatedButton(label)
            button.setObjectName("navigationButton")
            button.setIcon(
                phosphor_icon(PAGE_ICONS[_key], COLORS["primary"])
            )
            button.setToolTip(PAGE_TOOLTIPS[_key])
            button.setAccessibleName(PAGE_TOOLTIPS[_key])
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setMinimumHeight(36)
            button.clicked.connect(lambda _checked=False, page=index: self.show_page(page))
            self.navigation_buttons.append(button)
            navigation_layout.addWidget(button)
        root.addWidget(self.navigation)

        self.pages = QStackedWidget()
        self.vault_page = VaultPage(
            self.keepass_manager,
            self.authentication,
            self.unlock_vault,
            self.lock_vault,
            self.copy_sensitive,
            self.notify_action,
        )
        self.pages.addWidget(self.vault_page)
        self.image_gallery_page = ImageGalleryPage(
            self.keepass_manager,
            self.notify_action,
        )
        self.pages.addWidget(self.image_gallery_page)
        self.password_page = PasswordGeneratorPage(
            self.config_manager,
            self.notify_action,
            keepass_manager=self.keepass_manager,
            copy_sensitive=self.copy_sensitive,
        )
        self.pages.addWidget(self.password_page)
        self.phone_catalog_page = PhoneCatalogPage(
            self.keepass_manager,
            self.copy_sensitive,
            self.notify_action,
        )
        self.pages.addWidget(self.phone_catalog_page)
        self.security_page = SecurityPage(
            self.keepass_manager,
            self.authentication,
            self.lock_vault,
        )
        self.pages.addWidget(self.security_page)
        self.settings_page = SettingsPage(
            self.config_manager,
            self.theme_manager,
            QApplication.instance(),
            self,
            self.sound_manager,
            self._notify,
        )
        self.pages.addWidget(self.settings_page)
        self.pages.addWidget(AboutPage())
        root.addWidget(self.pages, 1)
        self.setCentralWidget(central)

        local_status = QLabel("Armazenamento local · sem sincronização em nuvem")
        local_status.setObjectName("mutedText")
        self.statusBar().addPermanentWidget(local_status)
        self.statusBar().showMessage("FortiCore Sentinel pronto.")
        quit_action = self.menuBar().addAction("Sair")
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)

        help_menu = self.menuBar().addMenu("Ajuda")
        tutorial_action = help_menu.addAction("Iniciar Tutorial da Página")
        tutorial_action.setShortcut(QKeySequence("F1"))
        tutorial_action.triggered.connect(self.start_tutorial_for_current_page)
        reset_tutorials_action = help_menu.addAction("Reiniciar Todos os Tutoriais")
        reset_tutorials_action.triggered.connect(self.reset_all_tutorials)

        self.show_page(0)
        self._refresh_vault_indicator()
        for index in range(len(PAGE_DEFINITIONS)):
            QShortcut(
                QKeySequence(f"Alt+{index + 1}"),
                self,
                activated=lambda page=index: self.show_page(page),
            )

    def show_page(self, index: int, auto_tutorial: bool = True):
        page_key = PAGE_DEFINITIONS[index][0]
        self._close_active_tutorial()
        if (
            self.pages.currentIndex() == 0
            and page_key != "vault"
            and self.config_manager.get("clear_search_on_close", True)
        ):
            self.vault_page.search_entry.clear()
            self.vault_page.refresh()
        self.pages.setCurrentIndex(index)
        self.navigation_buttons[index].setChecked(True)
        if page_key == "vault":
            self.vault_page.refresh()
        elif page_key == "images":
            self.image_gallery_page.refresh()
        elif page_key == "contacts":
            self.phone_catalog_page.refresh()
        elif page_key == "security":
            self.security_page.refresh()

        if auto_tutorial and self.tutorial_manager.should_show_tutorial(page_key):
            self._pending_tutorial_page = page_key
            self._tutorial_launch_timer.start(180)

    def _launch_pending_tutorial(self):
        page_key = self._pending_tutorial_page
        self._pending_tutorial_page = None
        if page_key:
            self._launch_page_tutorial(page_key)

    def _close_active_tutorial(self):
        self._tutorial_launch_timer.stop()
        self._pending_tutorial_page = None
        overlay = self._active_tutorial_overlay
        self._active_tutorial_overlay = None
        if overlay is not None:
            try:
                overlay.close_without_recording()
            except Exception:
                try:
                    overlay.deleteLater()
                except Exception:
                    pass
        self.demo_environment.deactivate()

    def _on_tutorial_finished(self, page_key: str):
        self._active_tutorial_overlay = None
        self.demo_environment.deactivate(page_key)
        self._refresh_vault_indicator()

    def _launch_page_tutorial(self, page_key: str, force: bool = False):
        current_index = self.pages.currentIndex()
        if not (0 <= current_index < len(PAGE_DEFINITIONS)):
            return
        if PAGE_DEFINITIONS[current_index][0] != page_key:
            return
        if not force and not self.tutorial_manager.should_show_tutorial(page_key):
            return
        current_page = self.pages.currentWidget()
        if current_page is None:
            return
        steps = get_tutorial_for_page(page_key)
        if not steps:
            return

        self._close_active_tutorial()
        self.demo_environment.activate(page_key, current_page)

        overlay = TutorialOverlay(
            page_widget=current_page,
            steps=steps,
            page_key=page_key,
            tutorial_manager=self.tutorial_manager,
            parent=current_page,
            before_step_callback=self.demo_environment.prepare_step,
            config_manager=self.config_manager,
        )
        overlay.tutorial_completed.connect(lambda k=page_key: self._on_tutorial_finished(k))
        overlay.tutorial_dismissed.connect(lambda k=page_key: self._on_tutorial_finished(k))
        self._active_tutorial_overlay = overlay
        overlay.show()
        overlay.raise_()

    def start_vault_tutorial(self):
        """Navigates to the Vault page and immediately launches its interactive tutorial."""
        self.show_page(0, auto_tutorial=False)
        self._launch_page_tutorial("vault", force=True)

    def start_tutorial_for_current_page(self):
        current_index = self.pages.currentIndex()
        if 0 <= current_index < len(PAGE_DEFINITIONS):
            page_key = PAGE_DEFINITIONS[current_index][0]
            self._launch_page_tutorial(page_key, force=True)

    def reset_all_tutorials(self):
        self.tutorial_manager.reset_all()
        self.notify_action("Todos os tutoriais interativos foram reiniciados.")

    def _prompt_environment_inspector(self):
        if self.config_manager.get("environment_inspector_prompted", False):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Verificar o ambiente")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(
            "Deseja executar uma análise somente leitura do ambiente Windows?\n\n"
            "Você pode continuar sem realizar a análise. Neste caso, o ambiente "
            "será mostrado como não verificado."
        ))
        actions = QHBoxLayout()
        run_button = QPushButton("Executar análise")
        skip_button = QPushButton("Continuar sem verificar")
        actions.addWidget(run_button)
        actions.addWidget(skip_button)
        layout.addLayout(actions)

        def mark_prompted():
            if hasattr(self.config_manager, "set"):
                self.config_manager.set("environment_inspector_prompted", True)

        def run_inspection():
            mark_prompted()
            dialog.accept()
            for index, (key, _label) in enumerate(PAGE_DEFINITIONS):
                if key == "security":
                    self.show_page(index)
                    break
            self.security_page.start_environment_inspection()

        def skip():
            mark_prompted()
            self.security_page.inspector_status.setText("Ambiente não verificado")
            dialog.reject()

        run_button.clicked.connect(run_inspection)
        skip_button.clicked.connect(skip)
        dialog.setModal(False)
        dialog.resize(520, 180)
        dialog.show()
        self._environment_inspector_prompt = dialog


    def _refresh_vault_indicator(self):
        unlocked = not self.keepass_manager.is_database_locked()
        self.vault_indicator.set_status(
            "Cofre desbloqueado" if unlocked else "Cofre bloqueado",
            unlocked,
        )

    def _request_credentials(self):
        dialog = VaultAuthenticationDialog(
            self.authentication,
            self,
            self._notify,
            config_manager=self.config_manager,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return dialog.password
        return None

    def _notify(self, level, title, message):
        sound_event = {
            "info": "notification",
            "warning": "security_warning",
            "error": "error",
        }.get(level, "notification")
        self.sound_manager.play(sound_event)
        if level == "info":
            if self.config_manager.get("notify_actions", True):
                self.notify_action(f"{title}: {message}", None, play_sound=False)
            return
        if level == "warning":
            QMessageBox.warning(self, title, message)
        else:
            QMessageBox.critical(self, title, message)

    def notify_action(self, message, sound_event="notification", play_sound=True):
        if play_sound and sound_event:
            self.sound_manager.play(sound_event)
        if self.config_manager.get("notify_actions", True):
            self.statusBar().showMessage(message, 5000)

    def _sound_playback_error(self, message):
        self.statusBar().showMessage(f"Efeitos sonoros indisponíveis: {message}", 8000)

    def unlock_vault(self):
        if self.keepass_manager.open_database():
            self._reset_inactivity_timer()
        self.vault_page.refresh()
        self.password_page.refresh_state()
        self.security_page.refresh()
        self._refresh_vault_indicator()

    def lock_vault(self):
        was_unlocked = not self.keepass_manager.is_database_locked()
        self._inactivity_timer.stop()
        self._clear_owned_clipboard()
        self.vault_page.clear_sensitive_data()
        self.phone_catalog_page.clear_sensitive_data()
        self.image_gallery_page.clear_sensitive_data()
        self.password_page.clear_sensitive_data()
        self._close_active_tutorial()
        self.keepass_manager.close_database()
        self.vault_page.refresh()
        self.password_page.refresh_state()
        self.security_page.refresh()
        self._refresh_vault_indicator()
        if was_unlocked:
            self.notify_action("Cofre bloqueado; sessão encerrada.", "vault_locked")

    def _vault_opened(self):
        self.vault_page.refresh()
        self.security_page.refresh()
        self._refresh_vault_indicator()
        self._reset_inactivity_timer()
        self.notify_action(
            "Cofre desbloqueado e integridade verificada.", "vault_unlocked"
        )

    def _reset_inactivity_timer(self):
        minutes = self.config_manager.get("auto_lock_minutes", 15)
        if minutes > 0 and not self.keepass_manager.is_database_locked():
            self._inactivity_timer.start(minutes * 60 * 1000)
        else:
            self._inactivity_timer.stop()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and self.config_manager.get("lock_on_minimize", False)
            and not self.keepass_manager.is_database_locked()
        ):
            self.lock_vault()

    def copy_sensitive(self, value):
        if not value:
            return
        QApplication.clipboard().setText(value)
        self._owned_clipboard_text = value
        self._clipboard_timer.stop()
        timeout = self.config_manager.get("auto_clear_clipboard_seconds", 30)
        if timeout:
            self._clipboard_timer.start(timeout * 1000)
        clipboard_status = (
            "limpeza temporizada ativa"
            if timeout
            else "limpeza automática desativada nas configurações"
        )
        self.statusBar().showMessage(f"Informação copiada; {clipboard_status}.")

    def _clear_owned_clipboard(self):
        if self._owned_clipboard_text is None:
            return
        clipboard = QApplication.clipboard()
        if clipboard.text() == self._owned_clipboard_text:
            clipboard.clear()
        self._owned_clipboard_text = None

    def eventFilter(self, watched, event):
        if event.type() in (
            QEvent.Type.KeyPress,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseMove,
            QEvent.Type.Wheel,
        ):
            self._reset_inactivity_timer()
        return super().eventFilter(watched, event)

    def closeEvent(self, event):
        if self.config_manager.get("confirm_on_exit", True):
            answer = QMessageBox.question(
                self,
                "Sair do FortiCore Sentinel",
                "Deseja fechar o FortiCore Sentinel?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.password_page.clear_sensitive_data()
        self._close_active_tutorial()
        self._inactivity_timer.stop()
        self._clipboard_timer.stop()
        self._clear_owned_clipboard()
        self.settings_page.flush_pending_settings()
        self.vault_page.clear_sensitive_data()
        self.phone_catalog_page.clear_sensitive_data()
        self.image_gallery_page.clear_sensitive_data()
        self.sound_manager.stop_all()
        self.keepass_manager.close_database()
        application = QApplication.instance()
        if application is not None:
            application.removeEventFilter(self)
        event.accept()

    def apply_language(self):
        page_keys = [item[0] for item in PAGE_DEFINITIONS]
        for button, key in zip(self.navigation_buttons, page_keys):
            button.setText(tr(self.config_manager, key, button.text()))
            button.setAccessibleName(tr(self.config_manager, key, button.accessibleName()))
        translate_widget_tree(self, self.config_manager)
        for action in self.menuBar().actions():
            action.setText(translate_text(self.config_manager, action.text()))
            for child in action.menu().actions() if action.menu() is not None else []:
                child.setText(translate_text(self.config_manager, child.text()))
        self.statusBar().showMessage(
            tr(self.config_manager, "status_ready", "FortiCore Sentinel pronto.")
        )
        if hasattr(self.settings_page, "refresh_language"):
            self.settings_page.refresh_language()

    def apply_runtime_preferences(self):
        application = QApplication.instance()
        if application is not None:
            self.theme_manager.apply(
                application, self.theme_manager.current_style(), persist=False
            )
        self.statusBar().setVisible(
            self.config_manager.get("show_status_bar", True)
        )
        self.password_page.password.setEchoMode(
            QLineEdit.EchoMode.Password
            if self.config_manager.get("mask_passwords_by_default", True)
            else QLineEdit.EchoMode.Normal
        )
        self.vault_page.mask_passwords_by_default = self.config_manager.get(
            "mask_passwords_by_default", True
        )
        self.sound_manager.set_volume(self.config_manager.get("sound_volume", 50))
        self._reset_inactivity_timer()


def create_application(argv=None):
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "FortiCore.Sentinel.1_0"
            )
        except Exception:
            pass
    application = QApplication.instance()
    if application is None:
        application = QApplication(argv or [])
    application.setApplicationName("FortiCore Sentinel")
    application.setApplicationVersion("1.0 Beta")
    app_icon = load_app_icon()
    if not app_icon.isNull():
        application.setWindowIcon(app_icon)
    return application


def run_qt_pilot(argv=None) -> int:
    application = create_application(argv)
    config_manager = ConfigManager.get_instance()
    theme_manager = QtThemeManager(config_manager)
    theme_manager.apply(application, theme_manager.current_style(), persist=False)
    keepass_manager = KeePassManager(config_manager=config_manager)
    authentication = AuthenticationService(keepass_manager.pasta_cofre)
    splash = QtStartupSplash(config_manager, keepass_manager, authentication)
    splash.exec()
    splash.wait_for_checks()
    window = MainWindow(
        config_manager=config_manager,
        theme_manager=theme_manager,
        keepass_manager=keepass_manager,
        authentication_service=authentication,
    )
    if splash.failures:
        window.statusBar().showMessage(
            f"Inicialização concluída com {len(splash.failures)} alerta(s); "
            "consulte Segurança antes de desbloquear o cofre.",
            10000,
        )
    if config_manager.get("start_minimized", False):
        window.showMinimized()
    else:
        window.show()
    return application.exec()
