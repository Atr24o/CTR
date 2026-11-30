// main.js - VERSÃO COMPLETA COM STORAGE

// ===== AUTENTICAÇÃO =====
let usuarioLogado = false;
let notificacoesCarregadas = [];
let assinaturaNotificacoes = '';

function verificarSessao() {
    return storage.isLogado();
}

async function fazerLogout() {
    if (await confirmarPopup('Deseja realmente sair?')) {
        try {
            await apiRequest('/logout', { method: 'POST' });
            storage.fazerLogout();
            usuarioLogado = false;
            await alert('✅ Logout realizado com sucesso!');
            window.location.href = 'Main_page.html';
        } catch (error) {
            await alert('❌ Não foi possível encerrar a sessão: ' + error.message);
        }
    }
}

function getUsuarioLogado() {
    return storage.getUsuarioLogado();
}

function atualizarInterfaceUsuario() {
    const botaoUser = document.getElementById('user');
    const usuario = getUsuarioLogado();
    const linkUsuario = botaoUser ? botaoUser.closest('a') : null;

    if (botaoUser) {
        if (usuario) {
            const perfil = storage.getUsuarioPorId(usuario.id);
            botaoUser.setAttribute('data-text', usuario.nome || 'Usuário');
            if (linkUsuario) {
                linkUsuario.href = 'Perfil.html';
            }

            const icon = botaoUser.querySelector('img');
            if (icon) {
                icon.src = perfil && perfil.avatar ? perfil.avatar : 'css/images/User.png';
                icon.style.border = '2px solid #4caf50';
                icon.style.borderRadius = '50%';
            }

            botaoUser.onclick = function(event) {
                event.preventDefault();
                window.location.href = 'Perfil.html';
            };
        } else {
            botaoUser.setAttribute('data-text', 'Visitante');
            if (linkUsuario) {
                linkUsuario.href = 'Login.html';
            }

            const icon = botaoUser.querySelector('img');
            if (icon) {
                icon.src = 'css/images/User.png';
                icon.style.border = 'none';
            }

            botaoUser.onclick = function(event) {
                event.preventDefault();
                window.location.href = 'Login.html';
            };
        }
    }
}

// ===== MODAL =====
function mostrarAviso() {
    return mostrarPopup('Você precisa estar logado para criar ou entrar em uma equipe.', 'Acesso restrito');
}

// ===== VERIFICAÇÃO =====
function verificarLogin(event) {
    console.log('🔍 Verificando login...');

    const estaLogado = verificarSessao();
    console.log('📊 Status:', estaLogado ? 'Logado' : 'Não logado');

    if (!estaLogado) {
        event.preventDefault();
        console.log('🚫 Acesso bloqueado!');
        mostrarAviso();
        return false;
    }

    console.log('✅ Acesso permitido!');
    return true;
}

async function redirecionarSeNaoLogado() {
    if (!verificarSessao()) {
        await alert('❌ Você precisa estar logado para acessar esta página!');
        window.location.href = 'Main_page.html';
        return false;
    }

    try {
        const resposta = await apiRequest('/verificar_sessao');
        if (!resposta.logado) {
            storage.fazerLogout();
            await alert('❌ Sua sessão expirou. Entre novamente.');
            window.location.href = 'Login.html';
            return false;
        }
        storage.fazerLogin(Object.assign({}, storage.getUsuarioLogado(), resposta.usuario));
    } catch (error) {
        await alert('❌ Não foi possível conectar ao servidor: ' + error.message);
        return false;
    }
    return true;
}

