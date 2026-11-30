const tiposDeMidiaChat = new Set([
    'image/jpeg', 'image/png', 'image/webp', 'image/gif',
    'video/mp4', 'video/webm', 'video/quicktime'
]);
const reacoesChat = ['👍', '❤️', '😂', '😮', '😢', '🙏', '👏'];
let usuarioChat = null;
let contatosChat = [];
let contatoSelecionado = null;
let mensagensChat = [];
let assinaturaMensagens = '';
let assinaturaContatos = '';
let midiaSelecionada = null;
let editorImagem = null;
let editorVideo = null;
let mensagemRespondida = null;
let mensagemParaEncaminhar = null;
let rotacaoImagem = 0;
let zoomImagem = 1;
let sincronizandoChat = false;
let erroSincronizacaoChat = false;

document.addEventListener('DOMContentLoaded', inicializarChat);

async function inicializarChat() {
    if (!await redirecionarSeNaoLogado()) return;
    usuarioChat = storage.getUsuarioLogado();
    configurarEventosChat();
    window.setInterval(sincronizarChat, 2500);
    document.addEventListener('visibilitychange', function() {
        if (document.visibilityState === 'visible') sincronizarChat();
    });

    try {
        await carregarContatosChat();
        const destinatario = Number(new URLSearchParams(window.location.search).get('usuario'));
        if (destinatario && contatosChat.some(contato => contato.id === destinatario)) {
            await selecionarContato(destinatario);
        }
    } catch (error) {
        mostrarErroChat('Não foi possível carregar as conversas: ' + error.message);
    }
}

function configurarEventosChat() {
    document.getElementById('chat-busca').addEventListener('input', renderizarContatosChat);
    document.getElementById('chat-formulario').addEventListener('submit', enviarMensagemChat);
    document.getElementById('chat-arquivo').addEventListener('change', selecionarMidiaChat);
    document.getElementById('chat-remover-arquivo').addEventListener('click', removerMidiaChat);
    document.getElementById('ver-perfil-contato').addEventListener('click', verPerfilContato);
    document.getElementById('bloquear-contato').addEventListener('click', alternarBloqueioContato);
    document.getElementById('chat-cancelar-resposta').addEventListener('click', limparRespostaChat);
    document.getElementById('chat-confirmar-encaminhamento').addEventListener(
        'click',
        confirmarEncaminhamentoChat
    );
    document.querySelectorAll('[data-fechar-editor]').forEach(botao => {
        botao.addEventListener('click', fecharEditorMidia);
    });
    document.getElementById('editor-aplicar').addEventListener('click', aplicarEdicaoMidia);
    document.querySelectorAll('[data-fechar-perfil]').forEach(botao => {
        botao.addEventListener('click', fecharPerfilContato);
    });
    document.querySelectorAll('[data-fechar-encaminhar]').forEach(botao => {
        botao.addEventListener('click', fecharEncaminhamentoChat);
    });
    document.querySelectorAll('[data-fechar-dados-midia]').forEach(botao => {
        botao.addEventListener('click', fecharDadosMidiaChat);
    });
    document.addEventListener('keydown', function(evento) {
        if (evento.key === 'Escape') {
            const menuAberto = document.querySelector('.chat-mensagem-menu:not([hidden])');
            const toggle = menuAberto &&
                menuAberto.parentElement.querySelector('.chat-menu-toggle');
            fecharMenusMensagem();
            if (toggle) toggle.focus();
        }
    });
    document.addEventListener('click', function(evento) {
        if (!evento.target.closest('.chat-mensagem-menu-wrapper')) {
            fecharMenusMensagem();
        }
    });
}

async function carregarContatosChat() {
    const contatos = await apiRequest('/chat/contatos');
    const assinatura = JSON.stringify(contatos);
    contatosChat = contatos;
    if (assinatura !== assinaturaContatos) {
        assinaturaContatos = assinatura;
        renderizarContatosChat();
    }
    if (contatoSelecionado) {
        const contatoAtualizado = contatosChat.find(item => item.id === contatoSelecionado.id);
        if (contatoAtualizado) {
            contatoSelecionado = contatoAtualizado;
            atualizarCabecalhoConversa();
        } else {
            contatoSelecionado = null;
            mensagensChat = [];
            assinaturaMensagens = '';
            document.getElementById('chat-conversa').hidden = true;
            document.getElementById('chat-intro').hidden = false;
            document.getElementById('chat-mensagens').replaceChildren();
        }
    }
}

