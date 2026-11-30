let equipeAtual = null;
let usuarioAtual = null;
let equipeAtualDados = null;
let trabalhos = [];
let trabalhoSelecionado = null;
let membrosEquipe = [];
let assinaturaDetalhes = null;
let sincronizacaoEmAndamento = false;
let erroSincronizacaoRegistrado = false;

document.addEventListener('DOMContentLoaded', inicializarTrabalhos);

async function inicializarTrabalhos() {
    if (!await redirecionarSeNaoLogado()) return;

    usuarioAtual = storage.getUsuarioLogado();
    atualizarBotaoUsuario(usuarioAtual);

    try {
        const parametros = new URLSearchParams(window.location.search);
        const trabalhoId = parametros.get('trabalho');
        if (trabalhoId) {
            const id = Number(trabalhoId);
            if (!Number.isSafeInteger(id) || id <= 0) {
                throw new Error('O trabalho informado na notificação é inválido.');
            }
            trabalhoSelecionado = await buscarTrabalho(id);
            equipeAtual = String(trabalhoSelecionado.equipe_id);
            localStorage.setItem('equipeAtual', equipeAtual);
        } else {
            equipeAtual = localStorage.getItem('equipeAtual');
        }
        if (!equipeAtual) {
            await alert('❌ Nenhuma equipe selecionada!');
            window.location.href = 'Entrar_Equipes.html';
            return;
        }

        [equipeAtualDados, membrosEquipe] = await Promise.all([
            apiRequest('/equipes/' + equipeAtual),
            apiRequest('/equipes/' + equipeAtual + '/membros')
        ]);
        configurarPermissoesEquipe();
        configurarEventos();
        await carregarTrabalhos();
        iniciarSincronizacao();
        if (trabalhoSelecionado) await abrirDetalhes(trabalhoSelecionado.id);
    } catch (error) {
        await alert('❌ Não foi possível carregar os trabalhos: ' + error.message);
    }
}

function atualizarBotaoUsuario(usuario) {
    const botao = document.getElementById('user');
    if (botao && usuario) botao.setAttribute('data-text', usuario.nome || 'Usuário');
}

function ehLider() {
    return Boolean(usuarioAtual && equipeAtualDados &&
        Number(equipeAtualDados.criador_id) === Number(usuarioAtual.id));
}

function configurarPermissoesEquipe() {
    if (!ehLider()) return;
    const linkNovo = document.getElementById('link-novo-trabalho');
    const botaoMembros = document.getElementById('btn-gerenciar-membros');
    if (linkNovo) linkNovo.style.display = '';
    if (botaoMembros) {
        botaoMembros.style.display = '';
        botaoMembros.addEventListener('click', abrirModalMembros);
    }
}

function configurarEventos() {
    document.getElementById('filtro-status')
        ?.addEventListener('change', filtrarTrabalhos);

    const formularioEnvio = document.getElementById('form-envio-etapa');
    if (formularioEnvio) formularioEnvio.addEventListener('submit', enviarEtapa);

    document.getElementById('adicionar-etapa-edicao')
        ?.addEventListener('click', adicionarEtapaEdicao);
    document.getElementById('salvar-etapas')
        ?.addEventListener('click', salvarEtapas);

    document.querySelectorAll('[data-fechar-modal]').forEach(botao => {
        botao.addEventListener('click', () => fecharModal(botao.dataset.fecharModal));
    });
    document.querySelectorAll('.modal').forEach(modal => {
        modal.addEventListener('click', evento => {
            if (evento.target === modal) modal.style.display = 'none';
        });
    });
    document.querySelectorAll('#modal-detalhes .fechar-modal')
        .forEach(botao => botao.addEventListener('click', () => fecharModal('modal-detalhes')));
}

async function carregarTrabalhos() {
    trabalhos = await apiRequest('/equipes/' + equipeAtual + '/trabalhos');
    renderizarTrabalhos();
}

function iniciarSincronizacao() {
    window.setInterval(sincronizarAtualizacoes, 2000);
    document.addEventListener('visibilitychange', function() {
        if (document.visibilityState === 'visible') sincronizarAtualizacoes();
    });
}

