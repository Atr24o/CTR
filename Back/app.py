from flask import Flask, request, jsonify, session, send_file, send_from_directory
from flask_cors import CORS
from storage.local_storage import LocalStorage
from storage.work_storage import WorkStorage
from utils.validadores import Validadores
import hashlib
import os
import uuid
from pathlib import Path

app = Flask(__name__)
app.secret_key = '7pr0j3t07ctr7'
CORS(app, supports_credentials=True)

BASE_DIR = Path(__file__).resolve().parent
PAGES_DIR = BASE_DIR.parent / 'Pages'
STORAGE_DIR = BASE_DIR / 'storage' / 'data'
UPLOADS_DIR = BASE_DIR / 'storage' / 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

storage = LocalStorage(data_dir=str(STORAGE_DIR))
work_storage = WorkStorage(str(STORAGE_DIR), str(UPLOADS_DIR))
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


def validar_etapas(etapas):
    if not isinstance(etapas, list) or not 1 <= len(etapas) <= 30:
        raise ValueError('O trabalho deve ter entre 1 e 30 etapas.')

    nomes = []
    normalizadas = []
    for etapa in etapas:
        nome = etapa.get('nome') if isinstance(etapa, dict) else etapa
        etapa_id = etapa.get('id') if isinstance(etapa, dict) else None
        if etapa_id is not None and not isinstance(etapa_id, str):
            raise ValueError('Identificador de etapa inválido.')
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
            'nome': nome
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
    if usuario_id is None:
        return jsonify({'erro': 'Usuário não autenticado'}), 401
    if usuario_id != id:
        return jsonify({'erro': 'Você só pode excluir sua própria conta'}), 403
    if not storage.buscar_usuario_por_id(id):
        return jsonify({'erro': 'Usuário não encontrado'}), 404

    for equipe in storage.buscar_equipes_por_criador(id):
        if not deletar_trabalhos_da_equipe(equipe['id']):
            return jsonify({'erro': 'Não foi possível remover os trabalhos da equipe'}), 500
        storage.deletar_equipe(equipe['id'])

    for equipe in storage.buscar_equipes_do_usuario(id):
        storage.deletar_membro(equipe['id'], id)

    for equipe in storage.buscar_todas_equipes():
        for convite in storage.buscar_convites_por_equipe(equipe['id']):
            if id in (convite['usuario_id'], convite['remetente_id']):
                storage.deletar_convite(convite['id'])

    if not storage.deletar_usuario(id):
        return jsonify({'erro': 'Não foi possível excluir a conta'}), 500

    session.clear()
    return jsonify({
        'mensagem': 'Conta e equipes criadas por você excluídas com sucesso'
    }), 200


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

    dados = request.get_json(silent=True) or {}
    campos_obrigatorios = ('titulo', 'descricao', 'responsavel_id', 'data_entrega')
    if any(not dados.get(campo) for campo in campos_obrigatorios):
        return jsonify({'erro': 'Título, descrição, responsável e data são obrigatórios'}), 400

    try:
        responsavel_id = int(dados['responsavel_id'])
        etapas = validar_etapas(dados.get('etapas'))
    except (TypeError, ValueError) as erro:
        return jsonify({'erro': str(erro)}), 400

    if not usuario_e_membro(equipe_id, responsavel_id):
        return jsonify({'erro': 'O responsável precisa ser membro da equipe'}), 400

    titulo = dados['titulo'].strip()
    descricao = dados['descricao'].strip()
    if not titulo or len(titulo) > 160 or not descricao:
        return jsonify({'erro': 'Informe um título válido e uma descrição'}), 400

    trabalho = work_storage.criar({
        'equipe_id': equipe_id,
        'titulo': titulo,
        'descricao': descricao,
        'responsavel_id': responsavel_id,
        'criado_por_id': usuario_id,
        'data_entrega': dados['data_entrega'],
        'prioridade': dados.get('prioridade', 'media'),
        'categoria': dados.get('categoria', ''),
        'tags': dados.get('tags', []),
        'anexos': dados.get('anexos', []),
        'permitir_comentarios': dados.get('permitir_comentarios') is not False,
        'etapas': [etapa['nome'] for etapa in etapas]
    })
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
    if not equipe_do_usuario(trabalho['equipe_id'], usuario_id):
        return jsonify({'erro': 'Você não participa desta equipe'}), 403
    if trabalho['responsavel_id'] != usuario_id:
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

import os
from flask import Flask

app = Flask(__name__)

import os
from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro():
    if request.method == 'POST':
        return jsonify({"status": "sucesso", "mensagem": "Dados recebidos com sucesso!"})
    return "Página de cadastro a funcionar."

if __name__ == '__main__':
    print("🚀 Servidor iniciado com armazenamento LOCAL")
    print("📁 Dados salvos em: Back/storage/data/")
    print("🔄 Para migrar para banco de dados, basta substituir LocalStorage por DAO")
    
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)