function renderizarContatosChat() {
    const container = document.getElementById('chat-contatos');
    const busca = document.getElementById('chat-busca').value.trim().toLocaleLowerCase();
    const filtrados = contatosChat.filter(contato =>
        contato.nome.toLocaleLowerCase().includes(busca) ||
        contato.email.toLocaleLowerCase().includes(busca)
    );
    container.replaceChildren();

    if (!filtrados.length) {
        const vazio = document.createElement('p');
        vazio.className = 'chat-vazio';
        vazio.textContent = contatosChat.length
            ? 'Nenhuma pessoa corresponde à busca.'
            : 'Você ainda não compartilha uma equipe com outras pessoas.';
        container.appendChild(vazio);
        return;
    }

    filtrados.forEach(contato => {
        const botao = document.createElement('button');
        botao.type = 'button';
        botao.className = 'chat-contato';
        if (contatoSelecionado && contatoSelecionado.id === contato.id) {
            botao.classList.add('selecionado');
        }
        const avatar = document.createElement('img');
        avatar.src = contato.avatar || 'css/images/User.png';
        avatar.alt = '';
        const informacoes = document.createElement('span');
        informacoes.className = 'chat-contato-info';
        const nome = document.createElement('strong');
        nome.textContent = contato.nome;
        const ultima = document.createElement('span');
        ultima.textContent = contato.ultima_mensagem ||
            (contato.equipes || []).map(equipe => equipe.nome).join(', ');
        informacoes.append(nome, ultima);
        botao.append(avatar, informacoes);

        if (contato.nao_lidas > 0) {
            const naoLidas = document.createElement('span');
            naoLidas.className = 'chat-nao-lidas';
            naoLidas.textContent = String(contato.nao_lidas);
            naoLidas.setAttribute('aria-label', `${contato.nao_lidas} mensagens não lidas`);
            botao.appendChild(naoLidas);
        }
        botao.addEventListener('click', () => selecionarContato(contato.id));
        container.appendChild(botao);
    });
}

async function selecionarContato(contatoId) {
    contatoSelecionado = contatosChat.find(contato => contato.id === Number(contatoId));
    if (!contatoSelecionado) return;
    mensagensChat = [];
    assinaturaMensagens = '';
    limparRespostaChat();
    document.getElementById('chat-intro').hidden = true;
    document.getElementById('chat-conversa').hidden = false;
    atualizarCabecalhoConversa();
    renderizarContatosChat();
    try {
        await carregarMensagensChat();
        await carregarContatosChat();
    } catch (error) {
        mostrarErroChat('Não foi possível abrir esta conversa: ' + error.message);
    }
}

function atualizarCabecalhoConversa() {
    if (!contatoSelecionado) return;
    document.getElementById('conversa-avatar').src =
        contatoSelecionado.avatar || 'css/images/User.png';
    document.getElementById('conversa-nome').textContent = contatoSelecionado.nome;
    document.getElementById('conversa-status').textContent =
        (contatoSelecionado.equipes || []).map(equipe => equipe.nome).join(', ');

    const bloqueadoPorMim = contatoSelecionado.bloqueado_por_mim;
    const bloqueouVoce = contatoSelecionado.bloqueou_voce;
    const aviso = document.getElementById('chat-aviso-bloqueio');
    const formulario = document.getElementById('chat-formulario');
    const botaoBloqueio = document.getElementById('bloquear-contato');
    const bloqueado = bloqueadoPorMim || bloqueouVoce;

    botaoBloqueio.textContent = bloqueadoPorMim ? 'Desbloquear' : 'Bloquear';
    botaoBloqueio.hidden = bloqueouVoce && !bloqueadoPorMim;
    aviso.hidden = !bloqueado;
    aviso.textContent = bloqueadoPorMim
        ? 'Você bloqueou esta pessoa. Desbloqueie para voltar a conversar.'
        : 'Esta pessoa bloqueou a conversa. Você não pode enviar mensagens.';
    formulario.hidden = bloqueado;
}

async function carregarMensagensChat() {
    if (!contatoSelecionado) return;
    const mensagens = await apiRequest(
        '/chat/conversas/' + contatoSelecionado.id + '/mensagens'
    );
    const assinatura = JSON.stringify(mensagens);
    if (assinatura !== assinaturaMensagens) {
        mensagensChat = mensagens;
        assinaturaMensagens = assinatura;
        renderizarMensagensChat();
    }
}