async function sincronizarAtualizacoes() {
    if (sincronizacaoEmAndamento || document.visibilityState !== 'visible') return;
    sincronizacaoEmAndamento = true;

    try {
        const trabalhosAtualizados = await apiRequest('/equipes/' + equipeAtual + '/trabalhos');
        if (JSON.stringify(trabalhosAtualizados) !== JSON.stringify(trabalhos)) {
            trabalhos = trabalhosAtualizados;
            renderizarTrabalhos();
        }

        const modalDetalhes = document.getElementById('modal-detalhes');
        if (trabalhoSelecionado && modalDetalhes && modalDetalhes.style.display !== 'none') {
            const [trabalho, mensagens] = await Promise.all([
                buscarTrabalho(trabalhoSelecionado.id),
                apiRequest('/trabalhos/' + trabalhoSelecionado.id + '/mensagens')
            ]);
            const assinaturaNova = JSON.stringify({ trabalho, mensagens });
            if (assinaturaNova !== assinaturaDetalhes) {
                const campoMensagem = document.getElementById('texto-mensagem-trabalho');
                const rascunhoMensagem = campoMensagem ? campoMensagem.value : '';
                const estavaDigitando = campoMensagem && document.activeElement === campoMensagem;
                const selecao = estavaDigitando
                    ? [campoMensagem.selectionStart, campoMensagem.selectionEnd]
                    : null;

                trabalhoSelecionado = trabalho;
                await renderizarDetalhes(trabalho, mensagens);

                const campoMensagemAtualizado = document.getElementById('texto-mensagem-trabalho');
                if (campoMensagemAtualizado) {
                    campoMensagemAtualizado.value = rascunhoMensagem;
                    if (estavaDigitando) {
                        campoMensagemAtualizado.focus();
                        campoMensagemAtualizado.setSelectionRange(selecao[0], selecao[1]);
                    }
                }
            }
        }
        erroSincronizacaoRegistrado = false;
    } catch (error) {
        if (!erroSincronizacaoRegistrado) {
            console.error('Não foi possível sincronizar os trabalhos em tempo real:', error);
            erroSincronizacaoRegistrado = true;
        }
    } finally {
        sincronizacaoEmAndamento = false;
    }
}

function nomeResponsavel(trabalho) {
    const responsaveisIds = trabalho.responsaveis_ids || [trabalho.responsavel_id];
    const nomes = responsaveisIds
        .map(id => membrosEquipe.find(item => Number(item.usuario_id) === Number(id)))
        .filter(membro => membro && membro.usuario)
        .map(membro => membro.usuario.nome);
    return nomes.length ? nomes.join(', ') : 'Membro da equipe';
}

function formatarData(valor) {
    if (!valor) return 'Sem data';
    const data = new Date(valor + (valor.length === 10 ? 'T00:00:00' : ''));
    return Number.isNaN(data.getTime()) ? escaparHTML(valor) : data.toLocaleDateString('pt-BR');
}

function statusDoTrabalho(trabalho) {
    if (trabalho.status !== 'concluido' && trabalho.data_entrega) {
        const entrega = new Date(trabalho.data_entrega + 'T23:59:59');
        if (!Number.isNaN(entrega.getTime()) && entrega < new Date()) return 'atrasado';
    }
    return trabalho.status;
}

function textoStatus(status) {
    return {
        pendente: 'Pendente',
        em_andamento: 'Em andamento',
        concluido: 'Concluído',
        atrasado: 'Atrasado'
    }[status] || 'Pendente';
}

