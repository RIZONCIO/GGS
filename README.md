# FortiCore

FortiCore é um aplicativo desktop local para organização de senhas e dados pessoais,
com gerador de senhas, cofre KeePass (.kdbx), catálogo telefônico, galeria de imagens
e recursos de segurança para o ambiente Windows.

O projeto busca oferecer uma interface prática para manter informações sensíveis
em um banco local protegido, sem exigir sincronização em nuvem.

## Principais funcionalidades

- Geração de senhas configurável
- Cofre KeePass compatível com bancos `.kdbx`
- Autenticação e bloqueio de sessão
- Catálogo telefônico protegido
- Armazenamento de imagens no cofre
- Backup, verificação de integridade e recuperação
- Environment Inspector
- Temas visuais, modos claro/escuro e efeitos sonoros locais
- Idiomas: português brasileiro, português de Portugal, inglês, espanhol e russo
- Verificação individual de e-mails vazados por meio do XposedOrNot

## Privacidade e segurança

- Os dados são destinados ao armazenamento local do usuário.
- Consultas de vazamento são realizadas somente após confirmação explícita.
- Senhas não são enviadas ao serviço de consulta de e-mails.
- A consulta principal utiliza a API pública do XposedOrNot.
- O FortiCore também disponibiliza um link manual para o
  [Have I Been Pwned](https://haveibeenpwned.com/) sem enviar o e-mail
  automaticamente.
- Nenhum resultado pode garantir que um endereço nunca esteve comprometido.

Este projeto não promete proteção absoluta. Senhas mestras, backups e configurações
do sistema continuam sendo responsabilidade do usuário.

## Compatibilidade

FortiCore usa Python e uma interface Qt; o suporte operacional principal é Windows.
Bancos `.kdbx` podem ser utilizados por clientes KeePass compatíveis.

Requisitos gerais de desenvolvimento:

- Python 3.8 ou superior
- pip
- Dependências listadas em `requirements.txt`
- PySide6 para a interface piloto Qt

## Como obter o projeto

```bash
git clone https://github.com/RIZONCIO/GGS.git
cd GGS
python -m pip install -r requirements.txt
```

Para iniciar a interface Qt piloto:

```bash
python run_qt_pilot.pyw
```

## Desenvolvimento e testes

Instale as dependências e execute a suíte pytest disponível no repositório:

```bash
python -m pip install -r requirements.txt
pytest
```

Execute testes específicos durante alterações relacionadas:

```bash
pytest tests/test_qt_settings.py
pytest tests/test_qt_hibp.py
pytest tests/test_qt_pilot.py
```

Não execute lançadores diferentes simultaneamente quando ambos puderem acessar
o mesmo banco KeePass.

## Contribuição

Contribuições são bem-vindas. Antes de enviar alterações:

1. Crie uma branch a partir da versão atual.
2. Preserve configurações, cofres e dados existentes.
3. Inclua testes para novos comportamentos.
4. Execute a menor suíte relacionada e depois a regressão necessária.
5. Abra um Pull Request descrevendo alterações, validação e riscos.

Evite incluir cofres, chaves, credenciais, dados pessoais ou resultados contendo
informações privadas em issues, commits ou relatórios.

## Problemas e segurança

- Relate bugs e solicitações pelo
  [GitHub Issues](https://github.com/RIZONCIO/GGS/issues).
- Para vulnerabilidades, não publique detalhes exploráveis publicamente; use o canal
  privado de contato disponível no perfil ou repositório oficial.
- Consulte o projeto antes de assumir formatos, caminhos ou mecanismos internos:
  o repositório evita documentar detalhes operacionais desnecessários à utilização.

## Licença

Este projeto está licenciado sob a [MIT License](LICENSE).

## Links oficiais

- Repositório: https://github.com/RIZONCIO/GGS
- XposedOrNot: https://xposedornot.com/
- Have I Been Pwned: https://haveibeenpwned.com/
