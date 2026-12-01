import sys
import string
import pytest
from unittest.mock import MagicMock
import gerador_de_senha as root_gen
import assets.gerador_de_senha as asset_gen


def test_generator_no_random_module():
    """Garante que secrets é utilizado e random não é importado nos geradores."""
    import inspect
    for module in [root_gen, asset_gen]:
        source = inspect.getsource(module)
        assert "import secrets" in source
        assert "import random" not in source
        assert "random." not in source


def test_password_length_without_keyword():
    """Testa se o comprimento gerado é exatamente o solicitado sem keyword."""
    for length in [8, 12, 16, 24, 32]:
        pwd_root = root_gen.generate_password(password_length=length)
        pwd_asset = asset_gen.generate_password(password_length=length)
        assert len(pwd_root) == length
        assert len(pwd_asset) == length


def test_password_length_with_keyword():
    """Testa se o comprimento gerado respeita o slider mesmo com keyword."""
    keyword = "chave"
    for length in [12, 16, 20]:
        pwd_root = root_gen.generate_password(keyword=keyword, password_length=length)
        pwd_asset = asset_gen.generate_password(keyword=keyword, password_length=length)
        assert len(pwd_root) == length
        assert len(pwd_asset) == length
        assert keyword in pwd_root
        assert keyword in pwd_asset


def test_password_keyword_longer_than_slider():
    """Rejeita uma palavra que não cabe no comprimento solicitado."""
    long_keyword = "super_longa_palavra_chave_2026"
    for module in [root_gen, asset_gen]:
        with pytest.raises(ValueError, match="maior que o comprimento"):
            module.generate_password(keyword=long_keyword, password_length=10)


def test_keyword_is_preserved_and_surrounded_by_random_characters():
    for module in [root_gen, asset_gen]:
        password = module.generate_password(
            keyword="Lucas",
            password_length=20,
            uppercase_var=False,
            lowercase_var=False,
            numbers_var=True,
            symbols_var=True,
        )
        assert len(password) == 20
        assert password.count("Lucas") == 1
        prefix, suffix = password.split("Lucas")
        assert prefix + suffix
        assert all(
            char.isdigit() or char in string.punctuation
            for char in prefix + suffix
        )


def test_keyword_requires_random_characters_on_both_sides():
    for module in [root_gen, asset_gen]:
        with pytest.raises(ValueError, match="antes e depois"):
            module.generate_password(
                keyword="tamanho",
                password_length=8,
                uppercase_var=False,
                lowercase_var=False,
                numbers_var=True,
                symbols_var=False,
            )

        password = module.generate_password(
            keyword="tamanho",
            password_length=9,
            uppercase_var=False,
            lowercase_var=False,
            numbers_var=True,
            symbols_var=False,
        )
        prefix, suffix = password.split("tamanho")
        assert len(password) == 9
        assert prefix.isdigit()
        assert suffix.isdigit()


def test_remove_duplicates_guarantee():
    """Testa que remove_duplicates=True nunca produz caracteres repetidos."""
    # Sem keyword
    for length in [10, 16, 20]:
        pwd = root_gen.generate_password(remove_duplicates=True, password_length=length)
        assert len(pwd) == len(set(pwd))  # Todos os caracteres são únicos
        assert len(pwd) == length

    # Uma palavra repetida não pode ser preservada com a opção de não repetir.
    keyword_rep = "araraquara"
    with pytest.raises(ValueError, match="contém caracteres repetidos"):
        root_gen.generate_password(
            keyword=keyword_rep,
            remove_duplicates=True,
            password_length=16,
        )

    pwd_kw = root_gen.generate_password(
        keyword="arq",
        remove_duplicates=True,
        password_length=16,
    )
    assert len(pwd_kw) == len(set(pwd_kw))
    assert "arq" in pwd_kw


