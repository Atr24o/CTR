// envio_trabalhos.js - Funções para enviar trabalhos

let equipeAtual = null;
let etapasTrabalho = ['Etapa 1', 'Etapa 2', 'Etapa 3'];

// ===== INICIALIZAÇÃO =====
document.addEventListener('DOMContentLoaded', async function() {
    console.log('🚀 Página Envio de Trabalhos carregada');
    if (!await redirecionarSeNaoLogado()) return;

    const usuarioLogado = storage.getUsuarioLogado();
    atualizarBotaoUsuario(usuarioLogado);

    // Busca equipe atual
    equipeAtual = localStorage.getItem('equipeAtual');
    if (!equipeAtual) {
        await alert('❌ Nenhuma equipe selecionada!');
        window.location.href = 'Entrar_Equipes.html';
        return;
    }

    await carregarMembrosEquipe();
    configurarEtapas();
    configurarPreviewAnexos();
    configurarDataEntrega();
});

function atualizarBotaoUsuario(usuario) {
    const botaoUser = document.getElementById('user');
    if (botaoUser && usuario) {
        botaoUser.setAttribute('data-text', usuario.nome || 'Usuário');
    }
}

// ===== CARREGAR MEMBROS DA EQUIPE =====
async function carregarMembrosEquipe() {
    try {
        const membros = await apiRequest('/equipes/' + equipeAtual + '/membros');
        const select = document.getElementById('responsavel');

        if (!select) return;

        select.replaceChildren();

        membros.forEach(membro => {
            const option = document.createElement('option');
            option.value = membro.usuario_id;
            option.textContent = `${membro.usuario.nome} (${membro.usuario.email})`;
            select.appendChild(option);
        });

    } catch (error) {
        await alert('❌ Não foi possível carregar os membros da equipe: ' + error.message);
    }
}

function configurarEtapas() {
    const botaoAdicionar = document.getElementById('adicionar-etapa');
    if (botaoAdicionar) botaoAdicionar.addEventListener('click', () => adicionarEtapa());
    renderizarEtapas();
}

function renderizarEtapas() {
    const container = document.getElementById('etapas-lista');
    if (!container) return;
    container.replaceChildren();

    etapasTrabalho.forEach((nome, index) => {
        const linha = document.createElement('div');
        linha.className = 'etapa-form-row';
        const input = document.createElement('input');
        input.type = 'text';
        input.maxLength = 120;
        input.required = true;
        input.value = nome;
        input.setAttribute('aria-label', `Nome da etapa ${index + 1}`);
        const remover = document.createElement('button');
        remover.type = 'button';
        remover.textContent = 'Remover';
        remover.disabled = etapasTrabalho.length === 1;
        remover.addEventListener('click', () => removerEtapa(index));
        linha.append(input, remover);
        container.appendChild(linha);
    });
}

function sincronizarEtapas() {
    etapasTrabalho = Array.from(document.querySelectorAll('#etapas-lista input'))
        .map(input => input.value);
}

function adicionarEtapa(nome) {
    sincronizarEtapas();
    if (etapasTrabalho.length >= 30) {
        alert('O limite é de 30 etapas por trabalho.');
        return;
    }
    const numerosExistentes = etapasTrabalho
        .map(etapa => /^Etapa\s+(\d+)$/i.exec(etapa.trim()))
        .filter(Boolean)
        .map(resultado => Number(resultado[1]));
    const numeroAnterior = numerosExistentes.length
        ? Math.max(...numerosExistentes)
        : etapasTrabalho.length;
    etapasTrabalho.push(nome || `Etapa ${numeroAnterior + 1}`);
    renderizarEtapas();
}

function removerEtapa(index) {
    sincronizarEtapas();
    if (etapasTrabalho.length <= 1) return;
    etapasTrabalho.splice(index, 1);
    renderizarEtapas();
}

// ===== CONFIGURAR PREVIEW DE ANEXOS =====
function configurarPreviewAnexos() {
    const inputAnexos = document.getElementById('anexos');
    if (!inputAnexos) return;

    inputAnexos.addEventListener('change', function() {
        const files = this.files;
        const previewDiv = document.getElementById('preview-anexos');
        const listaAnexos = document.getElementById('lista-anexos');

        if (files.length > 0) {
            previewDiv.style.display = 'block';
            listaAnexos.innerHTML = '';

            Array.from(files).forEach(file => {
                const li = document.createElement('li');
                li.textContent = `${file.name} (${formatarTamanho(file.size)})`;
                listaAnexos.appendChild(li);
            });
        } else {
            previewDiv.style.display = 'none';
        }
    });
}

