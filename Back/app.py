from flask import Flask, request, jsonify, session, send_file, send_from_directory
from flask_cors import CORS
from storage.chat_storage import ChatStorage
from storage.local_storage import LocalStorage
from storage.work_storage import WorkStorage
from utils.validadores import Validadores
from datetime import date
import hashlib
import json
import os
import shutil
import uuid
from pathlib import Path
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = '7pr0j3t07ctr7'
CORS(app, supports_credentials=True)

BASE_DIR = Path(__file__).resolve().parent
PAGES_DIR = BASE_DIR.parent / 'Pages'
STORAGE_DIR = BASE_DIR / 'storage' / 'data'
UPLOADS_DIR = BASE_DIR / 'storage' / 'uploads'
CHAT_UPLOADS_DIR = BASE_DIR / 'storage' / 'chat_uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

storage = LocalStorage(data_dir=str(STORAGE_DIR))
work_storage = WorkStorage(str(STORAGE_DIR), str(UPLOADS_DIR))
chat_storage = ChatStorage(str(STORAGE_DIR), str(CHAT_UPLOADS_DIR))
validadores = Validadores()


@app.errorhandler(413)
def arquivo_muito_grande(_error):
    return jsonify({'erro': 'O arquivo excede o limite de 16 MB.'}), 413


def usuario_atual():
    return session.get('usuario_id')


def usuario_e_membro(equipe_id, usuario_id):
    return any(
        membro['usuario_id'] == usuario_id
        for membro in storage.buscar_membros_por_equipe(equipe_id)
    )


def equipe_do_usuario(equipe_id, usuario_id):
    equipe = storage.buscar_equipe_por_id(equipe_id)
    if not equipe or not usuario_e_membro(equipe_id, usuario_id):
        return None
    return equipe


def deletar_trabalhos_da_equipe(equipe_id):
    for trabalho in work_storage.listar_por_equipe(equipe_id):
        arquivos = work_storage.deletar(trabalho['id'])
        if arquivos is None:
            return False
        work_storage.remover_arquivos(arquivos)
    return True


def usuarios_compartilham_equipe(primeiro_id, segundo_id):
    if primeiro_id == segundo_id:
        return False
    equipes_primeiro = {
        equipe['id'] for equipe in storage.buscar_equipes_do_usuario(primeiro_id)
    }
    equipes_segundo = {
        equipe['id'] for equipe in storage.buscar_equipes_do_usuario(segundo_id)
    }
    return bool(equipes_primeiro & equipes_segundo)


def mensagem_chat_publica(mensagem, usuario_id=None):
    resultado = mensagem.copy()
    midia = resultado.get('midia')
    if midia:
        midia = midia.copy()
        midia.pop('nome_arquivo_servidor', None)
        midia['url'] = f"/api/chat/mensagens/{resultado['id']}/arquivo"
        resultado['midia'] = midia

    favoritos = resultado.pop('favoritada_por', [])
    resultado['favoritada_por_mim'] = usuario_id in favoritos
    resultado['fixada'] = bool(resultado.get('fixada', False))
    resposta = chat_storage.buscar_mensagem(resultado.get('responder_a_id'))
    if resposta and {
        resposta['remetente_id'], resposta['destinatario_id']
    } == {
        resultado['remetente_id'], resultado['destinatario_id']
    }:
        resumo = 'Mensagem apagada' if resposta['apagada'] else (
            resposta['conteudo'] or (
                'Foto' if resposta.get('midia', {}).get('tipo') == 'imagem' else 'Vídeo'
            )
        )
        resultado['resposta_a'] = {
            'id': resposta['id'],
            'remetente_id': resposta['remetente_id'],
            'conteudo': resumo
        }
    else:
        resultado['resposta_a'] = None
    return resultado


def validar_etapas(etapas):
    if not isinstance(etapas, list) or not 1 <= len(etapas) <= 30:
        raise ValueError('O trabalho deve ter entre 1 e 30 etapas.')

    nomes = []
    numeros_usados = set()
    normalizadas = []
    for etapa in etapas:
        nome = etapa.get('nome') if isinstance(etapa, dict) else etapa
        etapa_id = etapa.get('id') if isinstance(etapa, dict) else None
        numero = etapa.get('numero') if isinstance(etapa, dict) else None
        if etapa_id is not None and not isinstance(etapa_id, str):
            raise ValueError('Identificador de etapa inválido.')
        if numero is not None and (
            isinstance(numero, bool) or not isinstance(numero, int) or numero < 1
        ):
            raise ValueError('Número de etapa inválido.')
        if numero is not None and numero in numeros_usados:
            raise ValueError('O número de cada etapa precisa ser diferente.')
        if numero is not None:
            numeros_usados.add(numero)
        if not isinstance(nome, str):
            raise ValueError('O nome de cada etapa precisa ser um texto.')
        nome = nome.strip()
        if not nome or len(nome) > 120:
            raise ValueError('Cada etapa precisa ter um nome de até 120 caracteres.')
        if nome.casefold() in nomes:
            raise ValueError('Os nomes das etapas precisam ser diferentes.')
        nomes.append(nome.casefold())
        normalizadas.append({
            'id': etapa_id,
            'nome': nome,
            'numero': numero
        })
    return normalizadas


def resposta_usuario(usuario):
    return {
        'id': usuario['id'],
        'nome': usuario['nome'],
        'email': usuario['email'],
        'profissao': usuario.get('profissao', ''),
        'avatar': usuario.get('avatar')
    }

# ========== ROTAS DE AUTH ==========

# CADASTRO
@app.route('/api/cadastrar', methods=['POST'])
def cadastrar():
    """Rota para cadastro de usuário"""
    dados = request.get_json(silent=True) or {}

    if not dados.get('nome') or not dados.get('email') or not dados.get('senha'):
        return jsonify({'erro': 'Todos os campos são obrigatórios'}), 400

    if not validadores.validar_email(dados['email']):
        return jsonify({'erro': 'Email inválido'}), 400

    if len(dados['senha']) < 8:
        return jsonify({'erro': 'Senha deve ter no mínimo 8 caracteres'}), 400

    if dados.get('senha') != dados.get('conf_senha'):
        return jsonify({'erro': 'As senhas estão diferentes'}), 400

    if storage.buscar_usuario_por_email(dados['email']):
        return jsonify({'erro': 'Email já cadastrado'}), 400

    senha_hash = hashlib.sha256(dados['senha'].encode()).hexdigest()
    usuario_data = {
        'nome': dados['nome'],
        'email': dados['email'],
        'senha': senha_hash,
        'profissao': dados.get('profissao', '')
    }

    resultado = storage.inserir_usuario(usuario_data)
    if resultado:
        return jsonify({
            'mensagem': 'Cadastro realizado com sucesso!',
            'usuario': resposta_usuario(resultado)
        }), 201
    else:
        return jsonify({'erro': 'Erro ao cadastrar usuário'}), 500


# LOGIN
@app.route('/api/login', methods=['POST'])
def login():
    """Rota para login de usuário"""
    dados = request.get_json(silent=True) or {}

    if not dados.get('email') or not dados.get('senha'):
        return jsonify({'erro': 'Email e senha são obrigatórios'}), 400

    usuario = storage.buscar_usuario_por_email(dados['email'])

    if not usuario:
        return jsonify({'erro': 'Usuário não encontrado'}), 404

    senha_hash = hashlib.sha256(dados['senha'].encode()).hexdigest()
    if usuario['senha'] != senha_hash:
        return jsonify({'erro': 'Senha incorreta'}), 401

    session['usuario_id'] = usuario['id']
    session['usuario_nome'] = usuario['nome']
    session['usuario_email'] = usuario['email']

    return jsonify({
        'mensagem': 'Login realizado com sucesso!',
        'usuario': resposta_usuario(usuario)
    }), 200


