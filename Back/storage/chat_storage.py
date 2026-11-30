import copy
import json
import os
import threading
from datetime import datetime
from pathlib import Path


class ChatStorage:
    def __init__(self, data_dir, uploads_dir):
        self.data_file = Path(data_dir) / 'chat.json'
        self.uploads_dir = Path(uploads_dir)
        self._lock = threading.RLock()
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        if not self.data_file.exists():
            self._save(self._empty_data())

    @staticmethod
    def _empty_data():
        return {
            'next_message_id': 1,
            'next_notification_id': 1,
            'next_report_id': 1,
            'messages': [],
            'blocks': [],
            'notifications': [],
            'reports': []
        }

    def _load(self):
        try:
            with self.data_file.open('r', encoding='utf-8') as arquivo:
                dados = json.load(arquivo)
        except FileNotFoundError:
            dados = self._empty_data()
        for chave, valor in self._empty_data().items():
            dados.setdefault(chave, valor)
        return dados

    def _save(self, dados):
        temporario = self.data_file.with_suffix('.tmp')
        with temporario.open('w', encoding='utf-8') as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        os.replace(temporario, self.data_file)

    def listar_mensagens(self, usuario_id, outro_usuario_id):
        with self._lock:
            mensagens = [
                mensagem for mensagem in self._load()['messages']
                if {mensagem['remetente_id'], mensagem['destinatario_id']}
                == {usuario_id, outro_usuario_id}
            ]
            return copy.deepcopy(mensagens)

    def buscar_mensagem(self, mensagem_id):
        with self._lock:
            mensagem = next(
                (item for item in self._load()['messages'] if item['id'] == mensagem_id),
                None
            )
            return copy.deepcopy(mensagem) if mensagem else None

    def marcar_mensagens_lidas(self, usuario_id, outro_usuario_id):
        with self._lock:
            dados = self._load()
            alterado = False
            for mensagem in dados['messages']:
                if (
                    mensagem['destinatario_id'] == usuario_id
                    and mensagem['remetente_id'] == outro_usuario_id
                    and not mensagem['lida']
                ):
                    mensagem['lida'] = True
                    alterado = True
            for notificacao in dados['notifications']:
                if (
                    notificacao['usuario_id'] == usuario_id
                    and notificacao['remetente_id'] == outro_usuario_id
                    and notificacao['tipo'] == 'mensagem'
                    and not notificacao.get('consumida', False)
                ):
                    notificacao['lida'] = True
                    notificacao['consumida'] = True
                    alterado = True
            if alterado:
                self._save(dados)

    def contar_mensagens_nao_lidas(self, usuario_id, outro_usuario_id):
        with self._lock:
            return sum(
                not mensagem['lida'] and not mensagem['apagada']
                for mensagem in self._load()['messages']
                if mensagem['destinatario_id'] == usuario_id
                and mensagem['remetente_id'] == outro_usuario_id
            )

    def criar_mensagem(
        self,
        remetente_id,
        destinatario_id,
        conteudo,
        midia=None,
        responder_a_id=None,
        encaminhada=False,
        encaminhada_de=None
    ):
        with self._lock:
            dados = self._load()
            mensagem = {
                'id': dados['next_message_id'],
                'remetente_id': remetente_id,
                'destinatario_id': destinatario_id,
                'conteudo': conteudo,
                'midia': copy.deepcopy(midia),
                'reacoes': [],
                'responder_a_id': responder_a_id,
                'encaminhada': encaminhada,
                'encaminhada_de': encaminhada_de,
                'fixada': False,
                'favoritada_por': [],
                'data_criacao': datetime.now().isoformat(),
                'data_edicao': None,
                'lida': False,
                'apagada': False
            }
            dados['messages'].append(mensagem)
            dados['next_message_id'] += 1
            self._save(dados)
            return copy.deepcopy(mensagem)

    def editar_mensagem(self, mensagem_id, usuario_id, conteudo):
        with self._lock:
            dados = self._load()
            mensagem = next(
                (item for item in dados['messages'] if item['id'] == mensagem_id),
                None
            )
            if not mensagem or mensagem['remetente_id'] != usuario_id or mensagem['apagada']:
                return None
            mensagem['conteudo'] = conteudo
            mensagem['data_edicao'] = datetime.now().isoformat()
            self._save(dados)
            return copy.deepcopy(mensagem)

    def apagar_mensagem(self, mensagem_id, usuario_id):
        with self._lock:
            dados = self._load()
            mensagem = next(
                (item for item in dados['messages'] if item['id'] == mensagem_id),
                None
            )
            if not mensagem or mensagem['remetente_id'] != usuario_id or mensagem['apagada']:
                return None
            midia = mensagem.get('midia')
            nome_arquivo = midia.get('nome_arquivo_servidor') if midia else None
            mensagem['conteudo'] = ''
            mensagem['midia'] = None
            mensagem['apagada'] = True
            mensagem['fixada'] = False
            mensagem['favoritada_por'] = []
            mensagem['data_edicao'] = datetime.now().isoformat()
            self._save(dados)
            return nome_arquivo

    def alternar_reacao(self, mensagem_id, usuario_id, emoji):
        with self._lock:
            dados = self._load()
            mensagem = next(
                (item for item in dados['messages'] if item['id'] == mensagem_id),
                None
            )
            if not mensagem or mensagem['apagada']:
                return None
            reacoes = mensagem['reacoes']
            existente = next(
                (item for item in reacoes
                 if item['usuario_id'] == usuario_id and item['emoji'] == emoji),
                None
            )
            if existente:
                reacoes.remove(existente)
            else:
                reacoes.append({'usuario_id': usuario_id, 'emoji': emoji})
            self._save(dados)
            return copy.deepcopy(mensagem)

    def definir_mensagem_fixada(self, mensagem_id, fixada):
        with self._lock:
            dados = self._load()
            mensagem = next(
                (item for item in dados['messages'] if item['id'] == mensagem_id),
                None
            )
            if not mensagem or mensagem['apagada']:
                return None
            mensagem['fixada'] = bool(fixada)
            self._save(dados)
            return copy.deepcopy(mensagem)

    def definir_mensagem_favorita(self, mensagem_id, usuario_id, favorita):
        with self._lock:
            dados = self._load()
            mensagem = next(
                (item for item in dados['messages'] if item['id'] == mensagem_id),
                None
            )
            if not mensagem or mensagem['apagada']:
                return None
            favoritos = mensagem.setdefault('favoritada_por', [])
            if favorita and usuario_id not in favoritos:
                favoritos.append(usuario_id)
            elif not favorita and usuario_id in favoritos:
                favoritos.remove(usuario_id)
            self._save(dados)
            return copy.deepcopy(mensagem)

    def denunciar_mensagem(self, mensagem_id, usuario_id, motivo):
        with self._lock:
            dados = self._load()
            mensagem = next(
                (item for item in dados['messages'] if item['id'] == mensagem_id),
                None
            )
            if not mensagem or mensagem['apagada']:
                return None
            if any(
                item['mensagem_id'] == mensagem_id
                and item['denunciante_id'] == usuario_id
                for item in dados['reports']
            ):
                return False
            denuncia = {
                'id': dados['next_report_id'],
                'mensagem_id': mensagem_id,
                'denunciante_id': usuario_id,
                'denunciado_id': (
                    mensagem['destinatario_id']
                    if mensagem['remetente_id'] == usuario_id
                    else mensagem['remetente_id']
                ),
                'motivo': motivo,
                'data_criacao': datetime.now().isoformat()
            }
            dados['reports'].append(denuncia)
            dados['next_report_id'] += 1
            self._save(dados)
            return copy.deepcopy(denuncia)

    def bloquear(self, bloqueador_id, bloqueado_id):
        with self._lock:
            dados = self._load()
            if not any(
                item['bloqueador_id'] == bloqueador_id
                and item['bloqueado_id'] == bloqueado_id
                for item in dados['blocks']
            ):
                dados['blocks'].append({
                    'bloqueador_id': bloqueador_id,
                    'bloqueado_id': bloqueado_id,
                    'data_criacao': datetime.now().isoformat()
                })
                self._save(dados)

    def desbloquear(self, bloqueador_id, bloqueado_id):
        with self._lock:
            dados = self._load()
            antes = len(dados['blocks'])
            dados['blocks'] = [
                item for item in dados['blocks']
                if not (
                    item['bloqueador_id'] == bloqueador_id
                    and item['bloqueado_id'] == bloqueado_id
                )
            ]
            if len(dados['blocks']) != antes:
                self._save(dados)

    def quem_bloqueou(self, usuario_id, outro_usuario_id):
        with self._lock:
            return [
                item['bloqueador_id']
                for item in self._load()['blocks']
                if {item['bloqueador_id'], item['bloqueado_id']}
                == {usuario_id, outro_usuario_id}
            ]

    def criar_notificacao(self, usuario_id, tipo, texto, remetente_id, referencia_id=None):
        with self._lock:
            dados = self._load()
            notificacao = {
                'id': dados['next_notification_id'],
                'usuario_id': usuario_id,
                'tipo': tipo,
                'texto': texto,
                'remetente_id': remetente_id,
                'referencia_id': referencia_id,
                'lida': False,
                'consumida': False,
                'data_criacao': datetime.now().isoformat()
            }
            dados['notifications'].append(notificacao)
            dados['next_notification_id'] += 1
            self._save(dados)
            return copy.deepcopy(notificacao)

    def listar_notificacoes(self, usuario_id, limite=30):
        with self._lock:
            notificacoes = [
                item for item in self._load()['notifications']
                if item['usuario_id'] == usuario_id
                and not item.get('consumida', False)
            ]
            notificacoes.sort(key=lambda item: item['id'], reverse=True)
            return copy.deepcopy(notificacoes[:limite])

    def contar_nao_lidas(self, usuario_id):
        with self._lock:
            return sum(
                not item['lida'] and not item.get('consumida', False)
                for item in self._load()['notifications']
                if item['usuario_id'] == usuario_id
            )

    def marcar_notificacao_lida(self, notificacao_id, usuario_id):
        with self._lock:
            dados = self._load()
            notificacao = next(
                (item for item in dados['notifications']
                 if item['id'] == notificacao_id and item['usuario_id'] == usuario_id),
                None
            )
            if not notificacao:
                return False
            if notificacao.get('consumida', False):
                return False
            notificacao['lida'] = True
            notificacao['consumida'] = True
            self._save(dados)
            return True

    def marcar_todas_lidas(self, usuario_id):
        with self._lock:
            dados = self._load()
            alterado = False
            for notificacao in dados['notifications']:
                if notificacao['usuario_id'] == usuario_id and not notificacao['lida']:
                    notificacao['lida'] = True
                    alterado = True
            if alterado:
                self._save(dados)

    def deletar_usuario(self, usuario_id):
        with self._lock:
            dados = self._load()
            mensagens_removidas = [
                mensagem for mensagem in dados['messages']
                if usuario_id in (
                    mensagem['remetente_id'],
                    mensagem['destinatario_id']
                )
            ]
            ids_mensagens_removidas = {
                mensagem['id'] for mensagem in mensagens_removidas
            }
            arquivos_removidos = []
            for mensagem in mensagens_removidas:
                midia = mensagem.get('midia')
                if midia and midia.get('nome_arquivo_servidor'):
                    arquivos_removidos.append(midia['nome_arquivo_servidor'])
            dados['messages'] = [
                mensagem for mensagem in dados['messages']
                if mensagem['id'] not in ids_mensagens_removidas
            ]
            dados['blocks'] = [
                bloqueio for bloqueio in dados['blocks']
                if usuario_id not in (
                    bloqueio['bloqueador_id'],
                    bloqueio['bloqueado_id']
                )
            ]
            dados['notifications'] = [
                notificacao for notificacao in dados['notifications']
                if usuario_id not in (
                    notificacao['usuario_id'],
                    notificacao['remetente_id']
                )
            ]
            dados['reports'] = [
                denuncia for denuncia in dados['reports']
                if denuncia['mensagem_id'] not in ids_mensagens_removidas
                and usuario_id not in (
                    denuncia['denunciante_id'],
                    denuncia['denunciado_id']
                )
            ]

            for mensagem in dados['messages']:
                favoritos = mensagem.get('favoritada_por', [])
                if usuario_id in favoritos:
                    mensagem['favoritada_por'] = [
                        favorito_id for favorito_id in favoritos
                        if favorito_id != usuario_id
                    ]
                mensagem['reacoes'] = [
                    reacao for reacao in mensagem.get('reacoes', [])
                    if reacao['usuario_id'] != usuario_id
                ]
                if mensagem.get('responder_a_id') in ids_mensagens_removidas:
                    mensagem['responder_a_id'] = None

            self._save(dados)
            return arquivos_removidos

    def remover_arquivos(self, nomes_arquivos):
        for nome in nomes_arquivos:
            caminho = self.uploads_dir / nome
            if caminho.parent == self.uploads_dir and caminho.exists():
                caminho.unlink()
