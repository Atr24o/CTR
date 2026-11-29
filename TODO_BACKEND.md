# ToDo: entender e configurar o servidor do CTR

Este guia explica o servidor em linguagem simples e mostra como iniciá-lo no Windows. Você não precisa configurar MySQL para rodar a versão atual.

## Em poucas palavras

- **Servidor (Back):** o programa Python em [Back/app.py](./Back/app.py). Ele recebe pedidos da página, verifica permissões e devolve respostas.
- **Site (Pages):** os arquivos HTML, CSS e JavaScript. Eles conversam com o servidor por endereços que começam com `/api`.
- **API:** o conjunto desses endereços. Por exemplo, `/api/login` recebe os dados de login.
- **Dados:** atualmente são guardados em arquivos JSON no computador do servidor, não num banco MySQL.
- **Arquivos enviados:** ficam numa pasta do servidor; o navegador recebe o arquivo por uma rota autenticada.

O próprio Flask entrega as páginas do site. Por isso, abra o endereço do servidor no navegador; não abra os HTML por duplo clique (`file://`).

## Como iniciar localmente no Windows

Abra o PowerShell e execute estes comandos. Eles criam um ambiente Python separado para este projeto, instalam as dependências e iniciam o servidor:

```powershell
cd C:caminho_para_o_arquivo\CTR\Back
py --version
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Se o projeto estiver em outra pasta, troque o caminho no comando `cd`.

Se `py --version` não funcionar, instale o Python para Windows e habilite o Python Launcher durante a instalação. Use sempre o mesmo Python para instalar os pacotes e iniciar o servidor.

Quando aparecer a mensagem de que o servidor está rodando na porta `5000`, abra:

```text
http://127.0.0.1:5000/
```

A página inicial leva ao login. Para parar o servidor, volte ao PowerShell e pressione **Ctrl+C**.

### Sobre o arquivo start.bat

[Back/start.bat](./Back/start.bat) é um atalho que inicia `py app.py`. Ele é útil se as dependências estiverem instaladas no Python escolhido pelo `py`. Para garantir o uso do ambiente `.venv` criado acima, prefira iniciar com:

```powershell
.\.venv\Scripts\python.exe app.py
```

## Onde os dados ficam

O servidor cria e usa estas pastas dentro de [Back/storage/](./Back/storage/):

- `data\usuarios.json`: contas de usuário.
- `data\equipes.json`: equipes.
- `data\membros_equipe.json`: integrantes das equipes.
- `data\convites.json`: convites.
- `data\trabalhos.json`: trabalhos, etapas, envios e mensagens.
- `uploads\`: arquivos enviados pelos funcionários.

Esses arquivos são dados reais do projeto. Antes de reinstalar, trocar de computador ou alterar o armazenamento, pare o servidor e faça uma cópia de `Back\storage\data` e `Back\storage\uploads`. O [.gitignore](./.gitignore) impede que esses dados sejam adicionados ao Git.

## Como funciona o fluxo de trabalho

1. A página envia uma solicitação para uma rota `/api/...`.
2. O servidor valida os dados e verifica quem está conectado e quais permissões essa pessoa tem.
3. O servidor grava a alteração nos arquivos JSON ou, no caso de um anexo, na pasta `uploads`.
4. O navegador atualiza a tela com a resposta do servidor.

No fluxo de progresso, o funcionário responsável envia um arquivo para a próxima etapa. O líder/criador da equipe revisa esse envio. Só uma aprovação aumenta a porcentagem; cada etapa aprovada representa uma parte igual do total. Os uploads têm limite de 16 MB.

Algumas rotas importantes de [Back/app.py](./Back/app.py):

| O que faz | Método e endereço |
|---|---|
| Criar conta | `POST /api/cadastrar` |
| Entrar / sair | `POST /api/login` e `POST /api/logout` |
| Verificar a sessão | `GET /api/verificar_sessao` |
| Listar ou criar trabalhos de uma equipe | `GET` ou `POST /api/equipes/<id>/trabalhos` |
| Editar as etapas | `PUT /api/trabalhos/<id>/etapas` |
| Enviar arquivo para uma etapa | `POST /api/trabalhos/<id>/etapas/<etapa_id>/envios` |
| Aprovar ou rejeitar envio | `POST /api/trabalhos/<id>/etapas/<etapa_id>/envios/<envio_id>/decisao` |
| Baixar um arquivo enviado | `GET /api/envios/<envio_id>/arquivo` |

`GET` significa consultar; `POST` significa criar ou enviar; `PUT` significa atualizar; `DELETE` significa excluir. Esses endereços são usados pelo site automaticamente — normalmente você não precisa digitá-los no navegador.

## MySQL: importante

Apesar de [Back/requirements.txt](./Back/requirements.txt) incluir o conector MySQL e existirem módulos antigos de banco de dados, o servidor principal importa `LocalStorage` e `WorkStorage`, que gravam em JSON. **Instalar MySQL, por si só, não faz o site passar a usar esse banco.** Migrar exige alterar e testar o código de armazenamento.

Também existe código auxiliar de conexão MySQL com uma credencial escrita diretamente no arquivo. Ele não é usado pelo servidor principal. Antes de usar essa conexão, remova a credencial do código e substitua-a por uma configuração segura. Nunca compartilhe ou publique credenciais.

## ToDo para configurar com segurança mais tarde

- [ ] Fazer uma cópia de `Back\storage\data` e `Back\storage\uploads`.
- [ ] Confirmar que o servidor funciona localmente seguindo os passos acima.
- [ ] Se precisar de MySQL, planejar a migração de JSON para banco; não basta instalar o MySQL.
- [ ] Mover segredos (incluindo a chave de sessão do Flask) para configurações fora do código. O pacote `python-dotenv` está listado, mas o servidor ainda não carrega um arquivo `.env`.
- [ ] Trocar o modo de desenvolvimento antes de publicar: [Back/app.py](./Back/app.py) inicia com `debug=True` e escuta em `0.0.0.0`. Isso é adequado apenas para desenvolvimento controlado; não exponha esse servidor na internet.
- [ ] Antes de uso público, revisar segurança de senhas, sessões, HTTPS, backups e servidor de produção.
- [ ] Decidir se os dados antigos que existem somente no `localStorage` dos navegadores precisam ser migrados. Eles não são importados automaticamente para o servidor.

## Se algo der errado

- **`py` não é reconhecido:** instale o Python para Windows e abra um PowerShell novo.
- **`No module named flask` ou erro parecido:** instale os pacotes com o mesmo Python que vai iniciar o servidor: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- **O site abre, mas a API falha:** confirme que você acessou `http://127.0.0.1:5000/` e que a janela do servidor continua aberta.
- **A porta 5000 está ocupada:** outro programa pode estar usando-a. Pare esse programa ou altere a porta no final de [Back/app.py](./Back/app.py) e use a nova porta no navegador.
- **Upload recusado por tamanho:** o limite atual do servidor é 16 MB.
