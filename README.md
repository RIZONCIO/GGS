# 🛡️ FortiCore Sentinel 1.0 Beta

**Gerador de Senhas Seguras & Cofre KeePass com 2FA**

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![KeePass](https://img.shields.io/badge/Format-KeePass_KDBX-orange.svg)](https://keepass.info)

## 📋 Sobre o Projeto

FortiCore Sentinel 1.0 Beta combina geração criptográfica de senhas com um cofre local KeePass (.kdbx), além de catálogo telefônico e galeria de imagens protegidos no próprio banco. Esta versão mantém a arquitetura e o formato KeePass existentes.

### ✨ Principais Características

- 🔐 **Banco KeePass (.kdbx)**: Formato padrão da indústria
- 🛡️ **Criptografia AES-256**: Com Argon2 KDF para derivação de chaves
- ✅ **Verificação HMAC**: Integridade dos dados garantida
- 🔒 **2FA Obrigatório**: Autenticação de dois fatores com TOTP
- 🎨 **Estilos visuais**: Aero Glass, Frutiger Aero, Windows 7 Basic e Windows Classic, com modos claro e escuro independentes
- ☎ **Catálogo Telefônico**: importação VCF/CSV e QR vCard selecionado manualmente; dados armazenados como campos protegidos no KeePass
- 🖼️ **Armazém de Imagens**: anexos binários protegidos dentro do KeePass, com prévia em memória e compressão opcional
- 🔄 **Compatibilidade**: Funciona com KeePass, KeePassXC e apps móveis

## 🏗️ Estrutura do Projeto

```
FortiCore-Sentinel/
├── main.py                          # Arquivo principal
├── requirements.txt                 # Dependências
├── requirements-optional-qr.txt     # Decodificação opcional de QR offline
├── README.md                       # Este arquivo
│
├── assets/                         # Módulos de funcionalidade
│   ├── __init__.py
│   ├── autenticacao_2fa.py        # Sistema 2FA existente
│   ├── cripto_cofre.py            # Sistema antigo (para migração)
│   └── gerador_de_senha.py        # Gerador de senhas existente
│
├── core/                          # Núcleo do sistema
│   ├── __init__.py
│   └── keepass_manager.py         # Gerenciador KeePass com HMAC
│
├── ui/                            # Interface gráfica
│   ├── __init__.py
│   ├── components/startup_splash.py # Verificações rápidas de inicialização
│   ├── main_window.py             # Janela principal
│   │
│   ├── components/                # Componentes reutilizáveis
│   │   ├── __init__.py
│   │   ├── header.py              # Cabeçalho da aplicação
│   │   └── status_bar.py          # Barra de status
│   │
│   └── tabs/                      # Abas da aplicação
│       ├── __init__.py
│       ├── password_generator_tab.py  # Gerador de senhas
│       ├── vault_tab.py               # Cofre KeePass
│       ├── security_tab.py            # Configurações de segurança
│       ├── phone_catalog_tab.py       # Catálogo telefônico KeePass
│       ├── image_gallery_tab.py       # Galeria de anexos KeePass
│       └── about_tab.py               # Sobre o projeto
│
├── utils/                         # Utilitários
│   ├── __init__.py
│   └── caminhos.py               # Gerenciamento de caminhos (existente)
│
├── img/                          # Imagens e ícones
│   ├── Mascote-Urso-logo.ico     # Ícone principal da aplicação
│   └── logo.ico                  # Ícone legado (fallback)
│
└── cofre/                        # Pasta de dados (criada automaticamente)
    ├── forticore.kdbx            # Banco KeePass
    ├── forticore.kdbx.hmac       # Verificação de integridade
    ├── .hmac_key                 # Chave HMAC (oculta)
    ├── chave_2fa.txt             # Chave 2FA
    └── qrcode_ja_mostrado.flag   # Flag de configuração
```

Os contatos, pastas e imagens permanecem dentro do arquivo KeePass. A
documentação de armazenamento, recuperação e limitações está em
[`docs/protected-storage-design.md`](docs/protected-storage-design.md).
Para decodificar uma imagem de QR Code vCard, instale manualmente a dependência
opcional com `pip install -r requirements-optional-qr.txt`. O programa não
baixa nem instala pacotes durante a inicialização.

## 🚀 Instalação e Configuração

### Pré-requisitos

- Python 3.8 ou superior
- pip (gerenciador de pacotes Python)

### 1. Clonar o Repositório

```bash
git clone https://github.com/seu-usuario/forticore-sentinel.git
cd forticore-sentinel
```

### 2. Instalar Dependências

```bash
pip install -r requirements.txt
```

### 3. Executar a Aplicação

```bash
python main.py
```

### 4. Primeira Configuração

1. **Configurar 2FA**: Na primeira execução, será exibido um QR Code para configurar o Google Authenticator
2. **Criar Senha Mestra**: Defina uma senha forte para proteger seu cofre
3. **Começar a Usar**: Gere senhas e salve no cofre seguro!

### Aparência e recursos do Windows

Em **Configurações → Estilo Visual**, escolha um dos quatro estilos. A escolha é aplicada imediatamente e salva independentemente do modo **Claro/Escuro**. A barra superior usa gradientes e reflexos desenhados para evocar o vidro Aero; o Tkinter não oferece transparência seletiva confiável para essa barra, então o aplicativo não torna a janela inteira translúcida.

As miniaturas do **Aero Peek**, o encaixe do **Aero Snap** e o **Aero Shake** permanecem sob controle nativo do Windows. O FortiCore não simula esses recursos; miniaturas nativas podem refletir o conteúdo visível da janela.

Em **Configurações → Efeitos Sonoros**, é possível ativar/desativar os sons e testar a prévia de cada evento. O app procura WAVs PCM em `%WINDIR%\Media`; não copia nem redistribui áudio do Windows. Arquivos pessoais opcionais e o mapeamento de eventos estão documentados em [assets/sounds/windows7/README.md](./assets/sounds/windows7/README.md). A reprodução usa o volume do sistema, pois `winsound` não oferece controle de ganho por arquivo.

### Piloto de migração para Qt Widgets

O piloto PySide6 pode ser aberto com `python run_qt_pilot.pyw`. Ele integra o cofre
KeePass e a página Segurança aos serviços existentes: senha mestra Argon2id,
autenticação TOTP, verificação HMAC fail-closed, CRUD/pesquisa, campos
personalizados protegidos, limpeza temporizada da área de transferência, bloqueio
por inatividade e backup/restauração verificados. Senhas e campos protegidos ficam
ocultos por padrão. O Catálogo Telefônico Qt também foi integrado ao mesmo `.kdbx`,
em um grupo próprio, com contatos de múltiplos telefones, pesquisa, categorias,
importação VCF/CSV com pré-visualização, exportação explícita e QR Code limitado aos
campos selecionados. Arquivos exportados e QR Codes podem expor dados pessoais.
O Armazenamento de Imagens ainda está pendente no piloto. `run.pyw` permanece o
lançamento estável; a interface Qt ainda é experimental e não substitui a versão
principal. Não execute os dois lançadores simultaneamente, pois eles podem acessar
o mesmo cofre.

Os fluxos Qt usam diálogos Qt e não carregam a interface Tkinter no processo do
piloto. Os serviços de autenticação e KeePass existentes continuam responsáveis
pelos formatos e mecanismos de segurança. A suíte cobre os cofres de teste
descartáveis; a validação de equivalência completa com a interface estável ainda
está pendente.

A barra de título do piloto é nativa do Windows para manter Alt+F4, foco, encaixe e
redimensionamento. Aero Glass é uma representação Qt por gradientes e superfícies,
não uma promessa de transparência Aero real. A identidade escolhida é armazenada em
`qt_visual_style` sem alterar a preferência visual legada.

## 🔧 Migração do Sistema Anterior

Se você já usava o FortiCore Sentinel v1.x, pode importar seus dados:

1. Abra a aba **"🔒 Segurança"**
2. Clique em **"📥 Importar Sistema Antigo"**
3. Selecione os arquivos `._dados.sjson` e `.chave_aes`
4. Seus dados serão importados para o novo formato KeePass

## 🛡️ Segurança

### Criptografia e Padrões

- **AES-256-CBC**: Criptografia de nível militar
- **Argon2 KDF**: Derivação de chave resistente a ataques
- **HMAC-SHA256**: Verificação de integridade
- **TOTP 2FA**: Autenticação de dois fatores padrão RFC 6238

### Boas Práticas Implementadas

- ✅ Dados armazenados apenas localmente
- ✅ Senhas nunca armazenadas em texto plano
- ✅ Verificação de integridade automática
- ✅ 2FA obrigatório para operações sensíveis
- ✅ Geração criptográfica segura de senhas

## 📱 Compatibilidade

### Desktop

- **KeePass 2.x** (Windows)
- **KeePassXC** (Windows, Linux, macOS)
- **MacPass** (macOS)

### Mobile

- **KeePass2Android** (Android)
- **Strongbox** (iOS)
- **KeePassium** (iOS)

## 🔄 Funcionalidades Principais

### Gerador de Senhas

- Comprimento configurável (6-50 caracteres)
- Tipos de caracteres personalizáveis
- Remoção de caracteres duplicados
- Indicador de força em tempo real

### Cofre KeePass

- Adicionar/editar/excluir entradas
- Busca avançada em tempo real
- Organização por grupos
- Notas e metadados completos

### Segurança e Backup

- Backup com verificação de integridade
- Alteração de senha mestra
- Verificação manual de integridade
- Exportação segura (sem senhas)

## 🐛 Solução de Problemas

### Erro ao Abrir Banco

- Verifique se a senha mestra está correta
- Execute verificação de integridade na aba Segurança

### 2FA Não Funciona

- Verifique se o horário do sistema está correto
- Reconfigure o 2FA se necessário

### Banco Corrompido

- Restaure do último backup
- Use a verificação HMAC para validar integridade

## 🤝 Contribuindo

1. Fork o projeto
2. Crie uma branch para sua feature (`git checkout -b feature/AmazingFeature`)
3. Commit suas mudanças (`git commit -m 'Add some AmazingFeature'`)
4. Push para a branch (`git push origin feature/AmazingFeature`)
5. Abra um Pull Request

## 📄 Licença

Este projeto está licenciado sob a MIT License - veja o arquivo [LICENSE](LICENSE) para detalhes.

## 📞 Suporte

- 🐛 **Issues**: [GitHub Issues](https://github.com/seu-usuario/forticore-sentinel/issues)
- 📧 **Email**: seu-email@exemplo.com
- 📖 **Wiki**: [Documentação Completa](https://github.com/seu-usuario/forticore-sentinel/wiki)

## 🙏 Agradecimentos

- **KeePass**: Pela criação do formato padrão .kdbx
- **PyKeePass**: Biblioteca essencial para manipulação de bancos
- **ttkbootstrap**: Interface moderna e elegante
- **Comunidade Python**: Pelo ecossistema incrível

---

**⚠️ Aviso**: Este software é fornecido "como está". Mantenha sempre backups de seus dados e lembre-se de suas senhas mestras. Sem elas, os dados são irrecuperáveis por design de segurança.