def test_character_filters():
    """Testa filtros de caracteres personalizados."""
    # Apenas dígitos
    pwd_digits = root_gen.generate_password(
        custom_password=True,
        uppercase_var=False,
        lowercase_var=False,
        numbers_var=True,
        symbols_var=False,
        password_length=10
    )
    assert pwd_digits.isdigit()
    assert len(pwd_digits) == 10

    # Nenhuma opção selecionada
    for module in [root_gen, asset_gen]:
        with pytest.raises(ValueError, match="conjunto de caracteres"):
            module.generate_password(
                custom_password=True,
                uppercase_var=False,
                lowercase_var=False,
                numbers_var=False,
                symbols_var=False,
                password_length=10,
            )


def test_no_repeat_mode_rejects_impossible_requested_length():
    for module in [root_gen, asset_gen]:
        with pytest.raises(ValueError, match="caracteres únicos disponíveis"):
            module.generate_password(
                keyword="",
                uppercase_var=False,
                lowercase_var=False,
                numbers_var=True,
                symbols_var=False,
                remove_duplicates=True,
                password_length=11,
            )


def test_generator_ui_copies_and_saves_the_displayed_password(monkeypatch):
    from ui.tabs import password_generator_tab as generator_tab

    tab = generator_tab.PasswordGeneratorTab.__new__(
        generator_tab.PasswordGeneratorTab
    )
    displayed_password = "A1!Lucas9x"
    tab.senha_gerada = MagicMock()
    tab.senha_gerada.get.return_value = displayed_password
    tab.clipboard_manager = MagicMock()
    tab.keepass_manager = MagicMock()
    tab.keepass_manager.add_entry.return_value = True
    tab.keyword_var = MagicMock()
    tab.keyword_var.get.return_value = "Conta Lucas"
    tab.mensagem_var = MagicMock()
    tab.status_bar = MagicMock()
    tab.tab_frame = MagicMock()

    monkeypatch.setattr(generator_tab, "verificar_apenas_2fa", lambda _parent: True)
    monkeypatch.setattr(generator_tab, "show_info", lambda *args, **kwargs: None)

    tab.copy_password()
    tab.save_to_vault()

    tab.clipboard_manager.copy.assert_called_once_with(
        displayed_password, sensitive=True
    )
    assert tab.keepass_manager.add_entry.call_args.kwargs["password"] == displayed_password


def test_generator_ui_plays_only_for_user_requested_generation(monkeypatch):
    from ui.tabs import password_generator_tab as generator_tab

    tab = generator_tab.PasswordGeneratorTab.__new__(
        generator_tab.PasswordGeneratorTab
    )
    tab.keyword_var = MagicMock()
    tab.keyword_var.get.return_value = ""
    tab.custom_password_var = MagicMock()
    tab.custom_password_var.get.return_value = True
    tab.uppercase_var = MagicMock()
    tab.uppercase_var.get.return_value = True
    tab.lowercase_var = MagicMock()
    tab.lowercase_var.get.return_value = True
    tab.numbers_var = MagicMock()
    tab.numbers_var.get.return_value = True
    tab.symbols_var = MagicMock()
    tab.symbols_var.get.return_value = True
    tab.remove_duplicates_var = MagicMock()
    tab.remove_duplicates_var.get.return_value = False
    tab.password_length_var = MagicMock()
    tab.password_length_var.get.return_value = 16
    tab.senha_gerada = MagicMock()
    tab.strength_progress = MagicMock()
    tab.strength_label = MagicMock()
    tab.mensagem_var = MagicMock()
    tab.status_bar = MagicMock()
    tab.tab_frame = MagicMock()

    monkeypatch.setattr(
        generator_tab.gerador_de_senha,
        "generate_password",
        lambda *_args: "A1!bcdefghijklmn",
    )
    monkeypatch.setattr(generator_tab, "update_status", lambda *_args: None)
    play_sound = MagicMock()
    monkeypatch.setattr(generator_tab, "play_sound", play_sound)

    tab.generate_password(notify_sound=False)
    play_sound.assert_not_called()
    tab.generate_password()
    play_sound.assert_called_once_with("password_generated")
