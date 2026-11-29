let equipeAtual = null;
let equipesDoUsuario = [];

document.addEventListener('DOMContentLoaded', async function() {
    if (!await redirecionarSeNaoLogado()) return;
    atualizarBotaoUsuario(storage.getUsuarioLogado());
    await Promise.all([carregarMinhasEquipes(), carregarMeusConvites()]);
});

function atualizarBotaoUsuario(usuario) {
    const botaoUser = document.getElementById('user');
    if (botaoUser && usuario) {
        botaoUser.setAttribute('data-text', usuario.nome || 'Usuário');
    }
}

async function carregarMinhasEquipes() {
    const usuario = storage.getUsuarioLogado();
    const container = document.querySelector('#gps .hgrid');
    if (!usuario || !container) return;
    container.replaceChildren();

    try {
        equipesDoUsuario = await apiRequest('/equipes/usuario/' + usuario.id);
        if (equipesDoUsuario.length === 0) {
            mostrarVazio(container, 'Você ainda não participa de nenhuma equipe.');
            mostrarMembrosVazio('Nenhuma equipe selecionada.');
            return;
        }

        const cards = await Promise.all(equipesDoUsuario.map(async function(equipe) {
            const membros = await apiRequest('/equipes/' + equipe.id + '/membros');
            const card = document.createElement('div');
            card.id = 'grupos';
            card.innerHTML = `
                <h3 class="nome-equipe"></h3>
                <p class="descricao-equipe"></p>
                <p class="papel-equipe"></p>
                <p class="total-membros"></p>
                <button type="button" class="ver-membros">Ver Membros</button>
                <button type="button" class="ver-trabalhos">📋 Ver Trabalhos</button>
            `;
            card.querySelector('.nome-equipe').textContent =
                (equipe.criador_id === usuario.id ? '👑 ' : '') + equipe.nome;
            card.querySelector('.descricao-equipe').textContent = equipe.descricao || 'Sem descrição';
            card.querySelector('.papel-equipe').textContent =
                equipe.criador_id === usuario.id ? 'Criador' : 'Membro';
            card.querySelector('.total-membros').textContent = `${membros.length} membro(s)`;
            card.querySelector('.ver-membros').addEventListener('click', () => visualizarEquipe(equipe.id));
            card.querySelector('.ver-trabalhos').addEventListener('click', () => acessarTrabalhos(equipe.id));
            if (equipe.criador_id === usuario.id) {
                const botaoExcluir = document.createElement('button');
                botaoExcluir.type = 'button';
                botaoExcluir.className = 'excluir-equipe';
                botaoExcluir.textContent = 'Excluir equipe';
                botaoExcluir.addEventListener('click', () => excluirEquipe(equipe));
                card.appendChild(botaoExcluir);
            }
            return card;
        }));
        cards.forEach(card => container.appendChild(card));
        equipeAtual = equipesDoUsuario[0].id;
        await carregarMembrosEquipe(equipeAtual);
    } catch (error) {
        await alert('❌ Não foi possível carregar as equipes: ' + error.message);
    }
}

async function excluirEquipe(equipe) {
    const confirmado = await confirmarPopup(
        `Excluir a equipe "${equipe.nome}" também removerá seus trabalhos e anexos. Esta ação não pode ser desfeita. Deseja continuar?`,
        'Excluir equipe'
    );
    if (!confirmado) return;

    try {
        const resposta = await apiRequest('/equipes/' + equipe.id, { method: 'DELETE' });
        if (String(localStorage.getItem('equipeAtual')) === String(equipe.id)) {
            localStorage.removeItem('equipeAtual');
        }
        await alert(resposta.mensagem || 'Equipe excluída com sucesso.');
        await carregarMinhasEquipes();
    } catch (error) {
        await alert('Não foi possível excluir a equipe: ' + error.message);
    }
}

function mostrarVazio(container, mensagem) {
    const item = document.createElement('div');
    item.id = 'grupos';
    item.textContent = mensagem;
    container.appendChild(item);
}

function mostrarMembrosVazio(mensagem) {
    const container = document.querySelector('#equipe .grid');
    if (!container) return;
    container.replaceChildren();
    const item = document.createElement('div');
    item.id = 'membros';
    item.textContent = mensagem;
    container.appendChild(item);
}

async function visualizarEquipe(equipeId) {
    equipeAtual = equipeId;
    await carregarMembrosEquipe(equipeId);
    const listaMembros = document.getElementById('lista');
    if (listaMembros) listaMembros.scrollIntoView({ behavior: 'smooth' });
}