# LOGOUT
@app.route('/api/logout', methods=['POST'])
def logout():
    """Rota para logout"""
    session.clear()
    return jsonify({'mensagem': 'Logout realizado com sucesso'}), 200


@app.route('/api/verificar_sessao', methods=['GET'])
def verificar_sessao():
    """Verifica se o usuário está logado"""
    if 'usuario_id' in session:
        return jsonify({
            'logado': True,
            'usuario': {
                'id': session['usuario_id'],
                'nome': session.get('usuario_nome'),
                'email': session.get('usuario_email')
            }
        }), 200
    else:
        return jsonify({'logado': False}), 200


# ========== ROTAS DE USUÁRIOS ==========

@app.route('/api/usuarios', methods=['GET'])
def listar_usuarios():
    """Lista todos os usuários"""
    if not usuario_atual():
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    usuarios = storage.buscar_todos_usuarios()
    return jsonify([resposta_usuario(usuario) for usuario in usuarios]), 200


@app.route('/api/usuarios/<int:id>', methods=['GET'])
def buscar_usuario(id):
    """Busca um usuário específico"""
    if usuario_atual() != id:
        return jsonify({'erro': 'Sem permissão para visualizar este usuário'}), 403
    usuario = storage.buscar_usuario_por_id(id)
    if usuario:
        return jsonify(resposta_usuario(usuario)), 200
    else:
        return jsonify({'erro': 'Usuário não encontrado'}), 404


@app.route('/api/usuarios/<int:id>', methods=['PUT'])
def atualizar_usuario(id):
    """Atualiza um usuário"""
    if usuario_atual() != id:
        return jsonify({'erro': 'Sem permissão para atualizar este usuário'}), 403
    dados = request.get_json(silent=True) or {}
    usuario = storage.buscar_usuario_por_id(id)

    if not usuario:
        return jsonify({'erro': 'Usuário não encontrado'}), 404

    if 'nome' in dados:
        nome = dados['nome'].strip()
        if not nome:
            return jsonify({'erro': 'Nome é obrigatório'}), 400
        usuario['nome'] = nome
    if 'email' in dados:
        email = dados['email'].strip()
        if not validadores.validar_email(email):
            return jsonify({'erro': 'Email inválido'}), 400
        usuario_existente = storage.buscar_usuario_por_email(email)
        if usuario_existente and usuario_existente['id'] != id:
            return jsonify({'erro': 'Este email já está cadastrado'}), 400
        usuario['email'] = email
    if 'profissao' in dados:
        usuario['profissao'] = dados['profissao']
    if dados.get('senha'):
        if len(dados['senha']) < 8:
            return jsonify({'erro': 'A senha deve ter no mínimo 8 caracteres'}), 400
        usuario['senha'] = hashlib.sha256(dados['senha'].encode()).hexdigest()
    if 'avatar' in dados:
        avatar = dados['avatar']
        if avatar and (not isinstance(avatar, str) or
                       not avatar.startswith('data:image/') or len(avatar) > 1400000):
            return jsonify({'erro': 'Imagem de perfil inválida ou maior que 1 MB'}), 400
        usuario['avatar'] = avatar

    if storage.atualizar_usuario(id, usuario):
        session['usuario_nome'] = usuario['nome']
        session['usuario_email'] = usuario['email']
        return jsonify({
            'mensagem': 'Usuário atualizado com sucesso',
            'usuario': resposta_usuario(usuario)
        }), 200
    else:
        return jsonify({'erro': 'Erro ao atualizar'}), 500


@app.route('/api/usuarios/<int:id>', methods=['DELETE'])
def deletar_usuario(id):
    """Deleta um usuário"""
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    if usuario_id != id:
        return jsonify({'erro': 'Você só pode excluir seu próprio perfil'}), 403

    equipes_criadas = [
        equipe for equipe in storage.buscar_equipes_do_usuario(usuario_id)
        if equipe.get('criador_id') == usuario_id
    ]
    for equipe in equipes_criadas:
        if not deletar_trabalhos_da_equipe(equipe['id']):
            return jsonify({'erro': 'Não foi possível remover os trabalhos da conta'}), 500
        storage.deletar_equipe(equipe['id'])

    for equipe in storage.buscar_equipes_do_usuario(usuario_id):
        storage.deletar_membro(equipe['id'], usuario_id)

    arquivos_chat = chat_storage.deletar_usuario(usuario_id)
    chat_storage.remover_arquivos(arquivos_chat)
    if storage.deletar_usuario(id):
        session.clear()
        return jsonify({'mensagem': 'Usuário deletado com sucesso'}), 200
    else:
        return jsonify({'erro': 'Erro ao deletar'}), 500


# ========== ROTAS DE EQUIPES ==========

@app.route('/api/equipes', methods=['POST'])
def criar_equipe():
    """Cria uma nova equipe"""
    if 'usuario_id' not in session:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    dados = request.get_json(silent=True) or {}

    if not dados.get('nome'):
        return jsonify({'erro': 'Nome da equipe é obrigatório'}), 400

    equipe_data = {
        'nome': dados['nome'],
        'descricao': dados.get('descricao', ''),
        'criador_id': session['usuario_id']
    }

    resultado = storage.inserir_equipe(equipe_data)
    if resultado:
        membro_data = {
            'equipe_id': resultado['id'],
            'usuario_id': session['usuario_id'],
            'papel': 'criador'
        }
        storage.inserir_membro(membro_data)

        return jsonify({
            'mensagem': 'Equipe criada com sucesso!',
            'equipe': resultado
        }), 201
    else:
        return jsonify({'erro': 'Erro ao criar equipe'}), 500


@app.route('/api/equipes', methods=['GET'])
def listar_equipes():
    """Lista todas as equipes"""
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    equipes = storage.buscar_equipes_do_usuario(usuario_id)
    return jsonify(equipes), 200


@app.route('/api/equipes/<int:id>', methods=['GET'])
def buscar_equipe(id):
    """Busca uma equipe específica"""
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    equipe = equipe_do_usuario(id, usuario_id)
    if equipe:
        return jsonify(equipe), 200
    else:
        return jsonify({'erro': 'Equipe não encontrada'}), 404


@app.route('/api/equipes/usuario/<int:usuario_id>', methods=['GET'])
def listar_equipes_usuario(usuario_id):
    """Lista equipes que o usuário participa"""
    if usuario_atual() != usuario_id:
        return jsonify({'erro': 'Sem permissão para visualizar estas equipes'}), 403
    equipes = storage.buscar_equipes_do_usuario(usuario_id)
    return jsonify(equipes), 200