function renderizarTrabalhos() {
    const container = document.getElementById('lista-trabalhos');
    if (!container) return;
    if (!trabalhos.length) {
        container.innerHTML = '<p class="lista-vazia">Ainda não há trabalhos nesta equipe.</p>';
        return;
    }

    container.innerHTML = '';
    trabalhos.forEach(trabalho => {
        const status = statusDoTrabalho(trabalho);
        const etapas = trabalho.etapas || [];
        const aprovadas = etapas.filter(etapa => etapa.status === 'aprovada').length;
        const aguardando = etapas.some(etapa => etapa.status === 'em_analise');
        const responsaveisIds = trabalho.responsaveis_ids || [trabalho.responsavel_id];
        const souResponsavel = responsaveisIds
            .some(id => Number(id) === Number(usuarioAtual.id));
        const temEtapaDisponivel = etapas.some(etapa =>
            etapa.status !== 'aprovada' && etapa.status !== 'em_analise');
        const progresso = Math.max(0, Math.min(100, Number(trabalho.percentual) || 0));
        const card = document.createElement('article');
        card.className = 'trabalho-card';
        card.dataset.status = status;
        card.innerHTML = `
            <div class="trabalho-header">
                <h3>${escaparHTML(trabalho.titulo)}</h3>
                <span class="status ${escaparHTML(status)}">${textoStatus(status)}</span>
            </div>
            <div class="trabalho-info">
                <p><strong>Responsáveis:</strong> ${escaparHTML(nomeResponsavel(trabalho))}</p>
                <p><strong>Data de entrega:</strong> ${formatarData(trabalho.data_entrega)}</p>
                <p><strong>Descrição:</strong> ${escaparHTML(trabalho.descricao)}</p>
                <p><strong>Etapas aceitas:</strong> ${aprovadas} de ${etapas.length}</p>
                <div class="barra-progresso" role="progressbar" aria-valuenow="${progresso}" aria-valuemin="0" aria-valuemax="100">
                    <span style="width: ${progresso}%"></span>
                </div>
                <p class="percentual-progresso">${progresso}% concluído${aguardando ? ' · Envio aguardando revisão' : ''}</p>
            </div>
            <div class="trabalho-acoes"></div>
        `;

        const acoes = card.querySelector('.trabalho-acoes');
        adicionarBotao(acoes, 'Ver detalhes', 'btn-detalhes', () => abrirDetalhes(trabalho.id));
        if (souResponsavel && trabalho.status !== 'concluido') {
            adicionarBotao(
                acoes,
                temEtapaDisponivel
                    ? (aguardando ? 'Enviar outra etapa' : 'Atualizar status')
                    : 'Aguardando revisão',
                'btn-status',
                () => atualizarStatus(trabalho.id),
                !temEtapaDisponivel
            );
        }
        if (ehLider()) {
            adicionarBotao(acoes, 'Editar', 'btn-editar', () => editarTrabalho(trabalho.id));
            adicionarBotao(acoes, 'Excluir', 'btn-deletar', () => deletarTrabalho(trabalho.id));
        }
        container.appendChild(card);
    });
    filtrarTrabalhos();
}

function adicionarBotao(container, texto, classe, acao, desabilitado) {
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.className = classe;
    botao.textContent = texto;
    botao.disabled = Boolean(desabilitado);
    botao.addEventListener('click', acao);
    container.appendChild(botao);
}

function filtrarTrabalhos() {
    const filtro = document.getElementById('filtro-status');
    const statusSelecionado = filtro ? filtro.value : 'todos';
    document.querySelectorAll('#lista-trabalhos .trabalho-card').forEach(card => {
        card.style.display = statusSelecionado === 'todos' ||
            card.dataset.status === statusSelecionado ? '' : 'none';
    });
}

async function buscarTrabalho(id) {
    return apiRequest('/trabalhos/' + id);
}

async function abrirDetalhes(id) {
    try {
        const [trabalho, mensagens] = await Promise.all([
            buscarTrabalho(id),
            apiRequest('/trabalhos/' + id + '/mensagens')
        ]);
        trabalhoSelecionado = trabalho;
        await renderizarDetalhes(trabalho, mensagens);
        abrirModal('modal-detalhes');
    } catch (error) {
        await alert('❌ Não foi possível carregar os detalhes: ' + error.message);
    }
}

