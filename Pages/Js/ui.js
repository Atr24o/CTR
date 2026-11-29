(function() {
    const filaDialogos = [];
    let dialogoAtivo = false;
    let overlay;
    let titulo;
    let mensagem;
    let campoTexto;
    let botaoCancelar;
    let botaoConfirmar;
    let dialogoAtual;

    function criarDialogo() {
        overlay = document.createElement('div');
        overlay.className = 'dialog-overlay';
        overlay.hidden = true;
        overlay.innerHTML = `
            <section class="app-dialog" role="alertdialog" aria-modal="true" aria-labelledby="dialog-title" aria-describedby="dialog-message">
                <h2 id="dialog-title"></h2>
                <p id="dialog-message"></p>
                <input class="dialog-input" type="text">
                <div class="dialog-actions">
                    <button class="dialog-button dialog-button--cancel" type="button"></button>
                    <button class="dialog-button dialog-button--confirm" type="button"></button>
                </div>
            </section>
        `;
        document.body.appendChild(overlay);

        titulo = overlay.querySelector('#dialog-title');
        mensagem = overlay.querySelector('#dialog-message');
        campoTexto = overlay.querySelector('.dialog-input');
        botaoCancelar = overlay.querySelector('.dialog-button--cancel');
        botaoConfirmar = overlay.querySelector('.dialog-button--confirm');

        botaoCancelar.addEventListener('click', function() {
            concluirDialogo(dialogoAtual.type === 'prompt' ? null : false);
        });
        botaoConfirmar.addEventListener('click', function() {
            concluirDialogo(dialogoAtual.type === 'prompt' ? campoTexto.value : true);
        });
        campoTexto.addEventListener('keydown', function(event) {
            if (event.key === 'Enter') {
                event.preventDefault();
                concluirDialogo(campoTexto.value);
            }
        });
        overlay.addEventListener('click', function(event) {
            if (event.target === overlay) {
                concluirDialogo(dialogoAtual.type === 'prompt' ? null : false);
            }
        });
        document.addEventListener('keydown', function(event) {
            if (dialogoAtivo && event.key === 'Escape') {
                concluirDialogo(dialogoAtual.type === 'prompt' ? null : false);
            }
        });
    }

    function concluirDialogo(resultado) {
        if (!dialogoAtual) return;

        const dialogo = dialogoAtual;
        dialogoAtual = null;
        overlay.hidden = true;
        dialogoAtivo = false;
        dialogo.resolve(resultado);
        processarFila();
    }

    function processarFila() {
        if (dialogoAtivo || filaDialogos.length === 0) return;

        dialogoAtivo = true;
        dialogoAtual = filaDialogos.shift();
        titulo.textContent = dialogoAtual.title;
        mensagem.textContent = dialogoAtual.message;
        mensagem.hidden = !dialogoAtual.message;
        campoTexto.hidden = dialogoAtual.type !== 'prompt';
        campoTexto.value = dialogoAtual.value || '';
        campoTexto.placeholder = dialogoAtual.placeholder || '';
        campoTexto.type = dialogoAtual.inputType || 'text';
        botaoCancelar.hidden = dialogoAtual.type === 'alert';
        botaoCancelar.textContent = dialogoAtual.cancelLabel || 'Cancelar';
        botaoConfirmar.textContent = dialogoAtual.confirmLabel || 'OK';
        overlay.hidden = false;

        window.requestAnimationFrame(function() {
            if (dialogoAtual && dialogoAtual.type === 'prompt') {
                campoTexto.focus();
            } else if (dialogoAtual) {
                botaoConfirmar.focus();
            }
        });
    }

    function abrirDialogo(opcoes) {
        return new Promise(function(resolve) {
            filaDialogos.push(Object.assign({ title: 'Aviso', message: '' }, opcoes, { resolve }));
            processarFila();
        });
    }

    window.mostrarPopup = function(message, title) {
        return abrirDialogo({ type: 'alert', title: title || 'Aviso', message: String(message) });
    };
    window.confirmarPopup = function(message, title) {
        return abrirDialogo({
            type: 'confirm',
            title: title || 'Confirmação',
            message: String(message),
            confirmLabel: 'Confirmar'
        });
    };
    window.solicitarTextoPopup = function(message, options) {
        options = options || {};
        return abrirDialogo({
            type: 'prompt',
            title: options.title || 'Informação',
            message: String(message),
            value: options.value || '',
            placeholder: options.placeholder || '',
            inputType: options.inputType || 'text',
            confirmLabel: options.confirmLabel || 'Continuar'
        });
    };

    window.alert = function(message) {
        return window.mostrarPopup(message);
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', criarDialogo, { once: true });
    } else {
        criarDialogo();
    }
})();
