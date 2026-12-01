import os
import hashlib
import hmac
import shutil
from datetime import datetime
from typing import List, Dict, Optional
import secrets
import time


from utils.caminhos import get_pasta_cofre


class KeePassManager:
    def __init__(
        self,
        config_manager=None,
        credential_provider=None,
        notification_handler=None,
        session_closer=None,
    ):
        """Inicializa o gerenciador KeePass - SEM OPERAÇÕES AUTOMÁTICAS"""
        self.pasta_cofre = get_pasta_cofre()
        self.db_path = os.path.join(self.pasta_cofre, "forticore.kdbx")
        self.hmac_key_path = os.path.join(self.pasta_cofre, ".hmac_key")
        self.db = None
        self.master_password = None
        self._initialized = False
        self._pending_save = False  # NOVO: Flag para controlar salvamentos pendentes
        self._auto_backup_in_progress = False
        self.on_database_opened = None
        self.config_manager = config_manager
        self.credential_provider = credential_provider
        self.notification_handler = notification_handler
        self.session_closer = session_closer

        # Criar pasta se não existir - OPERAÇÃO SEGURA
        if not os.path.exists(self.pasta_cofre):
            os.makedirs(self.pasta_cofre)

    def _notify(self, level: str, title: str, message: str):
        if self.notification_handler is not None:
            return self.notification_handler(level, title, message)
        if level == "info":
            from utils.notifications import show_info

            return show_info(title, message)
        from utils.notifications import messagebox

        return getattr(messagebox, f"show{level}")(title, message)

    def _close_auth_session(self) -> bool:
        try:
            if self.session_closer is not None:
                self.session_closer()
            else:
                from assets.autenticacao_2fa import encerrar_sessao

                encerrar_sessao()
            return True
        except Exception as error:
            self._notify(
                "error", "Falha ao encerrar sessão", f"Não foi possível encerrar: {error}"
            )
            return False

    def _lazy_init(self, creating_new: bool = False):
        """Inicialização lazy - só executa quando necessário"""
        if not self._initialized:
            self._ensure_hmac_key(creating_new=creating_new)
            self._initialized = True

    def _ensure_hmac_key(self, creating_new: bool = False):
        """Garante que existe uma chave HMAC para cofre novo ou valida chave existente"""
        if not os.path.exists(self.hmac_key_path):
            if self.database_exists() and not creating_new:
                raise FileNotFoundError(
                    f"Chave HMAC não encontrada para o cofre existente: {self.hmac_key_path}. "
                    "Assinaturas não podem ser verificadas nem regeneradas sobre dados não verificados."
                )
            # Gerar nova chave HMAC apenas para cofre novo
            hmac_key = secrets.token_bytes(32)  # 256 bits
            with open(self.hmac_key_path, "wb") as f:
                f.write(hmac_key)
            try:
                os.chmod(self.hmac_key_path, 0o600)
            except Exception:
                pass
            if os.name == "nt":  # Windows
                try:
                    os.system(f'attrib +H "{self.hmac_key_path}"')
                except Exception:
                    pass

    def _get_hmac_key(self) -> bytes:
        """Obtém a chave HMAC"""
        if not os.path.exists(self.hmac_key_path):
            self._lazy_init(creating_new=False)
        with open(self.hmac_key_path, "rb") as f:
            key = f.read()
        if len(key) < 32:
            raise ValueError("Chave HMAC corrompida ou incompleta.")
        return key

    def _calculate_hmac(self, data: bytes) -> str:
        """Calcula HMAC-SHA256 dos dados"""
        key = self._get_hmac_key()
        return hmac.new(key, data, hashlib.sha256).hexdigest()

    def _verify_hmac(self, data: bytes, expected_hmac: str) -> bool:
        """Verifica integridade dos dados usando HMAC"""
        calculated_hmac = self._calculate_hmac(data)
        return hmac.compare_digest(calculated_hmac, expected_hmac)

    def _get_master_password(self) -> Optional[str]:
        """Obtém a senha mestra do usuário através da interface 2FA unificada"""
        if self.master_password:
            return self.master_password

        if self.credential_provider is not None:
            password = self.credential_provider()
        else:
            from assets.autenticacao_2fa import obter_senha_mestre

            password = obter_senha_mestre()

        if password:
            self.master_password = password

        return password

    def get_database_path(self) -> str:
        """Retorna o caminho do banco de dados"""
        return self.db_path

    def database_exists(self) -> bool:
        """Verifica se o banco de dados existe"""
        return os.path.exists(self.db_path)

    def _safe_save_with_hmac(self):
        """NOVO: Salva o banco e atualiza HMAC de forma segura"""
        if not self.db:
            return False

        try:
            # 1. Salvar o banco primeiro
            self.db.save()

            # 2. Aguardar um momento para o sistema operacional finalizar a escrita
            time.sleep(0.1)

            # 3. Verificar se o arquivo foi realmente escrito
            if not os.path.exists(self.db_path):
                return False

            # 4. APENAS AGORA calcular e salvar o HMAC
            if not self._save_database_hmac():
                return False

            if not self._verify_database_integrity():
                raise OSError("A integridade do cofre não foi confirmada após salvar.")

            if self._auto_backup_enabled():
                self._create_automatic_backup()

            self._pending_save = False
            return True

        except Exception as e:
            print(f"Erro ao salvar com HMAC: {e}")
            return False

    def create_database(self) -> bool:
        """Cria um novo banco de dados KeePass - VERSÃO CORRIGIDA SEM DUPLICAÇÃO DE INTERFACE"""
        try:
            from pykeepass import create_database, PyKeePass

            # CORREÇÃO: Usar apenas a interface do autenticacao_2fa.py
            # Não criar diálogos aqui - usar obter_senha_mestre que já tem tudo integrado
            password = self._get_master_password()

            if not password:
                return False

            # Inicialização explícita para novo cofre
            self._ensure_hmac_key(creating_new=True)
            self._initialized = True

            # Criar banco com a senha obtida da interface unificada
            create_database(self.db_path, password=password)

            # Abrir banco recém-criado
            self.db = PyKeePass(self.db_path, password=password)
            self.master_password = password

            # Criar grupo principal
            main_group = self.db.add_group(self.db.root_group, "FortiCore Senhas")

            # Adicionar entrada de metadados
            metadata = (
                f"Criado em: {datetime.now().isoformat()}\n"
                "Versão: FortiCore Sentinel 1.0 Beta"
            )
            self.db.add_entry(
                main_group,
                title="📋 Metadados do Cofre",
                username="system",
                password="",
                notes=metadata,
            )

            # Usar salvamento seguro
            if self._safe_save_with_hmac():
                self._notify_database_opened()
                self._notify("info", "Sucesso", "Cofre KeePass criado com sucesso!")
                return True
            else:
                self._notify("error", "Erro", "Falha ao salvar cofre inicial!")
                self.db = None
                self.master_password = None
                self._close_auth_session()
                return False

        except Exception as e:
            self.db = None
            self.master_password = None
            self._close_auth_session()
            self._notify("error", "Erro", f"Erro ao criar cofre: {str(e)}")
            return False

    def open_database(self) -> bool:
        """Abre o banco de dados KeePass com verificação estrita de integridade HMAC"""
        try:
            # Import dinâmico
            from pykeepass import PyKeePass
            from pykeepass.exceptions import CredentialsError

            # Se o banco não existe, redirecionar para criação
            if not self.database_exists():
                return self.create_database()

            # 1. VERIFICAÇÃO ESTRITA DE INTEGRIDADE ANTES DE ABRIR OU DESCRIPTOGRAFAR
            if not self._verify_database_integrity():
                self._notify(
                    "error",
                    "Falha de Integridade",
                    "A integridade do cofre falhou!\n\n"
                    "A assinatura HMAC é inválida, ausente ou ilegível.\n"
                    "O cofre NÃO será aberto e a assinatura NÃO foi regenerada sobre dados não verificados.\n\n"
                    "Utilize o procedimento de restauração de backup para recuperar seu cofre.",
                )
                self.db = None
                self.master_password = None
                self._close_auth_session()
                return False

            password = self._get_master_password()
            if not password:
                self.db = None
                self.master_password = None
                self._close_auth_session()
                return False

            try:
                self.db = PyKeePass(self.db_path, password=password)
                self.master_password = password
                self._notify_database_opened()
                return True
            except CredentialsError:
                self._notify("error", "Erro", "Senha incorreta!")
                self.master_password = None
                self.db = None
                self._close_auth_session()
                return False

        except FileNotFoundError:
            # Banco não existe, criar novo
            return self.create_database()
        except Exception as e:
            self.db = None
            self.master_password = None
            self._close_auth_session()
            self._notify("error", "Erro", f"Erro ao abrir cofre: {str(e)}")
            return False

    def _save_database_hmac(self) -> bool:
        """Salva o HMAC do banco de dados - VERSÃO CORRIGIDA"""
        if not os.path.exists(self.db_path):
            return False

        try:
            # CORREÇÃO 1: Aguardar para garantir que o arquivo está disponível
            max_attempts = 3
            for attempt in range(max_attempts):
                try:
                    with open(self.db_path, "rb") as f:
                        db_data = f.read()
                    break
                except (OSError, IOError) as e:
                    if attempt == max_attempts - 1:
                        print(
                            f"Erro ao ler arquivo para HMAC após {max_attempts} tentativas: {e}"
                        )
                        return False
                    time.sleep(0.2)  # Aguardar 200ms antes de tentar novamente

            hmac_value = self._calculate_hmac(db_data)
            hmac_file = self.db_path + ".hmac"
            hmac_tmp = hmac_file + ".tmp"

            # Salvar HMAC de forma atômica para evitar PermissionError com atributos do Windows e corrupção
            for attempt in range(max_attempts):
                try:
                    with open(hmac_tmp, "w", encoding="utf-8") as f:
                        f.write(hmac_value)
                    os.replace(hmac_tmp, hmac_file)
                    break
                except (OSError, IOError) as e:
                    if attempt == max_attempts - 1:
                        print(
                            f"Erro ao salvar HMAC após {max_attempts} tentativas: {e}"
                        )
                        return False
                    time.sleep(0.2)

            # Tornar arquivo HMAC oculto
            if os.name == "nt":  # Windows
                try:
                    os.system(f'attrib +H "{hmac_file}"')
                except Exception:
                    pass

            return True

        except Exception as e:
            print(f"Erro ao salvar HMAC: {e}")
            return False

    def _auto_backup_enabled(self) -> bool:
        if self.config_manager is None:
            from utils.config_manager import ConfigManager

            self.config_manager = ConfigManager.get_instance()
        return self.config_manager.get("auto_backup", True) is True

    def _create_automatic_backup(self):
        if self._auto_backup_in_progress:
            return

        backup_dir = os.path.join(self.pasta_cofre, "backups")
        os.makedirs(backup_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup_path = os.path.join(backup_dir, f"forticore-{timestamp}.kdbx")
        self._auto_backup_in_progress = True
        try:
            self._copy_verified_backup(backup_path)
        finally:
            self._auto_backup_in_progress = False

    def _copy_verified_backup(self, backup_path: str):
        if not self.database_exists():
            raise FileNotFoundError("O arquivo do cofre não existe.")
        if not os.path.exists(self.hmac_key_path):
            raise FileNotFoundError("A chave HMAC do cofre não existe.")
        if not self._verify_database_integrity():
            raise ValueError("O cofre não passou na verificação de integridade.")

        files = (
            (self.db_path, backup_path),
            (self.db_path + ".hmac", backup_path + ".hmac"),
            (self.hmac_key_path, backup_path + ".hmac_key"),
        )
        created_files = []
        try:
            for source, destination in files:
                if os.path.exists(destination):
                    raise FileExistsError(
                        f"O arquivo de backup já existe: {destination}"
                    )
                with open(source, "rb") as source_file, open(
                    destination, "xb"
                ) as destination_file:
                    created_files.append(destination)
                    shutil.copyfileobj(source_file, destination_file)
                    destination_file.flush()
                    os.fsync(destination_file.fileno())
                shutil.copystat(source, destination)
        except Exception:
            for created_file in created_files:
                if os.path.exists(created_file):
                    os.remove(created_file)
            raise

    def _notify_database_opened(self):
        if self.on_database_opened is not None:
            self.on_database_opened()

    def _verify_database_integrity(self) -> bool:
        """Verifica a integridade do banco de dados de forma estrita"""
        if not os.path.exists(self.db_path):
            return True  # Não existe ainda (cofre novo em criação)

        # Para cofres existentes, verificar se a chave HMAC existe
        if not os.path.exists(self.hmac_key_path):
            print("Erro de integridade: Chave HMAC ausente para cofre existente.")
            return False

        hmac_file = self.db_path + ".hmac"
        if not os.path.exists(hmac_file):
            print("Erro de integridade: Assinatura HMAC ausente para cofre existente.")
            return False

        try:
            max_attempts = 3
            expected_hmac = None

            for attempt in range(max_attempts):
                try:
                    with open(hmac_file, "r") as f:
                        expected_hmac = f.read().strip()
                    break
                except (OSError, IOError) as e:
                    if attempt == max_attempts - 1:
                        print(f"Erro ao ler arquivo HMAC após {max_attempts} tentativas: {e}")
                        return False
                    time.sleep(0.1)

            if not expected_hmac or len(expected_hmac) != 64:
                print("Erro de integridade: Assinatura HMAC inválida ou ilegível.")
                return False

            current_data = None
            for attempt in range(max_attempts):
                try:
                    with open(self.db_path, "rb") as f:
                        current_data = f.read()
                    break
                except (OSError, IOError) as e:
                    if attempt == max_attempts - 1:
                        print(f"Erro ao ler cofre para HMAC após {max_attempts} tentativas: {e}")
                        return False
                    time.sleep(0.1)

            if current_data is None:
                return False

            # Verificar integridade com hmac.compare_digest
            return self._verify_hmac(current_data, expected_hmac)

        except Exception as e:
            print(f"Erro ao verificar integridade: {e}")
            return False

    def ensure_open(self) -> bool:
        """Garante que o banco está aberto"""
        if self.db is None:
            return self.open_database()
        return True

    def add_entry(
        self,
        title: str,
        username: str = "",
        password: str = "",
        url: str = "",
        notes: str = "",
        custom_properties: Optional[Dict[str, str]] = None,
        protected_properties: Optional[List[str]] = None,
        group_name: str = "FortiCore Senhas",
    ) -> bool:
        """Adiciona uma nova entrada ao cofre com suporte a campos personalizados e proteção"""
        try:
            if not self.ensure_open():
                return False

            main_group = self._get_or_create_group(group_name)

            # Adicionar metadados às notas
            timestamp = datetime.now().isoformat()
            enhanced_notes = (
                f"{notes}\n\n--- Metadados ---\nCriado: {timestamp}\n"
                "FortiCore Sentinel 1.0 Beta"
            )

            # Adicionar entrada
            entry = self.db.add_entry(
                main_group,
                title=title,
                username=username,
                password=password,
                url=url,
                notes=enhanced_notes,
            )

            # Adicionar campos personalizados se fornecidos
            if custom_properties and hasattr(entry, "set_custom_property"):
                for k, v in custom_properties.items():
                    if k and str(v).strip():
                        is_prot = bool(protected_properties and k in protected_properties)
                        entry.set_custom_property(k, str(v), protect=is_prot)

            # CORREÇÃO: Usar salvamento seguro
            return self._safe_save_with_hmac()

        except Exception as e:
            self._notify("error", "Erro", f"Erro ao adicionar entrada: {str(e)}")
            return False

    def _get_or_create_group(self, group_path: str):
        if not group_path or any(not part.strip() for part in group_path.split("/")):
            raise ValueError("O caminho do grupo KeePass é inválido.")
        parent = self.db.root_group
        for segment in group_path.split("/"):
            group = next(
                (child for child in parent.subgroups if child.name == segment),
                None,
            )
            parent = (
                group if group is not None else self.db.add_group(parent, segment)
            )
        return parent

    @staticmethod
    def _normalize_gallery_folder(folder_path: str) -> str:
        parts = [segment.strip() for segment in folder_path.split("/")]
        if not parts or any(not part or part in {".", ".."} for part in parts):
            raise ValueError("O caminho da pasta da galeria é inválido.")
        if any(any(ord(character) < 32 for character in part) for part in parts):
            raise ValueError("O nome da pasta contém caracteres inválidos.")
        return "/".join(parts)

    @staticmethod
    def _unique_gallery_title(group, title: str, excluded_entry=None) -> str:
        base = title.strip() or "Imagem"
        occupied = {
            entry.title.casefold()
            for entry in group.entries
            if entry is not excluded_entry
        }
        if base.casefold() not in occupied:
            return base
        counter = 2
        while f"{base} ({counter})".casefold() in occupied:
            counter += 1
        return f"{base} ({counter})"

    def create_gallery_folder(self, folder_path: str) -> bool:
        """Create a protected KeePass group for an image-gallery folder."""
        if not self.ensure_open():
            return False
        path = self._normalize_gallery_folder(folder_path)
        self._get_or_create_group(f"FortiCore Imagens/{path}")
        if not self._safe_save_with_hmac():
            raise OSError("Não foi possível salvar a nova pasta no cofre.")
        return True

    def get_gallery_folders(self) -> List[str]:
        if not self.ensure_open():
            return []
        root = next(
            (group for group in self.db.root_group.subgroups if group.name == "FortiCore Imagens"),
            None,
        )
        if root is None:
            return []

        folders = []

        def visit(group, prefix):
            for child in group.subgroups:
                path = f"{prefix}/{child.name}" if prefix else child.name
                folders.append(path)
                visit(child, path)

        visit(root, "")
        return folders

    def add_gallery_image(
        self,
        title: str,
        filename: str,
        image_data: bytes,
        metadata: Dict[str, str],
        original_data: Optional[bytes] = None,
    ):
        """Store image versions and protected metadata as KeePass attachments."""
        if not self.ensure_open():
            return None
        if not image_data:
            raise ValueError("A imagem selecionada está vazia.")
        if not filename or any(ord(character) < 32 for character in filename):
            raise ValueError("O nome do arquivo da imagem é inválido.")
        folder = metadata.get("gallery_folder", "").strip()
        group_path = "FortiCore Imagens"
        if folder:
            group_path += "/" + self._normalize_gallery_folder(folder)
        group = self._get_or_create_group(group_path)
        image_id = str(metadata.get("gallery_id") or secrets.token_hex(16))
        properties = {
            "forticore_kind": "image",
            "gallery_id": image_id,
            "gallery_filename": filename,
            "gallery_optimized_filename": filename,
            "gallery_original_filename": "",
            **metadata,
        }
        for key, value in properties.items():
            if value is not None:
                properties[key] = str(value)
        if original_data is not None and original_data != image_data:
            stem, extension = os.path.splitext(filename)
            properties["gallery_original_filename"] = f"{stem}.original{extension}"

        binary_ids = []
        entry = None
        try:
            optimized_binary = self.db.add_binary(
                image_data, compressed=True, protected=True
            )
            binary_ids.append(optimized_binary)
            original_binary = None
            if original_data is not None and original_data != image_data:
                original_binary = self.db.add_binary(
                    original_data, compressed=True, protected=True
                )
                binary_ids.append(original_binary)
            entry = self.db.add_entry(
                group,
                title=self._unique_gallery_title(group, title or filename),
                username="",
                password="",
                notes="",
            )
            for key, value in properties.items():
                if key and str(value).strip():
                    entry.set_custom_property(key, str(value), protect=True)
            entry.add_attachment(optimized_binary, filename)
            if original_binary is not None:
                entry.add_attachment(
                    original_binary, properties["gallery_original_filename"]
                )
            if not self._safe_save_with_hmac():
                raise OSError("Não foi possível salvar a imagem no cofre.")
            if self.read_gallery_image(entry, filename) != image_data:
                raise OSError(
                    "A imagem otimizada armazenada não passou pela verificação."
                )
            original_filename = properties["gallery_original_filename"]
            if original_filename and self.read_gallery_image(entry, original_filename) != original_data:
                raise OSError(
                    "A imagem original armazenada não passou pela verificação."
                )
            return entry
        except Exception:
            if entry is not None:
                self.db.delete_entry(entry)
            for binary_id in binary_ids:
                if not self.db.find_attachments(id=binary_id, first=True):
                    self.db.delete_binary(binary_id)
            self._safe_save_with_hmac()
            raise

    def get_gallery_images(self):
        if not self.ensure_open():
            return []
        images = []
        for entry in self.db.entries:
            properties = entry.custom_properties or {}
            if properties.get("forticore_kind") != "image":
                continue
            attachments = list(entry.attachments)
            if not attachments:
                continue
            optimized_filename = properties.get("gallery_optimized_filename", "")
            attachment = next(
                (
                    candidate
                    for candidate in attachments
                    if candidate.filename == optimized_filename
                ),
                attachments[0],
            )
            images.append(
                {
                    "id": properties.get("gallery_id", ""),
                    "entry": entry,
                    "attachment": attachment,
                    "attachments": attachments,
                    "title": entry.title,
                    "filename": attachment.filename,
                    "folder": properties.get("gallery_folder", ""),
                    "metadata": dict(properties),
                    "created": entry.ctime.isoformat() if entry.ctime else "",
                    "modified": entry.mtime.isoformat() if entry.mtime else "",
                }
            )
        return images

    def update_gallery_image(
        self,
        entry,
        title: Optional[str] = None,
        folder: Optional[str] = None,
        metadata: Optional[Dict[str, str]] = None,
    ) -> bool:
        """Rename or move an image and update its protected gallery metadata."""
        if not self.ensure_open():
            return False
        properties = entry.custom_properties or {}
        if properties.get("forticore_kind") != "image":
            raise ValueError("A entrada selecionada não é uma imagem da galeria.")
        target_group = entry.group
        if folder is not None:
            normalized = self._normalize_gallery_folder(folder) if folder.strip() else ""
            group_path = "FortiCore Imagens"
            if normalized:
                group_path += "/" + normalized
            target_group = self._get_or_create_group(group_path)
            entry.set_custom_property("gallery_folder", normalized, protect=True)
        if title is not None:
            entry.title = self._unique_gallery_title(
                target_group, title, excluded_entry=entry
            )
        if entry.group != target_group:
            self.db.move_entry(entry, target_group)
        if metadata:
            for key, value in metadata.items():
                if key.startswith(("gallery_", "image_")) and key not in {
                    "gallery_id",
                    "gallery_filename",
                    "gallery_optimized_filename",
                    "gallery_original_filename",
                }:
                    if key in (entry.custom_properties or {}):
                        entry.delete_custom_property(key)
                    if value is not None and str(value).strip():
                        entry.set_custom_property(key, str(value), protect=True)
        if not self._safe_save_with_hmac():
            raise OSError("Não foi possível atualizar a imagem no cofre.")
        return True

    def read_gallery_image(self, entry, filename: str) -> bytes:
        if not self.ensure_open():
            return b""
        if (entry.custom_properties or {}).get("forticore_kind") != "image":
            raise ValueError("A entrada selecionada não é uma imagem da galeria.")
        for attachment in entry.attachments:
            if attachment.filename == filename:
                return attachment.binary
        raise FileNotFoundError(f"Anexo de imagem não encontrado: {filename}")

    def get_contact_entries(self):
        if not self.ensure_open():
            return []
        contacts = []
        for entry in self.db.entries:
            properties = entry.custom_properties or {}
            if properties.get("forticore_kind") != "contact":
                continue
            contacts.append(
                {
                    "id": properties.get("contact_id", ""),
                    **{
                        field: properties.get(field, "")
                        for field in (
                            "first_name",
                            "last_name",
                            "phones",
                            "name",
                            "phone",
                            "email",
                            "company",
                            "category",
                            "address",
                            "notes",
                        )
                    },
                    "entry": entry,
                }
            )
        return contacts

    def delete_contact(self, entry) -> bool:
        if not self.ensure_open():
            return False
        if (entry.custom_properties or {}).get("forticore_kind") != "contact":
            raise ValueError("A entrada selecionada não é um contato do catálogo.")
        self.db.delete_entry(entry)
        if not self._safe_save_with_hmac():
            raise OSError("Não foi possível remover o contato do cofre.")
        return True

    def delete_gallery_image(self, entry) -> bool:
        if not self.ensure_open():
            return False
        if (entry.custom_properties or {}).get("forticore_kind") != "image":
            raise ValueError("A entrada selecionada não é uma imagem da galeria.")
        binary_ids = sorted(
            (attachment.id for attachment in entry.attachments), reverse=True
        )
        self.db.delete_entry(entry)
        for binary_id in binary_ids:
            if not self.db.find_attachments(id=binary_id, first=True):
                self.db.delete_binary(binary_id)
        if not self._safe_save_with_hmac():
            raise OSError("Não foi possível remover a imagem do cofre.")
        return True

    def search_entries(self, query: str) -> List[Dict]:
        """Busca entradas no cofre"""
        try:
            if not self.ensure_open():
                return []

            results = []
            query_lower = query.lower()

            for entry in self.db.entries:
                if self._is_catalog_entry(entry):
                    continue
                # Extrair propriedades personalizadas
                custom_props = {}
                protected_props = []
                if hasattr(entry, "custom_properties") and entry.custom_properties:
                    for k, v in entry.custom_properties.items():
                        custom_props[k] = v
                        try:
                            if entry.is_custom_property_protected(k):
                                protected_props.append(k)
                        except Exception:
                            pass

                custom_match = any(query_lower in str(v).lower() for v in custom_props.values())

                # Buscar em título, username, URL, notas e campos personalizados
                if (
                    query_lower in entry.title.lower()
                    or query_lower in (entry.username or "").lower()
                    or query_lower in (entry.url or "").lower()
                    or query_lower in (entry.notes or "").lower()
                    or custom_match
                ):

                    results.append(
                        {
                            "title": entry.title,
                            "username": entry.username or "",
                            "password": entry.password or "",
                            "url": entry.url or "",
                            "notes": entry.notes or "",
                            "created": entry.ctime.isoformat() if entry.ctime else "",
                            "modified": entry.mtime.isoformat() if entry.mtime else "",
                            "entry_object": entry,
                            "custom_properties": custom_props,
                            "protected_properties": protected_props,
                        }
                    )

            return results

        except Exception as e:
            self._notify("error", "Erro", f"Erro ao buscar entradas: {str(e)}")
            return []

    def get_all_entries(self) -> List[Dict]:
        """Retorna todas as entradas do cofre com seus campos personalizados"""
        try:
            if not self.ensure_open():
                return []

            results = []
            for entry in self.db.entries:
                if self._is_catalog_entry(entry):
                    continue
                # Pular entrada de metadados do sistema
                if entry.title == "📋 Metadados do Cofre":
                    continue

                custom_props = {}
                protected_props = []
                if hasattr(entry, "custom_properties") and entry.custom_properties:
                    for k, v in entry.custom_properties.items():
                        custom_props[k] = v
                        try:
                            if entry.is_custom_property_protected(k):
                                protected_props.append(k)
                        except Exception:
                            pass

                results.append(
                    {
                        "title": entry.title,
                        "username": entry.username or "",
                        "password": entry.password or "",
                        "url": entry.url or "",
                        "notes": entry.notes or "",
                        "created": entry.ctime.isoformat() if entry.ctime else "",
                        "modified": entry.mtime.isoformat() if entry.mtime else "",
                        "entry_object": entry,
                        "custom_properties": custom_props,
                        "protected_properties": protected_props,
                    }
                )

            return results

        except Exception as e:
            print(f"Erro ao obter entradas: {e}")
            return []

    @staticmethod
    def _is_catalog_entry(entry) -> bool:
        properties = entry.custom_properties or {}
        return properties.get("forticore_kind") in {"contact", "image"}

    def count_entries(self) -> int:
        """Conta o número de entradas (excluindo metadados)"""
        try:
            if not self.ensure_open():
                return 0

            return sum(
                1
                for entry in self.db.entries
                if entry.title != "📋 Metadados do Cofre"
                and not self._is_catalog_entry(entry)
            )
        except:
            return 0

    def update_entry(
        self,
        entry_object,
        title: str = None,
        username: str = None,
        password: str = None,
        url: str = None,
        notes: str = None,
        custom_properties: Optional[Dict[str, str]] = None,
        protected_properties: Optional[List[str]] = None,
    ) -> bool:
        """Atualiza uma entrada existente e seus campos personalizados"""
        try:
            if not self.ensure_open():
                return False

            # Atualizar campos se fornecidos
            if title is not None:
                entry_object.title = title
            if username is not None:
                entry_object.username = username
            if password is not None:
                entry_object.password = password
            if url is not None:
                entry_object.url = url
            if notes is not None:
                # Preservar metadados existentes e adicionar modificação
                timestamp = datetime.now().isoformat()
                if "--- Metadados ---" in notes:
                    # Atualizar metadados existentes
                    notes += f"\nModificado: {timestamp}"
                else:
                    # Adicionar novos metadados
                    notes += (
                        f"\n\n--- Metadados ---\nModificado: {timestamp}\n"
                        "FortiCore Sentinel 1.0 Beta"
                    )
                entry_object.notes = notes

            # Atualizar campos personalizados se fornecido
            if custom_properties is not None and hasattr(entry_object, "custom_properties"):
                current_keys = list(entry_object.custom_properties.keys())
                for old_key in current_keys:
                    if (
                        old_key not in custom_properties
                        or not str(custom_properties[old_key]).strip()
                    ):
                        try:
                            entry_object.delete_custom_property(old_key)
                        except Exception:
                            pass
                for k, v in custom_properties.items():
                    if k and str(v).strip():
                        is_prot = bool(protected_properties and k in protected_properties)
                        entry_object.set_custom_property(k, str(v), protect=is_prot)

            # CORREÇÃO: Usar salvamento seguro
            return self._safe_save_with_hmac()

        except Exception as e:
            self._notify("error", "Erro", f"Erro ao atualizar entrada: {str(e)}")
            return False

    def delete_entry(self, entry_object) -> bool:
        """Exclui uma entrada do cofre - VERSÃO CORRIGIDA"""
        try:
            if not self.ensure_open():
                return False

            # Mover para lixeira se disponível, senão deletar permanentemente
            if hasattr(self.db, "trash"):
                self.db.move_entry(entry_object, self.db.trash)
            else:
                self.db.delete_entry(entry_object)

            # CORREÇÃO: Usar salvamento seguro
            return self._safe_save_with_hmac()

        except Exception as e:
            self._notify("error", "Erro", f"Erro ao excluir entrada: {str(e)}")
            return False

    def backup_database(self, backup_path: str) -> bool:
        """Cria backup do banco de dados"""
        try:
            if not os.path.exists(self.db_path):
                return False

            if self.db and not self._safe_save_with_hmac():
                return False

            # Aguardar para garantir que o arquivo foi salvo
            time.sleep(0.2)
            self._copy_verified_backup(backup_path)
            return True

        except Exception as e:
            self._notify("error", "Erro", f"Erro ao fazer backup: {str(e)}")
            return False

    def restore_database(self, backup_path: str) -> bool:
        """Restaura somente backups com HMAC e chave verificáveis."""
        try:
            import tempfile

            if not os.path.exists(backup_path):
                self._notify("error", "Erro", "Arquivo de backup não encontrado!")
                return False

            if os.path.abspath(backup_path) == os.path.abspath(self.db_path):
                raise ValueError("Selecione um backup, não o arquivo do cofre atual.")

            backup_hmac_file = backup_path + ".hmac"
            backup_key_file = backup_path + ".hmac_key"
            if not os.path.exists(backup_hmac_file):
                raise FileNotFoundError("Assinatura HMAC do backup não encontrada.")

            key_path = (
                backup_key_file
                if os.path.exists(backup_key_file)
                else self.hmac_key_path
            )
            if not os.path.exists(key_path):
                raise FileNotFoundError("Chave HMAC do backup não encontrada.")

            with open(key_path, "rb") as f:
                backup_key = f.read()
            if len(backup_key) < 32:
                raise ValueError("Chave HMAC do backup inválida ou incompleta.")

            with open(backup_hmac_file, "r", encoding="utf-8") as f:
                expected_backup_hmac = f.read().strip()
            if len(expected_backup_hmac) != 64:
                raise ValueError("Assinatura HMAC do backup inválida.")

            with open(backup_path, "rb") as f:
                backup_data = f.read()
            calculated_hmac = hmac.new(
                backup_key, backup_data, hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(calculated_hmac, expected_backup_hmac):
                self._notify(
                    "error",
                    "Falha de Integridade",
                    "O arquivo de backup falhou na verificação de integridade HMAC! Restauração cancelada."
                )
                return False

            staged_files = []
            replacements = []
            try:
                for source_path, destination_path in (
                    (backup_path, self.db_path),
                    (backup_hmac_file, self.db_path + ".hmac"),
                ):
                    with tempfile.NamedTemporaryFile(
                        dir=self.pasta_cofre, delete=False
                    ) as staged:
                        staged_path = staged.name
                    staged_files.append(staged_path)
                    shutil.copy2(source_path, staged_path)
                    replacements.append((staged_path, destination_path))

                if os.path.exists(backup_key_file):
                    with tempfile.NamedTemporaryFile(
                        dir=self.pasta_cofre, delete=False
                    ) as staged:
                        staged_path = staged.name
                    staged_files.append(staged_path)
                    shutil.copy2(backup_key_file, staged_path)
                    replacements.append((staged_path, self.hmac_key_path))

                self.close_database()
                for staged_path, destination_path in replacements:
                    os.replace(staged_path, destination_path)
                    staged_files.remove(staged_path)
            finally:
                for staged_path in staged_files:
                    if os.path.exists(staged_path):
                        os.remove(staged_path)

            if not self._verify_database_integrity():
                raise OSError("A integridade do cofre restaurado não foi confirmada.")

            self._notify(
                "info", "Sucesso", "Cofre restaurado com sucesso a partir do backup!"
            )
            return True

        except Exception as e:
            self._notify("error", "Erro", f"Erro ao restaurar backup: {str(e)}")
            return False

    def change_master_password(self, new_password: str) -> bool:
        """Altera a senha mestra do cofre"""
        try:
            if not self.ensure_open():
                return False

            if len(new_password) < 8:
                self._notify(
                    "error",
                    "Erro", "Nova senha deve ter pelo menos 8 caracteres!"
                )
                return False

            # Alterar senha
            self.db.password = new_password

            # CORREÇÃO: Usar salvamento seguro
            if self._safe_save_with_hmac():
                # Atualizar senha em memória APENAS se salvamento foi bem-sucedido
                self.master_password = new_password
                return True
            else:
                return False

        except Exception as e:
            self._notify("error", "Erro", f"Erro ao alterar senha: {str(e)}")
            return False

    def get_database_stats(self) -> Dict:
        """Retorna estatísticas do banco de dados"""
        try:
            if not self.ensure_open():
                return {
                    "total_entries": 0,
                    "total_groups": 0,
                    "database_size": 0,
                    "integrity_verified": False,
                    "created": None,
                    "last_modified": None,
                }

            stats = {
                "total_entries": len(
                    [
                        e
                        for e in self.db.entries
                        if e.title != "📋 Metadados do Cofre"
                        and not self._is_catalog_entry(e)
                    ]
                ),
                "total_groups": len(self.db.groups),
                "database_size": (
                    os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0
                ),
                "integrity_verified": self._verify_database_integrity(),
                "created": None,
                "last_modified": None,
            }

            # Tentar obter datas dos metadados
            for entry in self.db.entries:
                if entry.title == "📋 Metadados do Cofre":
                    if entry.notes and "Criado em:" in entry.notes:
                        # Extrair data de criação das notas
                        for line in entry.notes.split("\n"):
                            if line.startswith("Criado em:"):
                                stats["created"] = line.replace(
                                    "Criado em:", ""
                                ).strip()
                                break
                    break

            # Data de última modificação do arquivo
            if os.path.exists(self.db_path):
                mtime = os.path.getmtime(self.db_path)
                stats["last_modified"] = datetime.fromtimestamp(mtime).isoformat()

            return stats

        except Exception as e:
            print(f"Erro ao obter estatísticas: {e}")
            return {
                "total_entries": 0,
                "total_groups": 0,
                "database_size": 0,
                "integrity_verified": False,
                "created": None,
                "last_modified": None,
            }

    def close_database(self):
        """Fecha o banco de dados e limpa senha da memória - VERSÃO CORRIGIDA"""
        save_succeeded = True
        if self.db:
            try:
                # CORREÇÃO: Salvar uma última vez antes de fechar
                save_succeeded = self._safe_save_with_hmac()
                if not save_succeeded:
                    self._notify(
                        "error",
                        "Falha ao bloquear cofre",
                        "Não foi possível confirmar o salvamento final do cofre.",
                    )

                # Aguardar um pouco para garantir que tudo foi salvo
                time.sleep(0.2)

            except Exception as e:
                print(f"Erro ao salvar antes de fechar: {e}")
            finally:
                self.db = None

        self.master_password = None
        self._pending_save = False

        if not self._close_auth_session():
            save_succeeded = False
        return save_succeeded

    def is_database_locked(self) -> bool:
        """Verifica se o banco está travado (fechado)"""
        return self.db is None

    def export_to_csv(self, csv_path: str) -> bool:
        """Exporta entradas para CSV (sem senhas por segurança)"""
        try:
            if not self.ensure_open():
                return False

            import csv

            entries = self.get_all_entries()

            with open(csv_path, "w", newline="", encoding="utf-8") as csvfile:
                fieldnames = ["title", "username", "url", "created", "modified"]
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

                writer.writeheader()
                for entry in entries:
                    writer.writerow(
                        {
                            "title": entry["title"],
                            "username": entry["username"],
                            "url": entry["url"],
                            "created": (
                                entry["created"][:10] if entry["created"] else ""
                            ),  # Só a data
                            "modified": (
                                entry["modified"][:10] if entry["modified"] else ""
                            ),
                        }
                    )

            return True

        except Exception as e:
            self._notify("error", "Erro", f"Erro ao exportar: {str(e)}")
            return False

    def import_from_csv(self, csv_path: str) -> bool:
        """Importa entradas de arquivo CSV - VERSÃO CORRIGIDA"""
        try:
            if not self.ensure_open():
                return False

            import csv

            imported_count = 0
            errors = []

            with open(csv_path, "r", newline="", encoding="utf-8") as csvfile:
                # Detectar automaticamente o delimitador
                sample = csvfile.read(1024)
                csvfile.seek(0)
                sniffer = csv.Sniffer()
                delimiter = sniffer.sniff(sample).delimiter

                reader = csv.DictReader(csvfile, delimiter=delimiter)

                # Verificar se tem as colunas necessárias
                required_columns = ["title"]

                if not any(col in reader.fieldnames for col in required_columns):
                    self._notify(
                        "error",
                        "Erro", "CSV deve conter pelo menos uma coluna 'title'!"
                    )
                    return False

                # CORREÇÃO: Coletar todas as entradas primeiro, depois salvar uma vez
                entries_to_add = []

                for row_num, row in enumerate(reader, start=2):
                    try:
                        # Limpar dados
                        title = str(row.get("title", "")).strip()
                        username = str(row.get("username", "")).strip()
                        password = str(row.get("password", "")).strip()
                        url = str(row.get("url", "")).strip()
                        notes = str(row.get("notes", "")).strip()

                        # Título é obrigatório
                        if not title:
                            errors.append(f"Linha {row_num}: Título vazio")
                            continue

                        # Adicionar prefixo de importação
                        title = f"[CSV] {title}"

                        # Adicionar metadados às notas
                        import_notes = f"Importado de CSV em {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                        if notes:
                            import_notes = f"{notes}\n\n{import_notes}"

                        entries_to_add.append(
                            {
                                "title": title,
                                "username": username,
                                "password": password,
                                "url": url,
                                "notes": import_notes,
                            }
                        )

                    except Exception as e:
                        errors.append(f"Linha {row_num}: Erro - {str(e)}")
                        continue

                # CORREÇÃO: Adicionar todas as entradas e salvar UMA vez
                if entries_to_add:
                    # Encontrar ou criar grupo principal
                    main_group = None
                    for group in self.db.groups:
                        if group.name == "FortiCore Senhas":
                            main_group = group
                            break

                    if not main_group:
                        main_group = self.db.add_group(
                            self.db.root_group, "FortiCore Senhas"
                        )

                    # Adicionar todas as entradas
                    for entry_data in entries_to_add:
                        try:
                            timestamp = datetime.now().isoformat()
                            enhanced_notes = (
                                f"{entry_data['notes']}\n\n--- Metadados ---\n"
                                f"Criado: {timestamp}\nFortiCore Sentinel 1.0 Beta"
                            )

                            self.db.add_entry(
                                main_group,
                                title=entry_data["title"],
                                username=entry_data["username"],
                                password=entry_data["password"],
                                url=entry_data["url"],
                                notes=enhanced_notes,
                            )
                            imported_count += 1
                        except Exception as e:
                            errors.append(
                                f"Erro ao adicionar '{entry_data['title']}': {str(e)}"
                            )

                    # CORREÇÃO: Salvar UMA ÚNICA VEZ após todas as adições
                    if not self._safe_save_with_hmac():
                        self._notify(
                            "error",
                            "Erro", "Falha ao salvar entradas importadas!"
                        )
                        return False

            # Mostrar resultado
            result_msg = f"Importadas {imported_count} entradas com sucesso!"
            if errors:
                result_msg += f"\n\nErros encontrados:\n" + "\n".join(
                    errors[:5]
                )  # Mostrar só os primeiros 5 erros
                if len(errors) > 5:
                    result_msg += f"\n... e mais {len(errors) - 5} erros."

            self._notify("info", "Importação CSV", result_msg)
            return imported_count > 0

        except Exception as e:
            self._notify("error", "Erro", f"Erro na importação CSV: {str(e)}")
            return False

    def import_from_old_system(self, old_dados_file: str, old_key_file: str) -> bool:
        """Importa dados do sistema antigo (cripto_cofre)"""
        try:
            if not self.ensure_open():
                return False

            # Importar módulo antigo temporariamente
            import json
            import base64
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
            from cryptography.hazmat.primitives import padding
            from cryptography.hazmat.backends import default_backend

            # Ler chave antiga
            with open(old_key_file, "rb") as f:
                old_key = f.read()

            # Ler dados antigos
            with open(old_dados_file, "r") as f:
                old_data = json.load(f)

            # Descriptografar e importar
            backend = default_backend()
            imported_count = 0

            # CORREÇÃO: Coletar entradas primeiro, salvar depois
            entries_to_add = []

            for keyword, encrypted_entries in old_data.items():
                for encrypted_entry in encrypted_entries:
                    try:
                        # Descriptografar entrada antiga
                        dado_bytes = base64.b64decode(encrypted_entry)
                        iv = dado_bytes[:16]
                        criptografado = dado_bytes[16:]

                        cipher = Cipher(
                            algorithms.AES(old_key), modes.CBC(iv), backend=backend
                        )
                        decryptor = cipher.decryptor()
                        dados_preenchidos = (
                            decryptor.update(criptografado) + decryptor.finalize()
                        )

                        unpadder = padding.PKCS7(128).unpadder()
                        decrypted_data = (
                            unpadder.update(dados_preenchidos) + unpadder.finalize()
                        ).decode()

                        # Tentar fazer parse se for JSON
                        try:
                            parsed_data = json.loads(decrypted_data)
                            password = parsed_data.get("senha", decrypted_data)
                            old_notes = f"Importado do sistema antigo\n{decrypted_data}"
                        except:
                            password = decrypted_data
                            old_notes = "Importado do sistema antigo"

                        entries_to_add.append(
                            {
                                "title": f"[IMPORTADO] {keyword}",
                                "username": "Usuário Importado",
                                "password": password,
                                "url": "",
                                "notes": old_notes,
                            }
                        )

                    except Exception as e:
                        print(f"Erro ao importar entrada: {e}")
                        continue

            # CORREÇÃO: Adicionar todas as entradas e salvar UMA vez
            if entries_to_add:
                # Encontrar ou criar grupo principal
                main_group = None
                for group in self.db.groups:
                    if group.name == "FortiCore Senhas":
                        main_group = group
                        break

                if not main_group:
                    main_group = self.db.add_group(
                        self.db.root_group, "FortiCore Senhas"
                    )

                # Adicionar todas as entradas
                for entry_data in entries_to_add:
                    try:
                        timestamp = datetime.now().isoformat()
                        enhanced_notes = (
                            f"{entry_data['notes']}\n\n--- Metadados ---\n"
                            f"Criado: {timestamp}\nFortiCore Sentinel 1.0 Beta"
                        )

                        self.db.add_entry(
                            main_group,
                            title=entry_data["title"],
                            username=entry_data["username"],
                            password=entry_data["password"],
                            url=entry_data["url"],
                            notes=enhanced_notes,
                        )
                        imported_count += 1
                    except Exception as e:
                        print(f"Erro ao adicionar entrada importada: {e}")

                # CORREÇÃO: Salvar UMA ÚNICA VEZ
                if self._safe_save_with_hmac():
                    self._notify(
                        "info",
                        "Importação",
                        f"Importadas {imported_count} entradas do sistema antigo!",
                    )
                    return True
                else:
                    self._notify(
                        "error", "Erro", "Falha ao salvar entradas importadas!"
                    )
                    return False
            else:
                self._notify("info", "Importação", "Nenhuma entrada foi importada.")
                return False

        except Exception as e:
            self._notify("error", "Erro", f"Erro na importação: {str(e)}")
            return False