function renderizarMensagensChat() {
    const container = document.getElementById('chat-mensagens');
    const estavaNoFinal =
        container.scrollHeight - container.scrollTop - container.clientHeight < 100;
    container.replaceChildren();
    if (!mensagensChat.length) {
        const vazio = document.createElement('p');
        vazio.className = 'chat-vazio';
        vazio.textContent = 'Ainda não há mensagens. Comece a conversa!';
        container.appendChild(vazio);
        return;
    }

    mensagensChat.forEach(mensagem => {
        const minha = mensagem.remetente_id === usuarioChat.id;
        const bolha = document.createElement('article');
        bolha.className = `chat-mensagem${minha ? ' minha' : ''}`;
        bolha.dataset.mensagemId = mensagem.id;
        const nomeAutor = minha ? 'Você' : contatoSelecionado.nome;
        const estado = minha ? (mensagem.lida ? 'Lida' : 'Enviada') : '';
        const editada = mensagem.data_edicao ? ' · editada' : '';
        let conteudo = '';

        if (mensagem.apagada) {
            conteudo = '<p><em>Mensagem apagada</em></p>';
        } else {
            if (mensagem.midia) {
                const url = escaparHTML(mensagem.midia.url);
                const nomeArquivo = escaparHTML(mensagem.midia.nome_arquivo);
                conteudo += mensagem.midia.tipo === 'imagem'
                    ? `<img class="chat-mensagem-media" src="${url}" alt="${nomeArquivo}" loading="lazy">`
                    : `<video class="chat-mensagem-media" src="${url}" controls preload="metadata"></video>`;
            }
            if (mensagem.conteudo) conteudo += `<p>${escaparHTML(mensagem.conteudo)}</p>`;
        }

        const resposta = mensagem.resposta_a
            ? `<div class="chat-mensagem-resposta">
                <strong>${mensagem.resposta_a.remetente_id === usuarioChat.id
                    ? 'Você'
                    : escaparHTML(contatoSelecionado.nome)}</strong>
                <span>${escaparHTML(mensagem.resposta_a.conteudo)}</span>
            </div>`
            : '';
        const etiquetas = [];
        if (mensagem.encaminhada) etiquetas.push('Encaminhada');
        if (mensagem.fixada) etiquetas.push('Fixada');
        if (mensagem.favoritada_por_mim) etiquetas.push('★ Favorita');
        const htmlEtiquetas = etiquetas.length
            ? `<div class="chat-mensagem-etiquetas">${etiquetas
                .map(etiqueta => `<span>${etiqueta}</span>`).join('')}</div>`
            : '';
        const reacoes = {};
        (mensagem.reacoes || []).forEach(reacao => {
            reacoes[reacao.emoji] = (reacoes[reacao.emoji] || 0) + 1;
        });
        const botoesReacao = Object.keys(reacoes).map(emoji =>
            `<button class="chat-reacao" type="button" data-reagir="${escaparHTML(emoji)}">${escaparHTML(emoji)} ${reacoes[emoji]}</button>`
        ).join('');
        const bloqueado = contatoSelecionado.bloqueado_por_mim ||
            contatoSelecionado.bloqueou_voce;
        const menu = mensagem.apagada ? '' : criarMenuMensagem(mensagem, minha, bloqueado);

        bolha.innerHTML = `
            ${menu}
            <div class="chat-mensagem-meta">
                <span>${escaparHTML(nomeAutor)}</span>
                <span>${formatarDataHoraChat(mensagem.data_criacao)}${editada}</span>
            </div>
            ${htmlEtiquetas}
            ${resposta}
            ${conteudo}
            ${estado ? `<div class="chat-mensagem-meta"><span></span><span>${estado}</span></div>` : ''}
            ${botoesReacao ? `<div class="chat-reacoes">${botoesReacao}</div>` : ''}
        `;
        bolha.querySelectorAll('.chat-reacoes [data-reagir]').forEach(botao => {
            botao.addEventListener('click', () =>
                reagirMensagem(mensagem.id, botao.dataset.reagir));
        });
        configurarMenuMensagem(bolha, mensagem);
        container.appendChild(bolha);
    });
    if (estavaNoFinal) container.scrollTop = container.scrollHeight;
}

function criarMenuMensagem(mensagem, minha, bloqueado) {
    const opcoes = mensagem.midia
        ? [
            ['dados-midia', mensagem.midia.tipo === 'imagem' ? 'Dados da imagem' : 'Dados do vídeo'],
            ['responder', 'Responder'],
            ['copiar', 'Copiar'],
            ...(!bloqueado ? [['reagir', 'Reagir']] : []),
            ['baixar', 'Baixar'],
            ['encaminhar', 'Encaminhar'],
            ['fixar', mensagem.fixada ? 'Desafixar' : 'Fixar'],
            ['favoritar', mensagem.favoritada_por_mim ? 'Remover dos favoritos' : 'Favoritar'],
            ...(minha ? [['apagar-midia', 'Apagar']] : [])
        ]
        : [
            ['responder', 'Responder'],
            ...(minha ? [['editar', 'Editar']] : []),
            ['copiar', 'Copiar'],
            ...(!bloqueado ? [['reagir', 'Reagir']] : []),
            ['encaminhar', 'Encaminhar'],
            ['fixar', mensagem.fixada ? 'Desafixar' : 'Fixar'],
            ['favoritar', mensagem.favoritada_por_mim ? 'Remover dos favoritos' : 'Favoritar'],
            ['denunciar', 'Denunciar']
        ];
    const botoes = opcoes.map(([acao, texto]) =>
        `<button type="button" role="menuitem" data-acao-mensagem="${acao}">${texto}</button>`
    ).join('');
    const emojis = !bloqueado
        ? `<div class="chat-menu-reacoes" hidden>
            ${reacoesChat.map(emoji =>
                `<button type="button" data-reagir="${escaparHTML(emoji)}" aria-label="Reagir com ${escaparHTML(emoji)}">${escaparHTML(emoji)}</button>`
            ).join('')}
        </div>`
        : '';
    return `
        <div class="chat-mensagem-menu-wrapper">
            <button type="button" class="chat-menu-toggle" aria-label="Opções da mensagem" aria-haspopup="menu" aria-expanded="false">⌄</button>
            <div class="chat-mensagem-menu" role="menu" hidden>${botoes}${emojis}</div>
        </div>
    `;
}