function iniciarBannerSlideshow() {
    const imagemBanner = document.getElementById('banner-imagem');
    const envelopes = document.querySelectorAll('.envelope-banner');
    if (!imagemBanner || envelopes.length === 0 || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        return;
    }

    const slides = [
        {
            src: 'css/images/home-office.jpg',
            alt: 'Notebook em uma estação de trabalho em casa'
        },
        {
            src: 'css/images/trabalho-remoto.jpg',
            alt: 'Estação de trabalho com uma chamada de vídeo em andamento'
        }
    ];
    let indiceAtual = 0;
    const duracaoTransicao = 1800;
    const momentoTrocaImagem = duracaoTransicao / 2;
    const tempoExibicao = 7000;

    slides.forEach(function(slide) {
        const imagem = new Image();
        imagem.src = slide.src;
    });

    function trocarImagem() {
        imagemBanner.classList.add('is-fading');
        envelopes.forEach(function(envelope) {
            envelope.classList.add('is-sending');
        });
        window.setTimeout(function() {
            indiceAtual = (indiceAtual + 1) % slides.length;
            imagemBanner.src = slides[indiceAtual].src;
            imagemBanner.alt = slides[indiceAtual].alt;
            imagemBanner.classList.remove('is-fading');
        }, momentoTrocaImagem);
        window.setTimeout(function() {
            envelopes.forEach(function(envelope) {
                envelope.classList.remove('is-sending');
            });
            window.setTimeout(trocarImagem, tempoExibicao);
        }, duracaoTransicao);
    }

    window.setTimeout(trocarImagem, tempoExibicao);
}

