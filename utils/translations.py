"""Small, centralized translation catalog for the FortiCore Qt interface."""

from __future__ import annotations

SUPPORTED_LANGUAGES = (
    ("pt-BR", "Português (Brasil)"),
    ("pt-PT", "Português (Portugal)"),
    ("en", "English"),
    ("es", "Español"),
    ("ru", "Русский"),
)


_TRANSLATIONS = {
    "pt-BR": {},
    "pt-PT": {},
    "en": {
        "settings": "Settings",
        "appearance": "Appearance",
        "interface": "Interface",
        "notifications": "Notifications",
        "sound_effects": "Sound effects",
        "behavior": "Behavior",
        "language": "Language",
        "about": "About",
        "security": "Security",
        "vault": "Passwords",
        "images": "Photos & Media",
        "password": "Generator",
        "contacts": "Contacts",
        "status_ready": "FortiCore Sentinel ready.",
        "status_local": "Local storage · no cloud synchronization",
        "confirm_exit": "Confirm before closing the application",
        "font_normal": "Normal",
        "font_large": "Large",
        "density_compact": "Compact",
        "density_normal": "Normal",
        "density_comfortable": "Comfortable",
    },
    "es": {
        "settings": "Configuración",
        "appearance": "Apariencia",
        "interface": "Interfaz",
        "notifications": "Notificaciones",
        "sound_effects": "Efectos de sonido",
        "behavior": "Comportamiento",
        "language": "Idioma",
        "about": "Acerca de",
        "security": "Seguridad",
        "vault": "Contraseñas",
        "images": "Fotos y multimedia",
        "password": "Generador",
        "contacts": "Contactos",
        "status_ready": "FortiCore Sentinel listo.",
        "status_local": "Almacenamiento local · sin sincronización en la nube",
        "confirm_exit": "Confirmar antes de cerrar la aplicación",
        "font_normal": "Normal",
        "font_large": "Grande",
        "density_compact": "Compacta",
        "density_normal": "Normal",
        "density_comfortable": "Cómoda",
    },
    "ru": {
        "settings": "Настройки",
        "appearance": "Оформление",
        "interface": "Интерфейс",
        "notifications": "Уведомления",
        "sound_effects": "Звуковые эффекты",
        "behavior": "Поведение",
        "language": "Язык",
        "about": "О программе",
        "security": "Безопасность",
        "vault": "Пароли",
        "images": "Фото и медиа",
        "password": "Генератор",
        "contacts": "Контакты",
        "status_ready": "FortiCore Sentinel готов.",
        "status_local": "Локальное хранилище · без облачной синхронизации",
        "confirm_exit": "Подтверждать перед закрытием приложения",
        "font_normal": "Обычный",
        "font_large": "Крупный",
        "density_compact": "Компактная",
        "density_normal": "Обычная",
        "density_comfortable": "Комфортная",
    },
}


_PT_PT_OVERRIDES = {
    "settings": "Definições",
    "appearance": "Aspeto",
    "interface": "Interface",
    "notifications": "Notificações",
    "sound_effects": "Efeitos sonoros",
    "behavior": "Comportamento",
    "language": "Idioma",
    "about": "Acerca",
    "security": "Segurança",
    "vault": "Palavras-passe",
    "images": "Fotografias e multimédia",
    "password": "Gerador",
    "contacts": "Contactos",
    "status_ready": "FortiCore Sentinel pronto.",
    "status_local": "Armazenamento local · sem sincronização na nuvem",
    "confirm_exit": "Confirmar antes de fechar a aplicação",
    "font_normal": "Normal",
    "font_large": "Grande",
    "density_compact": "Compacta",
    "density_normal": "Normal",
    "density_comfortable": "Confortável",
}
_TRANSLATIONS["pt-PT"].update(_PT_PT_OVERRIDES)


_PT_BR_FALLBACK = {
    "settings": "Configurações",
    "appearance": "Aparência",
    "interface": "Interface",
    "notifications": "Notificações",
    "sound_effects": "Efeitos sonoros",
    "behavior": "Comportamento",
    "language": "Idioma",
    "about": "Sobre",
    "security": "Segurança",
    "vault": "Senhas",
    "images": "Fotos & Mídias",
    "password": "Gerador",
    "contacts": "Contatos",
    "status_ready": "FortiCore Sentinel pronto.",
    "status_local": "Armazenamento local · sem sincronização em nuvem",
    "confirm_exit": "Confirmar antes de fechar o aplicativo",
    "font_normal": "Normal",
    "font_large": "Grande",
    "density_compact": "Compacta",
    "density_normal": "Normal",
    "density_comfortable": "Confortável",
}
_TRANSLATIONS["pt-BR"].update(_PT_BR_FALLBACK)


