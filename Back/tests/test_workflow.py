import io
import sys
import tempfile
import unittest
from pathlib import Path


BACK_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACK_DIR))

import app as app_module
from storage.local_storage import LocalStorage
from storage.work_storage import WorkStorage


class WorkflowApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        app_module.storage = LocalStorage(str(root / 'data'))
        app_module.work_storage = WorkStorage(
            str(root / 'data'),
            str(root / 'uploads')
        )
        app_module.app.config.update(TESTING=True)
        self.leader = app_module.app.test_client()
        self.worker = app_module.app.test_client()
        self.create_user(self.leader, 'Líder', 'lider@example.com')
        self.leader_user = self.login(self.leader, 'lider@example.com')
        self.create_user(self.worker, 'Funcionário', 'funcionario@example.com')
        self.worker_user = self.login(self.worker, 'funcionario@example.com')

        response = self.leader.post('/api/equipes', json={
            'nome': 'Equipe de teste',
            'descricao': 'Equipe para validar etapas'
        })
        self.assertEqual(response.status_code, 201)
        self.team_id = response.get_json()['equipe']['id']

        response = self.leader.post('/api/convites', json={
            'equipe_id': self.team_id,
            'email': 'funcionario@example.com'
        })
        self.assertEqual(response.status_code, 201)
        invitation_id = response.get_json()['convite']['id']
        response = self.worker.post(f'/api/convites/{invitation_id}/aceitar')
        self.assertEqual(response.status_code, 200)

        response = self.leader.post(
            f'/api/equipes/{self.team_id}/trabalhos',
            json={
                'titulo': 'Entregar relatório',
                'descricao': 'Preparar e revisar o relatório.',
                'responsavel_id': self.worker_user['id'],
                'data_entrega': '2030-12-31',
                'etapas': ['Preparar', 'Revisar']
            }
        )
        self.assertEqual(response.status_code, 201)
        self.work = response.get_json()

    def tearDown(self):
        self.temp_dir.cleanup()

    @staticmethod
    def create_user(client, nome, email):
        response = client.post('/api/cadastrar', json={
            'nome': nome,
            'email': email,
            'senha': 'senha-segura-123',
            'conf_senha': 'senha-segura-123'
        })
        if response.status_code != 201:
            raise AssertionError(response.get_json())

    @staticmethod
    def login(client, email):
        response = client.post('/api/login', json={
            'email': email,
            'senha': 'senha-segura-123'
        })
        if response.status_code != 200:
            raise AssertionError(response.get_json())
        return response.get_json()['usuario']

    def enviar_arquivo(self, etapa):
        return self.worker.post(
            f"/api/trabalhos/{self.work['id']}/etapas/{etapa['id']}/envios",
            data={
                'descricao': 'Arquivo de comprovação',
                'arquivo': (io.BytesIO(b'conteudo de teste'), 'progresso.txt')
            },
            content_type='multipart/form-data'
        )

    def decidir_envio(self, etapa, envio, decisao):
        return self.leader.post(
            f"/api/trabalhos/{self.work['id']}/etapas/{etapa['id']}"
            f"/envios/{envio['id']}/decisao",
            json={'decisao': decisao, 'feedback': 'Revisado'}
        )

    def test_progress_advances_only_after_leader_approval(self):
        primeira, segunda = self.work['etapas']

        response = self.enviar_arquivo(primeira)
        self.assertEqual(response.status_code, 201)
        envio = response.get_json()['envio']
        self.assertEqual(response.get_json()['trabalho']['percentual'], 0)

        self.assertEqual(self.decidir_envio(primeira, envio, 'aprovado').status_code, 200)
        response = self.leader.get(f"/api/trabalhos/{self.work['id']}")
        self.assertEqual(response.get_json()['percentual'], 50)

        response = self.enviar_arquivo(segunda)
        self.assertEqual(response.status_code, 201)
        envio = response.get_json()['envio']
        self.assertEqual(self.decidir_envio(segunda, envio, 'rejeitado').status_code, 200)
        response = self.leader.get(f"/api/trabalhos/{self.work['id']}")
        self.assertEqual(response.get_json()['percentual'], 50)

        self.assertEqual(self.enviar_arquivo(segunda).status_code, 201)
        response = self.worker.get(
            f"/api/equipes/{self.team_id}/trabalhos"
        )
        self.assertEqual(response.get_json()[0]['percentual'], 50)

    def test_only_team_creator_can_review_or_change_stages(self):
        etapa = self.work['etapas'][0]
        response = self.enviar_arquivo(etapa)
        envio = response.get_json()['envio']

        response = self.worker.post(
            f"/api/trabalhos/{self.work['id']}/etapas/{etapa['id']}"
            f"/envios/{envio['id']}/decisao",
            json={'decisao': 'aprovado'}
        )
        self.assertEqual(response.status_code, 403)

        response = self.worker.put(
            f"/api/trabalhos/{self.work['id']}/etapas",
            json={'etapas': [{'nome': 'Nova etapa'}]}
        )
        self.assertEqual(response.status_code, 403)

    def test_download_is_authenticated_and_stage_edit_preserves_approval(self):
        etapa = self.work['etapas'][0]
        envio = self.enviar_arquivo(etapa).get_json()['envio']
        self.assertEqual(self.decidir_envio(etapa, envio, 'aprovado').status_code, 200)

        response = self.worker.get(envio['url_arquivo'])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b'conteudo de teste')
        response.close()

        response = self.leader.put(
            f"/api/trabalhos/{self.work['id']}/etapas",
            json={'etapas': [
                {'id': etapa['id'], 'nome': 'Preparação revisada'},
                {'id': self.work['etapas'][1]['id'], 'nome': 'Revisar'},
                {'nome': 'Entrega final'}
            ]}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['percentual'], 33)

        response = self.leader.put(
            f"/api/trabalhos/{self.work['id']}/etapas",
            json={'etapas': [{'nome': 'Apenas uma etapa'}]}
        )
        self.assertEqual(response.status_code, 400)

    def test_team_deletion_is_creator_only_and_removes_work_files(self):
        nome_arquivo = 'anexo-equipe.pdf'
        caminho_arquivo = app_module.work_storage.uploads_dir / nome_arquivo
        caminho_arquivo.write_bytes(b'arquivo de teste')

        dados = app_module.work_storage._load()
        dados['data'][0]['anexos'] = [{
            'id': 'anexo-1',
            'nome_arquivo_servidor': nome_arquivo
        }]
        app_module.work_storage._save(dados)

        response = self.worker.delete(f'/api/equipes/{self.team_id}')
        self.assertEqual(response.status_code, 403)
        self.assertTrue(caminho_arquivo.exists())

        response = self.leader.delete(f'/api/equipes/{self.team_id}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(app_module.work_storage.listar_por_equipe(self.team_id), [])
        self.assertFalse(caminho_arquivo.exists())

    def test_profile_deletion_is_authenticated_and_self_only(self):
        visitante = app_module.app.test_client()
        self.assertEqual(
            visitante.delete(f"/api/usuarios/{self.leader_user['id']}").status_code,
            401
        )
        self.assertEqual(
            self.worker.delete(f"/api/usuarios/{self.leader_user['id']}").status_code,
            403
        )
        self.assertIsNotNone(
            app_module.storage.buscar_usuario_por_id(self.leader_user['id'])
        )

        response = self.leader.delete(f"/api/usuarios/{self.leader_user['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(
            app_module.storage.buscar_usuario_por_id(self.leader_user['id'])
        )
        self.assertIsNone(app_module.storage.buscar_equipe_por_id(self.team_id))
        self.assertEqual(app_module.work_storage.listar_por_equipe(self.team_id), [])
        with self.leader.session_transaction() as sess:
            self.assertNotIn('usuario_id', sess)

    def test_member_can_delete_own_profile_without_deleting_team(self):
        response = self.worker.delete(f"/api/usuarios/{self.worker_user['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(
            app_module.storage.buscar_usuario_por_id(self.worker_user['id'])
        )
        self.assertIsNotNone(app_module.storage.buscar_equipe_por_id(self.team_id))
        self.assertFalse(
            app_module.storage.verificar_membro(
                self.team_id,
                self.worker_user['id']
            )
        )


if __name__ == '__main__':
    unittest.main()