async function renderizarDetalhes(trabalho, mensagens) {
    const container = document.getElementById('detalhes-conteudo');
    if (!container) return;
    const etapasHtml = (trabalho.etapas || []).map((etapa, indice) => {
        const enviosHtml = (etapa.envios || []).map(envio => `
            <div class="envio-progresso">
                <div class="envio-progresso-header">
                    <strong>${escaparHTML(envio.nome_arquivo)}</strong>
                    <span class="envio-status ${escaparHTML(envio.status)}">${textoStatusEnvio(envio.status)}</span>
                </div>
                <p>Enviado em ${formatarDataHora(envio.data_criacao)}</p>
                ${envio.descricao ? `<p>${escaparHTML(envio.descricao)}</p>` : ''}
                ${envio.feedback ? `<p><strong>Feedback:</strong> ${escaparHTML(envio.feedback)}</p>` : ''}
                <a href="${escaparHTML(envio.url_arquivo)}">Baixar arquivo</a>
                ${ehLider() && envio.status === 'pendente'
                    ? `<div class="workflow-actions">
                        <button type="button" data-decisao="aprovado" data-etapa="${escaparHTML(etapa.id)}" data-envio="${escaparHTML(envio.id)}">Aprovar</button>
                        <button type="button" class="workflow-secondary" data-decisao="rejeitado" data-etapa="${escaparHTML(etapa.id)}" data-envio="${escaparHTML(envio.id)}">Rejeitar</button>
                    </div>`
                    : ''}
            </div>
        `).join('');
        return `
            <section class="etapa-progresso">
                <div class="etapa-progresso-header">
                    <h4>${indice + 1}. ${escaparHTML(etapa.nome)}</h4>
                    <span class="etapa-status ${escaparHTML(etapa.status)}">${textoStatusEtapa(etapa.status)}</span>
                </div>
                ${enviosHtml || '<p>Nenhum arquivo enviado para esta etapa.</p>'}
            </section>
        `;
    }).join('');
    const anexos = (trabalho.anexos || []).map(nome => `<li>${escaparHTML(nome)}</li>`).join('');
    const mensagemHtml = (mensagens || []).map(mensagem => `
        <div class="mensagem-trabalho">
            <strong>${escaparHTML(mensagem.usuario && mensagem.usuario.nome || 'Membro')}</strong>
            <span>${formatarDataHora(mensagem.data_criacao)}</span>
            <p>${escaparHTML(mensagem.conteudo)}</p>
        </div>
    `).join('') || '<p>Nenhuma mensagem ainda.</p>';

    container.innerHTML = `
        <p><strong>Título:</strong> ${escaparHTML(trabalho.titulo)}</p>
        <p><strong>Responsáveis:</strong> ${escaparHTML(nomeResponsavel(trabalho))}</p>
        <p><strong>Data de entrega:</strong> ${formatarData(trabalho.data_entrega)}</p>
        <p><strong>Status:</strong> ${textoStatus(statusDoTrabalho(trabalho))}</p>
        <p><strong>Progresso aceito:</strong> ${Number(trabalho.percentual) || 0}%</p>
        <p><strong>Descrição:</strong></p>
        <p>${escaparHTML(trabalho.descricao)}</p>
        <p><strong>Anexos do trabalho:</strong></p>
        <ul>${anexos || '<li>Nenhum anexo</li>'}</ul>
        <h3>Etapas e envios</h3>
        ${etapasHtml}
        <h3>Mensagens</h3>
        <div id="mensagens-lista">${mensagemHtml}</div>
        ${trabalho.permitir_comentarios ? `
            <form id="form-mensagem-trabalho">
                <label for="texto-mensagem-trabalho">Adicionar mensagem</label>
                <textarea id="texto-mensagem-trabalho" maxlength="4000" required></textarea>
                <button type="submit">Enviar mensagem</button>
            </form>
        ` : ''}
    `;

    container.querySelectorAll('[data-decisao]').forEach(botao => {
        botao.addEventListener('click', () => decidirEnvio(
            trabalho.id,
            botao.dataset.etapa,
            botao.dataset.envio,
            botao.dataset.decisao
        ));
    });
    const formularioMensagem = document.getElementById('form-mensagem-trabalho');
    if (formularioMensagem) {
        formularioMensagem.addEventListener('submit', evento => enviarMensagem(evento, trabalho.id));
    }
    assinaturaDetalhes = JSON.stringify({ trabalho, mensagens });
}