// ===== INICIALIZAÇÃO =====
function iniciarPagina() {
    console.log('🚀 Inicializando página...');

    usuarioLogado = verificarSessao();
    atualizarInterfaceUsuario();
    iniciarBannerSlideshow();
    iniciarNotificacoes();

    const linkEntrar = document.getElementById('linkEntrar');
    const linkCriar = document.getElementById('linkCriar');

    console.log('🔍 Elementos encontrados:');
    console.log('  - linkEntrar:', linkEntrar ? '✅' : '❌');
    console.log('  - linkCriar:', linkCriar ? '✅' : '❌');

    if (linkEntrar) {
        linkEntrar.addEventListener('click', verificarLogin);
        console.log('✅ Evento adicionado ao linkEntrar');
    }

    function iniciarNotificacoes() {
        if (!storage.isLogado()) return;
        const header = document.querySelector('body > header');
        if (!header || document.getElementById('app-social-nav')) return;

        const nav = document.createElement('nav');
        nav.id = 'app-social-nav';
        nav.className = 'app-social-nav';
        nav.setAttribute('aria-label', 'Mensagens e notificações');
        nav.innerHTML = `
            <a class="app-social-chat" href="Chat.html" aria-label="Conversas" title="Conversas">
                <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                    <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-5 4v-4.7A2.5 2.5 0 0 1 4 13.5z"></path>
                </svg>
            </a>
            <button id="app-notification-toggle" type="button" aria-label="Notificações" title="Notificações" aria-expanded="false">
                <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                    <path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"></path>
                </svg>
                <span id="app-notification-count" hidden></span>
            </button>
        `;
        const userLink = header.querySelector('#user')?.closest('a');
        header.insertBefore(nav, userLink || null);

        const panel = document.createElement('section');
        panel.id = 'app-notification-panel';
        panel.className = 'app-notification-panel';
        panel.hidden = true;
        panel.innerHTML = `
            <div class="app-notification-heading">
                <strong>Notificações</strong>
                <button id="app-notification-read-all" type="button">Marcar todas como lidas</button>
            </div>
            <div id="app-notification-list"></div>
        `;
        header.appendChild(panel);

        document.getElementById('app-notification-toggle').addEventListener('click', function() {
            panel.hidden = !panel.hidden;
            this.setAttribute('aria-expanded', String(!panel.hidden));
            if (!panel.hidden) atualizarNotificacoes();
        });
        document.getElementById('app-notification-read-all').addEventListener('click', marcarTodasNotificacoesLidas);
        document.addEventListener('click', function(event) {
            if (!panel.hidden && !panel.contains(event.target) &&
                !document.getElementById('app-notification-toggle').contains(event.target)) {
                panel.hidden = true;
                document.getElementById('app-notification-toggle').setAttribute('aria-expanded', 'false');
            }
        });

        atualizarNotificacoes();
        window.setInterval(function() {
            if (document.visibilityState === 'visible') atualizarNotificacoes();
        }, 5000);
        document.addEventListener('visibilitychange', function() {
            if (document.visibilityState === 'visible') atualizarNotificacoes();
        });
    }

    async function atualizarNotificacoes() {
        try {
            const resposta = await apiRequest('/notificacoes');
            notificacoesCarregadas = resposta.notificacoes || [];
            document.getElementById('app-notification-count').textContent =
                resposta.nao_lidas ? String(resposta.nao_lidas) : '';
            document.getElementById('app-notification-count').hidden = !resposta.nao_lidas;
            document.getElementById('app-notification-toggle').setAttribute(
                'aria-label',
                resposta.nao_lidas
                    ? `Notificações, ${resposta.nao_lidas} não lidas`
                    : 'Notificações'
            );
            const assinatura = JSON.stringify(notificacoesCarregadas);
            if (assinatura !== assinaturaNotificacoes) {
                assinaturaNotificacoes = assinatura;
                renderizarNotificacoes();
            }
        } catch (error) {
            console.error('Não foi possível carregar as notificações:', error);
        }
    }

    function renderizarNotificacoes() {
        const lista = document.getElementById('app-notification-list');
        if (!lista) return;
        lista.replaceChildren();
        if (!notificacoesCarregadas.length) {
            const vazio = document.createElement('p');
            vazio.className = 'app-notification-empty';
            vazio.textContent = 'Você não tem notificações.';
            lista.appendChild(vazio);
            return;
        }

        notificacoesCarregadas.forEach(function(notificacao) {
            const botao = document.createElement('button');
            botao.type = 'button';
            botao.className = 'app-notification-item';
            if (!notificacao.lida) botao.classList.add('nao-lida');
            const texto = document.createElement('span');
            texto.textContent = notificacao.texto;
            const data = document.createElement('small');
            data.textContent = new Date(notificacao.data_criacao).toLocaleString('pt-BR');
            botao.append(texto, data);
            botao.addEventListener('click', function() {
                abrirNotificacao(notificacao);
            });
            lista.appendChild(botao);
        });
    }

    async function abrirNotificacao(notificacao) {
        try {
            await apiRequest('/notificacoes/' + notificacao.id + '/ler', { method: 'POST' });
            if (notificacao.tipo === 'mensagem') {
                window.location.href = 'Chat.html?usuario=' +
                    encodeURIComponent(notificacao.remetente.id);
            } else if ([
                'envio_progresso',
                'envio_aprovado',
                'envio_rejeitado'
            ].includes(notificacao.tipo)) {
                window.location.href = 'Trabalhos_Lancados.html?trabalho=' +
                    encodeURIComponent(notificacao.referencia_id);
            } else {
                window.location.href = 'Entrar_Equipes.html';
            }
        } catch (error) {
            await alert('Não foi possível abrir a notificação: ' + error.message);
        }
    }

    async function marcarTodasNotificacoesLidas() {
        try {
            await apiRequest('/notificacoes/ler-todas', { method: 'POST' });
            await atualizarNotificacoes();
        } catch (error) {
            await alert('Não foi possível atualizar as notificações: ' + error.message);
        }
    }

    if (linkCriar) {
        linkCriar.addEventListener('click', verificarLogin);
        console.log('✅ Evento adicionado ao linkCriar');
    }

    console.log('📝 Sistema de armazenamento local ativo');
    console.log('💾 Usuário logado:', getUsuarioLogado()?.nome || 'Nenhum');
}

// Executa quando a página carregar
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciarPagina);
} else {
    iniciarPagina();
}

// Torna funções globais
window.fazerLogout = fazerLogout;
window.verificarSessao = verificarSessao;
window.getUsuarioLogado = getUsuarioLogado;
window.redirecionarSeNaoLogado = redirecionarSeNaoLogado;