function configurarDataEntrega() {
    const campo = document.getElementById('data-entrega');
    if (!campo) return;
    const agora = new Date();
    const hoje = new Date(agora.getTime() - agora.getTimezoneOffset() * 60000)
        .toISOString()
        .slice(0, 10);
    campo.min = hoje;
    campo.addEventListener('input', function() {
        this.setCustomValidity(
            this.value && this.value < hoje
                ? 'A data de entrega não pode estar no passado.'
                : ''
        );
    });
}

function formatarTamanho(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
}

// ===== ENVIAR TRABALHO =====
async function enviarTrabalho() {
    const titulo = document.getElementById('titulo').value.trim();
    const responsaveisIds = Array.from(
        document.getElementById('responsavel').selectedOptions,
        option => Number(option.value)
    );
    const dataEntrega = document.getElementById('data-entrega').value;
    const prioridade = document.getElementById('prioridade').value;
    const categoria = document.getElementById('categoria').value;
    const descricao = document.getElementById('descricao').value.trim();
    const tags = document.getElementById('tags').value.trim();
    const permitirComentarios = document.getElementById('permitir-comentarios').checked;
    const anexos = document.getElementById('anexos').files;
    sincronizarEtapas();
    const etapas = etapasTrabalho.map(nome => nome.trim());

    // Validações
    if (!titulo || titulo === 'teste') {
        await alert('❌ Por favor, preencha o título do trabalho!');
        return;
    }

    if (!responsaveisIds.length) {
        await alert('❌ Por favor, selecione pelo menos um responsável!');
        return;
    }

    if (!dataEntrega) {
        await alert('❌ Por favor, selecione uma data de entrega!');
        return;
    }

    // Verifica se a data é futura
    const hoje = document.getElementById('data-entrega').min;
    if (dataEntrega < hoje) {
        await alert('❌ A data de entrega não pode estar no passado.');
        return;
    }

    if (!descricao || descricao === 'teste') {
        await alert('❌ Por favor, preencha a descrição do trabalho!');
        return;
    }
    if (etapas.some(nome => !nome)) {
        await alert('❌ Preencha o nome de todas as etapas.');
        return;
    }
    if (new Set(etapas.map(nome => nome.toLocaleLowerCase())).size !== etapas.length) {
        await alert('❌ Cada etapa deve ter um nome diferente.');
        return;
    }

    try {
        // Processa tags
        const tagsArray = tags ? tags.split(',').map(t => t.trim()).filter(t => t !== '' && t !== 'teste') : [];

        // Processa anexos
        const dadosTrabalho = {
            titulo,
            descricao,
            responsaveis_ids: responsaveisIds,
            responsavel_id: responsaveisIds[0],
            data_entrega: dataEntrega,
            prioridade,
            categoria,
            tags: tagsArray,
            etapas,
            permitir_comentarios: permitirComentarios
        };
        const formulario = new FormData();
        formulario.append('dados', JSON.stringify(dadosTrabalho));
        Array.from(anexos).forEach(arquivo => formulario.append('anexos', arquivo));

        await apiRequest('/equipes/' + equipeAtual + '/trabalhos', {
            method: 'POST',
            body: formulario
        });

        // Mostra modal de sucesso
        mostrarModalSucesso();

    } catch (error) {
        await alert('❌ Erro ao criar trabalho: ' + error.message);
        console.error('Erro:', error);
    }
}

// ===== SALVAR RASCUNHO =====
async function salvarRascunho() {
    const titulo = document.getElementById('titulo').value.trim();
    const responsaveisIds = Array.from(
        document.getElementById('responsavel').selectedOptions,
        option => option.value
    );
    const dataEntrega = document.getElementById('data-entrega').value;
    const prioridade = document.getElementById('prioridade').value;
    const categoria = document.getElementById('categoria').value;
    const descricao = document.getElementById('descricao').value.trim();
    const tags = document.getElementById('tags').value.trim();
    sincronizarEtapas();

    const rascunho = {
        id: 'rascunho_' + Date.now(),
        titulo: titulo || 'Rascunho sem título',
        responsaveisIds,
        dataEntrega,
        prioridade,
        categoria,
        descricao,
        tags,
        etapas: etapasTrabalho,
        dataSalvo: new Date().toISOString(),
        equipeId: equipeAtual
    };

    // Salva no localStorage
    let rascunhos = JSON.parse(localStorage.getItem('rascunhos') || '[]');
    rascunhos.push(rascunho);
    localStorage.setItem('rascunhos', JSON.stringify(rascunhos));

    await alert('✅ Rascunho salvo com sucesso!');
    carregarRascunhos();
}