function gerenciarEquipe(equipeId) {
    localStorage.setItem('equipeAtual', equipeId);
    window.location.href = 'Trabalhos_Lancados.html';
}

function acessarTrabalhos(equipeId) {
    gerenciarEquipe(equipeId);
}

async function carregarMembrosEquipe(equipeId) {
    const container = document.querySelector('#equipe .grid');
    if (!container) return;
    container.replaceChildren();
    try {
        const [membros, equipe] = await Promise.all([
            apiRequest('/equipes/' + equipeId + '/membros'),
            apiRequest('/equipes/' + equipeId)
        ]);
        const titulo = document.querySelector('#lista > p');
        if (titulo) titulo.textContent = `Membros da equipe: ${equipe.nome}`;

        if (membros.length === 0) {
            mostrarMembrosVazio('Nenhum membro ainda.');
            return;
        }
        membros.forEach(membro => {
            const card = document.createElement('div');
            card.id = 'membros';
            const dados = membro.usuario || {};
            const nome = document.createElement('p');
            const souEu = membro.usuario_id === storage.getUsuarioLogado().id;
            nome.textContent = `${membro.papel === 'criador' ? '👑 ' : ''}${dados.nome || 'Usuário'}${souEu ? ' (Você)' : ''}`;
            const email = document.createElement('p');
            email.textContent = dados.email || '';
            const profissao = document.createElement('p');
            profissao.textContent = dados.profissao || 'Sem profissão';
            const papel = document.createElement('p');
            papel.textContent = membro.papel === 'criador' ? 'Criador' : 'Membro';
            card.append(nome, email, profissao, papel);
            container.appendChild(card);
        });
    } catch (error) {
        await alert('❌ Não foi possível carregar os membros: ' + error.message);
    }
}

async function carregarMeusConvites() {
    const container = document.querySelector('#convidados .grid');
    const usuario = storage.getUsuarioLogado();
    if (!container || !usuario) return;
    container.replaceChildren();

    try {
        const convites = await apiRequest('/convites/usuario/' + usuario.id);
        if (convites.length === 0) {
            mostrarVazio(container, 'Nenhum convite pendente.');
            return;
        }
        convites.forEach(convite => {
            const card = document.createElement('div');
            card.id = 'convite';
            card.innerHTML = `
                <p class="convite-equipe"></p>
                <p class="convite-descricao"></p>
                <p class="convite-remetente"></p>
                <button type="button" class="aceitar">Entrar</button>
                <button type="button" class="recusar">Recusar</button>
            `;
            card.querySelector('.convite-equipe').textContent = convite.equipe.nome;
            card.querySelector('.convite-descricao').textContent =
                convite.equipe.descricao || 'Sem descrição';
            card.querySelector('.convite-remetente').textContent =
                `Convite de: ${convite.remetente.nome}`;
            card.querySelector('.aceitar').addEventListener('click', () => aceitarConviteHandler(convite.id));
            card.querySelector('.recusar').addEventListener('click', () => recusarConviteHandler(convite.id));
            container.appendChild(card);
        });
    } catch (error) {
        await alert('❌ Não foi possível carregar os convites: ' + error.message);
    }
}

async function aceitarConviteHandler(conviteId) {
    try {
        const resposta = await apiRequest('/convites/' + conviteId + '/aceitar', { method: 'POST' });
        await alert('✅ ' + resposta.mensagem);
        await Promise.all([carregarMinhasEquipes(), carregarMeusConvites()]);
    } catch (error) {
        await alert('❌ Erro ao aceitar o convite: ' + error.message);
    }
}

async function recusarConviteHandler(conviteId) {
    if (!await confirmarPopup('Deseja realmente recusar este convite?')) return;
    try {
        const resposta = await apiRequest('/convites/' + conviteId + '/recusar', { method: 'POST' });
        await alert('✅ ' + resposta.mensagem);
        await carregarMeusConvites();
    } catch (error) {
        await alert('❌ Erro ao recusar o convite: ' + error.message);
    }
}

window.visualizarEquipe = visualizarEquipe;
window.gerenciarEquipe = gerenciarEquipe;
window.acessarTrabalhos = acessarTrabalhos;
window.aceitarConviteHandler = aceitarConviteHandler;
window.recusarConviteHandler = recusarConviteHandler;
