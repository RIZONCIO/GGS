"""Short, non-blocking startup checks shown before the main window."""

import importlib.util
import hashlib
import hmac
import os
import queue
import threading
import tkinter as tk

import ttkbootstrap as ttkb
from PIL import Image, ImageTk

from ui.theme_manager import center_window


class StartupSplash:
    REQUIRED_MODULES = (
        ("KeePass", "pykeepass"),
        ("2FA / TOTP", "pyotp"),
        ("Argon2", "argon2"),
        ("Cryptography", "cryptography"),
        ("Image preview", "PIL"),
    )

    def __init__(self, root, config_manager, keepass_manager, on_complete):
        self.root = root
        self.config_manager = config_manager
        self.keepass_manager = keepass_manager
        self.on_complete = on_complete
        self.results = queue.Queue()
        self.window = ttkb.Toplevel(root)
        self.window.title("FortiCore Sentinel 1.0 Beta")
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", lambda: None)
        center_window(self.window, 500, 370, parent=root)

        container = ttkb.Frame(self.window, padding=24)
        container.pack(fill="both", expand=True)
        self.logo_image = self._load_logo()
        if self.logo_image:
            ttkb.Label(container, image=self.logo_image).pack(pady=(0, 8))
        ttkb.Label(
            container,
            text="FortiCore Sentinel",
            font=("Segoe UI", 21, "bold"),
            bootstyle="primary",
        ).pack()
        ttkb.Label(
            container,
            text="Sua vida digital, sob sua proteção.",
            font=("Segoe UI", 10),
        ).pack(pady=(2, 14))
        self.progress = ttkb.Progressbar(container, mode="indeterminate", length=420)
        self.progress.pack(fill="x", pady=(0, 10))
        self.status = ttkb.Label(container, text="Verificando componentes…")
        self.status.pack(anchor="w")
        self.details = ttkb.Label(
            container,
            text="As verificações não substituem uma auditoria de segurança.",
            justify="left",
            wraplength=440,
        )
        self.details.pack(anchor="w", fill="x", pady=(8, 0))
        self.progress.start(12)
        self.window.after(100, self._start_checks)

    def _load_logo(self):
        img_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "img"))
        mascot_ico = os.path.join(img_dir, "Mascote-Urso-logo.ico")
        legacy_ico = os.path.join(img_dir, "logo.ico")
        path = mascot_ico if os.path.isfile(mascot_ico) else legacy_ico
        try:
            with Image.open(path) as source:
                image = source.copy()
                image.thumbnail((76, 76))
            return ImageTk.PhotoImage(image)
        except (OSError, tk.TclError):
            return None

    def _start_checks(self):
        threading.Thread(target=self._run_checks, daemon=True).start()
        self.window.after(80, self._poll_results)

    def _run_checks(self):
        results = []
        failures = []
        for label, module_name in self.REQUIRED_MODULES:
            try:
                available = importlib.util.find_spec(module_name) is not None
            except (ImportError, ValueError) as error:
                available = False
                failures.append(f"{label}: erro ao verificar ({error})")
            results.append(f"{label}: {'disponível' if available else 'indisponível'}")
            if not available:
                failures.append(f"Dependência ausente: {label} ({module_name}).")

        hmac_ok = len(hmac.new(b"startup-check", b"", hashlib.sha256).digest()) == 32
        results.append(f"HMAC-SHA256: {'disponível' if hmac_ok else 'indisponível'}")
        if not hmac_ok:
            failures.append("Mecanismo HMAC indisponível.")

        results.append(
            "Configurações: "
            + ("carregadas" if self.config_manager.get("theme") else "valor padrão ativo")
        )
        try:
            database_exists = self.keepass_manager.database_exists()
        except Exception as error:
            database_exists = False
            failures.append(f"Não foi possível verificar o perfil do cofre: {error}")
        results.append(
            "Perfil do cofre: "
            + ("cofre existente" if database_exists else "novo cofre")
        )
        if database_exists:
            try:
                integrity_ok = self.keepass_manager._verify_database_integrity()
            except Exception as error:
                integrity_ok = False
                failures.append(f"Verificação de integridade falhou: {error}")
            results.append(
                "Integridade HMAC: "
                + ("assinatura válida" if integrity_ok else "falha ou indisponível")
            )
            if not integrity_ok and not any("integridade" in item.lower() for item in failures):
                failures.append("A assinatura de integridade do cofre não foi validada.")
        else:
            results.append("Integridade HMAC: não aplicável (cofre ainda não criado)")

        self.results.put((results, failures))

    def _poll_results(self):
        try:
            results, failures = self.results.get_nowait()
        except queue.Empty:
            if self.window.winfo_exists():
                self.window.after(80, self._poll_results)
            return

        self.progress.stop()
        self.progress.configure(mode="determinate", value=100)
        self.status.configure(
            text="Verificações concluídas"
            if not failures
            else f"Verificações concluídas com {len(failures)} alerta(s)",
            bootstyle="success" if not failures else "warning",
        )
        lines = results
        if failures:
            lines += ["", *failures]
        self.details.configure(text="\n".join(lines))
        self.window.after(900, lambda: self._finish(failures))

    def _finish(self, failures):
        if self.window.winfo_exists():
            self.window.destroy()
        self.on_complete(failures)
