import copy
import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path


class WorkStorage:
    def __init__(self, data_dir, uploads_dir):
        self.data_dir = Path(data_dir)
        self.uploads_dir = Path(uploads_dir)
        self.data_file = self.data_dir / 'trabalhos.json'
        self._lock = threading.RLock()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        if not self.data_file.exists():
            self._save({'next_id': 1, 'data': []})

    def _load(self):
        try:
            with self.data_file.open('r', encoding='utf-8') as arquivo:
                dados = json.load(arquivo)
        except FileNotFoundError:
            dados = {'next_id': 1, 'data': []}
        if not isinstance(dados.get('data'), list):
            raise ValueError('O arquivo de trabalhos contém dados inválidos.')
        return dados

    def _save(self, dados):
        temporario = self.data_file.with_suffix('.tmp')
        with temporario.open('w', encoding='utf-8') as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        os.replace(temporario, self.data_file)

    @staticmethod
    def _recalcular(trabalho):
        total_etapas = len(trabalho['etapas'])
        aprovadas = sum(etapa['status'] == 'aprovada' for etapa in trabalho['etapas'])
        trabalho['percentual'] = round((aprovadas / total_etapas) * 100) if total_etapas else 0
        if aprovadas == total_etapas:
            trabalho['status'] = 'concluido'
            trabalho['data_conclusao'] = trabalho.get('data_conclusao') or datetime.now().isoformat()
        else:
            trabalho.pop('data_conclusao', None)
            trabalho['status'] = 'em_andamento' if aprovadas else 'pendente'
        trabalho['data_atualizacao'] = datetime.now().isoformat()

    def listar_por_equipe(self, equipe_id):
        with self._lock:
            return [self.publicar(trabalho) for trabalho in self._load()['data']
                    if trabalho['equipe_id'] == equipe_id]

    def buscar(self, trabalho_id):
        with self._lock:
            return next((trabalho for trabalho in self._load()['data']
                         if trabalho['id'] == trabalho_id), None)

    @staticmethod
    def publicar(trabalho):
        resultado = copy.deepcopy(trabalho)
        for etapa in resultado['etapas']:
            for envio in etapa['envios']:
                envio.pop('nome_arquivo_servidor', None)
                envio['url_arquivo'] = f"/api/envios/{envio['id']}/arquivo"
        return resultado

    def criar(self, dados):
        with self._lock:
            trabalhos = self._load()
            agora = datetime.now().isoformat()
            trabalho = {
                'id': trabalhos['next_id'],
                'equipe_id': dados['equipe_id'],
                'titulo': dados['titulo'],
                'descricao': dados['descricao'],
                'responsavel_id': dados['responsavel_id'],
                'criado_por_id': dados['criado_por_id'],
                'data_entrega': dados['data_entrega'],
                'prioridade': dados.get('prioridade', 'media'),
                'categoria': dados.get('categoria', ''),
                'tags': dados.get('tags', []),
                'anexos': dados.get('anexos', []),
                'permitir_comentarios': dados.get('permitir_comentarios', True),
                'mensagens': [],
                'etapas': [
                    {
                        'id': uuid.uuid4().hex,
                        'nome': nome,
                        'ordem': ordem,
                        'status': 'pendente',
                        'envios': []
                    }
                    for ordem, nome in enumerate(dados['etapas'], start=1)
                ],
                'status': 'pendente',
                'percentual': 0,
                'data_criacao': agora,
                'data_atualizacao': agora
            }
            trabalhos['data'].append(trabalho)
            trabalhos['next_id'] += 1
            self._save(trabalhos)
            return self.publicar(trabalho)

    def editar_etapas(self, trabalho_id, etapas):
        with self._lock:
            trabalhos = self._load()
            trabalho = next((item for item in trabalhos['data'] if item['id'] == trabalho_id), None)
            if not trabalho:
                return None, []

            etapas_existentes = {etapa['id']: etapa for etapa in trabalho['etapas']}
            ids_existentes_recebidos = [
                etapa['id'] for etapa in etapas
                if etapa.get('id') in etapas_existentes
            ]
            if len(ids_existentes_recebidos) != len(set(ids_existentes_recebidos)):
                raise ValueError('Uma etapa não pode aparecer mais de uma vez.')
            ids_recebidos = set(ids_existentes_recebidos)
            removidas = [etapa for etapa in trabalho['etapas'] if etapa['id'] not in ids_recebidos]
            if any(etapa['status'] in ('aprovada', 'em_analise') for etapa in removidas):
                raise ValueError('Etapas aprovadas ou aguardando revisão não podem ser removidas.')

            arquivos_removidos = [
                envio['nome_arquivo_servidor']
                for etapa in removidas
                for envio in etapa['envios']
                if envio.get('nome_arquivo_servidor')
            ]
            etapas_atualizadas = []
            for ordem, especificacao in enumerate(etapas, start=1):
                etapa_id = especificacao.get('id')
                if etapa_id and etapa_id not in etapas_existentes:
                    raise ValueError('Uma das etapas informadas não pertence a este trabalho.')
                if etapa_id:
                    etapa = etapas_existentes[etapa_id]
                    etapa['nome'] = especificacao['nome']
                else:
                    etapa = {
                        'id': uuid.uuid4().hex,
                        'nome': especificacao['nome'],
                        'status': 'pendente',
                        'envios': []
                    }
                etapa['ordem'] = ordem
                etapas_atualizadas.append(etapa)

            trabalho['etapas'] = etapas_atualizadas
            self._recalcular(trabalho)
            self._save(trabalhos)
            return self.publicar(trabalho), arquivos_removidos

    def adicionar_envio(self, trabalho_id, etapa_id, dados_envio):
        with self._lock:
            trabalhos = self._load()
            trabalho = next((item for item in trabalhos['data'] if item['id'] == trabalho_id), None)
            if not trabalho:
                return None

            etapa = next((item for item in trabalho['etapas'] if item['id'] == etapa_id), None)
            if not etapa:
                raise ValueError('Etapa não encontrada.')
            if etapa['status'] == 'aprovada':
                raise ValueError('Esta etapa já foi aprovada.')
            if etapa['status'] == 'em_analise':
                raise ValueError('Esta etapa já tem um envio aguardando revisão.')

            proxima_etapa = next(
                (item for item in trabalho['etapas'] if item['status'] != 'aprovada'),
                None
            )
            if not proxima_etapa or proxima_etapa['id'] != etapa_id:
                raise ValueError('Envie as etapas na ordem definida pelo líder.')

            envio = {
                'id': uuid.uuid4().hex,
                'usuario_id': dados_envio['usuario_id'],
                'nome_arquivo': dados_envio['nome_arquivo'],
                'nome_arquivo_servidor': dados_envio['nome_arquivo_servidor'],
                'tipo_arquivo': dados_envio['tipo_arquivo'],
                'tamanho': dados_envio['tamanho'],
                'descricao': dados_envio.get('descricao', ''),
                'status': 'pendente',
                'feedback': '',
                'data_criacao': datetime.now().isoformat(),
                'data_decisao': None
            }
            etapa['envios'].append(envio)
            etapa['status'] = 'em_analise'
            trabalho['data_atualizacao'] = datetime.now().isoformat()
            self._save(trabalhos)
            envio_publicado = copy.deepcopy(envio)
            envio_publicado.pop('nome_arquivo_servidor', None)
            envio_publicado['url_arquivo'] = f"/api/envios/{envio['id']}/arquivo"
            return self.publicar(trabalho), envio_publicado

    def buscar_envio(self, envio_id):
        with self._lock:
            for trabalho in self._load()['data']:
                for etapa in trabalho['etapas']:
                    for envio in etapa['envios']:
                        if envio['id'] == envio_id:
                            return trabalho, etapa, envio
        return None, None, None

    def listar_mensagens(self, trabalho_id):
        trabalho = self.buscar(trabalho_id)
        return trabalho['mensagens'] if trabalho else None

    def adicionar_mensagem(self, trabalho_id, usuario_id, conteudo):
        with self._lock:
            trabalhos = self._load()
            trabalho = next((item for item in trabalhos['data'] if item['id'] == trabalho_id), None)
            if not trabalho:
                return None
            mensagem = {
                'id': uuid.uuid4().hex,
                'usuario_id': usuario_id,
                'conteudo': conteudo,
                'data_criacao': datetime.now().isoformat()
            }
            trabalho['mensagens'].append(mensagem)
            trabalho['data_atualizacao'] = datetime.now().isoformat()
            self._save(trabalhos)
            return copy.deepcopy(mensagem)

    def decidir_envio(self, trabalho_id, etapa_id, envio_id, decisao, feedback):
        with self._lock:
            trabalhos = self._load()
            trabalho = next((item for item in trabalhos['data'] if item['id'] == trabalho_id), None)
            if not trabalho:
                return None
            etapa = next((item for item in trabalho['etapas'] if item['id'] == etapa_id), None)
            if not etapa:
                raise ValueError('Etapa não encontrada.')
            envio = next((item for item in etapa['envios'] if item['id'] == envio_id), None)
            if not envio or envio['status'] != 'pendente':
                raise ValueError('Este envio já foi revisado ou não existe.')

            envio['status'] = decisao
            envio['feedback'] = feedback
            envio['data_decisao'] = datetime.now().isoformat()
            etapa['status'] = 'aprovada' if decisao == 'aprovado' else 'rejeitada'
            self._recalcular(trabalho)
            self._save(trabalhos)
            return self.publicar(trabalho)

    def deletar(self, trabalho_id):
        with self._lock:
            trabalhos = self._load()
            trabalho = next((item for item in trabalhos['data'] if item['id'] == trabalho_id), None)
            if not trabalho:
                return None
            nomes_arquivos = [
                envio['nome_arquivo_servidor']
                for etapa in trabalho['etapas']
                for envio in etapa['envios']
                if envio.get('nome_arquivo_servidor')
            ]
            nomes_arquivos.extend(
                anexo['nome_arquivo_servidor']
                for anexo in trabalho.get('anexos', [])
                if isinstance(anexo, dict) and anexo.get('nome_arquivo_servidor')
            )
            trabalhos['data'].remove(trabalho)
            self._save(trabalhos)
            return nomes_arquivos

    def remover_arquivos(self, nomes_arquivos):
        for nome in nomes_arquivos:
            caminho = self.uploads_dir / nome
            if caminho.parent == self.uploads_dir and caminho.exists():
                caminho.unlink()