def current_language(config_manager) -> str:
    language = config_manager.get("language", "pt-BR")
    return language if language in dict(SUPPORTED_LANGUAGES) else "pt-BR"


def tr(config_manager, key: str, fallback: str = "") -> str:
    language = current_language(config_manager)
    if key in _TRANSLATIONS.get(language, {}):
        return _TRANSLATIONS[language][key]
    if key in _TRANSLATIONS["pt-BR"]:
        return _TRANSLATIONS["pt-BR"][key]
    return fallback


def translate_text(config_manager, text: str) -> str:
    """Translate visible Portuguese text, including dynamic strings."""
    if not isinstance(text, str) or not text:
        return text
    language = current_language(config_manager)
    result = text

    # Normalize text previously produced by another language back to Portuguese
    # before applying the selected language. This makes live language switches
    # reversible instead of leaving labels in the previous language.
    for other_language in ("en", "es", "ru", "pt-PT"):
        reverse = _PHRASES.get(other_language, {})
        for source in sorted(reverse, key=len, reverse=True):
            target = reverse[source]
            if result == target:
                result = source
            elif target in result:
                result = result.replace(target, source)

    if language == "pt-BR":
        return result

    exact = _PHRASES.get(language, {}).get(result)
    if exact:
        return exact

    replacements = _PHRASES.get(language, {})
    for source in sorted(replacements, key=len, reverse=True):
        target = replacements[source]
        if source in result:
            result = result.replace(source, target)
    return result


def translate_widget_tree(root, config_manager) -> None:
    """Refresh text already created in Qt widgets and collection widgets."""
    if root is None:
        return

    def apply_one(widget):
        for method_name in ("setText", "setWindowTitle", "setPlaceholderText",
                            "setToolTip", "setAccessibleName"):
            if not hasattr(widget, method_name):
                continue
            getter_name = {
                "setText": "text",
                "setWindowTitle": "windowTitle",
                "setPlaceholderText": "placeholderText",
                "setToolTip": "toolTip",
                "setAccessibleName": "accessibleName",
            }[method_name]
            if not hasattr(widget, getter_name):
                continue
            try:
                getter = getattr(widget, getter_name)
                current = getter()
                setter = getattr(widget, method_name)
                translated = translate_text(config_manager, current)
                if translated != current:
                    setter(translated)
            except (AttributeError, RuntimeError, TypeError):
                pass

        if hasattr(widget, "count") and hasattr(widget, "itemText"):
            try:
                for index in range(widget.count()):
                    item_text = widget.itemText(index)
                    translated = translate_text(config_manager, item_text)
                    if translated != item_text:
                        widget.setItemText(index, translated)
            except (AttributeError, RuntimeError, TypeError):
                pass

        if hasattr(widget, "count") and hasattr(widget, "item"):
            try:
                for index in range(widget.count()):
                    item = widget.item(index)
                    if item is not None and hasattr(item, "text") and hasattr(item, "setText"):
                        item_text = item.text()
                        translated = translate_text(config_manager, item_text)
                        if translated != item_text:
                            item.setText(translated)
            except (AttributeError, RuntimeError, TypeError):
                pass

        if hasattr(widget, "horizontalHeader") and hasattr(widget, "columnCount"):
            try:
                header = widget.horizontalHeader()
                for column in range(widget.columnCount()):
                    text = widget.horizontalHeaderItem(column)
                    if text is not None:
                        model_text = text.text()
                        translated = translate_text(config_manager, model_text)
                        if translated != model_text:
                            text.setText(translated)
            except (AttributeError, RuntimeError, TypeError):
                pass

    apply_one(root)
    if hasattr(root, "findChildren"):
        try:
            from PySide6.QtWidgets import QWidget

            for widget in root.findChildren(QWidget):
                apply_one(widget)
        except (ImportError, RuntimeError, TypeError):
            pass


