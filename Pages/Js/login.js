// login.js
async function login() {
    const email = document.getElementById('email').value.trim();
    const senha = document.getElementById('senha').value;

    if (!email || !senha) {
        await alert('❌ Preencha todos os campos!');
        return;
    }

    try {
        const resultado = await apiRequest('/login', {
            method: 'POST',
            body: { email, senha }
        });
        const usuario = resultado.usuario;

        storage.fazerLogin(usuario);

        await alert('✅ Login realizado com sucesso!\nBem-vindo, ' + usuario.nome + '!');
        window.location.href = 'Main_page.html';

    } catch (error) {
        await alert('❌ Erro: ' + error.message);
        console.error('Erro no login:', error);
    }
}

// Permite fazer login com Enter
document.addEventListener('DOMContentLoaded', function() {
    const inputs = document.querySelectorAll('input');
    inputs.forEach(input => {
        input.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                login();
            }
        });
    });
});