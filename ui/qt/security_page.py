"""Qt security status and explicit HIBP k-anonymity email checks."""

import logging
from datetime import timezone
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QUrl, Signal, Slot, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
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
        except (HibpError, CredentialStoreUnavailable) as error:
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
        self.hibp_client = hibp_client or HibpClient()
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

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        heading = QLabel("Segurança")
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)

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
        layout.addWidget(status_group)

        self._build_hibp_panel(layout)
        layout.addStretch(1)
        self.refresh()
        self._refresh_hibp_local_state()

    def _build_hibp_panel(self, parent_layout):
        self.hibp_group = QGroupBox("Verificação de Exposição de E-mails")
        layout = QVBoxLayout(self.hibp_group)
        explanation = QLabel(
            "Consulta sob demanda à API oficial do Have I Been Pwned. "
            "A consulta privada por k-anonymity exige um plano HIBP que inclua "
            "IncludesKAnon (Pro ou superior). O plano e a chave são verificados "
            "somente após sua solicitação explícita."
        )
        explanation.setObjectName("mutedText")
        explanation.setWordWrap(True)
        layout.addWidget(explanation)

        key_form = QFormLayout()
        self.hibp_key_entry = QLineEdit()
        self.hibp_key_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.hibp_key_entry.setPlaceholderText("Chave HIBP de 32 caracteres hexadecimais")
        self.hibp_key_entry.setAccessibleName("Chave de API HIBP")
        key_form.addRow("Chave de API:", self.hibp_key_entry)
        layout.addLayout(key_form)

        key_actions = QHBoxLayout()
        self.verify_plan_button = AnimatedButton("Validar chave e verificar plano")
        self.verify_plan_button.setIcon(
            phosphor_icon("shield-check", COLORS["primary"])
        )
        self.verify_plan_button.clicked.connect(self._verify_hibp_plan)
        key_actions.addWidget(self.verify_plan_button)
        self.remove_key_button = AnimatedButton("Remover chave salva")
        self.remove_key_button.setIcon(phosphor_icon("trash", COLORS["muted"]))
        self.remove_key_button.clicked.connect(self._remove_hibp_key)
        key_actions.addWidget(self.remove_key_button)
        key_actions.addStretch(1)
        layout.addLayout(key_actions)

        email_form = QFormLayout()
        self.hibp_email_entry = QLineEdit()
        self.hibp_email_entry.setPlaceholderText("informe um único e-mail para consultar")
        self.hibp_email_entry.setAccessibleName("E-mail a consultar no HIBP")
        email_form.addRow("Endereço de e-mail:", self.hibp_email_entry)
        layout.addLayout(email_form)

        self.check_email_button = AnimatedButton("Verificar exposição")
        self.check_email_button.setObjectName("primaryButton")
        self.check_email_button.setIcon(
            phosphor_icon("magnifying-glass", COLORS["white"])
        )
        self.check_email_button.clicked.connect(self._confirm_email_check)
        layout.addWidget(self.check_email_button)

        privacy = QLabel(HIBP_PRIVACY_NOTICE)
        privacy.setObjectName("mutedText")
        privacy.setWordWrap(True)
        layout.addWidget(privacy)
        limitation = QLabel(
            "Somente resultados públicos retornados pelo HIBP são exibidos. "
            "A ausência de resultados não prova que nunca houve exposição; "
            "incidentes sensíveis ou removidos podem não aparecer."
        )
        limitation.setObjectName("mutedText")
        limitation.setWordWrap(True)
        layout.addWidget(limitation)

        self.hibp_result = QLabel(
            "Indisponível até salvar uma chave no cofre seguro do sistema e "
            "verificar que o plano permite k-anonymity."
        )
        self.hibp_result.setObjectName("sectionTitle")
        self.hibp_result.setWordWrap(True)
        self.hibp_result.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.hibp_result)
        self.hibp_timestamp = QLabel("")
        self.hibp_timestamp.setObjectName("mutedText")
        layout.addWidget(self.hibp_timestamp)

        source = QPushButton("Fonte: Have I Been Pwned · documentação oficial")
        source.setIcon(phosphor_icon("arrow-square-out", COLORS["muted"]))
        source.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(HIBP_API_DOCUMENTATION_URL))
        )
        layout.addWidget(source)
        key_link = QPushButton("Obter chave no site oficial do HIBP")
        key_link.setIcon(phosphor_icon("arrow-square-out", COLORS["muted"]))
        key_link.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(HIBP_API_KEY_URL))
        )
        layout.addWidget(key_link)
        plan_link = QPushButton("Consultar planos e requisitos HIBP")
        plan_link.setIcon(phosphor_icon("arrow-square-out", COLORS["muted"]))
        plan_link.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(HIBP_SUBSCRIPTION_URL))
        )
        layout.addWidget(plan_link)
        parent_layout.addWidget(self.hibp_group)

    def _refresh_hibp_local_state(self):
        self._subscription_verified = False
        self.remove_key_button.setEnabled(False)
        self.check_email_button.setEnabled(False)
        if self.credential_store is None or not self.credential_store.available():
            detail = self._credential_store_error or (
                "Nenhum cofre seguro compatível está disponível. "
                "A chave não será salva em texto simples."
            )
            self.hibp_result.setText(f"Integração indisponível: {detail}")
            self.verify_plan_button.setEnabled(False)
            self.hibp_email_entry.setEnabled(False)
            return
        self.verify_plan_button.setEnabled(True)
        self.hibp_email_entry.setEnabled(True)
        try:
            stored_key = self.credential_store.get()
        except CredentialStoreUnavailable as error:
            self.hibp_result.setText(f"Integração indisponível: {error}")
            self.verify_plan_button.setEnabled(False)
            self.hibp_email_entry.setEnabled(False)
            return
        if stored_key:
            self.remove_key_button.setEnabled(True)
            self.hibp_result.setText(
                "Chave salva no cofre seguro do sistema; o plano ainda não foi "
                "verificado nesta sessão. Nenhuma consulta foi executada."
            )
        else:
            self.hibp_result.setText(
                "Indisponível: configure uma chave HIBP e um plano com k-anonymity."
            )

    def _verify_hibp_plan(self):
        if self._active_worker is not None:
            return
        api_key = self.hibp_key_entry.text().strip()
        if not api_key and self.credential_store is not None:
            try:
                api_key = self.credential_store.get() or ""
            except CredentialStoreUnavailable as error:
                self.hibp_result.setText(f"Integração indisponível: {error}")
                return
        if not HIBP_API_KEY_PATTERN.fullmatch(api_key):
            self.hibp_result.setText(
                "Informe uma chave de API HIBP válida de 32 caracteres hexadecimais."
            )
            return
        answer = QMessageBox.question(
            self,
            "Verificar plano HIBP",
            "Será enviada a chave de API e os metadados de conexão, por HTTPS, "
            "ao endpoint /subscription/status do HIBP para confirmar se o plano "
            "inclui k-anonymity. Nenhum e-mail ou senha será enviado nesta etapa. "
            "Deseja continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.hibp_result.setText("Verificação do plano cancelada; nenhuma chamada foi feita.")
            return

        self._candidate_key = api_key
        self.hibp_key_entry.clear()
        self.hibp_result.setText("Verificando o plano HIBP por HTTPS…")
        self._start_worker(
            "subscription",
            lambda: self.hibp_client.verify_subscription(api_key),
        )

    def _confirm_email_check(self):
        if self._active_worker is not None:
            return
        if not self._subscription_verified:
            self.hibp_result.setText(
                "Verifique primeiro se sua assinatura HIBP permite k-anonymity."
            )
            return
        try:
            api_key = self.credential_store.get()
        except CredentialStoreUnavailable as error:
            self.hibp_result.setText(f"Integração indisponível: {error}")
            self._subscription_verified = False
            return
        if not api_key:
            self.hibp_result.setText(
                "Chave HIBP não encontrada no cofre seguro do sistema."
            )
            self._subscription_verified = False
            return
        try:
            email = self.hibp_client.validate_email(self.hibp_email_entry.text())
        except HibpError as error:
            self.hibp_result.setText(str(error))
            return
        answer = QMessageBox.question(
            self,
            "Confirmar consulta de exposição",
            f"{HIBP_PRIVACY_NOTICE}\n\n"
            "O HIBP receberá o prefixo SHA-1 de 6 caracteres e poderá observar "
            "o endereço IP e o User-Agent. O endereço completo não será transmitido. "
            "Esta verificação é única, não inclui outros e-mails do cofre e não é "
            "uma verificação de senhas. Deseja consultar este endereço?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.hibp_result.setText("Consulta cancelada; nenhum e-mail foi enviado.")
            return
        self.hibp_email_entry.clear()
        self.hibp_timestamp.clear()
        self.hibp_result.setText("Consultando apenas o prefixo de hash por HTTPS…")
        self._start_worker(
            "email",
            lambda: self.hibp_client.check_email(email, api_key),
        )

    def _start_worker(self, operation: str, action: Callable):
        worker = _HibpWorker(operation, action)
        worker.signals.completed.connect(self._on_hibp_complete)
        self._active_worker = worker
        self.verify_plan_button.setEnabled(False)
        self.check_email_button.setEnabled(False)
        self._thread_pool.start(worker)

    @Slot(str, object, object)
    def _on_hibp_complete(self, operation, result, error):
        self._active_worker = None
        self.verify_plan_button.setEnabled(
            self.credential_store is not None and self.credential_store.available()
        )
        if error is not None:
            self._candidate_key = None
            if operation == "subscription":
                self._subscription_verified = False
            self._show_hibp_error(error, operation)
            return

        if operation == "subscription" and isinstance(result, HibpSubscription):
            try:
                self.credential_store.save(self._candidate_key)
            except (CredentialStoreUnavailable, HibpError) as store_error:
                self._candidate_key = None
                self._subscription_verified = False
                self.hibp_result.setText(
                    f"Plano verificado, mas a chave não foi armazenada: {store_error}"
                )
                return
            self._candidate_key = None
            self._subscription_verified = True
            self.remove_key_button.setEnabled(True)
            self.check_email_button.setEnabled(True)
            self.hibp_result.setText(
                f"Plano {result.name} ativo; k-anonymity confirmado pelo HIBP. "
                f"Válido até {result.subscribed_until}. A chave está no cofre seguro."
            )
            return

        if operation == "email" and isinstance(result, HibpBreachResult):
            self._show_hibp_result(result)
            self.check_email_button.setEnabled(self._subscription_verified)
            return

        self._subscription_verified = False
        self.hibp_result.setText("O HIBP retornou um tipo de resultado inesperado.")

    def _show_hibp_error(self, error, operation):
        must_reverify = operation == "subscription" or (
            isinstance(error, HibpError)
            and error.code in {"unauthorized", "plan_unavailable", "subscription_expired"}
        )
        if must_reverify:
            self._subscription_verified = False
        self.check_email_button.setEnabled(
            operation == "email" and self._subscription_verified
        )
        if isinstance(error, CredentialStoreUnavailable):
            self.hibp_result.setText(f"Armazenamento seguro indisponível: {error}")
        elif isinstance(error, HibpError):
            self.hibp_result.setText(str(error))
        else:
            self.hibp_result.setText(
                "Não foi possível concluir a operação com o HIBP."
            )

    def _show_hibp_result(self, result: HibpBreachResult):
        if result.breach_names:
            names = "\n".join(f"• {name}" for name in result.breach_names)
            self.hibp_result.setText(
                f"Resultado HIBP: correspondência em {len(result.breach_names)} "
                f"registro(s) público(s).\n{names}"
            )
        else:
            self.hibp_result.setText(
                "Resultado HIBP: nenhuma correspondência pública encontrada para "
                "este prefixo de e-mail."
            )
        checked_at = result.checked_at.astimezone(timezone.utc)
        self.hibp_timestamp.setText(
            "Fonte: Have I Been Pwned · consultado em "
            f"{checked_at.strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )

    def _remove_hibp_key(self):
        if self.credential_store is None:
            return
        answer = QMessageBox.question(
            self,
            "Remover chave HIBP",
            "Remover a chave de API do cofre seguro deste sistema? "
            "Nenhum dado será enviado.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.credential_store.delete()
        except CredentialStoreUnavailable as error:
            self.hibp_result.setText(f"Não foi possível remover a chave: {error}")
            return
        self._subscription_verified = False
        self._candidate_key = None
        self.check_email_button.setEnabled(False)
        self.remove_key_button.setEnabled(False)
        self.hibp_result.setText(
            "Chave removida do cofre seguro. Integração indisponível até nova configuração."
        )
        self.hibp_timestamp.clear()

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