_PHRASES = {
    "en": {
        "Pesquisar nome": "Search name",
        "Configurações": "Settings",
        "Aparência": "Appearance",
        "Interface": "Interface",
        "Notificações": "Notifications",
        "Efeitos sonoros": "Sound effects",
        "Comportamento": "Behavior",
        "Idioma": "Language",
        "Sobre": "About",
        "Segurança": "Security",
        "Senhas": "Passwords",
        "Fotos & Mídias": "Photos & Media",
        "Gerador": "Generator",
        "Contatos": "Contacts",
        "Catálogo Telefônico": "Phone catalog",
        "Novo contato": "New contact",
        "Editar": "Edit",
        "Excluir": "Delete",
        "Detalhes": "Details",
        "Importar VCF/CSV": "Import VCF/CSV",
        "Exportar VCF": "Export VCF",
        "Exportar CSV": "Export CSV",
        "Compartilhar por QR": "Share by QR",
        "Atualizar": "Refresh",
        "Pesquisar nome, telefone, empresa ou categoria": "Search name, phone, company or category",
        "Somente duplicados": "Duplicates only",
        "Todas as categorias": "All categories",
        "Nome": "Name",
        "Telefone(s)": "Phone(s)",
        "E-mail": "Email",
        "Empresa": "Company",
        "Categoria": "Category",
        "Situação": "Status",
        "Armazenamento de Imagens": "Image storage",
        "Importar / otimizar sem perdas": "Import / lossless optimization",
        "Importar com perdas…": "Import with compression…",
        "Nova pasta": "New folder",
        "Renomear / mover": "Rename / move",
        "Visualizar": "View",
        "Atualizar": "Refresh",
        "Pesquisar nome, arquivo, pasta, categoria ou formato": "Search name, file, folder, category or format",
        "Nome": "Name",
        "Data de criação": "Creation date",
        "Data de importação": "Import date",
        "Todas as pastas": "All folders",
        "Gerador de Senhas Seguras": "Secure Password Generator",
        "NAVEGAÇÃO": "NAVIGATION",
        "Nova senha": "New password",
        "Personalizar": "Customize",
        "Orientações": "Guidance",
        "Geração local · sem consultas externas": "Local generation · no external queries",
        "A senha é gerada neste dispositivo. Ela nunca é enviada ao HIBP.": "The password is generated on this device. It is never sent to HIBP.",
        "SUA NOVA SENHA": "YOUR NEW PASSWORD",
        "Mostrar": "Show",
        "Ocultar": "Hide",
        "Mostrar ou ocultar senha": "Show or hide password",
        "Gerar novamente": "Generate again",
        "Senha gerada": "Generated password",
        "Gere uma senha para exibi-la aqui": "Generate a password to display it here",
        "Copiar": "Copy",
        "Qualidade estimada": "Estimated quality",
        "Aguardando senha": "Waiting for password",
        "Comprimento": "Length",
        "Maiúsculas": "Uppercase",
        "Minúsculas": "Lowercase",
        "Números": "Numbers",
        "Especiais": "Special characters",
        "Remover caracteres semelhantes": "Remove ambiguous characters",
        "Evitar duplicados": "Avoid duplicates",
        "Salvar esta senha no cofre": "Save this password in the vault",
        "Seu cofre está protegido": "Your vault is protected",
        "Estado local de segurança": "Local security status",
        "Atualizar estado": "Refresh status",
        "Bloquear cofre e encerrar sessão": "Lock vault and end session",
        "Sessão": "Session",
        "Integridade HMAC": "HMAC integrity",
        "Hash da senha": "Password hash",
        "Autenticação TOTP": "TOTP authentication",
        "KDF do KDBX": "KDBX KDF",
        "Environment Inspector": "Environment Inspector",
        "Executar análise do ambiente": "Run environment analysis",
        "Cancelar": "Cancel",
        "Nenhuma análise foi solicitada.": "No analysis was requested.",
        "Verificação de exposição de e-mails": "Email exposure check",
        "Endereço de e-mail": "Email address",
        "Verificar exposição": "Check exposure",
        "Ambiente não verificado": "Environment not checked",
        "Ativa": "Active",
        "Encerrada": "Ended",
        "Ainda não há cofre para verificar": "There is no vault to check yet",
        "PREFERÊNCIAS": "PREFERENCES",
        "Somente neste dispositivo": "Only on this device",
        "Suas preferências permanecem locais. O aplicativo não sincroniza configurações com a nuvem.": "Your preferences remain local. The app does not synchronize settings with the cloud.",
        "Aplicação imediata": "Applied immediately",
        "As preferências são aplicadas ao alterar os controles e permanecem salvas localmente neste dispositivo.": "Preferences are applied when controls change and remain saved locally on this device.",
        "Tamanho do texto": "Text size",
        "Densidade e espaçamento": "Density and spacing",
        "Normal": "Normal",
        "Grande": "Large",
        "Compacta": "Compact",
        "Confortável": "Comfortable",
        "Largura inicial (px)": "Initial width (px)",
        "Altura inicial (px)": "Initial height (px)",
        "Exibir barra de status": "Show status bar",
        "Ocultar senhas por padrão": "Hide passwords by default",
        "Exibir tutoriais interativos ao abrir as páginas": "Show interactive tutorials when opening pages",
        "Reiniciar tutoriais interativos": "Reset interactive tutorials",
        "Iniciar tutorial do Cofre": "Start vault tutorial",
        "Exibir confirmações e notificações de operações": "Show confirmations and operation notifications",
        "Ativar efeitos sonoros": "Enable sound effects",
        "Volume": "Volume",
        "Reproduzir prévia": "Play preview",
        "Confirmar antes de fechar o aplicativo": "Confirm before closing the application",
        "Iniciar minimizado": "Start minimized",
        "Criar backups automáticos ao salvar o cofre": "Create automatic backups when saving the vault",
        "Bloquear o cofre ao minimizar": "Lock the vault when minimized",
        "Bloqueio por inatividade": "Lock on inactivity",
        "Desativado": "Disabled",
        "Limpar área de transferência": "Clear clipboard",
        "Limpar a pesquisa do cofre ao sair da página": "Clear vault search when leaving the page",
        "Versão instalada": "Installed version",
        "Responsáveis": "Creators",
        "Identificação oficial ainda não configurada.": "Official creator information has not been configured.",
        "Licença": "License",
        "Abrir repositório no GitHub": "Open repository on GitHub",
        "Site oficial — disponível futuramente": "Official website — coming soon",
        "Sair": "Quit",
        "Ajuda": "Help",
        "Iniciar Tutorial da Página": "Start Page Tutorial",
        "Reiniciar Todos os Tutoriais": "Reset All Tutorials",
        "Fechar tutorial (Esc)": "Close tutorial (Esc)",
        "Pular tutorial": "Skip tutorial",
        "Anterior": "Previous",
        "Próximo": "Next",
        "Concluir": "Finish",
        "Sua vida digital, sob sua proteção.": "Your digital life, under your protection.",
        "Verificando dependências, preferências e armazenamento…": "Checking dependencies, preferences and storage…",
        "O cofre não será desbloqueado durante a inicialização.": "The vault will not be unlocked during startup.",
        "Verificações concluídas": "Checks completed",
        "Autenticação — FortiCore Sentinel": "Authentication — FortiCore Sentinel",
        "Senha mestra": "Master password",
        "Confirmar senha": "Confirm password",
        "Código TOTP": "TOTP code",
        "Desbloquear": "Unlock",
        "Configurar e desbloquear": "Set up and unlock",
        "Anterior": "Previous",
        "Próxima": "Next",
        "Ajustar à janela": "Fit to window",
        "Ver original": "View original",
        "Fechar": "Close",
        "Visualizador de imagens": "Image viewer",
        "Carregando imagem...": "Loading image...",
    },
    "es": {
        "Configurações": "Configuración",
        "Aparência": "Apariencia",
        "Interface": "Interfaz",
        "Notificações": "Notificaciones",
        "Efeitos sonoros": "Efectos de sonido",
        "Comportamento": "Comportamiento",
        "Idioma": "Idioma",
        "Sobre": "Acerca de",
        "Segurança": "Seguridad",
        "Senhas": "Contraseñas",
        "Fotos & Mídias": "Fotos y multimedia",
        "Gerador": "Generador",
        "Contatos": "Contactos",
        "Catálogo Telefônico": "Catálogo telefónico",
        "Novo contato": "Nuevo contacto",
        "Editar": "Editar",
        "Excluir": "Eliminar",
        "Detalhes": "Detalles",
        "Atualizar": "Actualizar",
        "Nome": "Nombre",
        "E-mail": "Correo electrónico",
        "Empresa": "Empresa",
        "Categoria": "Categoría",
        "Situação": "Estado",
        "Pesquisar nome, telefone, empresa ou categoria": "Buscar nombre, teléfono, empresa o categoría",
        "Somente duplicados": "Solo duplicados",
        "Todas as categorias": "Todas las categorías",
        "Armazenamento de Imagens": "Almacenamiento de imágenes",
        "Nova pasta": "Nueva carpeta",
        "Visualizar": "Ver",
        "Gerador de Senhas Seguras": "Generador de contraseñas seguras",
        "Gerar novamente": "Generar de nuevo",
        "Copiar": "Copiar",
        "Mostrar": "Mostrar",
        "Ocultar": "Ocultar",
        "Salvar esta senha no cofre": "Guardar esta contraseña en la caja fuerte",
        "Atualizar estado": "Actualizar estado",
        "Bloquear cofre e encerrar sessão": "Bloquear la caja fuerte y cerrar sesión",
        "Environment Inspector": "Inspector del entorno",
        "Executar análise do ambiente": "Ejecutar análisis del entorno",
        "Cancelar": "Cancelar",
        "Verificação de exposição de e-mails": "Comprobación de exposición de correos",
        "Endereço de e-mail": "Dirección de correo",
        "Verificar exposição": "Comprobar exposición",
        "Sair": "Salir",
        "Ajuda": "Ayuda",
        "Anterior": "Anterior",
        "Próximo": "Siguiente",
        "Concluir": "Finalizar",
        "Fechar": "Cerrar",
        "Visualizador de imagens": "Visor de imágenes",
        "Desbloquear": "Desbloquear",
    },
    "ru": {
        "Configurações": "Настройки",
        "Aparência": "Оформление",
        "Interface": "Интерфейс",
        "Notificações": "Уведомления",
        "Efeitos sonoros": "Звуковые эффекты",
        "Comportamento": "Поведение",
        "Idioma": "Язык",
        "Sobre": "О программе",
        "Segurança": "Безопасность",
        "Senhas": "Пароли",
        "Fotos & Mídias": "Фото и медиа",
        "Gerador": "Генератор",
        "Contatos": "Контакты",
        "Catálogo Telefônico": "Телефонный каталог",
        "Novo contato": "Новый контакт",
        "Editar": "Изменить",
        "Excluir": "Удалить",
        "Detalhes": "Подробности",
        "Atualizar": "Обновить",
        "Nome": "Имя",
        "E-mail": "Электронная почта",
        "Empresa": "Компания",
        "Categoria": "Категория",
        "Situação": "Состояние",
        "Pesquisar nome, telefone, empresa ou categoria": "Поиск по имени, телефону, компании или категории",
        "Somente duplicados": "Только дубликаты",
        "Todas as categorias": "Все категории",
        "Armazenamento de Imagens": "Хранилище изображений",
        "Nova pasta": "Новая папка",
        "Visualizar": "Просмотреть",
        "Gerador de Senhas Seguras": "Генератор надёжных паролей",
        "Gerar novamente": "Сгенерировать ещё раз",
        "Copiar": "Копировать",
        "Mostrar": "Показать",
        "Ocultar": "Скрыть",
        "Salvar esta senha no cofre": "Сохранить пароль в хранилище",
        "Atualizar estado": "Обновить состояние",
        "Bloquear cofre e encerrar sessão": "Заблокировать хранилище и завершить сеанс",
        "Environment Inspector": "Инспектор окружения",
        "Executar análise do ambiente": "Запустить анализ окружения",
        "Cancelar": "Отмена",
        "Verificação de exposição de e-mails": "Проверка утечек адресов электронной почты",
        "Endereço de e-mail": "Адрес электронной почты",
        "Verificar exposição": "Проверить утечки",
        "Sair": "Выход",
        "Ajuda": "Справка",
        "Anterior": "Назад",
        "Próximo": "Далее",
        "Concluir": "Готово",
        "Fechar": "Закрыть",
        "Visualizador de imagens": "Просмотр изображений",
        "Desbloquear": "Разблокировать",
    },
    "pt-PT": {
        "Configurações": "Definições",
        "Aparência": "Aspeto",
        "Sobre": "Acerca",
        "Senhas": "Palavras-passe",
        "Fotos & Mídias": "Fotografias e multimédia",
        "Contatos": "Contactos",
        "Catálogo Telefônico": "Catálogo telefónico",
        "Novo contato": "Novo contacto",
        "Editar": "Editar",
        "Excluir": "Eliminar",
        "Atualizar": "Atualizar",
        "Pesquisar nome, telefone, empresa ou categoria": "Pesquisar nome, telefone, empresa ou categoria",
        "Somente neste dispositivo": "Apenas neste dispositivo",
        "Confirmar antes de fechar o aplicativo": "Confirmar antes de fechar a aplicação",
        "Criar backups automáticos ao salvar o cofre": "Criar cópias de segurança automáticas ao guardar o cofre",
        "Bloquear o cofre ao minimizar": "Bloquear o cofre ao minimizar",
        "Iniciar minimizado": "Iniciar minimizado",
        "Sair": "Sair",
        "Ajuda": "Ajuda",
    },
}