// ===== CARREGAR RASCUNHOS =====
function carregarRascunhos() {
    const rascunhos = JSON.parse(localStorage.getItem('rascunhos') || '[]');
    const container = document.getElementById('lista-rascunhos');

    if (!container) return;

    // Filtra rascunhos da equipe atual
    const rascunhosEquipe = rascunhos.filter(r => r.equipeId === equipeAtual);

    if (rascunhosEquipe.length === 0) {
        container.innerHTML = '<p style="text-align: center; color: #999;">Nenhum rascunho salvo</p>';
        return;
    }

    container.innerHTML = '<h3>Rascunhos Salvos</h3>';

    rascunhosEquipe.forEach((rascunho, index) => {
        const div = document.createElement('div');
        div.className = 'rascunho-item';
        div.innerHTML = `
            <div class="rascunho-info">
                <h4>${rascunho.titulo}</h4>
                <p>Salvo em: ${new Date(rascunho.dataSalvo).toLocaleString('pt-BR')}</p>
            </div>
            <div class="rascunho-acoes">
                <button class="btn-carregar" onclick="carregarRascunho('${rascunho.id}')">Carregar</button>
                <button class="btn-excluir" onclick="excluirRascunho('${rascunho.id}')">Excluir</button>
            </div>
        `;
        container.appendChild(div);
    });
}

// ===== CARREGAR RASCUNHO =====
async function carregarRascunho(rascunhoId) {
    const rascunhos = JSON.parse(localStorage.getItem('rascunhos') || '[]');
    const rascunho = rascunhos.find(r => r.id === rascunhoId);

    if (!rascunho) {
        await alert('❌ Rascunho não encontrado!');
        return;
    }

    // Preenche o formulário
    document.getElementById('titulo').value = rascunho.titulo;
    const selectResponsaveis = document.getElementById('responsavel');
    const responsaveisIds = rascunho.responsaveisIds ||
        (rascunho.responsavelId ? [String(rascunho.responsavelId)] : []);
    Array.from(selectResponsaveis.options).forEach(option => {
        option.selected = responsaveisIds.map(String).includes(option.value);
    });
    document.getElementById('data-entrega').value = rascunho.dataEntrega || '';
    document.getElementById('prioridade').value = rascunho.prioridade || 'media';
    document.getElementById('categoria').value = rascunho.categoria || '';
    document.getElementById('descricao').value = rascunho.descricao;
    document.getElementById('tags').value = rascunho.tags || '';
    etapasTrabalho = Array.isArray(rascunho.etapas) && rascunho.etapas.length
        ? rascunho.etapas
        : ['Etapa 1', 'Etapa 2', 'Etapa 3'];
    renderizarEtapas();

    await alert('✅ Rascunho carregado!');

    // Scroll para o topo
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ===== EXCLUIR RASCUNHO =====
async function excluirRascunho(rascunhoId) {
    if (!await confirmarPopup('Deseja realmente excluir este rascunho?')) {
        return;
    }

    let rascunhos = JSON.parse(localStorage.getItem('rascunhos') || '[]');
    rascunhos = rascunhos.filter(r => r.id !== rascunhoId);
    localStorage.setItem('rascunhos', JSON.stringify(rascunhos));

    await alert('✅ Rascunho excluído!');
    carregarRascunhos();
}

// ===== MODAL DE SUCESSO =====
function mostrarModalSucesso() {
    const modal = document.getElementById('modal-sucesso');
    if (modal) {
        modal.style.display = 'flex';
    }
}

function fecharModalSucesso() {
    const modal = document.getElementById('modal-sucesso');
    if (modal) {
        modal.style.display = 'none';
    }
    // Redireciona para página de trabalhos
    window.location.href = 'Trabalhos_Lancados.html';
}

// Carrega rascunhos ao iniciar
document.addEventListener('DOMContentLoaded', function() {
    setTimeout(carregarRascunhos, 500);
});

// Torna funções globais
window.enviarTrabalho = enviarTrabalho;
window.salvarRascunho = salvarRascunho;
window.carregarRascunho = carregarRascunho;
window.excluirRascunho = excluirRascunho;
window.fecharModalSucesso = fecharModalSucesso;