function textoStatusEtapa(status) {
    return {
        pendente: 'Pendente',
        em_analise: 'Aguardando revisão',
        aprovada: 'Aprovada',
        rejeitada: 'Rejeitada'
    }[status] || 'Pendente';
}

function textoStatusEnvio(status) {
    return {
        pendente: 'Aguardando revisão',
        aprovado: 'Aprovado',
        rejeitado: 'Rejeitado'
    }[status] || status;
}

function formatarDataHora(valor) {
    if (!valor) return '';
    const data = new Date(valor);
    return Number.isNaN(data.getTime()) ? escaparHTML(valor) : data.toLocaleString('pt-BR');
}

async function atualizarStatus(trabalhoId) {
    try {
        const trabalho = await buscarTrabalho(trabalhoId);
        const etapasDisponiveis = (trabalho.etapas || []).filter(item =>
            item.status !== 'aprovada' && item.status !== 'em_analise');
        if (!etapasDisponiveis.length) {
            await alert('Todas as etapas já foram aprovadas ou estão aguardando revisão.');
            return;
        }

        trabalhoSelecionado = trabalho;
        const select = document.getElementById('etapa-envio-id');
        select.replaceChildren();
        etapasDisponiveis.forEach(etapa => {
            const option = document.createElement('option');
            option.value = etapa.id;
            option.textContent = etapa.nome;
            select.appendChild(option);
        });
        document.getElementById('descricao-envio').value = '';
        document.getElementById('arquivo-envio').value = '';
        abrirModal('modal-envio-etapa');
    } catch (error) {
        await alert('❌ Não foi possível abrir o envio: ' + error.message);
    }
}

async function enviarEtapa(evento) {
    evento.preventDefault();
    if (!trabalhoSelecionado) return;
    const arquivo = document.getElementById('arquivo-envio').files[0];
    if (!arquivo) {
        await alert('Selecione um arquivo para enviar.');
        return;
    }
    if (arquivo.size > 16 * 1024 * 1024) {
        await alert('O arquivo deve ter no máximo 16 MB.');
        return;
    }

    const dados = new FormData();
    dados.append('arquivo', arquivo);
    dados.append('descricao', document.getElementById('descricao-envio').value.trim());
    const etapaId = document.getElementById('etapa-envio-id').value;
    try {
        await apiRequest(`/trabalhos/${trabalhoSelecionado.id}/etapas/${encodeURIComponent(etapaId)}/envios`, {
            method: 'POST',
            body: dados
        });
        fecharModal('modal-envio-etapa');
        await carregarTrabalhos();
        await alert('✅ Arquivo enviado ao líder para revisão.');
    } catch (error) {
        await alert('❌ Não foi possível enviar o arquivo: ' + error.message);
    }
}

async function decidirEnvio(trabalhoId, etapaId, envioId, decisao) {
    let feedback = '';
    if (decisao === 'aprovado') {
        if (!await confirmarPopup('Aprovar este arquivo? O progresso da etapa será contabilizado.')) return;
    } else {
        feedback = await solicitarTextoPopup('Informe o motivo da rejeição para o funcionário.', {
            title: 'Rejeitar envio',
            placeholder: 'Motivo da rejeição'
        });
        if (feedback === null) return;
        if (!feedback.trim()) {
            await alert('Informe um motivo para rejeitar o envio.');
            return;
        }
    }

    try {
        await apiRequest(
            `/trabalhos/${trabalhoId}/etapas/${encodeURIComponent(etapaId)}/envios/${encodeURIComponent(envioId)}/decisao`,
            { method: 'POST', body: { decisao, feedback: feedback.trim() } }
        );
        await carregarTrabalhos();
        await abrirDetalhes(trabalhoId);
        await alert(decisao === 'aprovado'
            ? '✅ Envio aprovado e progresso atualizado.'
            : 'Envio rejeitado. O funcionário poderá reenviar esta etapa.');
    } catch (error) {
        await alert('❌ Não foi possível registrar a decisão: ' + error.message);
    }
}