function configurarMenuMensagem(bolha, mensagem) {
    const toggle = bolha.querySelector('.chat-menu-toggle');
    const menu = bolha.querySelector('.chat-mensagem-menu');
    if (!toggle || !menu) return;

    toggle.addEventListener('click', () => {
        const abrir = menu.hidden;
        fecharMenusMensagem();
        menu.hidden = !abrir;
        toggle.setAttribute('aria-expanded', String(abrir));
        if (abrir) menu.querySelector('[role="menuitem"]')?.focus();
    });
    menu.querySelectorAll('[data-acao-mensagem]').forEach(botao => {
        botao.addEventListener('click', () => {
            const acao = botao.dataset.acaoMensagem;
            if (acao === 'reagir') {
                const escolhas = menu.querySelector('.chat-menu-reacoes');
                escolhas.hidden = !escolhas.hidden;
                botao.setAttribute('aria-expanded', String(!escolhas.hidden));
                return;
            }
            fecharMenusMensagem();
            toggle.focus();
            executarAcaoMensagem(acao, mensagem);
        });
    });
    menu.querySelectorAll('[data-reagir]').forEach(botao => {
        botao.addEventListener('click', () => {
            fecharMenusMensagem();
            reagirMensagem(mensagem.id, botao.dataset.reagir);
        });
    });
}

function fecharMenusMensagem() {
    document.querySelectorAll('.chat-mensagem-menu').forEach(menu => {
        menu.hidden = true;
        const toggle = menu.parentElement.querySelector('.chat-menu-toggle');
        if (toggle) toggle.setAttribute('aria-expanded', 'false');
    });
}

async function executarAcaoMensagem(acao, mensagem) {
    try {
        if (acao === 'responder') {
            prepararRespostaChat(mensagem);
        } else if (acao === 'editar') {
            await editarMensagemChat(mensagem);
        } else if (acao === 'copiar') {
            await copiarMensagemChat(mensagem);
        } else if (acao === 'dados-midia') {
            abrirDadosMidiaChat(mensagem);
        } else if (acao === 'baixar') {
            baixarMidiaChat(mensagem);
        } else if (acao === 'encaminhar') {
            abrirEncaminhamentoChat(mensagem);
        } else if (acao === 'fixar') {
            await definirFixacaoMensagem(mensagem);
        } else if (acao === 'favoritar') {
            await definirFavoritoMensagem(mensagem);
        } else if (acao === 'apagar-midia') {
            await apagarMidiaChat(mensagem);
        } else if (acao === 'denunciar') {
            await denunciarMensagemChat(mensagem);
        }
    } catch (error) {
        mostrarErroChat('Não foi possível concluir a ação: ' + error.message);
    }
}

function formatarDataHoraChat(valor) {
    const data = new Date(valor);
    return Number.isNaN(data.getTime()) ? '' : data.toLocaleString('pt-BR');
}

async function enviarMensagemChat(evento) {
    evento.preventDefault();
    if (!contatoSelecionado) return;
    const texto = document.getElementById('chat-texto').value.trim();
    if (!texto && !midiaSelecionada) {
        mostrarErroChat('Escreva uma mensagem ou selecione uma foto/vídeo.');
        return;
    }

    const botao = document.getElementById('chat-enviar');
    botao.disabled = true;
    try {
        let body = { conteudo: texto };
        if (mensagemRespondida) body.responder_a_id = mensagemRespondida.id;
        if (midiaSelecionada) {
            body = new FormData();
            body.append('conteudo', texto);
            body.append('arquivo', midiaSelecionada);
            if (mensagemRespondida) {
                body.append('responder_a_id', mensagemRespondida.id);
            }
        }
        await apiRequest(
            '/chat/conversas/' + contatoSelecionado.id + '/mensagens',
            { method: 'POST', body }
        );
        document.getElementById('chat-texto').value = '';
        limparRespostaChat();
        removerMidiaChat();
        await Promise.all([carregarMensagensChat(), carregarContatosChat()]);
        document.getElementById('chat-texto').focus();
    } catch (error) {
        mostrarErroChat('Não foi possível enviar a mensagem: ' + error.message);
    } finally {
        botao.disabled = false;
    }
}

async function editarMensagemChat(mensagem) {
    const conteudo = await solicitarTextoPopup('Edite o texto da mensagem:', {
        title: 'Editar mensagem',
        value: mensagem.conteudo || '',
        placeholder: 'Texto da mensagem'
    });
    if (conteudo === null || conteudo.trim() === (mensagem.conteudo || '')) return;
    await apiRequest('/chat/mensagens/' + mensagem.id, {
        method: 'PATCH',
        body: { conteudo }
    });
    await carregarMensagensChat();
}

async function apagarMensagemChat(mensagemId, textoConfirmacao) {
    if (!await confirmarPopup(textoConfirmacao)) return;
    await apiRequest('/chat/mensagens/' + mensagemId, { method: 'DELETE' });
    await Promise.all([carregarMensagensChat(), carregarContatosChat()]);
}

async function reagirMensagem(mensagemId, emoji) {
    try {
        await apiRequest('/chat/mensagens/' + mensagemId + '/reacoes', {
            method: 'POST',
            body: { emoji }
        });
        await carregarMensagensChat();
    } catch (error) {
        mostrarErroChat('Não foi possível registrar a reação: ' + error.message);
    }
}

function prepararRespostaChat(mensagem) {
    mensagemRespondida = mensagem;
    document.getElementById('chat-resposta-autor').textContent =
        mensagem.remetente_id === usuarioChat.id ? 'você' : contatoSelecionado.nome;
    document.getElementById('chat-resposta-conteudo').textContent =
        resumoMensagemChat(mensagem);
    document.getElementById('chat-resposta-preview').hidden = false;
    document.getElementById('chat-texto').focus();
}

