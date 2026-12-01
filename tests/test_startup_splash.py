import queue

from ui.components.startup_splash import StartupSplash


class _Config:
    @staticmethod
    def get(key, default=None):
        return "w7_light" if key == "theme" else default


class _Vault:
    def __init__(self, exists):
        self.exists = exists
        self.integrity_checks = 0

    def database_exists(self):
        return self.exists

    def _verify_database_integrity(self):
        self.integrity_checks += 1
        return True


def _run_checks(vault):
    splash = StartupSplash.__new__(StartupSplash)
    splash.config_manager = _Config()
    splash.keepass_manager = vault
    splash.results = queue.Queue()
    splash._run_checks()
    return splash.results.get_nowait()


def test_splash_checks_existing_vault_integrity_without_unlocking():
    vault = _Vault(exists=True)

    results, failures = _run_checks(vault)

    assert any("Integridade HMAC: assinatura válida" in item for item in results)
    assert failures == []
    assert vault.integrity_checks == 1


def test_splash_reports_integrity_as_not_applicable_for_new_vault():
    vault = _Vault(exists=False)

    results, failures = _run_checks(vault)

    assert any("não aplicável" in item for item in results)
    assert failures == []
    assert vault.integrity_checks == 0