async function enviarMensagem(evento, trabalhoId) {
    evento.preventDefault();
    const campo = document.getElementById('texto-mensagem-trabalho');
    const conteudo = campo.value.trim();
    if (!conteudo) return;
    try {
        await apiRequest('/trabalhos/' + trabalhoId + '/mensagens', {
            method: 'POST',
            body: { conteudo }
        });
        await abrirDetalhes(trabalhoId);
    } catch (error) {
        await alert('❌ Não foi possível enviar a mensagem: ' + error.message);
    }
}

async function editarTrabalho(trabalhoId) {
    if (!ehLider()) return;
    try {
        trabalhoSelecionado = await buscarTrabalho(trabalhoId);
        renderizarEtapasEdicao(trabalhoSelecionado.etapas || []);
        abrirModal('modal-editar-etapas');
    } catch (error) {
        await alert('❌ Não foi possível carregar as etapas: ' + error.message);
    }
}

function renderizarEtapasEdicao(etapas) {
    const container = document.getElementById('etapas-edicao-lista');
    container.replaceChildren();
    etapas.forEach(etapa => criarLinhaEtapaEdicao(container, etapa));
}

function criarLinhaEtapaEdicao(container, etapa) {
    const linha = document.createElement('div');
    linha.className = 'etapa-edicao-row';
    if (etapa) linha.dataset.etapaId = etapa.id;
    const campo = document.createElement('input');
    campo.type = 'text';
    campo.maxLength = 120;
    campo.required = true;
    campo.value = etapa ? etapa.nome : '';
    campo.setAttribute('aria-label', 'Nome da etapa');
    const remover = document.createElement('button');
    remover.type = 'button';
    remover.textContent = 'Remover';
    const bloqueada = etapa && ['aprovada', 'em_analise'].includes(etapa.status);
    remover.disabled = Boolean(bloqueada);
    remover.title = bloqueada ? 'Etapa aprovada ou aguardando revisão' : '';
    remover.addEventListener('click', () => linha.remove());
    linha.append(campo, remover);
    container.appendChild(linha);
}

function adicionarEtapaEdicao() {
    const container = document.getElementById('etapas-edicao-lista');
    if (container.children.length >= 30) {
        alert('O limite é de 30 etapas por trabalho.');
        return;
    }
    criarLinhaEtapaEdicao(container, null);
}

async function salvarEtapas() {
    if (!trabalhoSelecionado || !ehLider()) return;
    const etapas = Array.from(document.querySelectorAll('#etapas-edicao-lista .etapa-edicao-row'))
        .map(linha => ({
            id: linha.dataset.etapaId || undefined,
            nome: linha.querySelector('input').value.trim()
        }));
    if (!etapas.length || etapas.length > 30 || etapas.some(etapa => !etapa.nome)) {
        await alert('Informe entre 1 e 30 etapas, cada uma com um nome.');
        return;
    }
    const nomes = etapas.map(etapa => etapa.nome.toLocaleLowerCase());
    if (new Set(nomes).size !== nomes.length) {
        await alert('Cada etapa deve ter um nome diferente.');
        return;
    }

    try {
        await apiRequest('/trabalhos/' + trabalhoSelecionado.id + '/etapas', {
            method: 'PUT',
            body: { etapas }
        });
        fecharModal('modal-editar-etapas');
        await carregarTrabalhos();
        await alert('✅ Etapas atualizadas com sucesso.');
    } catch (error) {
        await alert('❌ Não foi possível salvar as etapas: ' + error.message);
    }
}

async function deletarTrabalho(trabalhoId) {
    if (!ehLider()) return;
    if (!await confirmarPopup('Deseja realmente excluir este trabalho e seus arquivos enviados?')) return;
    try {
        await apiRequest('/trabalhos/' + trabalhoId, { method: 'DELETE' });
        await carregarTrabalhos();
        await alert('✅ Trabalho excluído.');
    } catch (error) {
        await alert('❌ Não foi possível excluir o trabalho: ' + error.message);
    }
}

