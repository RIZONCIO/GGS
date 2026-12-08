"""Qt settings panel backed by the existing persistent ConfigManager."""

from PySide6.QtCore import Qt, QSignalBlocker, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ui.assets.icons import phosphor_icon
from ui.theme.tokens import COLORS
from ui.widgets.animated import AnimatedButton, StatusIndicator
from utils.sound_manager import SoundManager
from utils.translations import SUPPORTED_LANGUAGES, tr


SETTING_CATEGORIES = (
    ("Aparência", "paint-brush", "Fontes e espaçamento da interface."),
    ("Interface", "monitor", "Dimensões da janela e opções visuais."),
    ("Notificações", "bell", "Mensagens exibidas durante as operações."),
    ("Efeitos sonoros", "speaker-high", "Áudio local, volume e pré-visualização."),
    ("Comportamento", "sliders-horizontal", "Privacidade, bloqueio e ações padrão."),
)


class SettingsPage(QWidget):
    """Apply preferences immediately while keeping legacy keys and values intact."""

    def __init__(
        self,
        config_manager,
        theme_manager,
        application,
        main_window,
        sound_manager,
        notify_error=None,
        parent=None,
    ):
        super().__init__(parent)
        self.config_manager = config_manager
        self.theme_manager = theme_manager
        self.application = application
        self.main_window = main_window
        self.sound_manager = sound_manager
        self.notify_error = notify_error
        self._volume_timer = QTimer(self)
        self._volume_timer.setSingleShot(True)
        self._volume_timer.setInterval(250)
        self._volume_timer.timeout.connect(self._save_volume)
        self._build_ui()

    def _build_ui(self):
        self.setObjectName("settingsPage")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(12)

        heading_row = QHBoxLayout()
        heading = QLabel("Configurações")
        heading.setObjectName("pageTitle")
        heading_row.addWidget(heading)
        heading_row.addStretch(1)
        local_status = StatusIndicator("Preferências locais", True)
        local_status.setToolTip(
            "As alterações são armazenadas neste dispositivo; não há sincronização em nuvem."
        )
        heading_row.addWidget(local_status)
        layout.addLayout(heading_row)

        introduction = QLabel(
            "Personalize a experiência do FortiCore Sentinel. As alterações são aplicadas "
            "imediatamente e salvas neste dispositivo."
        )
        introduction.setObjectName("mutedText")
        introduction.setWordWrap(True)
        layout.addWidget(introduction)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.category_panel = QFrame()
        self.category_panel.setObjectName("categoryPanel")
        self.category_panel.setFixedWidth(190)
        category_layout = QVBoxLayout(self.category_panel)
        category_layout.setContentsMargins(10, 12, 10, 10)
        category_layout.setSpacing(8)
        category_heading = QLabel("PREFERÊNCIAS")
        category_heading.setObjectName("fieldLabel")
        category_layout.addWidget(category_heading)

        self.category_list = QListWidget()
        self.category_list.setObjectName("settingsCategoryList")
        self.category_list.setAccessibleName("Categorias de configurações")
        self.category_list.setSpacing(3)
        category_layout.addWidget(self.category_list, 1)

        local_note = QFrame()
        local_note.setObjectName("heroCard")
        note_layout = QVBoxLayout(local_note)
        note_layout.setContentsMargins(10, 9, 10, 9)
        note_title = QLabel("Somente neste dispositivo")
        note_title.setObjectName("sectionTitle")
        note_detail = QLabel(
            "Suas preferências permanecem locais. O aplicativo não sincroniza "
            "configurações com a nuvem."
        )
        note_detail.setObjectName("mutedText")
        note_detail.setWordWrap(True)
        note_layout.addWidget(note_title)
        note_layout.addWidget(note_detail)
        category_layout.addWidget(local_note)
        body.addWidget(self.category_panel)

        self.categories = QStackedWidget()
        self.categories.setObjectName("settingsCategoryStack")
        self.category_list.currentRowChanged.connect(self.categories.setCurrentIndex)
        body.addWidget(self.categories, 1)
        layout.addLayout(body, 1)

        self._build_appearance_tab()
        self._build_interface_tab()
        self._build_notifications_tab()
        self._build_sound_tab()
        self._build_behavior_tab()
        self.category_list.setCurrentRow(0)

    def _new_category(self, category_index):
        name, icon_name, description = SETTING_CATEGORIES[category_index]
        item = QListWidgetItem(
            phosphor_icon(icon_name, COLORS["primary"]),
            name,
        )
        item.setData(Qt.ItemDataRole.UserRole, category_index)
        item.setToolTip(description)
        self.category_list.addItem(item)

        scroll = QScrollArea()
        scroll.setObjectName("settingsCategoryScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("settingsCategoryViewport")

        content = QWidget()
        content.setObjectName("settingsCategoryContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        card = QFrame()
        card.setObjectName("panelCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        title = QLabel(name)
        title.setObjectName("sectionTitle")
        description_label = QLabel(description)
        description_label.setObjectName("mutedText")
        description_label.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(description_label)

        content_layout.addWidget(card)
        local_changes = QFrame()
        local_changes.setObjectName("heroCard")
        changes_layout = QVBoxLayout(local_changes)
        changes_layout.setContentsMargins(12, 10, 12, 10)
        changes_title = QLabel("Aplicação imediata")
        changes_title.setObjectName("sectionTitle")
        changes_detail = QLabel(
            "As preferências são aplicadas ao alterar os controles e permanecem "
            "salvas localmente neste dispositivo."
        )
        changes_detail.setObjectName("mutedText")
        changes_detail.setWordWrap(True)
        changes_layout.addWidget(changes_title)
        changes_layout.addWidget(changes_detail)
        content_layout.addWidget(local_changes)
        content_layout.addStretch(1)
        scroll.setWidget(content)
        self.categories.addWidget(scroll)
        return layout

    def _combo(self, values, current):
        combo = QComboBox()
        for label, value in values:
            combo.addItem(label, value)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        return combo

    def _build_appearance_tab(self):
        layout = self._new_category(0)
        form = QFormLayout()
        self.language_combo = self._combo(
            [(label, code) for code, label in SUPPORTED_LANGUAGES],
            self.config_manager.get("language", "pt-BR"),
        )
        self.language_combo.currentIndexChanged.connect(
            lambda _index: self._change_language(
                self.language_combo.currentData()
            )
        )
        form.addRow(tr(self.config_manager, "language", "Idioma") + ":", self.language_combo)
        identity = QLabel("FortiCore Sentinel · modo escuro")
        identity.setObjectName("sectionTitle")
        form.addRow("Identidade visual:", identity)
        self.font_combo = self._combo(
            [("Normal", "normal"), ("Grande", "large")],
            self.config_manager.get("font_size", "normal"),
        )
        self.font_combo.currentIndexChanged.connect(
            lambda _index: self._persist(
                "font_size",
                self.font_combo.currentData(),
                self.font_combo,
                self._apply_theme,
            )
        )
        form.addRow("Tamanho do texto:", self.font_combo)
        self.density_combo = self._combo(
            [
                ("Compacta", "compact"),
                ("Normal", "normal"),
                ("Confortável", "comfortable"),
            ],
            self.config_manager.get("ui_density", "normal"),
        )
        self.density_combo.currentIndexChanged.connect(
            lambda _index: self._persist(
                "ui_density",
                self.density_combo.currentData(),
                self.density_combo,
                self._apply_theme,
            )
        )
        form.addRow("Densidade e espaçamento:", self.density_combo)
        layout.addLayout(form)
        layout.addWidget(
            QLabel(
                "A interface usa a paleta FortiCore, com fontes Geist e JetBrains Mono "
                "e alternativas do sistema quando necessário."
            )
        )
        layout.addStretch(1)

    def _build_interface_tab(self):
        layout = self._new_category(1)
        form = QFormLayout()
        self.width_spin = QSpinBox()
        self.width_spin.setRange(760, 2400)
        self.width_spin.setValue(self.config_manager.get("qt_window_width", 1320))
        self.width_spin.valueChanged.connect(
            lambda value: self._persist(
                "qt_window_width",
                value,
                self.width_spin,
                lambda: self.main_window.resize(
                    value, self.main_window.height()
                ),
            )
        )
        form.addRow("Largura inicial (px):", self.width_spin)
        self.height_spin = QSpinBox()
        self.height_spin.setRange(520, 1600)
        self.height_spin.setValue(self.config_manager.get("qt_window_height", 820))
        self.height_spin.valueChanged.connect(
            lambda value: self._persist(
                "qt_window_height",
                value,
                self.height_spin,
                lambda: self.main_window.resize(
                    self.main_window.width(), value
                ),
            )
        )
        form.addRow("Altura inicial (px):", self.height_spin)
        layout.addLayout(form)
        self.status_bar_check = self._checkbox(
            "Exibir barra de status",
            "show_status_bar",
            True,
            self.main_window.apply_runtime_preferences,
        )
        self.mask_passwords_check = self._checkbox(
            "Ocultar senhas por padrão",
            "mask_passwords_by_default",
            True,
            self.main_window.apply_runtime_preferences,
        )
        layout.addWidget(self.status_bar_check)
        layout.addWidget(self.mask_passwords_check)

        self.interactive_tutorials_check = self._checkbox(
            "Exibir tutoriais interativos ao abrir as páginas",
            "interactive_tutorials_enabled",
            True,
        )
        layout.addWidget(self.interactive_tutorials_check)

        tutorials_row = QHBoxLayout()
        self.reset_tutorials_button = AnimatedButton("Reiniciar tutoriais interativos")
        self.reset_tutorials_button.setIcon(
            phosphor_icon("arrows-clockwise", COLORS["muted"])
        )
        self.reset_tutorials_button.clicked.connect(self._reset_tutorials)
        tutorials_row.addWidget(self.reset_tutorials_button)
        self.launch_vault_tutorial_button = AnimatedButton("Iniciar tutorial do Cofre")
        self.launch_vault_tutorial_button.setIcon(
            phosphor_icon("play", COLORS["primary"])
        )
        self.launch_vault_tutorial_button.clicked.connect(self._start_vault_tutorial)
        tutorials_row.addWidget(self.launch_vault_tutorial_button)
        tutorials_row.addStretch(1)
        layout.addLayout(tutorials_row)

        layout.addStretch(1)

    def _build_notifications_tab(self):
        layout = self._new_category(2)
        self.notify_actions_check = self._checkbox(
            "Exibir confirmações e notificações de operações",
            "notify_actions",
            True,
        )
        layout.addWidget(self.notify_actions_check)
        layout.addWidget(
            QLabel(
                "Mensagens de ação usam textos genéricos e não incluem senhas "
                "nem conteúdo de entradas. Avisos e erros importantes continuam visíveis."
            )
        )
        layout.addStretch(1)

    def _build_sound_tab(self):
        layout = self._new_category(3)
        self.sound_enabled_check = self._checkbox(
            "Ativar efeitos sonoros",
            "sound_effects_enabled",
            True,
            self._apply_sound_enabled,
        )
        layout.addWidget(self.sound_enabled_check)
        volume_row = QHBoxLayout()
        volume_row.addWidget(QLabel("Volume:"))
        self.volume_slider = QSlider()
        self.volume_slider.setOrientation(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(self.config_manager.get("sound_volume", 50))
        self.volume_value = QLabel(f"{self.volume_slider.value()}%")
        self.volume_slider.valueChanged.connect(self._volume_changed)
        volume_row.addWidget(self.volume_slider, 1)
        volume_row.addWidget(self.volume_value)
        layout.addLayout(volume_row)

        self.sound_event_combo = QComboBox()
        for event, label in SoundManager.EVENT_LABELS.items():
            self.sound_event_combo.addItem(label, event)
        layout.addWidget(self.sound_event_combo)
        preview_row = QHBoxLayout()
        self.preview_button = AnimatedButton("Reproduzir prévia")
        self.preview_button.setIcon(
            phosphor_icon("play", COLORS["primary"])
        )
        self.preview_button.clicked.connect(self._preview_sound)
        preview_row.addWidget(self.preview_button)
        self.sound_status = QLabel()
        preview_row.addWidget(self.sound_status, 1)
        layout.addLayout(preview_row)
        self.sound_availability = QLabel()
        self.sound_availability.setWordWrap(True)
        layout.addWidget(self.sound_availability)
        layout.addWidget(
            QLabel(
                "São usados WAVs locais compatíveis em assets/sounds/windows7/ "
                "ou os arquivos existentes em %WINDIR%\\Media. Nenhum áudio proprietário "
                "é distribuído pelo aplicativo."
            )
        )
        self._refresh_sound_availability()
        layout.addStretch(1)

    def _build_behavior_tab(self):
        layout = self._new_category(4)
        self.confirm_exit_check = self._checkbox(
            "Confirmar antes de fechar o aplicativo",
            "confirm_on_exit",
            True,
        )
        self.start_minimized_check = self._checkbox(
            "Iniciar minimizado",
            "start_minimized",
            False,
        )
        self.auto_backup_check = self._checkbox(
            "Criar backups automáticos ao salvar o cofre",
            "auto_backup",
            True,
        )
        self.lock_on_minimize_check = self._checkbox(
            "Bloquear o cofre ao minimizar",
            "lock_on_minimize",
            False,
            self.main_window.apply_runtime_preferences,
        )
        layout.addWidget(self.confirm_exit_check)
        layout.addWidget(self.start_minimized_check)
        layout.addWidget(self.auto_backup_check)
        layout.addWidget(self.lock_on_minimize_check)

        form = QFormLayout()
        self.auto_lock_combo = self._combo(
            [
                ("Desativado", 0),
                ("5 minutos", 5),
                ("15 minutos", 15),
                ("30 minutos", 30),
            ],
            self.config_manager.get("auto_lock_minutes", 15),
        )
        self.auto_lock_combo.currentIndexChanged.connect(
            lambda _index: self._persist(
                "auto_lock_minutes",
                self.auto_lock_combo.currentData(),
                self.auto_lock_combo,
                self.main_window.apply_runtime_preferences,
            )
        )
        form.addRow("Bloqueio por inatividade:", self.auto_lock_combo)
        self.clipboard_combo = self._combo(
            [
                ("Desativado", 0),
                ("15 segundos", 15),
                ("30 segundos", 30),
                ("60 segundos", 60),
            ],
            self.config_manager.get("auto_clear_clipboard_seconds", 30),
        )
        self.clipboard_combo.currentIndexChanged.connect(
            lambda _index: self._persist(
                "auto_clear_clipboard_seconds",
                self.clipboard_combo.currentData(),
                self.clipboard_combo,
            )
        )
        form.addRow("Limpar área de transferência:", self.clipboard_combo)
        layout.addLayout(form)
        self.clear_search_check = self._checkbox(
            "Limpar a pesquisa do cofre ao sair da página",
            "clear_search_on_close",
            True,
        )
        layout.addWidget(self.clear_search_check)
        layout.addStretch(1)

    def _checkbox(self, label, key, default, apply=None):
        checkbox = QCheckBox(label)
        checkbox.setChecked(self.config_manager.get(key, default))
        checkbox.toggled.connect(
            lambda value: self._persist(key, value, checkbox, apply)
        )
        return checkbox

    def _change_language(self, language):
        if not self._persist("language", language, self.language_combo):
            return
        if hasattr(self.main_window, "apply_language"):
            self.main_window.apply_language()

    def refresh_language(self):
        category_keys = ("appearance", "interface", "notifications", "sound_effects", "behavior")
        for index, key in enumerate(category_keys):
            item = self.category_list.item(index)
            if item is not None:
                item.setText(tr(self.config_manager, key, item.text()))

    def _apply_theme(self):
        self.theme_manager.apply(
            self.application,
            self.theme_manager.current_style(),
            persist=False,
        )

    def _persist(self, key, value, control=None, apply=None):
        old_value = self.config_manager.get(key)
        try:
            self.config_manager.set(key, value)
            if apply is not None:
                apply()
        except (OSError, ValueError, RuntimeError) as error:
            rollback_error = None
            if self.config_manager.get(key) != old_value:
                try:
                    self.config_manager.set(key, old_value)
                except (OSError, ValueError) as failure:
                    rollback_error = failure
            if key in {"qt_visual_style", "font_size", "ui_density"}:
                try:
                    self._apply_theme()
                except (OSError, ValueError, RuntimeError) as failure:
                    rollback_error = rollback_error or failure
            if control is not None:
                self._restore_control(control, old_value)
            detail = f"{error}"
            if rollback_error is not None:
                detail += f"\nTambém falhou a restauração do valor anterior: {rollback_error}"
            self._show_error("Falha ao salvar preferência", detail)
            return False
        return True

    def _show_error(self, title, message):
        if self.notify_error is not None:
            self.notify_error("error", title, message)
        else:
            QMessageBox.critical(self, title, message)

    @staticmethod
    def _restore_control(control, value):
        blocker = QSignalBlocker(control)
        if isinstance(control, QComboBox):
            control.setCurrentIndex(control.findData(value))
        elif isinstance(control, QCheckBox):
            control.setChecked(value)
        elif isinstance(control, (QSpinBox, QSlider)):
            control.setValue(value)
        del blocker

    def _volume_changed(self, value):
        self.volume_value.setText(f"{value}%")
        self.sound_manager.set_volume(value)
        self._volume_timer.start()

    def _apply_sound_enabled(self):
        if not self.config_manager.get("sound_effects_enabled", True):
            self.sound_manager.stop_all()

    def _save_volume(self):
        if not self._persist(
            "sound_volume", self.volume_slider.value(), self.volume_slider
        ):
            self.sound_manager.set_volume(
                self.config_manager.get("sound_volume", 50)
            )

    def flush_pending_settings(self):
        if self._volume_timer.isActive():
            self._volume_timer.stop()
            self._save_volume()

    def _refresh_sound_availability(self):
        try:
            available = self.sound_manager.availability()
            count = sum(path is not None for path in available.values())
            missing = [
                SoundManager.EVENT_LABELS[event]
                for event, path in available.items()
                if path is None
            ]
        except (OSError, RuntimeError, ValueError) as error:
            self.sound_availability.setText(f"Não foi possível verificar os WAVs: {error}")
            return
        text = f"WAVs disponíveis: {count}/{len(available)}."
        if missing:
            text += " Ausentes: " + ", ".join(missing) + "."
        self.sound_availability.setText(text)

    def _preview_sound(self):
        self.flush_pending_settings()
        event = self.sound_event_combo.currentData()
        if not self.config_manager.get("sound_effects_enabled", True):
            self.sound_status.setText("Ative os efeitos sonoros para ouvir a prévia.")
            return
        if self.config_manager.get("sound_volume", 50) == 0:
            self.sound_status.setText("Aumente o volume acima de 0% para ouvir a prévia.")
            return
        if self.sound_manager.play(event):
            self.sound_status.setText("Solicitação de reprodução enviada.")
        else:
            self.sound_status.setText(
                self.sound_manager.last_error or "Som indisponível."
            )

    def _reset_tutorials(self):
        from ui.qt.tutorial_manager import TutorialManager

        TutorialManager.get_instance(self.config_manager).reset_all()
        if hasattr(self.main_window, "notify_action"):
            self.main_window.notify_action(
                "Tutoriais reiniciados. Eles serão apresentados na próxima visita a cada página."
            )
        else:
            QMessageBox.information(
                self,
                "Tutoriais Reiniciados",
                "Todos os tutoriais interativos foram reiniciados.\n"
                "Eles serão apresentados na primeira visita a cada página.",
            )

    def _start_vault_tutorial(self):
        from ui.qt.tutorial_manager import TutorialManager

        TutorialManager.get_instance(self.config_manager).reset_page("vault")
        if hasattr(self.main_window, "start_vault_tutorial"):
            self.main_window.start_vault_tutorial()
        elif hasattr(self.main_window, "show_page"):
            self.main_window.show_page(0)