@app.route('/api/equipes/<int:id>', methods=['PUT'])
def atualizar_equipe(id):
    """Atualiza uma equipe"""
    if 'usuario_id' not in session:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    dados = request.get_json(silent=True) or {}
    equipe = storage.buscar_equipe_por_id(id)

    if not equipe:
        return jsonify({'erro': 'Equipe não encontrada'}), 404

    if equipe['criador_id'] != session['usuario_id']:
        return jsonify({'erro': 'Apenas o criador pode editar a equipe'}), 403

    if dados.get('nome'):
        equipe['nome'] = dados['nome']
    if dados.get('descricao'):
        equipe['descricao'] = dados['descricao']

    if storage.atualizar_equipe(id, equipe):
        return jsonify({'mensagem': 'Equipe atualizada com sucesso'}), 200
    else:
        return jsonify({'erro': 'Erro ao atualizar'}), 500


@app.route('/api/equipes/<int:id>', methods=['DELETE'])
def deletar_equipe(id):
    """Deleta uma equipe"""
    if 'usuario_id' not in session:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    equipe = storage.buscar_equipe_por_id(id)

    if not equipe:
        return jsonify({'erro': 'Equipe não encontrada'}), 404

    if equipe['criador_id'] != session['usuario_id']:
        return jsonify({'erro': 'Apenas o criador pode deletar a equipe'}), 403

    if not deletar_trabalhos_da_equipe(id):
        return jsonify({'erro': 'Não foi possível remover os trabalhos da equipe'}), 500

    if storage.deletar_equipe(id):
        return jsonify({'mensagem': 'Equipe deletada com sucesso'}), 200
    else:
        return jsonify({'erro': 'Erro ao deletar'}), 500


# ========== ROTAS DE MEMBROS ==========

@app.route('/api/equipes/<int:equipe_id>/membros', methods=['GET'])
def listar_membros(equipe_id):
    """Lista membros de uma equipe"""
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    if not equipe_do_usuario(equipe_id, usuario_id):
        return jsonify({'erro': 'Você não participa desta equipe'}), 403
    membros = storage.buscar_membros_por_equipe(equipe_id)
    return jsonify(membros), 200


@app.route('/api/equipes/<int:equipe_id>/membros/<int:usuario_id>', methods=['DELETE'])
def remover_membro(equipe_id, usuario_id):
    """Remove um membro da equipe"""
    if 'usuario_id' not in session:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    equipe = storage.buscar_equipe_por_id(equipe_id)

    if not equipe:
        return jsonify({'erro': 'Equipe não encontrada'}), 404

    if equipe['criador_id'] != session['usuario_id'] and session['usuario_id'] != usuario_id:
        return jsonify({'erro': 'Sem permissão para remover membro'}), 403

    if storage.deletar_membro(equipe_id, usuario_id):
        return jsonify({'mensagem': 'Membro removido com sucesso'}), 200
    else:
        return jsonify({'erro': 'Erro ao remover membro'}), 500


# ========== ROTAS DE CONVITES ==========

@app.route('/api/convites', methods=['POST'])
def criar_convite():
    """Cria um convite para usuário entrar em equipe"""
    if 'usuario_id' not in session:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    dados = request.get_json(silent=True) or {}

    if not dados.get('equipe_id') or not dados.get('email'):
        return jsonify({'erro': 'Equipe e email são obrigatórios'}), 400

    usuario_convidado = storage.buscar_usuario_por_email(dados['email'])

    if not usuario_convidado:
        return jsonify({'erro': 'Usuário não encontrado'}), 404

    equipe_id = dados['equipe_id']

    equipe = storage.buscar_equipe_por_id(equipe_id)
    if not equipe:
        return jsonify({'erro': 'Equipe não encontrada'}), 404
    if equipe['criador_id'] != session['usuario_id']:
        return jsonify({'erro': 'Apenas o criador pode convidar membros'}), 403

    if storage.verificar_membro(equipe_id, usuario_convidado['id']):
        return jsonify({'erro': 'Usuário já é membro desta equipe'}), 400

    if storage.verificar_convite_existente(equipe_id, usuario_convidado['id']):
        return jsonify({'erro': 'Já existe um convite pendente para este usuário'}), 400

    convite_data = {
        'equipe_id': equipe_id,
        'usuario_id': usuario_convidado['id'],
        'remetente_id': session['usuario_id'],
        'status': 'pendente'
    }

    resultado = storage.inserir_convite(convite_data)
    if resultado:
        chat_storage.criar_notificacao(
            usuario_convidado['id'],
            'convite',
            f"Você recebeu um convite para entrar em {equipe['nome']}.",
            session['usuario_id'],
            resultado['id']
        )
        return jsonify({
            'mensagem': 'Convite enviado com sucesso!',
            'convite': resultado
        }), 201
    else:
        return jsonify({'erro': 'Erro ao criar convite'}), 500


@app.route('/api/convites/usuario/<int:usuario_id>', methods=['GET'])
def listar_convites_usuario(usuario_id):
    """Lista convites pendentes de um usuário"""
    if usuario_atual() != usuario_id:
        return jsonify({'erro': 'Sem permissão para visualizar estes convites'}), 403
    convites = storage.buscar_convites_por_usuario(usuario_id)
    return jsonify(convites), 200


@app.route('/api/convites/equipe/<int:equipe_id>', methods=['GET'])
def listar_convites_equipe(equipe_id):
    """Lista convites de uma equipe"""
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    equipe = storage.buscar_equipe_por_id(equipe_id)
    if not equipe or equipe['criador_id'] != usuario_id:
        return jsonify({'erro': 'Apenas o criador pode visualizar os convites'}), 403
    convites = storage.buscar_convites_por_equipe(equipe_id)
    return jsonify(convites), 200


@app.route('/api/convites/<int:convite_id>/aceitar', methods=['POST'])
def aceitar_convite(convite_id):
    """Aceita um convite de equipe"""
    if 'usuario_id' not in session:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    convite = storage.buscar_convite_por_id(convite_id)

    if not convite:
        return jsonify({'erro': 'Convite não encontrado'}), 404

    if convite['usuario_id'] != session['usuario_id']:
        return jsonify({'erro': 'Este convite não é para você'}), 403

    if convite['status'] != 'pendente':
        return jsonify({'erro': 'Convite já foi processado'}), 400

    membro_data = {
        'equipe_id': convite['equipe_id'],
        'usuario_id': convite['usuario_id'],
        'papel': 'membro'
    }

    if storage.inserir_membro(membro_data):
        storage.atualizar_status_convite(convite_id, 'aceito')
        return jsonify({'mensagem': 'Convite aceito! Você entrou na equipe'}), 200
    else:
        return jsonify({'erro': 'Erro ao aceitar convite'}), 500


@app.route('/api/convites/<int:convite_id>/recusar', methods=['POST'])
def recusar_convite(convite_id):
    """Recusa um convite de equipe"""
    if 'usuario_id' not in session:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    convite = storage.buscar_convite_por_id(convite_id)

    if not convite:
        return jsonify({'erro': 'Convite não encontrado'}), 404

    if convite['usuario_id'] != session['usuario_id']:
        return jsonify({'erro': 'Este convite não é para você'}), 403

    if convite['status'] != 'pendente':
        return jsonify({'erro': 'Convite já foi processado'}), 400

    if storage.atualizar_status_convite(convite_id, 'recusado'):
        equipe = storage.buscar_equipe_por_id(convite['equipe_id'])
        usuario = storage.buscar_usuario_por_id(session['usuario_id'])
        if equipe:
            nome_usuario = usuario['nome'] if usuario else 'Um usuário'
            chat_storage.criar_notificacao(
                equipe['criador_id'],
                'convite_recusado',
                f"{nome_usuario} recusou o convite para entrar em {equipe['nome']}.",
                session['usuario_id'],
                convite_id
            )
        return jsonify({'mensagem': 'Convite recusado'}), 200
    else:
        return jsonify({'erro': 'Erro ao recusar convite'}), 500