function abrirModal(id) {
    const modal = document.getElementById(id);
    if (modal) modal.style.display = 'flex';
}

function fecharModal(id) {
    const modal = document.getElementById(id);
    if (modal) modal.style.display = 'none';
}

function fecharModalMembros() {
    fecharModal('modal-membros');
}

async function abrirModalMembros() {
    abrirModal('modal-membros');
    await Promise.all([carregarMembrosParaModal(), carregarConvitesPendentes()]);
}

async function carregarMembrosParaModal() {
    const container = document.getElementById('lista-membros-equipe');
    try {
        membrosEquipe = await apiRequest('/equipes/' + equipeAtual + '/membros');
        container.innerHTML = membrosEquipe.map(membro => `
            <div class="membro-equipe-item">
                <span>${escaparHTML(membro.usuario.nome)} (${escaparHTML(membro.usuario.email)})</span>
                ${Number(membro.usuario_id) !== Number(equipeAtualDados.criador_id)
                    ? `<button type="button" data-remover-membro="${Number(membro.usuario_id)}">Remover</button>`
                    : '<strong>Líder</strong>'}
            </div>
        `).join('') || '<p>Nenhum membro encontrado.</p>';
        container.querySelectorAll('[data-remover-membro]').forEach(botao => {
            botao.addEventListener('click', () => removerMembroEquipe(Number(botao.dataset.removerMembro)));
        });
    } catch (error) {
        container.textContent = 'Não foi possível carregar os membros: ' + error.message;
    }
}

async function carregarConvitesPendentes() {
    const container = document.getElementById('lista-convites-pendentes');
    try {
        const convites = await apiRequest('/convites/equipe/' + equipeAtual);
        const pendentes = convites.filter(convite => convite.status === 'pendente');
        container.innerHTML = pendentes.map(convite => `
            <div class="convite-equipe-item">
                <span>${escaparHTML(convite.usuario.nome)} (${escaparHTML(convite.usuario.email)})</span>
                <button type="button" data-cancelar-convite="${Number(convite.id)}">Cancelar</button>
            </div>
        `).join('') || '<p>Nenhum convite pendente.</p>';
        container.querySelectorAll('[data-cancelar-convite]').forEach(botao => {
            botao.addEventListener('click', () => cancelarConvite(Number(botao.dataset.cancelarConvite)));
        });
    } catch (error) {
        container.textContent = 'Não foi possível carregar os convites: ' + error.message;
    }
}

async function enviarConviteEquipe() {
    const campo = document.getElementById('email-novo-membro');
    const email = campo.value.trim();
    if (!email) {
        await alert('Informe o email do membro.');
        return;
    }
    try {
        await apiRequest('/convites', { method: 'POST', body: { equipe_id: Number(equipeAtual), email } });
        campo.value = '';
        await carregarConvitesPendentes();
        await alert('✅ Convite enviado.');
    } catch (error) {
        await alert('❌ Não foi possível enviar o convite: ' + error.message);
    }
}

async function removerMembroEquipe(usuarioId) {
    if (!await confirmarPopup('Remover este membro da equipe?')) return;
    try {
        await apiRequest(`/equipes/${equipeAtual}/membros/${usuarioId}`, { method: 'DELETE' });
        await carregarMembrosParaModal();
        await carregarTrabalhos();
    } catch (error) {
        await alert('❌ Não foi possível remover o membro: ' + error.message);
    }
}

async function cancelarConvite(conviteId) {
    if (!await confirmarPopup('Cancelar este convite?')) return;
    try {
        await apiRequest('/convites/' + conviteId, { method: 'DELETE' });
        await carregarConvitesPendentes();
    } catch (error) {
        await alert('❌ Não foi possível cancelar o convite: ' + error.message);
    }
}

window.atualizarStatus = atualizarStatus;
window.editarTrabalho = editarTrabalho;
window.deletarTrabalho = deletarTrabalho;
window.abrirDetalhes = abrirDetalhes;
window.fecharModalMembros = fecharModalMembros;
window.enviarConviteEquipe = enviarConviteEquipe;
