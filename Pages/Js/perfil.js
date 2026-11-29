const tamanhoMaximoFoto = 1024 * 1024;
let avatarSelecionado = null;
let avatarEmCarregamento = false;
let usuarioDoPerfil = null;

document.addEventListener('DOMContentLoaded', async function() {
    if (!await redirecionarSeNaoLogado()) return;
    const sessao = storage.getUsuarioLogado();
    if (!sessao) {
        await alert('Faça login para visualizar seu perfil.');
        window.location.href = 'Login.html';
        return;
    }

    try {
        usuarioDoPerfil = await apiRequest('/usuarios/' + sessao.id);
    } catch (error) {
        mostrarMensagem(error.message || 'Não foi possível localizar os dados da sua conta.', 'erro');
        return;
    }

    document.getElementById('nome-perfil').value = usuarioDoPerfil.nome || '';
    document.getElementById('email-perfil').value = usuarioDoPerfil.email || '';
    document.getElementById('profissao-perfil').value = usuarioDoPerfil.profissao || '';
    document.getElementById('avatar-preview').src = usuarioDoPerfil.avatar || 'css/images/User.png';

    document.getElementById('form-perfil').addEventListener('submit', salvarPerfil);
    document.getElementById('foto-perfil').addEventListener('change', selecionarFoto);
    document.getElementById('sair-perfil').addEventListener('click', sairDaConta);
    document.getElementById('excluir-perfil').addEventListener('click', excluirPerfil);
});

function selecionarFoto(event) {
    const arquivo = event.target.files[0];
    if (!arquivo) return;

    const tiposPermitidos = ['image/jpeg', 'image/png', 'image/gif', 'image/webp'];
    if (!tiposPermitidos.includes(arquivo.type)) {
        mostrarMensagem('Escolha uma imagem JPG, PNG, GIF ou WebP.', 'erro');
        event.target.value = '';
        return;
    }

    if (arquivo.size > tamanhoMaximoFoto) {
        mostrarMensagem('A imagem deve ter no máximo 1 MB.', 'erro');
        event.target.value = '';
        return;
    }

    avatarEmCarregamento = true;
    const leitor = new FileReader();

    leitor.onload = function() {
        if (typeof leitor.result !== 'string') {
            avatarEmCarregamento = false;
            mostrarMensagem('Não foi possível carregar essa imagem.', 'erro');
            return;
        }

        avatarSelecionado = leitor.result;
        document.getElementById('avatar-preview').src = avatarSelecionado;
        avatarEmCarregamento = false;
        mostrarMensagem('Prévia da foto atualizada. Salve para aplicar.', '');
    };

    leitor.onerror = function() {
        avatarEmCarregamento = false;
        mostrarMensagem('Ocorreu um erro ao ler a imagem.', 'erro');
    };

    leitor.readAsDataURL(arquivo);
}

async function salvarPerfil(event) {
    event.preventDefault();

    if (avatarEmCarregamento) {
        mostrarMensagem('Aguarde o carregamento da imagem antes de salvar.', 'erro');
        return;
    }

    const nome = document.getElementById('nome-perfil').value.trim();
    const email = document.getElementById('email-perfil').value.trim();
    const profissao = document.getElementById('profissao-perfil').value.trim();
    const novaSenha = document.getElementById('nova-senha').value;
    const confirmarSenha = document.getElementById('confirmar-senha').value;

    if (!nome || !email) {
        mostrarMensagem('Nome e email são obrigatórios.', 'erro');
        return;
    }

    if (novaSenha || confirmarSenha) {
        if (novaSenha.length < 8) {
            mostrarMensagem('A nova senha deve ter no mínimo 8 caracteres.', 'erro');
            return;
        }

        if (novaSenha !== confirmarSenha) {
            mostrarMensagem('As senhas não coincidem.', 'erro');
            return;
        }
    }

    const dados = { nome, email, profissao };
    if (novaSenha) dados.senha = novaSenha;
    if (avatarSelecionado) dados.avatar = avatarSelecionado;

    try {
        const resposta = await apiRequest('/usuarios/' + usuarioDoPerfil.id, {
            method: 'PUT',
            body: dados
        });
        usuarioDoPerfil = resposta.usuario;
        storage.fazerLogin(usuarioDoPerfil);
        avatarSelecionado = null;
        document.getElementById('foto-perfil').value = '';
        document.getElementById('nova-senha').value = '';
        document.getElementById('confirmar-senha').value = '';
        mostrarMensagem('Perfil atualizado com sucesso.', 'sucesso');
    } catch (error) {
        console.error('Erro ao atualizar perfil:', error);
        mostrarMensagem(error.message || 'Não foi possível atualizar o perfil.', 'erro');
    }
}

async function sairDaConta() {
    if (!await confirmarPopup('Deseja sair da sua conta?')) return;

    try {
        await apiRequest('/logout', { method: 'POST' });
        storage.fazerLogout();
        window.location.href = 'Main_page.html';
    } catch (error) {
        await alert('Não foi possível encerrar a sessão: ' + error.message);
    }
}

async function excluirPerfil() {
    const confirmado = await confirmarPopup(
        'Excluir seu perfil é irreversível. As equipes que você criou e os trabalhos delas também serão removidos. Deseja continuar?',
        'Excluir perfil'
    );
    if (!confirmado) return;

    const botao = document.getElementById('excluir-perfil');
    botao.disabled = true;
    try {
        await apiRequest('/usuarios/' + usuarioDoPerfil.id, { method: 'DELETE' });
        const usuarios = storage.getUsuarios().filter(
            usuario => String(usuario.id) !== String(usuarioDoPerfil.id)
        );
        localStorage.setItem('usuarios', JSON.stringify(usuarios));
        localStorage.removeItem('equipeAtual');
        storage.fazerLogout();
        window.location.href = 'Login.html';
    } catch (error) {
        botao.disabled = false;
        console.error('Erro ao excluir perfil:', error);
        mostrarMensagem(error.message || 'Não foi possível excluir o perfil.', 'erro');
    }
}

function mostrarMensagem(texto, tipo) {
    const mensagem = document.getElementById('perfil-mensagem');
    mensagem.textContent = texto;
    mensagem.className = `perfil-mensagem${tipo ? ` ${tipo}` : ''}`;
}
