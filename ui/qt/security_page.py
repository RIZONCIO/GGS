"""Qt security status and explicit HIBP k-anonymity email checks."""

import logging
from datetime import timezone
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QUrl, Signal, Slot, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.assets.icons import phosphor_icon
from ui.theme.tokens import COLORS
from ui.widgets.animated import AnimatedButton
from utils.hibp_client import (
    HIBP_API_KEY_PATTERN,
    CredentialStoreUnavailable,
    HibpBreachResult,
    HibpClient,
    HibpCredentialStore,
    HibpError,
    HibpSubscription,
)
from utils.xposedornot_client import (
    XonBreachResult,
    XonError,
    XposedOrNotClient,
)
from core.environment_inspector.coordinator import EnvironmentInspector
from core.environment_inspector.report_manager import EnvironmentReportManager, ReportStorageError

HIBP_API_KEY_URL = "https://haveibeenpwned.com/API/Key"
HIBP_API_DOCUMENTATION_URL = "https://haveibeenpwned.com/API/v3"
HIBP_SUBSCRIPTION_URL = "https://haveibeenpwned.com/Subscription"
_LOGGER = logging.getLogger(__name__)
HIBP_PRIVACY_NOTICE = (
    "A consulta envia somente os primeiros 6 caracteres do SHA-1 do e-mail "
    "normalizado, a chave HIBP e metadados de conexão (como endereço IP e User-Agent). "
    "O endereço completo, senhas, hashes de senhas e o arquivo KeePass não são enviados."
)


class _WorkerSignals(QObject):
    completed = Signal(str, object, object)


class _HibpWorker(QRunnable):
    def __init__(self, operation: str, action: Callable):
        super().__init__()
        self.operation = operation
        self.action = action
        self.signals = _WorkerSignals()

    @Slot()
    def run(self):
        try:
            result = self.action()
        except (HibpError, XonError, CredentialStoreUnavailable) as error:
            self.signals.completed.emit(self.operation, None, error)
        except Exception as error:
            _LOGGER.error(
                "Unexpected HIBP operation failure (type=%s)",
                type(error).__name__,
            )
            self.signals.completed.emit(
                self.operation,
                None,
                HibpError(
                    "unexpected",
                    "A operação HIBP falhou inesperadamente; nenhum dado foi registrado.",
                ),
            )
        else:
            self.signals.completed.emit(self.operation, result, None)


class _InspectorSignals(QObject):
    progress = Signal(str, int, str)
    completed = Signal(object)
    failed = Signal(str)


class _InspectorWorker(QRunnable):
    def __init__(self, inspector):
        super().__init__()
        self.inspector = inspector
        self.signals = _InspectorSignals()

    @Slot()
    def run(self):
        try:
            report = self.inspector.run(
                lambda name, percent, message: self.signals.progress.emit(
                    name, percent, message
                )
            )
        except Exception as error:
            self.signals.failed.emit(type(error).__name__)
        else:
            self.signals.completed.emit(report)


