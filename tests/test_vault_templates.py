"""
Testes unitários para o cadastro flexível de modelos e campos personalizados no KeePass
"""

import os
import pytest
from unittest.mock import patch
from core.keepass_manager import KeePassManager
from ui.tabs.vault_tab import ENTRY_TEMPLATES


@pytest.fixture
def temp_vault_dir(tmp_path):
    vault_dir = tmp_path / "temp_cofre"
    vault_dir.mkdir()
    return str(vault_dir)


def test_entry_templates_definition():
    """Valida se todos os modelos requeridos estão definidos com estrutura correta"""
    expected_templates = ["login", "document", "finance", "license", "secure_note"]
    for t_key in expected_templates:
        assert t_key in ENTRY_TEMPLATES
        tpl = ENTRY_TEMPLATES[t_key]
        assert "name" in tpl
        assert "icon" in tpl
        assert "description" in tpl
        assert "fields" in tpl
        assert len(tpl["fields"]) > 0


def test_create_entry_with_custom_and_protected_properties(temp_vault_dir):
    """Testa criação e recuperação de entrada com campos personalizados e protegidos"""
    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaForte@987"):

        manager = KeePassManager()
        assert manager.create_database() is True

        # 1. Adicionar entrada de Documento Pessoal
        custom_doc = {
            "entry_type": "document",
            "cpf": "123.456.789-00",
            "rg": "12.345.678-9 SSP",
            "orgao": "SSP/SP",
        }
        protected_doc = ["cpf"]

        success = manager.add_entry(
            title="Meu CPF & RG",
            username="João da Silva",
            password="",
            url="https://servicos.receita.fazenda.gov.br",
            notes="Documentos pessoais digitalizados",
            custom_properties=custom_doc,
            protected_properties=protected_doc,
        )
        assert success is True

        # 2. Adicionar entrada Financeira
        custom_fin = {
            "entry_type": "finance",
            "card_number": "4111 2222 3333 4444",
            "cvv": "789",
            "pix_key": "joao@email.com",
        }
        protected_fin = ["cvv"]

        success = manager.add_entry(
            title="Cartão Nubank Ultravioleta",
            username="Nubank",
            password="PIN_SECRETO_1234",
            url="https://nubank.com.br",
            notes="Cartão de crédito pessoal",
            custom_properties=custom_fin,
            protected_properties=protected_fin,
        )
        assert success is True

        # 3. Ler entradas e validar integridade e campos protegidos
        entries = manager.get_all_entries()
        assert len(entries) == 2

        # Validar Documento
        doc_entry = next((e for e in entries if e["title"] == "Meu CPF & RG"), None)
        assert doc_entry is not None
        assert doc_entry["custom_properties"]["cpf"] == "123.456.789-00"
        assert "cpf" in doc_entry["protected_properties"]
        assert doc_entry["custom_properties"]["rg"] == "12.345.678-9 SSP"

        # Validar Finanças
        fin_entry = next((e for e in entries if e["title"] == "Cartão Nubank Ultravioleta"), None)
        assert fin_entry is not None
        assert fin_entry["password"] == "PIN_SECRETO_1234"
        assert fin_entry["custom_properties"]["cvv"] == "789"
        assert "cvv" in fin_entry["protected_properties"]
        assert fin_entry["custom_properties"]["card_number"] == "4111 2222 3333 4444"

        # 4. Validar busca considerando campos personalizados
        res_cpf = manager.search_entries("123.456")
        assert len(res_cpf) == 1
        assert res_cpf[0]["title"] == "Meu CPF & RG"

        res_pix = manager.search_entries("joao@email.com")
        assert len(res_pix) == 1
        assert res_pix[0]["title"] == "Cartão Nubank Ultravioleta"


def test_update_entry_custom_properties(temp_vault_dir):
    """Testa atualização de propriedades personalizadas em entrada existente"""
    with patch("core.keepass_manager.get_pasta_cofre", return_value=temp_vault_dir), \
         patch("tkinter.messagebox.showinfo"), \
         patch("core.keepass_manager.KeePassManager._get_master_password", return_value="SenhaForte@987"):

        manager = KeePassManager()
        assert manager.create_database() is True

        # Adicionar entrada inicial
        manager.add_entry(
            title="Licença Software",
            username="admin",
            password="OLD-KEY",
            custom_properties={"license_key": "OLD-KEY-123", "version": "1.0"},
            protected_properties=["license_key"],
        )

        entry = manager.get_all_entries()[0]
        assert entry["custom_properties"]["license_key"] == "OLD-KEY-123"

        # Atualizar propriedades
        updated = manager.update_entry(
            entry["entry_object"],
            title="Licença Software Pro",
            custom_properties={"license_key": "NEW-KEY-999", "version": "2.0", "seats": "5"},
            protected_properties=["license_key"],
        )
        assert updated is True

        refreshed = manager.get_all_entries()[0]
        assert refreshed["title"] == "Licença Software Pro"
        assert refreshed["custom_properties"]["license_key"] == "NEW-KEY-999"
        assert refreshed["custom_properties"]["seats"] == "5"
        assert "license_key" in refreshed["protected_properties"]