function limparRespostaChat() {
    mensagemRespondida = null;
    const preview = document.getElementById('chat-resposta-preview');
    if (preview) preview.hidden = true;
}

function resumoMensagemChat(mensagem) {
    if (mensagem.apagada) return 'Mensagem apagada';
    return mensagem.conteudo || (
        mensagem.midia && mensagem.midia.tipo === 'imagem' ? 'Foto' : 'Vídeo'
    );
}

async function copiarMensagemChat(mensagem) {
    if (!mensagem.midia) {
        if (!navigator.clipboard || !navigator.clipboard.writeText) {
            throw new Error('A cópia não é suportada neste navegador.');
        }
        await navigator.clipboard.writeText(mensagem.conteudo || '');
        await mostrarPopup('Texto copiado.');
        return;
    }

    const url = new URL(mensagem.midia.url, window.location.href).href;
    if (mensagem.midia.tipo === 'imagem' && navigator.clipboard &&
        navigator.clipboard.write && window.ClipboardItem && window.createImageBitmap) {
        const resposta = await fetch(url, { credentials: 'same-origin' });
        if (!resposta.ok) throw new Error('Não foi possível acessar a imagem.');
        const bitmap = await window.createImageBitmap(await resposta.blob());
        const canvas = document.createElement('canvas');
        canvas.width = bitmap.width;
        canvas.height = bitmap.height;
        canvas.getContext('2d').drawImage(bitmap, 0, 0);
        bitmap.close();
        const png = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
        if (!png) throw new Error('Não foi possível preparar a imagem para copiar.');
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': png })]);
        await mostrarPopup('Imagem copiada.');
        return;
    }
    if (!navigator.clipboard || !navigator.clipboard.writeText) {
        throw new Error('A cópia não é suportada neste navegador.');
    }
    await navigator.clipboard.writeText(url);
    await mostrarPopup('Link da mídia copiado.');
}

function abrirDadosMidiaChat(mensagem) {
    const media = mensagem.midia;
    const bolha = document.querySelector(
        `.chat-mensagem[data-mensagem-id="${mensagem.id}"]`
    );
    const elemento = bolha && bolha.querySelector('.chat-mensagem-media');
    const dados = [
        ['Arquivo', media.nome_arquivo],
        ['Tipo', media.mimetype || media.tipo],
        ['Tamanho', formatarTamanhoMidia(media.tamanho)],
        ['Enviada', formatarDataHoraChat(mensagem.data_criacao)]
    ];
    if (elemento instanceof HTMLImageElement && elemento.naturalWidth) {
        dados.push(['Dimensões', `${elemento.naturalWidth} × ${elemento.naturalHeight} px`]);
    } else if (elemento instanceof HTMLVideoElement && elemento.videoWidth) {
        dados.push(['Resolução', `${elemento.videoWidth} × ${elemento.videoHeight} px`]);
        if (Number.isFinite(elemento.duration)) {
            dados.push(['Duração', `${elemento.duration.toFixed(1)} segundos`]);
        }
    }
    const lista = document.getElementById('chat-dados-midia-lista');
    lista.replaceChildren();
    dados.forEach(([rotulo, valor]) => {
        const titulo = document.createElement('dt');
        titulo.textContent = rotulo;
        const detalhe = document.createElement('dd');
        detalhe.textContent = valor || 'Não disponível';
        lista.append(titulo, detalhe);
    });
    document.getElementById('chat-dados-midia-overlay').hidden = false;
}