class SecurityPage(QWidget):
    def __init__(
        self,
        manager,
        authentication,
        lock_callback,
        parent=None,
        hibp_client=None,
        credential_store=None,
    ):
        super().__init__(parent)
        self.manager = manager
        self.authentication = authentication
        self.lock_callback = lock_callback
        self.hibp_client = hibp_client or XposedOrNotClient()
        self.credential_store = credential_store
        self._credential_store_error = None
        if self.credential_store is None:
            try:
                self.credential_store = HibpCredentialStore()
            except CredentialStoreUnavailable as error:
                self._credential_store_error = str(error)
        self._subscription_verified = False
        self._candidate_key = None
        self._active_worker = None
        self._thread_pool = QThreadPool.globalInstance()
        self._inspector = None
        self._inspector_worker = None
        self._inspector_report = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.content_scroll = QScrollArea()
        self.content_scroll.setObjectName("securityPageScroll")
        self.content_scroll.setWidgetResizable(True)
        self.content_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.content_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.content_scroll.viewport().setObjectName("securityPageViewport")
        content = QWidget()
        content.setObjectName("securityPageContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 20, 24, 20)
        content_layout.setSpacing(12)
        self.content_scroll.setWidget(content)
        layout.addWidget(self.content_scroll, 1)

        heading = QLabel("Segurança")
        heading.setObjectName("pageTitle")
        content_layout.addWidget(heading)

        status_group = QGroupBox("Estado local de segurança")
        status_layout = QVBoxLayout(status_group)
        form = QFormLayout()
        self.session = QLabel()
        self.integrity = QLabel()
        self.password_hash = QLabel()
        self.totp = QLabel()
        self.kdf = QLabel()
        form.addRow("Sessão:", self.session)
        form.addRow("Integridade HMAC:", self.integrity)
        form.addRow("Hash da senha:", self.password_hash)
        form.addRow("Autenticação TOTP:", self.totp)
        form.addRow("KDF do KDBX:", self.kdf)
        status_layout.addLayout(form)
        actions = QHBoxLayout()
        refresh = AnimatedButton("Atualizar estado")
        refresh.setIcon(phosphor_icon("arrows-clockwise", COLORS["muted"]))
        refresh.clicked.connect(self.refresh)
        lock = AnimatedButton("Bloquear cofre e encerrar sessão")
        lock.setIcon(phosphor_icon("lock-key", COLORS["muted"]))
        lock.clicked.connect(self.lock_callback)
        actions.addWidget(refresh)
        actions.addWidget(lock)
        actions.addStretch(1)
        status_layout.addLayout(actions)
        content_layout.addWidget(status_group)

        self._build_environment_inspector_panel(content_layout)
        self._build_hibp_panel(content_layout)
        content_layout.addStretch(1)
        self.refresh()
        self._refresh_hibp_local_state()

    def _build_environment_inspector_panel(self, parent_layout):
        group = QGroupBox("Environment Inspector")
        layout = QVBoxLayout(group)
        explanation = QLabel(
            "Auditoria somente leitura do ambiente Windows. "
            "Nenhuma configuração será alterada e nenhuma ação corretiva será aplicada."
        )
        explanation.setWordWrap(True)
        explanation.setObjectName("mutedText")
        layout.addWidget(explanation)

        self.inspector_status = QLabel("Ambiente não verificado")
        layout.addWidget(self.inspector_status)
        self.inspector_progress = QProgressBar()
        self.inspector_progress.setRange(0, 100)
        self.inspector_progress.setValue(0)
        layout.addWidget(self.inspector_progress)
        self.inspector_current = QLabel("")
        layout.addWidget(self.inspector_current)

        actions = QHBoxLayout()
        self.inspector_start = AnimatedButton("Executar análise do ambiente")
        self.inspector_start.clicked.connect(self.start_environment_inspection)
        actions.addWidget(self.inspector_start)
        self.inspector_cancel = AnimatedButton("Cancelar")
        self.inspector_cancel.clicked.connect(self.cancel_environment_inspection)
        self.inspector_cancel.setEnabled(False)
        actions.addWidget(self.inspector_cancel)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.inspector_result = QTextEdit()
        self.inspector_result.setReadOnly(True)
        self.inspector_result.setMinimumHeight(150)
        self.inspector_result.setPlaceholderText(
            "Nenhuma análise foi solicitada."
        )
        layout.addWidget(self.inspector_result)
        parent_layout.addWidget(group)

    def start_environment_inspection(self):
        if self._inspector_worker is not None:
            return
        root = getattr(self.manager, "pasta_cofre", None)
        from utils.caminhos import get_pasta_cofre
        if not root:
            root = get_pasta_cofre()
        inspector_root = str(__import__("pathlib").Path(root).parent)
        self._inspector = EnvironmentInspector(
            root=inspector_root,
            forticore_version="1.0 Beta",
        )
        self._inspector_report = None
        self._inspector_worker = _InspectorWorker(self._inspector)
        self._inspector_worker.signals.progress.connect(self._update_inspector_progress)
        self._inspector_worker.signals.completed.connect(self._finish_environment_inspection)
        self._inspector_worker.signals.failed.connect(self._fail_environment_inspection)
        self.inspector_status.setText("Análise em execução")
        self.inspector_start.setEnabled(False)
        self.inspector_cancel.setEnabled(True)
        self.inspector_progress.setValue(0)
        self._thread_pool.start(self._inspector_worker)

    def cancel_environment_inspection(self):
        if self._inspector is not None:
            self._inspector.cancel()
        self.inspector_status.setText("Cancelamento solicitado")
        self.inspector_cancel.setEnabled(False)

    def _update_inspector_progress(self, name, percent, message):
        self.inspector_progress.setValue(percent)
        self.inspector_current.setText(f"{name}: {message}")

    def _finish_environment_inspection(self, report):
        self._inspector_report = report
        self._inspector_worker = None
        self.inspector_start.setEnabled(True)
        self.inspector_cancel.setEnabled(False)
        self.inspector_progress.setValue(100)
        self.inspector_status.setText(f"Resultado geral: {report.overall_risk.value}")
        lines = [
            f"Data: {report.generated_at}",
            f"Windows: {report.windows_version}",
            f"FortiCore: {report.forticore_version}",
            f"Resultado geral: {report.overall_risk.value}",
            "",
        ]
        for item in report.module_results:
            lines.append(f"[{item.risk.value}] {item.title}")
            lines.append(item.justification)
            if item.limitations:
                lines.append("Limitações: " + " ".join(item.limitations))
            if item.guidance:
                lines.append("Orientação: " + " ".join(item.guidance))
            lines.append("")
        self.inspector_result.setPlainText("\n".join(lines))
        answer = QMessageBox.question(
            self,
            "Salvar relatório",
            "Deseja salvar este relatório localmente no FortiCore?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                vault_directory = getattr(self.manager, "pasta_cofre", None)
                if not vault_directory:
                    from utils.caminhos import get_pasta_cofre
                    vault_directory = get_pasta_cofre()
                path = EnvironmentReportManager(vault_directory).save(report)
                QMessageBox.information(
                    self,
                    "Relatório salvo",
                    f"O relatório foi salvo localmente em:\n{path}",
                )
            except ReportStorageError as error:
                QMessageBox.warning(self, "Falha ao salvar relatório", str(error))

    def _fail_environment_inspection(self, error_name):
        self._inspector_worker = None
        self.inspector_start.setEnabled(True)
        self.inspector_cancel.setEnabled(False)
        self.inspector_status.setText("Análise inconclusiva")
        self.inspector_result.setPlainText(
            "A análise terminou com uma falha controlada "
            f"({error_name}). Nenhuma configuração foi alterada."
        )

    def _build_hibp_panel(self, parent_layout):
        self.hibp_group = QGroupBox("Verificação de exposição de e-mails")
        layout = QVBoxLayout(self.hibp_group)
        explanation = QLabel(
            "Consulta individual, sob demanda, à API pública do XposedOrNot. "
            "Não é necessária chave de API. O endereço completo é enviado ao "
            "fornecedor somente após a confirmação explícita deste usuário."
        )
        explanation.setObjectName("mutedText")
        explanation.setWordWrap(True)
        layout.addWidget(explanation)

        email_form = QFormLayout()
        self.hibp_email_entry = QLineEdit()
        self.hibp_email_entry.setPlaceholderText("informe um único e-mail para consultar")
        self.hibp_email_entry.setAccessibleName("E-mail a consultar no XposedOrNot")
        email_form.addRow("Endereço de e-mail:", self.hibp_email_entry)
        layout.addLayout(email_form)

        self.check_email_button = AnimatedButton("Verificar exposição")
        self.check_email_button.setObjectName("primaryButton")
        self.check_email_button.setIcon(
            phosphor_icon("magnifying-glass", COLORS["white"])
        )
        self.check_email_button.clicked.connect(self._confirm_email_check)
        layout.addWidget(self.check_email_button)

        privacy = QLabel(
            "Privacidade: o endereço normalizado é enviado por HTTPS ao "
            "XposedOrNot. O FortiCore não envia senhas, não consulta automaticamente "
            "e-mails armazenados e não mantém histórico desta consulta."
        )
        privacy.setObjectName("mutedText")
        privacy.setWordWrap(True)
        layout.addWidget(privacy)
        limitation = QLabel(
            "Somente resultados públicos retornados pelo fornecedor são exibidos. "
            "A ausência de resultados não prova que nunca houve exposição; "
            "dados podem estar ausentes ou desatualizados."
        )
        limitation.setObjectName("mutedText")
        limitation.setWordWrap(True)
        layout.addWidget(limitation)

        self.hibp_result = QLabel(
            "Nenhuma consulta realizada. Confirme antes de enviar o endereço."
        )
        self.hibp_result.setObjectName("sectionTitle")
        self.hibp_result.setWordWrap(True)
        self.hibp_result.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.hibp_result)
        self.hibp_timestamp = QLabel("")
        self.hibp_timestamp.setObjectName("mutedText")
        layout.addWidget(self.hibp_timestamp)

        source = QPushButton("Fonte: XposedOrNot · documentação oficial")
        source.setIcon(phosphor_icon("arrow-square-out", COLORS["muted"]))
        source.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl("https://xposedornot.com/api_doc")
            )
        )
        layout.addWidget(source)
        manual_link = QPushButton("Consulta manual no Have I Been Pwned")
        manual_link.setIcon(phosphor_icon("arrow-square-out", COLORS["muted"]))
        manual_link.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://haveibeenpwned.com/"))
        )
        layout.addWidget(manual_link)
        parent_layout.addWidget(self.hibp_group)

    def _refresh_hibp_local_state(self):
        self._subscription_verified = False
        self.hibp_email_entry.setEnabled(True)
        self.check_email_button.setEnabled(True)
        self.hibp_result.setText(
            "Nenhuma consulta realizada. Confirme antes de enviar o endereço."
        )

    def _confirm_email_check(self):
        if self._active_worker is not None:
            return
        try:
            email = self.hibp_client.validate_email(self.hibp_email_entry.text())
        except (HibpError, XonError) as error:
            self.hibp_result.setText(str(error))
            return
        answer = QMessageBox.question(
            self,
            "Confirmar consulta de exposição",
            "O XposedOrNot receberá o endereço completo por HTTPS e poderá observar "
            "o endereço IP e metadados de conexão. O FortiCore não envia senhas, "
            "não consulta automaticamente outros e-mails e não salva esta consulta. "
            "Deseja consultar este endereço?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.hibp_result.setText("Consulta cancelada; nenhum e-mail foi enviado.")
            return
        self.hibp_email_entry.clear()
        self.hibp_timestamp.clear()
        self.hibp_result.setText("Consultando o XposedOrNot por HTTPS…")
        self._start_worker(
            "email",
            lambda: self.hibp_client.check_email(email),
        )

    def _start_worker(self, operation: str, action: Callable):
        worker = _HibpWorker(operation, action)
        worker.signals.completed.connect(self._on_hibp_complete)
        self._active_worker = worker
        self.check_email_button.setEnabled(False)
        self._thread_pool.start(worker)

    @Slot(str, object, object)
    def _on_hibp_complete(self, operation, result, error):
        self._active_worker = None
        if error is not None:
            self._candidate_key = None
            self._show_hibp_error(error, operation)
            return
        if operation == "email" and isinstance(result, (HibpBreachResult, XonBreachResult)):
            self._show_hibp_result(result)
            self.check_email_button.setEnabled(True)
            return
        self.check_email_button.setEnabled(True)
        self.hibp_result.setText("O serviço retornou um tipo de resultado inesperado.")

    def _show_hibp_error(self, error, operation):
        self.check_email_button.setEnabled(operation == "email")
        if isinstance(error, CredentialStoreUnavailable):
            self.hibp_result.setText(f"Armazenamento seguro indisponível: {error}")
        elif isinstance(error, (HibpError, XonError)):
            self.hibp_result.setText(str(error))
        else:
            self.hibp_result.setText(
                "Não foi possível concluir a operação com o XposedOrNot."
            )

    def _show_hibp_result(self, result):
        if result.breach_names:
            names = "\n".join(f"• {name}" for name in result.breach_names)
            self.hibp_result.setText(
                f"Resultado XposedOrNot: correspondência em {len(result.breach_names)} "
                f"registro(s) público(s).\n{names}"
            )
        else:
            self.hibp_result.setText(
                "Resultado XposedOrNot: nenhum vazamento conhecido foi encontrado "
                "para este endereço."
            )
        checked_at = result.checked_at.astimezone(timezone.utc)
        self.hibp_timestamp.setText(
            "Fonte: XposedOrNot · consultado em "
            f"{checked_at.strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )

    def _remove_hibp_key(self):
        self.hibp_result.setText(
            "Esta integração não utiliza chave de API HIBP; "
            "nenhum dado foi armazenado."
        )

    def refresh(self):
        unlocked = not self.manager.is_database_locked()
        self.session.setText(
            "Ativa" if self.authentication.session_active and unlocked else "Encerrada"
        )
        if not self.manager.database_exists():
            self.integrity.setText("Ainda não há cofre para verificar")
        else:
            self.integrity.setText(
                "Verificada" if self.manager._verify_database_integrity() else "Falha"
            )
        hash_status = self.authentication.password_hash_status()
        self.password_hash.setText(
            {
                "argon2id": "Argon2id configurado",
                "legacy_sha256": "SHA-256 legado; será migrado ao autenticar",
                "missing": "Não configurado",
                "unreadable": "Arquivo inacessível",
                "invalid": "Formato inválido",
            }.get(hash_status, "Estado desconhecido")
        )
        totp_status = self.authentication.totp_status()
        self.totp.setText(
            {
                "configured": "Configurado",
                "missing": "Não configurado",
                "invalid": "Chave inválida",
            }.get(totp_status, "Estado desconhecido")
        )
        if not unlocked:
            self.kdf.setText("Disponível após desbloquear")
        else:
            try:
                self.kdf.setText(str(self.manager.db.kdf_algorithm))
            except (AttributeError, OSError, ValueError) as error:
                self.kdf.setText(f"Não foi possível consultar: {error}")