@app.route('/api/convites/<int:convite_id>', methods=['DELETE'])
def deletar_convite(convite_id):
    """Cancela um convite"""
    if 'usuario_id' not in session:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    convite = storage.buscar_convite_por_id(convite_id)

    if not convite:
        return jsonify({'erro': 'Convite não encontrado'}), 404

    if convite['remetente_id'] != session['usuario_id']:
        return jsonify({'erro': 'Apenas quem enviou pode cancelar o convite'}), 403

    if storage.deletar_convite(convite_id):
        return jsonify({'mensagem': 'Convite cancelado'}), 200
    else:
        return jsonify({'erro': 'Erro ao cancelar convite'}), 500


# ========== CHAT E NOTIFICAÇÕES ==========

@app.route('/api/chat/contatos', methods=['GET'])
def listar_contatos_chat():
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401

    contatos = {}
    for equipe in storage.buscar_equipes_do_usuario(usuario_id):
        for membro in storage.buscar_membros_por_equipe(equipe['id']):
            contato_id = membro['usuario_id']
            if contato_id == usuario_id:
                continue
            usuario = storage.buscar_usuario_por_id(contato_id)
            if not usuario:
                continue
            contato = contatos.setdefault(contato_id, {
                'id': contato_id,
                'nome': usuario['nome'],
                'email': usuario['email'],
                'profissao': usuario.get('profissao', ''),
                'avatar': usuario.get('avatar'),
                'equipes': []
            })
            contato['equipes'].append({'id': equipe['id'], 'nome': equipe['nome']})

    resultado = []
    for contato in contatos.values():
        mensagens = chat_storage.listar_mensagens(usuario_id, contato['id'])
        ultima = mensagens[-1] if mensagens else None
        bloqueadores = chat_storage.quem_bloqueou(usuario_id, contato['id'])
        contato['bloqueado_por_mim'] = usuario_id in bloqueadores
        contato['bloqueou_voce'] = contato['id'] in bloqueadores
        contato['nao_lidas'] = chat_storage.contar_mensagens_nao_lidas(
            usuario_id, contato['id']
        )
        contato['ultima_mensagem'] = None
        contato['ultima_data'] = ultima['data_criacao'] if ultima else ''
        if ultima:
            contato['ultima_mensagem'] = (
                'Mensagem apagada' if ultima['apagada']
                else ultima['conteudo'] or (
                    'Foto' if ultima.get('midia', {}).get('tipo') == 'imagem' else 'Vídeo'
                )
            )
        resultado.append(contato)

    resultado.sort(
        key=lambda item: (item['ultima_data'], item['nome'].casefold()),
        reverse=True
    )
    return jsonify(resultado), 200