function formatarTamanhoMidia(bytes) {
    if (!Number.isFinite(bytes)) return 'Não disponível';
    if (bytes < 1024) return `${bytes} bytes`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function fecharDadosMidiaChat() {
    document.getElementById('chat-dados-midia-overlay').hidden = true;
}

function baixarMidiaChat(mensagem) {
    const link = document.createElement('a');
    link.href = mensagem.midia.url;
    link.download = mensagem.midia.nome_arquivo;
    document.body.appendChild(link);
    link.click();
    link.remove();
}

function abrirEncaminhamentoChat(mensagem) {
    const elegiveis = contatosChat.filter(contato =>
        contato.id !== contatoSelecionado.id &&
        !contato.bloqueado_por_mim &&
        !contato.bloqueou_voce
    );
    if (!elegiveis.length) {
        mostrarErroChat('Não há outra pessoa disponível na sua equipe para encaminhar.');
        return;
    }
    mensagemParaEncaminhar = mensagem;
    const seletor = document.getElementById('chat-encaminhar-destinatario');
    seletor.replaceChildren();
    elegiveis.forEach(contato => {
        const opcao = document.createElement('option');
        opcao.value = String(contato.id);
        opcao.textContent = contato.nome;
        seletor.appendChild(opcao);
    });
    document.getElementById('chat-encaminhar-overlay').hidden = false;
    seletor.focus();
}

function fecharEncaminhamentoChat() {
    mensagemParaEncaminhar = null;
    document.getElementById('chat-encaminhar-overlay').hidden = true;
}

async function confirmarEncaminhamentoChat() {
    if (!mensagemParaEncaminhar) return;
    const botao = document.getElementById('chat-confirmar-encaminhamento');
    botao.disabled = true;
    try {
        await apiRequest(
            '/chat/mensagens/' + mensagemParaEncaminhar.id + '/encaminhar',
            {
                method: 'POST',
                body: {
                    destinatario_id: Number(
                        document.getElementById('chat-encaminhar-destinatario').value
                    )
                }
            }
        );
        fecharEncaminhamentoChat();
        await mostrarPopup('Mensagem encaminhada.');
        await carregarContatosChat();
    } catch (error) {
        mostrarErroChat('Não foi possível encaminhar: ' + error.message);
    } finally {
        botao.disabled = false;
    }
}

async function definirFixacaoMensagem(mensagem) {
    await apiRequest('/chat/mensagens/' + mensagem.id + '/fixar', {
        method: 'POST',
        body: { fixada: !mensagem.fixada }
    });
    await carregarMensagensChat();
}

async function definirFavoritoMensagem(mensagem) {
    await apiRequest('/chat/mensagens/' + mensagem.id + '/favoritos', {
        method: 'POST',
        body: { favorita: !mensagem.favoritada_por_mim }
    });
    await carregarMensagensChat();
}

async function apagarMidiaChat(mensagem) {
    await apagarMensagemChat(
        mensagem.id,
        'Apagar esta mídia e sua legenda para os dois participantes?'
    );
}

async function denunciarMensagemChat(mensagem) {
    const motivo = await solicitarTextoPopup('Descreva o motivo da denúncia (opcional):', {
        title: 'Denunciar mensagem',
        placeholder: 'Motivo da denúncia'
    });
    if (motivo === null) return;
    if (motivo.trim().length > 500) {
        mostrarErroChat('O motivo da denúncia deve ter até 500 caracteres.');
        return;
    }
    await apiRequest('/chat/mensagens/' + mensagem.id + '/denunciar', {
        method: 'POST',
        body: { motivo: motivo.trim() }
    });
    await mostrarPopup('Denúncia enviada. Obrigado por nos avisar.');
}

async function verPerfilContato() {
    if (!contatoSelecionado) return;
    try {
        const perfil = await apiRequest('/chat/contatos/' + contatoSelecionado.id);
        document.getElementById('perfil-contato-avatar').src =
            perfil.avatar || 'css/images/User.png';
        document.getElementById('perfil-contato-titulo').textContent = perfil.nome;
        document.getElementById('perfil-contato-profissao').textContent =
            perfil.profissao || 'Profissão não informada';
        document.getElementById('perfil-contato-email').textContent = perfil.email;
        document.getElementById('perfil-contato-equipes').textContent =
            'Equipe(s): ' + (contatoSelecionado.equipes || [])
                .map(equipe => equipe.nome).join(', ');
        document.getElementById('chat-perfil-overlay').hidden = false;
    } catch (error) {
        mostrarErroChat('Não foi possível abrir o perfil: ' + error.message);
    }
}

function fecharPerfilContato() {
    document.getElementById('chat-perfil-overlay').hidden = true;
}

async function alternarBloqueioContato() {
    if (!contatoSelecionado) return;
    const bloqueado = contatoSelecionado.bloqueado_por_mim;
    if (!bloqueado && !await confirmarPopup(
        'Bloquear esta pessoa? Ela não poderá enviar mensagens para você.'
    )) return;
    try {
        await apiRequest(
            '/chat/contatos/' + contatoSelecionado.id + '/bloqueio',
            { method: bloqueado ? 'DELETE' : 'POST' }
        );
        await carregarContatosChat();
        renderizarMensagensChat();
    } catch (error) {
        mostrarErroChat('Não foi possível alterar o bloqueio: ' + error.message);
    }
}

async function selecionarMidiaChat(evento) {
    const arquivo = evento.target.files[0];
    if (!arquivo) return;
    if (!tiposDeMidiaChat.has(arquivo.type)) {
        mostrarErroChat('Escolha uma foto JPG, PNG, WebP, GIF ou vídeo MP4, WebM ou MOV.');
        evento.target.value = '';
        return;
    }
    if (arquivo.size > 16 * 1024 * 1024) {
        mostrarErroChat('A mídia deve ter no máximo 16 MB.');
        evento.target.value = '';
        return;
    }
    midiaSelecionada = arquivo;
    document.getElementById('chat-arquivo-nome').textContent = arquivo.name;
    document.getElementById('chat-remover-arquivo').hidden = false;
    try {
        if (arquivo.type.startsWith('image/')) await abrirEditorImagem(arquivo);
        else await abrirEditorVideo(arquivo);
    } catch (error) {
        removerMidiaChat();
        mostrarErroChat('Não foi possível abrir o editor: ' + error.message);
    }
}

async function abrirEditorImagem(arquivo) {
    fecharEditorMidia();
    rotacaoImagem = 0;
    zoomImagem = 1;
    const url = URL.createObjectURL(arquivo);
    editorImagem = new Image();
    editorImagem.onload = function() {
        URL.revokeObjectURL(url);
        document.getElementById('editor-aplicar').disabled = false;
        desenharPreviaImagem();
    };
    editorImagem.onerror = function() {
        URL.revokeObjectURL(url);
        mostrarErroEditor('Não foi possível ler a imagem.');
    };
    editorImagem.src = url;
    document.getElementById('editor-controles').innerHTML = `
        <div class="editor-rotacao">
            <button type="button" id="girar-imagem-esquerda">Girar à esquerda</button>
            <button type="button" id="girar-imagem-direita">Girar à direita</button>
        </div>
        <label>Recorte central / zoom
            <input id="zoom-imagem" type="range" min="1" max="3" step="0.1" value="1">
        </label>
    `;
    document.getElementById('girar-imagem-esquerda').addEventListener('click', () => {
        rotacaoImagem = (rotacaoImagem + 270) % 360;
        desenharPreviaImagem();
    });
    document.getElementById('girar-imagem-direita').addEventListener('click', () => {
        rotacaoImagem = (rotacaoImagem + 90) % 360;
        desenharPreviaImagem();
    });
    document.getElementById('zoom-imagem').addEventListener('input', evento => {
        zoomImagem = Number(evento.target.value);
        desenharPreviaImagem();
    });
    document.getElementById('editor-aplicar').disabled = true;
    document.getElementById('editor-aplicar').textContent = 'Aplicar edição';
    document.getElementById('chat-editor').hidden = false;
}

function desenharPreviaImagem() {
    if (!editorImagem || !editorImagem.complete) return;
    const canvas = criarCanvasImagem();
    document.getElementById('editor-preview').replaceChildren(canvas);
}

function criarCanvasImagem() {
    const escala = Math.min(
        1,
        1600 / Math.max(editorImagem.naturalWidth, editorImagem.naturalHeight)
    );
    const largura = Math.max(1, Math.round(editorImagem.naturalWidth * escala));
    const altura = Math.max(1, Math.round(editorImagem.naturalHeight * escala));
    const girada = document.createElement('canvas');
    const trocaDimensoes = rotacaoImagem % 180 !== 0;
    girada.width = trocaDimensoes ? altura : largura;
    girada.height = trocaDimensoes ? largura : altura;
    const contextoGirada = girada.getContext('2d');
    contextoGirada.translate(girada.width / 2, girada.height / 2);
    contextoGirada.rotate(rotacaoImagem * Math.PI / 180);
    contextoGirada.drawImage(editorImagem, -largura / 2, -altura / 2, largura, altura);

    const corteLargura = girada.width / zoomImagem;
    const corteAltura = girada.height / zoomImagem;
    const esquerda = (girada.width - corteLargura) / 2;
    const topo = (girada.height - corteAltura) / 2;
    const escalaPreview = Math.min(1, 720 / Math.max(corteLargura, corteAltura));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(corteLargura * escalaPreview));
    canvas.height = Math.max(1, Math.round(corteAltura * escalaPreview));
    canvas.getContext('2d').drawImage(
        girada,
        esquerda, topo, corteLargura, corteAltura,
        0, 0, canvas.width, canvas.height
    );
    return canvas;
}

