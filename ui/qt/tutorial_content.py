"""Tutorial step definitions and structured guidance for FortiCore Sentinel."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class TutorialStep:
    """A single contextual onboarding or tutorial step."""

    step_id: str
    title: str
    content: str
    target_attr: Optional[str] = None
    mascot_key: Optional[str] = None  # None -> defaults to professor
    position_hint: str = "auto"  # 'auto', 'top', 'bottom', 'left', 'right', 'center'
    fallback_text: Optional[str] = None
    fallback_target_attr: Optional[str] = None
    demo_action: Optional[str] = None


# Official tutorial steps for each supported page
TUTORIAL_DEFINITIONS: Dict[str, List[TutorialStep]] = {
    "vault": [
        TutorialStep(
            step_id="vault_intro",
            title="Bem-vindo ao Cofre de Senhas (Demonstração)",
            content=(
                "Você está vendo o Cofre Demonstrativo com exemplos 100% fictícios, "
                "criados apenas em memória para este tutorial. Suas senhas reais e o "
                "arquivo KeePass (KDBX 4 / Argon2id) permanecem totalmente isolados."
            ),
            target_attr="hero",
            mascot_key="passwords",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="vault_categories",
            title="Organização das Categorias",
            content=(
                "Use o painel de categorias para filtrar suas entradas por Login, "
                "Documento, Finanças, Licença ou Nota segura. Clique em uma categoria "
                "fictícia para observar a filtragem imediata."
            ),
            target_attr="category_panel",
            mascot_key="professor",
            position_hint="right",
        ),
        TutorialStep(
            step_id="vault_accounts_list",
            title="Lista de Contas",
            content=(
                "A lista central exibe os registros do cofre com tipo, serviço, usuário "
                "e data de modificação. Selecione qualquer conta demonstrativa para "
                "inspecionar seus dados ou dê um duplo clique para abrir os detalhes."
            ),
            target_attr="list_panel",
            fallback_target_attr="table",
            mascot_key="professor",
            position_hint="right",
            demo_action="ensure_entry_selected",
        ),
        TutorialStep(
            step_id="vault_credentials",
            title="Campos de Usuário e Senha",
            content=(
                "Aqui ficam o e-mail/usuário e a senha da conta selecionada. Por segurança, "
                "a senha inicia oculta, podendo ser revelada pelo botão de visualização ou "
                "copiada com limpeza automática da área de transferência."
            ),
            target_attr="credentials_panel",
            fallback_target_attr="detail_panel",
            mascot_key="professor",
            position_hint="left",
            demo_action="ensure_entry_selected",
            fallback_text="Selecione uma conta demonstrativa na lista para exibir os campos de usuário e senha.",
        ),
        TutorialStep(
            step_id="vault_details",
            title="Visualização dos Detalhes",
            content=(
                "O painel lateral e o botão 'Ver detalhes' apresentam o endereço do site, "
                "anotações e campos personalizados protegidos. Clique em 'Ver detalhes' ou "
                "em uma conta fictícia para testar a visualização."
            ),
            target_attr="detail_panel",
            mascot_key="professor",
            position_hint="left",
            demo_action="ensure_entry_selected",
        ),
        TutorialStep(
            step_id="vault_search",
            title="Funcionamento da Pesquisa",
            content=(
                "Digite o nome de um serviço, e-mail ou usuário neste campo e pressione "
                "Enter (ou clique em 'Buscar') para localizar rapidamente qualquer conta."
            ),
            target_attr="search_entry",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="vault_add",
            title="Adicionar Nova Conta",
            content=(
                "Clique em 'Nova Senha' para cadastrar credenciais com categoria, URL, "
                "notas e campos extras. Durante a demonstração, novos itens são simulados "
                "apenas em memória e descartados ao encerrar o tutorial."
            ),
            target_attr="add_button",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="vault_edit",
            title="Editar Entradas",
            content=(
                "Com uma conta selecionada, o botão 'Editar' abre o formulário de edição. "
                "No ambiente demonstrativo, você pode testar a edição sem modificar nada "
                "no arquivo KDBX real."
            ),
            target_attr="edit_button",
            fallback_target_attr="detail_panel",
            mascot_key="professor",
            position_hint="left",
            demo_action="ensure_entry_selected",
        ),
        TutorialStep(
            step_id="vault_delete",
            title="Excluir Entradas",
            content=(
                "O botão 'Excluir' remove uma credencial após confirmação explícita. "
                "Durante o tutorial, clicar em excluir explica o comportamento e simula "
                "a remoção apenas na lista fictícia em memória."
            ),
            target_attr="delete_button",
            fallback_target_attr="detail_panel",
            mascot_key="professor",
            position_hint="left",
            demo_action="ensure_entry_selected",
        ),
        TutorialStep(
            step_id="vault_backup",
            title="Backup e Restauração",
            content=(
                "Use 'Backup' para exportar uma cópia criptografada (.kdbx) verificada por "
                "HMAC e 'Restaurar' para recuperar um backup salvo. Na demonstração, essas "
                "ações apenas explicam o processo sem alterar arquivos."
            ),
            target_attr="backup_controls",
            fallback_target_attr="backup_button",
            mascot_key="professor",
            position_hint="bottom",
        ),
    ],
    "password": [
        TutorialStep(
            step_id="generator_intro",
            title="Gerador de Alta Entropia",
            content=(
                "Gere senhas fortes, imprevisíveis e em total conformidade "
                "com as diretrizes do NIST SP 800-63B, totalmente em memória local."
            ),
            target_attr="result_card",
            mascot_key="passwords",
            position_hint="center",
        ),
        TutorialStep(
            step_id="generator_button",
            title="Gerar Nova Senha",
            content=(
                "Clique em 'Gerar novamente' a qualquer momento para obter instantaneamente "
                "uma combinação nova de alta segurança criptográfica."
            ),
            target_attr="generate_button",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="generator_length",
            title="Comprimento da Senha",
            content=(
                "Ajuste o controle deslizante para escolher o tamanho da senha. "
                "Recomendamos pelo menos 16 a 24 caracteres para serviços críticos."
            ),
            target_attr="length_slider",
            mascot_key="professor",
            position_hint="top",
            fallback_text="Ajuste o número de caracteres nas opções para aumentar a entropia da senha.",
        ),
        TutorialStep(
            step_id="generator_options",
            title="Seleção de Caracteres",
            content=(
                "Personalize quais conjuntos incluir: maiúsculas, minúsculas, números "
                "e caracteres especiais. Você também pode incluir uma palavra personalizada."
            ),
            target_attr="options_card",
            mascot_key="professor",
            position_hint="top",
        ),
        TutorialStep(
            step_id="generator_strength",
            title="Avaliação da Senha",
            content=(
                "Acompanhe o medidor de força e a estimativa de entropia em bits, "
                "garantindo que sua senha resista a ataques modernos de força bruta."
            ),
            target_attr="strength_progress",
            fallback_target_attr="strength_label",
            mascot_key="professor",
            position_hint="bottom",
            fallback_text="O medidor de qualidade avalia visualmente a robustez da sua nova senha.",
        ),
        TutorialStep(
            step_id="generator_save",
            title="Salvamento Direto no Cofre",
            content=(
                "Gostou da senha gerada? Clique em 'Salvar esta senha no cofre' "
                "para armazená-la diretamente sem precisar digitar ou copiar."
            ),
            target_attr="save_button",
            mascot_key="professor",
            position_hint="top",
        ),
    ],
    "images": [
        TutorialStep(
            step_id="images_intro",
            title="Fotos e Mídias Protegidas",
            content=(
                "Armazene fotos, recibos e documentos gráficos dentro do cofre KeePass. "
                "Nenhum arquivo temporário é deixado desprotegido em disco."
            ),
            target_attr="views",
            mascot_key="photos",
            position_hint="center",
        ),
        TutorialStep(
            step_id="images_import",
            title="Importação e Otimização",
            content=(
                "Importe imagens usando otimização sem perdas (lossless) para fidelidade total "
                "ou com perdas (lossy) para economizar espaço de armazenamento."
            ),
            target_attr="import_button",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="images_organize",
            title="Pastas e Organização",
            content=(
                "Crie pastas personalizadas e organize suas mídias por categorias "
                "como Documentos, Recibos, Cartões e Pessoais."
            ),
            target_attr="folder_button",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="images_filters",
            title="Pesquisa e Filtros",
            content=(
                "Encontre mídias por nome, pasta, categoria ou visualize "
                "apenas potenciais imagens duplicadas para manter o cofre limpo."
            ),
            target_attr="search_entry",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="images_viewer",
            title="Visualizador Seguro Integrado",
            content=(
                "Dê um duplo clique ou use 'Visualizar' para inspecionar fotos em tamanho real "
                "com zoom e rotação sem decodificar arquivos para a pasta temporária."
            ),
            target_attr="view_button",
            mascot_key="professor",
            position_hint="bottom",
        ),
    ],
    "contacts": [
        TutorialStep(
            step_id="contacts_intro",
            title="Catálogo Telefônico Seguro",
            content=(
                "Guarde seus contatos pessoais, telefones, e-mails e notas confidenciais "
                "criptografados localmente sob a proteção do seu cofre."
            ),
            target_attr="table",
            mascot_key="contacts",
            position_hint="center",
        ),
        TutorialStep(
            step_id="contacts_add",
            title="Cadastro de Novos Contatos",
            content=(
                "Cadastre contatos completos com múltiplos números telefônicos, "
                "e-mail, endereço comercial e observações seguras."
            ),
            target_attr="add_button",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="contacts_search",
            title="Pesquisa Rápida",
            content=(
                "Filtre instantaneamente por nome, telefone, empresa ou categoria "
                "para encontrar qualquer contato em frações de segundo."
            ),
            target_attr="search_entry",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="contacts_categories",
            title="Categorias e Duplicados",
            content=(
                "Organize por Pessoal, Trabalho ou Família, e ative a detecção "
                "de contatos duplicados para manter sua agenda organizada."
            ),
            target_attr="category_filter",
            mascot_key="professor",
            position_hint="bottom",
        ),
        TutorialStep(
            step_id="contacts_import_export",
            title="Importação e Exportação",
            content=(
                "Migre contatos facilmente através de arquivos VCF (vCard) e CSV, "
                "ou compartilhe dados com segurança através de códigos QR."
            ),
            target_attr="import_button",
            mascot_key="professor",
            position_hint="bottom",
        ),
    ],
}


def get_tutorial_for_page(page_key: str) -> List[TutorialStep]:
    """Returns the list of tutorial steps for a given page, or empty list."""
    return TUTORIAL_DEFINITIONS.get(page_key.lower().strip(), [])