@app.route('/api/chat/contatos/<int:outro_usuario_id>', methods=['GET'])
def obter_perfil_contato_chat(outro_usuario_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    usuario = storage.buscar_usuario_por_id(outro_usuario_id)
    if not usuario:
        return jsonify({'erro': 'Usuário não encontrado'}), 404
    if not usuarios_compartilham_equipe(usuario_id, outro_usuario_id):
        return jsonify({'erro': 'O chat é permitido apenas entre membros da mesma equipe'}), 403
    return jsonify(resposta_usuario(usuario)), 200


@app.route(
    '/api/chat/conversas/<int:outro_usuario_id>/mensagens',
    methods=['GET', 'POST']
)
def mensagens_chat(outro_usuario_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    if not storage.buscar_usuario_por_id(outro_usuario_id):
        return jsonify({'erro': 'Usuário não encontrado'}), 404
    if not usuarios_compartilham_equipe(usuario_id, outro_usuario_id):
        return jsonify({'erro': 'O chat é permitido apenas entre membros da mesma equipe'}), 403

    if request.method == 'GET':
        chat_storage.marcar_mensagens_lidas(usuario_id, outro_usuario_id)
        mensagens = chat_storage.listar_mensagens(usuario_id, outro_usuario_id)
        return jsonify([
            mensagem_chat_publica(mensagem, usuario_id) for mensagem in mensagens
        ]), 200

    if chat_storage.quem_bloqueou(usuario_id, outro_usuario_id):
        return jsonify({'erro': 'Não é possível enviar mensagens enquanto houver bloqueio'}), 403
    dados = request.form if request.mimetype == 'multipart/form-data' else (
        request.get_json(silent=True) or {}
    )
    if not hasattr(dados, 'get'):
        return jsonify({'erro': 'Formato de mensagem inválido'}), 400
    conteudo = dados.get('conteudo', '')
    if not isinstance(conteudo, str):
        return jsonify({'erro': 'A mensagem precisa ser um texto'}), 400
    conteudo = conteudo.strip()
    if len(conteudo) > 4000:
        return jsonify({'erro': 'A mensagem não pode passar de 4000 caracteres'}), 400

    responder_a_id = dados.get('responder_a_id')
    if responder_a_id not in (None, ''):
        try:
            responder_a_id = int(responder_a_id)
        except (TypeError, ValueError):
            return jsonify({'erro': 'Mensagem respondida inválida'}), 400
        resposta = chat_storage.buscar_mensagem(responder_a_id)
        if not resposta or {
            resposta['remetente_id'], resposta['destinatario_id']
        } != {usuario_id, outro_usuario_id}:
            return jsonify({'erro': 'A resposta precisa ser da conversa atual'}), 400
    else:
        responder_a_id = None

    arquivo = request.files.get('arquivo')
    midia = None
    if arquivo and arquivo.filename:
        nome_original = os.path.basename(arquivo.filename.replace('\\', '/')).strip()
        extensao = Path(nome_original).suffix.lower()
        tipos_permitidos = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.webp': 'image/webp',
            '.gif': 'image/gif',
            '.mp4': 'video/mp4',
            '.webm': 'video/webm',
            '.mov': 'video/quicktime'
        }
        mimetype = tipos_permitidos.get(extensao)
        if not mimetype or arquivo.mimetype not in (mimetype, 'application/octet-stream'):
            return jsonify({'erro': 'Envie uma foto ou vídeo em formato compatível'}), 400
        nome_servidor = uuid.uuid4().hex + extensao
        caminho = chat_storage.uploads_dir / nome_servidor
        arquivo.save(caminho)
        tamanho = caminho.stat().st_size
        if not tamanho:
            caminho.unlink()
            return jsonify({'erro': 'O arquivo selecionado está vazio'}), 400
        midia = {
            'nome_arquivo': nome_original,
            'nome_arquivo_servidor': nome_servidor,
            'mimetype': mimetype,
            'tipo': 'imagem' if mimetype.startswith('image/') else 'video',
            'tamanho': tamanho
        }
    if not conteudo and not midia:
        return jsonify({'erro': 'Escreva uma mensagem ou selecione uma foto/vídeo'}), 400

    mensagem = chat_storage.criar_mensagem(
        usuario_id,
        outro_usuario_id,
        conteudo,
        midia,
        responder_a_id=responder_a_id
    )
    remetente = storage.buscar_usuario_por_id(usuario_id)
    chat_storage.criar_notificacao(
        outro_usuario_id,
        'mensagem',
        f"Nova mensagem de {remetente['nome']}.",
        usuario_id,
        mensagem['id']
    )
    return jsonify(mensagem_chat_publica(mensagem, usuario_id)), 201


def validar_participacao_mensagem(mensagem, usuario_id):
    if usuario_id not in (mensagem['remetente_id'], mensagem['destinatario_id']):
        return None, jsonify({'erro': 'Você não participa desta conversa'}), 403
    outro_usuario_id = (
        mensagem['destinatario_id']
        if mensagem['remetente_id'] == usuario_id
        else mensagem['remetente_id']
    )
    if not usuarios_compartilham_equipe(usuario_id, outro_usuario_id):
        return None, jsonify({'erro': 'O chat é permitido apenas entre membros da mesma equipe'}), 403
    return outro_usuario_id, None, None


@app.route('/api/chat/mensagens/<int:mensagem_id>', methods=['PATCH', 'DELETE'])
def editar_ou_apagar_mensagem_chat(mensagem_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    mensagem = chat_storage.buscar_mensagem(mensagem_id)
    if not mensagem:
        return jsonify({'erro': 'Mensagem não encontrada'}), 404
    _outro_usuario_id, erro, status = validar_participacao_mensagem(mensagem, usuario_id)
    if erro:
        return erro, status
    if mensagem['remetente_id'] != usuario_id:
        return jsonify({'erro': 'Você só pode editar ou apagar suas próprias mensagens'}), 403
    if mensagem['apagada']:
        return jsonify({'erro': 'A mensagem já foi apagada'}), 400

    if request.method == 'PATCH':
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({'erro': 'Formato de mensagem inválido'}), 400
        conteudo = dados.get('conteudo')
        if not isinstance(conteudo, str) or len(conteudo.strip()) > 4000:
            return jsonify({'erro': 'A mensagem deve ter até 4000 caracteres'}), 400
        conteudo = conteudo.strip()
        if not conteudo and not mensagem.get('midia'):
            return jsonify({'erro': 'A mensagem não pode ficar vazia'}), 400
        atualizada = chat_storage.editar_mensagem(mensagem_id, usuario_id, conteudo)
        return jsonify(mensagem_chat_publica(atualizada, usuario_id)), 200

    nome_arquivo = chat_storage.apagar_mensagem(mensagem_id, usuario_id)
    if nome_arquivo:
        (chat_storage.uploads_dir / nome_arquivo).unlink(missing_ok=True)
    return jsonify({'mensagem': 'Mensagem apagada'}), 200


@app.route('/api/chat/mensagens/<int:mensagem_id>/reacoes', methods=['POST'])
def reagir_mensagem_chat(mensagem_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    dados = request.get_json(silent=True)
    emojis_permitidos = {'👍', '❤️', '😂', '😮', '😢', '🙏', '👏'}
    emoji = dados.get('emoji') if isinstance(dados, dict) else None
    if not isinstance(emoji, str) or emoji not in emojis_permitidos:
        return jsonify({'erro': 'Reação não permitida'}), 400
    mensagem = chat_storage.buscar_mensagem(mensagem_id)
    if not mensagem:
        return jsonify({'erro': 'Mensagem não encontrada'}), 404
    outro_usuario_id, erro, status = validar_participacao_mensagem(mensagem, usuario_id)
    if erro:
        return erro, status
    if mensagem['apagada']:
        return jsonify({'erro': 'Não é possível reagir a uma mensagem apagada'}), 400
    if chat_storage.quem_bloqueou(usuario_id, outro_usuario_id):
        return jsonify({'erro': 'Não é possível reagir enquanto houver bloqueio'}), 403
    atualizada = chat_storage.alternar_reacao(mensagem_id, usuario_id, emoji)
    return jsonify(mensagem_chat_publica(atualizada, usuario_id)), 200


@app.route('/api/chat/mensagens/<int:mensagem_id>/fixar', methods=['POST'])
def fixar_mensagem_chat(mensagem_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    mensagem = chat_storage.buscar_mensagem(mensagem_id)
    if not mensagem:
        return jsonify({'erro': 'Mensagem não encontrada'}), 404
    _outro_usuario_id, erro, status = validar_participacao_mensagem(mensagem, usuario_id)
    if erro:
        return erro, status
    dados = request.get_json(silent=True)
    fixada = dados.get('fixada') if isinstance(dados, dict) else None
    if not isinstance(fixada, bool):
        return jsonify({'erro': 'Informe se a mensagem deve ficar fixada'}), 400
    atualizada = chat_storage.definir_mensagem_fixada(mensagem_id, fixada)
    if not atualizada:
        return jsonify({'erro': 'Não é possível fixar uma mensagem apagada'}), 400
    return jsonify(mensagem_chat_publica(atualizada, usuario_id)), 200


@app.route('/api/chat/mensagens/<int:mensagem_id>/favoritos', methods=['POST'])
def favoritar_mensagem_chat(mensagem_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    mensagem = chat_storage.buscar_mensagem(mensagem_id)
    if not mensagem:
        return jsonify({'erro': 'Mensagem não encontrada'}), 404
    _outro_usuario_id, erro, status = validar_participacao_mensagem(mensagem, usuario_id)
    if erro:
        return erro, status
    dados = request.get_json(silent=True)
    favorita = dados.get('favorita') if isinstance(dados, dict) else None
    if not isinstance(favorita, bool):
        return jsonify({'erro': 'Informe se a mensagem deve ficar favoritada'}), 400
    atualizada = chat_storage.definir_mensagem_favorita(
        mensagem_id, usuario_id, favorita
    )
    if not atualizada:
        return jsonify({'erro': 'Não é possível favoritar uma mensagem apagada'}), 400
    return jsonify(mensagem_chat_publica(atualizada, usuario_id)), 200


@app.route('/api/chat/mensagens/<int:mensagem_id>/denunciar', methods=['POST'])
def denunciar_mensagem_chat(mensagem_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    mensagem = chat_storage.buscar_mensagem(mensagem_id)
    if not mensagem:
        return jsonify({'erro': 'Mensagem não encontrada'}), 404
    _outro_usuario_id, erro, status = validar_participacao_mensagem(mensagem, usuario_id)
    if erro:
        return erro, status
    dados = request.get_json(silent=True)
    motivo = dados.get('motivo', '') if isinstance(dados, dict) else None
    if not isinstance(motivo, str) or len(motivo.strip()) > 500:
        return jsonify({'erro': 'O motivo deve ter até 500 caracteres'}), 400
    denuncia = chat_storage.denunciar_mensagem(
        mensagem_id, usuario_id, motivo.strip()
    )
    if denuncia is False:
        return jsonify({'erro': 'Você já denunciou esta mensagem'}), 409
    if not denuncia:
        return jsonify({'erro': 'Não é possível denunciar uma mensagem apagada'}), 400
    return jsonify({'mensagem': 'Denúncia enviada'}), 201


@app.route('/api/chat/mensagens/<int:mensagem_id>/encaminhar', methods=['POST'])
def encaminhar_mensagem_chat(mensagem_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    mensagem = chat_storage.buscar_mensagem(mensagem_id)
    if not mensagem or mensagem['apagada']:
        return jsonify({'erro': 'Mensagem não encontrada'}), 404
    _outro_usuario_id, erro, status = validar_participacao_mensagem(mensagem, usuario_id)
    if erro:
        return erro, status
    dados = request.get_json(silent=True)
    destinatario_id = dados.get('destinatario_id') if isinstance(dados, dict) else None
    if not isinstance(destinatario_id, int) or isinstance(destinatario_id, bool):
        return jsonify({'erro': 'Destinatário inválido'}), 400
    if destinatario_id == usuario_id or not storage.buscar_usuario_por_id(destinatario_id):
        return jsonify({'erro': 'Destinatário inválido'}), 400
    if not usuarios_compartilham_equipe(usuario_id, destinatario_id):
        return jsonify({'erro': 'Só é possível encaminhar para alguém da sua equipe'}), 403
    if chat_storage.quem_bloqueou(usuario_id, destinatario_id):
        return jsonify({'erro': 'Não é possível encaminhar enquanto houver bloqueio'}), 403

    midia = mensagem.get('midia')
    if midia:
        origem = chat_storage.uploads_dir / midia['nome_arquivo_servidor']
        if not origem.is_file():
            return jsonify({'erro': 'A mídia original não está mais disponível'}), 404
        nome_servidor = uuid.uuid4().hex + Path(midia['nome_arquivo_servidor']).suffix
        copia = chat_storage.uploads_dir / nome_servidor
        try:
            shutil.copyfile(origem, copia)
        except OSError:
            return jsonify({'erro': 'Não foi possível copiar a mídia'}), 500
        midia = midia.copy()
        midia['nome_arquivo_servidor'] = nome_servidor

    try:
        encaminhada = chat_storage.criar_mensagem(
            usuario_id,
            destinatario_id,
            mensagem['conteudo'],
            midia,
            encaminhada=True,
            encaminhada_de=mensagem['remetente_id']
        )
    except OSError:
        if midia:
            (chat_storage.uploads_dir / midia['nome_arquivo_servidor']).unlink(missing_ok=True)
        return jsonify({'erro': 'Não foi possível salvar a mensagem encaminhada'}), 500

    remetente = storage.buscar_usuario_por_id(usuario_id)
    chat_storage.criar_notificacao(
        destinatario_id,
        'mensagem',
        f"Nova mensagem de {remetente['nome']}.",
        usuario_id,
        encaminhada['id']
    )
    return jsonify(mensagem_chat_publica(encaminhada, usuario_id)), 201


@app.route('/api/chat/mensagens/<int:mensagem_id>/arquivo', methods=['GET'])
def baixar_midia_chat(mensagem_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    mensagem = chat_storage.buscar_mensagem(mensagem_id)
    if not mensagem:
        return jsonify({'erro': 'Arquivo não encontrado'}), 404
    _outro_usuario_id, erro, status = validar_participacao_mensagem(mensagem, usuario_id)
    if erro:
        return erro, status
    if mensagem['apagada'] or not mensagem.get('midia'):
        return jsonify({'erro': 'Arquivo não encontrado'}), 404
    caminho = chat_storage.uploads_dir / mensagem['midia']['nome_arquivo_servidor']
    if not caminho.is_file():
        return jsonify({'erro': 'Arquivo não está mais disponível'}), 404
    return send_file(caminho, mimetype=mensagem['midia']['mimetype'], as_attachment=False)


@app.route('/api/chat/contatos/<int:outro_usuario_id>/bloqueio', methods=['POST', 'DELETE'])
def bloquear_ou_desbloquear_contato(outro_usuario_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    if usuario_id == outro_usuario_id or not storage.buscar_usuario_por_id(outro_usuario_id):
        return jsonify({'erro': 'Usuário inválido'}), 400
    if request.method == 'POST':
        if not usuarios_compartilham_equipe(usuario_id, outro_usuario_id):
            return jsonify({'erro': 'Só é possível bloquear um contato da sua equipe'}), 403
        chat_storage.bloquear(usuario_id, outro_usuario_id)
        return jsonify({'mensagem': 'Contato bloqueado'}), 200
    chat_storage.desbloquear(usuario_id, outro_usuario_id)
    return jsonify({'mensagem': 'Contato desbloqueado'}), 200


@app.route('/api/notificacoes', methods=['GET'])
def listar_notificacoes():
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    notificacoes = chat_storage.listar_notificacoes(usuario_id)
    for notificacao in notificacoes:
        remetente = storage.buscar_usuario_por_id(notificacao['remetente_id'])
        notificacao['remetente'] = (
            {'id': remetente['id'], 'nome': remetente['nome']}
            if remetente else {'id': None, 'nome': 'Usuário'}
        )
    return jsonify({
        'notificacoes': notificacoes,
        'nao_lidas': chat_storage.contar_nao_lidas(usuario_id)
    }), 200


@app.route('/api/notificacoes/<int:notificacao_id>/ler', methods=['POST'])
def marcar_notificacao_lida(notificacao_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    if not chat_storage.marcar_notificacao_lida(notificacao_id, usuario_id):
        return jsonify({'erro': 'Notificação não encontrada'}), 404
    return jsonify({'mensagem': 'Notificação marcada como lida'}), 200


@app.route('/api/notificacoes/ler-todas', methods=['POST'])
def marcar_todas_notificacoes_lidas():
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    chat_storage.marcar_todas_lidas(usuario_id)
    return jsonify({'mensagem': 'Notificações marcadas como lidas'}), 200


# ========== TRABALHOS E ETAPAS ==========

@app.route('/api/equipes/<int:equipe_id>/trabalhos', methods=['GET'])
def listar_trabalhos(equipe_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    if not equipe_do_usuario(equipe_id, usuario_id):
        return jsonify({'erro': 'Você não participa desta equipe'}), 403
    return jsonify(work_storage.listar_por_equipe(equipe_id)), 200


@app.route('/api/equipes/<int:equipe_id>/trabalhos', methods=['POST'])
def criar_trabalho(equipe_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    equipe = storage.buscar_equipe_por_id(equipe_id)
    if not equipe:
        return jsonify({'erro': 'Equipe não encontrada'}), 404
    if equipe['criador_id'] != usuario_id:
        return jsonify({'erro': 'Apenas o criador da equipe pode criar trabalhos'}), 403

    arquivos_upload = []
    if request.mimetype == 'multipart/form-data':
        try:
            dados = json.loads(request.form.get('dados', '{}'))
        except (json.JSONDecodeError, TypeError):
            return jsonify({'erro': 'Os dados do trabalho são inválidos'}), 400
        arquivos_upload = request.files.getlist('anexos')
    else:
        dados = request.get_json(silent=True) or {}
    if not isinstance(dados, dict):
        return jsonify({'erro': 'Os dados do trabalho são inválidos'}), 400

    responsaveis_brutos = dados.get('responsaveis_ids')
    if responsaveis_brutos is None:
        responsavel = dados.get('responsavel_id')
        responsaveis_brutos = [responsavel] if responsavel else []
    campos_obrigatorios = ('titulo', 'descricao', 'data_entrega')
    if any(not dados.get(campo) for campo in campos_obrigatorios):
        return jsonify({'erro': 'Título, descrição e data são obrigatórios'}), 400
    if not isinstance(responsaveis_brutos, list) or not responsaveis_brutos:
        return jsonify({'erro': 'Selecione pelo menos um responsável'}), 400

    try:
        responsaveis_ids = [int(item) for item in responsaveis_brutos]
        etapas = validar_etapas(dados.get('etapas'))
    except (TypeError, ValueError) as erro:
        return jsonify({'erro': str(erro)}), 400

    if len(set(responsaveis_ids)) != len(responsaveis_ids):
        return jsonify({'erro': 'Um membro não pode ser selecionado mais de uma vez'}), 400
    if any(not usuario_e_membro(equipe_id, responsavel_id) for responsavel_id in responsaveis_ids):
        return jsonify({'erro': 'Todos os responsáveis precisam ser membros da equipe'}), 400

    titulo = dados['titulo'].strip()
    descricao = dados['descricao'].strip()
    if not titulo or len(titulo) > 160 or not descricao:
        return jsonify({'erro': 'Informe um título válido e uma descrição'}), 400
    try:
        data_entrega = date.fromisoformat(dados['data_entrega'])
    except (TypeError, ValueError):
        return jsonify({'erro': 'Informe uma data de entrega válida'}), 400
    if data_entrega.isoformat() != dados['data_entrega']:
        return jsonify({'erro': 'Informe uma data de entrega válida'}), 400
    if data_entrega < date.today():
        return jsonify({'erro': 'A data de entrega não pode estar no passado'}), 400

    anexos = dados.get('anexos', [])
    arquivos_salvos = []
    if arquivos_upload:
        anexos = []
        try:
            for arquivo in arquivos_upload:
                if not arquivo.filename:
                    continue
                nome_arquivo = secure_filename(
                    os.path.basename(arquivo.filename.replace('\\', '/'))
                )
                if not nome_arquivo:
                    raise ValueError('Um dos nomes de arquivo é inválido.')
                nome_servidor = uuid.uuid4().hex
                arquivos_salvos.append(nome_servidor)
                caminho_arquivo = work_storage.uploads_dir / nome_servidor
                arquivo.save(caminho_arquivo)
                tamanho = caminho_arquivo.stat().st_size
                if tamanho == 0:
                    raise ValueError('Os anexos não podem estar vazios.')
                anexos.append({
                    'id': uuid.uuid4().hex,
                    'nome_arquivo': nome_arquivo,
                    'nome_arquivo_servidor': nome_servidor,
                    'tipo_arquivo': arquivo.mimetype or 'application/octet-stream',
                    'tamanho': tamanho
                })
        except ValueError as erro:
            work_storage.remover_arquivos(arquivos_salvos)
            return jsonify({'erro': str(erro)}), 400
        except OSError:
            work_storage.remover_arquivos(arquivos_salvos)
            return jsonify({'erro': 'Não foi possível salvar os anexos'}), 500

    try:
        trabalho = work_storage.criar({
            'equipe_id': equipe_id,
            'titulo': titulo,
            'descricao': descricao,
            'responsavel_id': responsaveis_ids[0],
            'responsaveis_ids': responsaveis_ids,
            'criado_por_id': usuario_id,
            'data_entrega': dados['data_entrega'],
            'prioridade': dados.get('prioridade', 'media'),
            'categoria': dados.get('categoria', ''),
            'tags': dados.get('tags', []),
            'anexos': anexos,
            'permitir_comentarios': dados.get('permitir_comentarios') is not False,
            'etapas': etapas
        })
    except (OSError, TypeError, ValueError):
        work_storage.remover_arquivos(arquivos_salvos)
        raise
    return jsonify(trabalho), 201


@app.route('/api/trabalhos/<int:trabalho_id>', methods=['GET'])
def obter_trabalho(trabalho_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    trabalho = work_storage.buscar(trabalho_id)
    if not trabalho:
        return jsonify({'erro': 'Trabalho não encontrado'}), 404
    if not equipe_do_usuario(trabalho['equipe_id'], usuario_id):
        return jsonify({'erro': 'Você não participa desta equipe'}), 403
    return jsonify(work_storage.publicar(trabalho)), 200


@app.route('/api/trabalhos/<int:trabalho_id>/mensagens', methods=['GET', 'POST'])
def mensagens_trabalho(trabalho_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    trabalho = work_storage.buscar(trabalho_id)
    if not trabalho:
        return jsonify({'erro': 'Trabalho não encontrado'}), 404
    if not equipe_do_usuario(trabalho['equipe_id'], usuario_id):
        return jsonify({'erro': 'Você não participa desta equipe'}), 403

    if request.method == 'GET':
        mensagens = work_storage.listar_mensagens(trabalho_id)
        for mensagem in mensagens:
            usuario = storage.buscar_usuario_por_id(mensagem['usuario_id'])
            mensagem['usuario'] = {'nome': usuario['nome'] if usuario else 'Usuário'}
        return jsonify(mensagens), 200

    if not trabalho['permitir_comentarios']:
        return jsonify({'erro': 'Comentários estão desativados neste trabalho'}), 403
    dados = request.get_json(silent=True) or {}
    conteudo = dados.get('conteudo', '')
    if not isinstance(conteudo, str) or not conteudo.strip() or len(conteudo) > 4000:
        return jsonify({'erro': 'A mensagem deve ter entre 1 e 4000 caracteres'}), 400
    mensagem = work_storage.adicionar_mensagem(
        trabalho_id,
        usuario_id,
        conteudo.strip()
    )
    usuario = storage.buscar_usuario_por_id(usuario_id)
    mensagem['usuario'] = {'nome': usuario['nome']}
    return jsonify(mensagem), 201


@app.route('/api/trabalhos/<int:trabalho_id>/etapas', methods=['PUT'])
def editar_etapas_trabalho(trabalho_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    trabalho = work_storage.buscar(trabalho_id)
    if not trabalho:
        return jsonify({'erro': 'Trabalho não encontrado'}), 404
    equipe = storage.buscar_equipe_por_id(trabalho['equipe_id'])
    if not equipe or equipe['criador_id'] != usuario_id:
        return jsonify({'erro': 'Apenas o criador da equipe pode editar as etapas'}), 403

    dados = request.get_json(silent=True) or {}
    try:
        etapas = validar_etapas(dados.get('etapas'))
        trabalho_atualizado, arquivos_removidos = work_storage.editar_etapas(
            trabalho_id,
            etapas
        )
    except ValueError as erro:
        return jsonify({'erro': str(erro)}), 400
    work_storage.remover_arquivos(arquivos_removidos)
    return jsonify(trabalho_atualizado), 200


@app.route(
    '/api/trabalhos/<int:trabalho_id>/etapas/<etapa_id>/envios',
    methods=['POST']
)
def enviar_etapa(trabalho_id, etapa_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    trabalho = work_storage.buscar(trabalho_id)
    if not trabalho:
        return jsonify({'erro': 'Trabalho não encontrado'}), 404
    equipe = storage.buscar_equipe_por_id(trabalho['equipe_id'])
    if not equipe or not equipe_do_usuario(trabalho['equipe_id'], usuario_id):
        return jsonify({'erro': 'Você não participa desta equipe'}), 403
    responsaveis_ids = trabalho.get('responsaveis_ids') or [trabalho['responsavel_id']]
    if usuario_id not in responsaveis_ids:
        return jsonify({'erro': 'Apenas o responsável pode enviar o progresso'}), 403

    arquivo = request.files.get('arquivo')
    if not arquivo or not arquivo.filename:
        return jsonify({'erro': 'Selecione um arquivo para enviar'}), 400
    nome_arquivo = os.path.basename(arquivo.filename.replace('\\', '/')).strip()
    if not nome_arquivo:
        return jsonify({'erro': 'Nome de arquivo inválido'}), 400

    descricao = request.form.get('descricao', '').strip()
    if len(descricao) > 2000:
        return jsonify({'erro': 'A descrição não pode passar de 2000 caracteres.'}), 400
    nome_servidor = uuid.uuid4().hex
    caminho_arquivo = work_storage.uploads_dir / nome_servidor
    arquivo.save(caminho_arquivo)
    if caminho_arquivo.stat().st_size == 0:
        caminho_arquivo.unlink()
        return jsonify({'erro': 'O arquivo selecionado está vazio.'}), 400
    try:
        trabalho_atualizado, envio = work_storage.adicionar_envio(
            trabalho_id,
            etapa_id,
            {
                'usuario_id': usuario_id,
                'nome_arquivo': nome_arquivo,
                'nome_arquivo_servidor': nome_servidor,
                'tipo_arquivo': arquivo.mimetype or 'application/octet-stream',
                'tamanho': caminho_arquivo.stat().st_size,
                'descricao': descricao
            }
        )
    except ValueError as erro:
        caminho_arquivo.unlink(missing_ok=True)
        return jsonify({'erro': str(erro)}), 400
    if equipe['criador_id'] != usuario_id:
        remetente = storage.buscar_usuario_por_id(usuario_id)
        etapa = next(
            item for item in trabalho_atualizado['etapas']
            if item['id'] == etapa_id
        )
        chat_storage.criar_notificacao(
            equipe['criador_id'],
            'envio_progresso',
            f"{remetente['nome']} enviou progresso de "
            f"'{trabalho['titulo']}' para revisão da etapa '{etapa['nome']}'.",
            usuario_id,
            trabalho_id
        )
    return jsonify({'trabalho': trabalho_atualizado, 'envio': envio}), 201


@app.route(
    '/api/trabalhos/<int:trabalho_id>/etapas/<etapa_id>/envios/<envio_id>/decisao',
    methods=['POST']
)
def decidir_envio(trabalho_id, etapa_id, envio_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    trabalho = work_storage.buscar(trabalho_id)
    if not trabalho:
        return jsonify({'erro': 'Trabalho não encontrado'}), 404
    equipe = storage.buscar_equipe_por_id(trabalho['equipe_id'])
    if not equipe or equipe['criador_id'] != usuario_id:
        return jsonify({'erro': 'Apenas o criador da equipe pode revisar os envios'}), 403

    dados = request.get_json(silent=True) or {}
    decisao = dados.get('decisao')
    if decisao not in ('aprovado', 'rejeitado'):
        return jsonify({'erro': 'A decisão deve ser aprovado ou rejeitado'}), 400
    feedback = dados.get('feedback', '').strip()
    try:
        trabalho_atualizado = work_storage.decidir_envio(
            trabalho_id,
            etapa_id,
            envio_id,
            decisao,
            feedback
        )
    except ValueError as erro:
        return jsonify({'erro': str(erro)}), 400
    if not trabalho_atualizado:
        return jsonify({'erro': 'Trabalho não encontrado'}), 404

    etapa = next(
        (item for item in trabalho_atualizado['etapas'] if item['id'] == etapa_id),
        None
    )
    envio = next(
        (
            item for item in (etapa['envios'] if etapa else [])
            if item['id'] == envio_id
        ),
        None
    )
    if not etapa or not envio:
        return jsonify({'erro': 'Envio não encontrado'}), 404
    if envio['usuario_id'] != usuario_id:
        tipo_notificacao = 'envio_aprovado' if decisao == 'aprovado' else 'envio_rejeitado'
        texto = (
            f"O líder {'aprovou' if decisao == 'aprovado' else 'rejeitou'} "
            f"seu envio da etapa '{etapa['nome']}' do trabalho '{trabalho['titulo']}'."
        )
        if decisao == 'rejeitado' and feedback:
            texto += f" Motivo: {feedback}"
        chat_storage.criar_notificacao(
            envio['usuario_id'],
            tipo_notificacao,
            texto,
            usuario_id,
            trabalho_id
        )
    return jsonify(trabalho_atualizado), 200


@app.route('/api/envios/<envio_id>/arquivo', methods=['GET'])
def baixar_arquivo_envio(envio_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    trabalho, _etapa, envio = work_storage.buscar_envio(envio_id)
    if not trabalho or not envio:
        return jsonify({'erro': 'Arquivo não encontrado'}), 404
    if not equipe_do_usuario(trabalho['equipe_id'], usuario_id):
        return jsonify({'erro': 'Você não pode acessar este arquivo'}), 403

    caminho = work_storage.uploads_dir / envio['nome_arquivo_servidor']
    if not caminho.is_file():
        return jsonify({'erro': 'O arquivo não está mais disponível'}), 404
    return send_file(
        caminho,
        mimetype=envio['tipo_arquivo'],
        as_attachment=True,
        download_name=envio['nome_arquivo']
    )


@app.route('/api/trabalhos/<int:trabalho_id>/anexos/<anexo_id>/arquivo', methods=['GET'])
def baixar_anexo_trabalho(trabalho_id, anexo_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    trabalho = work_storage.buscar(trabalho_id)
    if not trabalho:
        return jsonify({'erro': 'Trabalho não encontrado'}), 404
    if not equipe_do_usuario(trabalho['equipe_id'], usuario_id):
        return jsonify({'erro': 'Você não pode acessar este arquivo'}), 403
    anexo = next(
        (item for item in trabalho.get('anexos', [])
         if isinstance(item, dict) and item.get('id') == anexo_id),
        None
    )
    if not anexo:
        return jsonify({'erro': 'Anexo não encontrado'}), 404
    caminho = work_storage.uploads_dir / anexo['nome_arquivo_servidor']
    if not caminho.is_file():
        return jsonify({'erro': 'O anexo não está mais disponível'}), 404
    return send_file(
        caminho,
        mimetype=anexo['tipo_arquivo'],
        as_attachment=True,
        download_name=anexo['nome_arquivo']
    )


@app.route('/api/trabalhos/<int:trabalho_id>', methods=['DELETE'])
def deletar_trabalho(trabalho_id):
    usuario_id = usuario_atual()
    if not usuario_id:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    trabalho = work_storage.buscar(trabalho_id)
    if not trabalho:
        return jsonify({'erro': 'Trabalho não encontrado'}), 404
    equipe = storage.buscar_equipe_por_id(trabalho['equipe_id'])
    if not equipe or equipe['criador_id'] != usuario_id:
        return jsonify({'erro': 'Apenas o criador da equipe pode excluir trabalhos'}), 403
    arquivos_removidos = work_storage.deletar(trabalho_id)
    work_storage.remover_arquivos(arquivos_removidos)
    return jsonify({'mensagem': 'Trabalho removido com sucesso'}), 200


# ========== INICIALIZAÇÃO ==========

@app.route('/')
def index():
    return send_from_directory(str(PAGES_DIR), 'Login.html')

@app.route('/<path:filename>')
def serve_static(filename):
    return send_from_directory(str(PAGES_DIR), filename)

if __name__ == '__main__':
    print("🚀 Servidor iniciado com armazenamento LOCAL")
    print("📁 Dados salvos em: Back/storage/data/")
    print("🔄 Para migrar para banco de dados, basta substituir LocalStorage por DAO")
    app.run(debug=True, host='0.0.0.0', port=5000)