async function abrirEditorVideo(arquivo) {
    fecharEditorMidia();
    const preview = document.getElementById('editor-preview');
    editorVideo = document.createElement('video');
    editorVideo.controls = true;
    editorVideo.preload = 'metadata';
    editorVideo.src = URL.createObjectURL(arquivo);
    preview.replaceChildren(editorVideo);
    document.getElementById('editor-controles').innerHTML = `
        <label>Início do corte (segundos)
            <input id="corte-inicio" type="number" min="0" step="0.1" value="0">
        </label>
        <label>Fim do corte (segundos)
            <input id="corte-fim" type="number" min="0" step="0.1">
        </label>
        <p>O vídeo editado será enviado em formato WebM quando o navegador oferecer suporte.</p>
    `;
    await new Promise((resolve, reject) => {
        editorVideo.addEventListener('loadedmetadata', resolve, { once: true });
        editorVideo.addEventListener(
            'error',
            () => reject(new Error('Formato de vídeo inválido.')),
            { once: true }
        );
    });
    const campoFim = document.getElementById('corte-fim');
    campoFim.max = String(editorVideo.duration);
    campoFim.value = String(editorVideo.duration);
    document.getElementById('corte-inicio').max = String(editorVideo.duration);
    document.getElementById('editor-aplicar').disabled = false;
    document.getElementById('editor-aplicar').textContent = 'Aplicar corte';
    document.getElementById('chat-editor').hidden = false;
}

async function aplicarEdicaoMidia() {
    if (editorImagem) {
        try {
            const canvas = criarCanvasImagem();
            const usaJpeg = midiaSelecionada.type === 'image/jpeg';
            const mimetype = usaJpeg ? 'image/jpeg' : 'image/png';
            const blob = await new Promise(resolve =>
                canvas.toBlob(resolve, mimetype, 0.92));
            if (!blob) throw new Error('Não foi possível gerar a imagem editada.');
            if (blob.size > 16 * 1024 * 1024) {
                throw new Error('A imagem editada ultrapassou o limite de 16 MB.');
            }
            const nome = midiaSelecionada.name.replace(/\.[^.]+$/, usaJpeg ? '.jpg' : '.png');
            midiaSelecionada = new File([blob], nome, { type: mimetype });
            document.getElementById('chat-arquivo-nome').textContent = nome;
            fecharEditorMidia();
        } catch (error) {
            mostrarErroEditor(error.message);
        }
        return;
    }
    if (!editorVideo) return;
    const inicio = Number(document.getElementById('corte-inicio').value);
    const fim = Number(document.getElementById('corte-fim').value);
    if (!Number.isFinite(inicio) || !Number.isFinite(fim) ||
        inicio < 0 || fim <= inicio || fim > editorVideo.duration) {
        mostrarErroEditor('Informe um intervalo de corte válido.');
        return;
    }
    if (inicio <= 0.05 && fim >= editorVideo.duration - 0.05) {
        fecharEditorMidia();
        return;
    }

    const botao = document.getElementById('editor-aplicar');
    botao.disabled = true;
    botao.textContent = 'Preparando vídeo...';
    try {
        midiaSelecionada = await cortarVideo(midiaSelecionada, editorVideo, inicio, fim);
        document.getElementById('chat-arquivo-nome').textContent = midiaSelecionada.name;
        fecharEditorMidia();
    } catch (error) {
        mostrarErroEditor(error.message);
    } finally {
        botao.disabled = false;
        botao.textContent = 'Aplicar corte';
    }
}

