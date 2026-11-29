let membrosConvidados = [];

document.addEventListener('DOMContentLoaded', async function() {
    if (!await redirecionarSeNaoLogado()) return;

    atualizarBotaoUsuario(storage.getUsuarioLogado());
    configurarEventos();
    renderizarMembros();
    await carregarConvitesPendentes();
});

function atualizarBotaoUsuario(usuario) {
    const botaoUser = document.getElementById('user');
    if (botaoUser && usuario) {
        botaoUser.setAttribute('data-text', usuario.nome || 'Usuário');
    }
}

function configurarEventos() {
    const inputBusca = document.getElementById('busca');
    const btnCriar = document.getElementById('criar');

    if (inputBusca) {
        inputBusca.addEventListener('keypress', function(event) {
            if (event.key === 'Enter') adicionarMembro();
        });
    }
    if (btnCriar) btnCriar.addEventListener('click', criarEquipeHandler);
}

async function adicionarMembro() {
    const inputBusca = document.getElementById('busca');
    const email = inputBusca.value.trim();

    if (!email || !email.includes('@') || !email.includes('.')) {
        await alert('⚠️ Digite um email válido.');
        return;
    }

    try {
        const usuarios = await apiRequest('/usuarios');
        const usuario = usuarios.find(item => item.email.toLowerCase() === email.toLowerCase());
        if (!usuario) {
            await alert('❌ Usuário não encontrado. Peça para a pessoa criar uma conta primeiro.');
            return;
        }

        const usuarioLogado = storage.getUsuarioLogado();
        if (usuario.id === usuarioLogado.id) {
            await alert('⚠️ Você não pode convidar a si mesmo.');
            return;
        }
        if (membrosConvidados.some(membro => membro.id === usuario.id)) {
            await alert('⚠️ Este usuário já foi adicionado.');
            return;
        }

        membrosConvidados.push(usuario);
        inputBusca.value = '';
        renderizarMembros();
        await alert('✅ ' + usuario.nome + ' adicionado à lista!');
    } catch (error) {
        await alert('❌ Não foi possível buscar esse usuário: ' + error.message);
    }
}

function renderizarMembros() {
    const container = document.querySelector('#equipe .grid');
    if (!container) return;

    container.replaceChildren();
    const usuarioLogado = storage.getUsuarioLogado();
    const lider = document.createElement('div');
    lider.id = 'membros';
    lider.innerHTML = `
        <p><strong>👑 <span class="nome-lider"></span></strong></p>
        <span class="email-lider"></span>
        <span style="font-size: 11px; color: #007bff; margin-top: 5px; display: block;">Líder da Equipe</span>
    `;
    lider.querySelector('.nome-lider').textContent = usuarioLogado.nome || 'Usuário';
    lider.querySelector('.email-lider').textContent = usuarioLogado.email || '';
    container.appendChild(lider);

    if (membrosConvidados.length === 0) {
        const vazio = document.createElement('div');
        vazio.id = 'membros';
        vazio.textContent = 'Nenhum membro adicionado ainda.';
        container.appendChild(vazio);
        return;
    }

    membrosConvidados.forEach((membro, index) => {
        const card = document.createElement('div');
        card.id = 'membros';
        const nome = document.createElement('p');
        const forte = document.createElement('strong');
        forte.textContent = membro.nome;
        nome.appendChild(forte);
        const email = document.createElement('span');
        email.textContent = membro.email;
        const remover = document.createElement('button');
        remover.type = 'button';
        remover.textContent = 'Remover';
        remover.addEventListener('click', () => removerMembroLista(index));
        card.append(nome, email, remover);
        container.appendChild(card);
    });
}

async function removerMembroLista(index) {
    const membro = membrosConvidados[index];
    if (membro && await confirmarPopup('Remover ' + membro.nome + ' da lista?')) {
        membrosConvidados.splice(index, 1);
        renderizarMembros();
    }
}

async function criarEquipeHandler() {
    const nomeEquipe = await solicitarTextoPopup('Digite o nome da equipe:', {
        title: 'Criar equipe',
        placeholder: 'Nome da equipe'
    });
    if (!nomeEquipe || !nomeEquipe.trim()) {
        await alert('⚠️ Nome da equipe é obrigatório.');
        return;
    }

    const descricao = await solicitarTextoPopup('Digite uma descrição para a equipe (opcional):', {
        title: 'Descrição da equipe',
        placeholder: 'Descrição (opcional)'
    }) || '';

    try {
        const resposta = await apiRequest('/equipes', {
            method: 'POST',
            body: { nome: nomeEquipe.trim(), descricao: descricao.trim() }
        });
        const resultados = await Promise.all(membrosConvidados.map(async function(membro) {
            try {
                await apiRequest('/convites', {
                    method: 'POST',
                    body: { equipe_id: resposta.equipe.id, email: membro.email }
                });
                return null;
            } catch (error) {
                return membro.email + ': ' + error.message;
            }
        }));
        const falhas = resultados.filter(Boolean);
        const mensagem = falhas.length
            ? `Equipe criada. Alguns convites não puderam ser enviados:\n${falhas.join('\n')}`
            : `Equipe "${resposta.equipe.nome}" criada com sucesso!`;
        await alert(mensagem);
        membrosConvidados = [];
        window.location.href = 'Entrar_Equipes.html';
    } catch (error) {
        await alert('❌ Erro ao criar equipe: ' + error.message);
    }
}

async function carregarConvitesPendentes() {
    const container = document.querySelector('#convidados .grid');
    if (!container) return;
    container.replaceChildren();

    try {
        const usuario = storage.getUsuarioLogado();
        const equipes = await apiRequest('/equipes/usuario/' + usuario.id);
        const minhasEquipes = equipes.filter(equipe => equipe.criador_id === usuario.id);

        if (minhasEquipes.length === 0) {
            container.innerHTML = '<div id="convite"><p class="vazio-equipes"></p></div>';
            container.querySelector('.vazio-equipes').textContent = 'Você ainda não criou nenhuma equipe.';
            return;
        }

        const cards = await Promise.all(minhasEquipes.map(async function(equipe) {
            const [membros, convites] = await Promise.all([
                apiRequest('/equipes/' + equipe.id + '/membros'),
                apiRequest('/convites/equipe/' + equipe.id)
            ]);
            const pendentes = convites.filter(convite => convite.status === 'pendente').length;
            const card = document.createElement('div');
            card.id = 'convite';
            card.innerHTML = `
                <p><strong class="equipe-nome"></strong></p>
                <p class="equipe-descricao"></p>
                <p class="equipe-membros"></p>
                <p class="equipe-convites"></p>
                <button type="button">Gerenciar Equipe</button>
            `;
            card.querySelector('.equipe-nome').textContent = '👑 ' + equipe.nome;
            card.querySelector('.equipe-descricao').textContent = equipe.descricao || 'Sem descrição';
            card.querySelector('.equipe-membros').textContent = `👥 ${membros.length} membro(s)`;
            card.querySelector('.equipe-convites').textContent = `📧 ${pendentes} convite(s) pendente(s)`;
            card.querySelector('button').addEventListener('click', () => gerenciarEquipe(equipe.id));
            return card;
        }));
        cards.forEach(card => container.appendChild(card));
    } catch (error) {
        await alert('❌ Não foi possível carregar suas equipes: ' + error.message);
    }
}

function gerenciarEquipe(equipeId) {
    localStorage.setItem('equipeAtual', equipeId);
    window.location.href = 'Trabalhos_Lancados.html';
}

window.removerMembroLista = removerMembroLista;
window.gerenciarEquipe = gerenciarEquipe;