async function cortarVideo(arquivo, video, inicio, fim) {
    const capturar = video.captureStream || video.mozCaptureStream;
    if (!capturar || !window.MediaRecorder) {
        throw new Error('Este navegador não oferece suporte ao corte de vídeo. Tente Chrome ou Edge atualizado.');
    }
    const tipo = MediaRecorder.isTypeSupported('video/webm;codecs=vp9,opus')
        ? 'video/webm;codecs=vp9,opus'
        : 'video/webm';
    if (!MediaRecorder.isTypeSupported(tipo)) {
        throw new Error('O navegador não oferece um formato de vídeo editável compatível.');
    }
    video.pause();
    if (Math.abs(video.currentTime - inicio) > 0.05) {
        await new Promise(resolve => {
            video.addEventListener('seeked', resolve, { once: true });
            video.currentTime = inicio;
        });
    }
    const stream = capturar.call(video);
    const gravador = new MediaRecorder(stream, { mimeType: tipo });
    const partes = [];
    return new Promise((resolve, reject) => {
        let finalizado = false;
        const limpar = () => {
            stream.getTracks().forEach(track => track.stop());
            video.removeEventListener('timeupdate', verificarFim);
            video.removeEventListener('ended', parar);
        };
        const parar = () => {
            if (gravador.state !== 'inactive') gravador.stop();
            video.pause();
        };
        const verificarFim = () => {
            if (video.currentTime >= fim) parar();
        };
        const falhar = erro => {
            if (finalizado) return;
            finalizado = true;
            limpar();
            reject(erro);
        };
        gravador.ondataavailable = evento => {
            if (evento.data.size) partes.push(evento.data);
        };
        gravador.onerror = () => falhar(new Error('Falha ao processar o vídeo.'));
        gravador.onstop = () => {
            if (finalizado) return;
            finalizado = true;
            limpar();
            const blob = new Blob(partes, { type: gravador.mimeType || 'video/webm' });
            if (!blob.size) {
                reject(new Error('O navegador não conseguiu gerar o vídeo editado.'));
                return;
            }
            if (blob.size > 16 * 1024 * 1024) {
                reject(new Error('O vídeo editado ultrapassou o limite de 16 MB.'));
                return;
            }
            const nome = arquivo.name.replace(/\.[^.]+$/, '') + '-editado.webm';
            resolve(new File([blob], nome, { type: 'video/webm' }));
        };
        video.addEventListener('timeupdate', verificarFim);
        video.addEventListener('ended', parar);
        gravador.start();
        video.play().catch(() => {
            parar();
            falhar(new Error('Não foi possível reproduzir o vídeo para aplicar o corte.'));
        });
    });
}

function mostrarErroEditor(texto) {
    document.getElementById('editor-erro').textContent = texto;
}

function fecharEditorMidia() {
    document.getElementById('chat-editor').hidden = true;
    document.getElementById('editor-preview').replaceChildren();
    document.getElementById('editor-controles').replaceChildren();
    document.getElementById('editor-erro').textContent = '';
    const aplicar = document.getElementById('editor-aplicar');
    aplicar.disabled = false;
    aplicar.textContent = 'Aplicar edição';
    if (editorVideo && editorVideo.src.startsWith('blob:')) {
        URL.revokeObjectURL(editorVideo.src);
    }
    editorVideo = null;
    editorImagem = null;
}

function removerMidiaChat() {
    midiaSelecionada = null;
    document.getElementById('chat-arquivo').value = '';
    document.getElementById('chat-arquivo-nome').textContent = '';
    document.getElementById('chat-remover-arquivo').hidden = true;
    fecharEditorMidia();
}

async function sincronizarChat() {
    if (sincronizandoChat || document.visibilityState !== 'visible') return;
    sincronizandoChat = true;
    try {
        await carregarContatosChat();
        if (contatoSelecionado) await carregarMensagensChat();
        erroSincronizacaoChat = false;
    } catch (error) {
        if (!erroSincronizacaoChat) {
            console.error('Não foi possível sincronizar o chat:', error);
            erroSincronizacaoChat = true;
        }
    } finally {
        sincronizandoChat = false;
    }
}

function mostrarErroChat(mensagem) {
    mostrarPopup(mensagem, 'Chat');
}
