import re
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Optional, List
from datetime import datetime
from models.models import PerfilEnum


# ── Auth ──────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    senha: str
    lembrar: bool = False


class CadastroRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str
    email: str
    senha: str
    lembrar: bool = False
    perfil: str = "aluno"
    codigo_responsavel: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    perfil: str
    nome: str
    usuario_id: int
    escola_id: Optional[int] = None
    escola_nome: Optional[str] = None
    email_verificado: Optional[bool] = None
    email_verification_sent: Optional[bool] = None
    access_status: Optional[str] = None
    pacotes: List[str] = []
    pacote_redes_sociais_links: Optional[dict] = None


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: Optional[str] = None


class MfaCodeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    totp_code: str = Field(min_length=6, max_length=8)


class MfaBackupBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_code: str = Field(min_length=5, max_length=20)


class EmailOtpBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=6, max_length=6)


class MfaDisableBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    senha: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(min_length=6, max_length=8)


class MfaSetupBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    senha: Optional[str] = Field(default=None, min_length=1, max_length=128)


class PasswordResetRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=5, max_length=200)


class PasswordResetConfirmBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=500)
    nova_senha: str = Field(min_length=8, max_length=128)


class MagicLinkRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=5, max_length=200)


class MagicLinkConfirmBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=500)


class SuporteEntrarRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motivo: Optional[str] = Field(default=None, max_length=500)


class SuporteEntrarResponse(BaseModel):
    access_token: Optional[str] = None
    token_type: str = "bearer"
    user: dict
    suporte_sessao_id: int


class FinalizarSuporteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suporte_sessao_id: Optional[int] = None


# ── Usuario ───────────────────────────────────────────────────────────────────
class UsuarioBase(BaseModel):
    nome: str
    email: str
    perfil: PerfilEnum
    telefone: Optional[str] = None


class UsuarioCreate(UsuarioBase):
    senha: str


class UsuarioOut(UsuarioBase):
    id: int
    ativo: bool
    foto_url: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UsuarioUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: Optional[str] = None
    telefone: Optional[str] = None
    foto_url: Optional[str] = None
    ativo: Optional[bool] = None


class ContractLeadPublicCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str
    cargo: str
    escola: str
    email: str
    telefone: str
    tipo_escola: str
    plano_interesse: str
    quantidade_alunos: Optional[int] = None
    mensagem: Optional[str] = None


class ContractLeadStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str



# ── Segurança / payloads restritos ───────────────────────────────────────────
class CodigoEscolarRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codigo_escolar: str = Field(min_length=5, max_length=20)


class CodigoResponsavelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codigo: str = Field(min_length=5, max_length=20)


class TransferenciaAlunoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aluno_id: int
    escola_destino_id: int
    motivo: Optional[str] = Field(default=None, max_length=500)


class TransferenciaAlunoDecisao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motivo: Optional[str] = Field(default=None, max_length=500)


class ProfissionalEscolaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=3, max_length=200)
    email: str = Field(min_length=5, max_length=200)
    senha: str = Field(min_length=8, max_length=128)
    perfil: str = Field(default="coordenador", max_length=20)
    telefone: Optional[str] = Field(default=None, max_length=30)
    registro: Optional[str] = Field(default=None, max_length=50)
    formacao: Optional[str] = Field(default=None, max_length=200)
    escola_id: Optional[int] = None


class AdminUsuarioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=3, max_length=200)
    email: str = Field(min_length=5, max_length=200)
    senha: str = Field(min_length=8, max_length=128)
    perfil: str = Field(default="coordenador", max_length=20)
    escola_id: Optional[int] = None
    telefone: Optional[str] = Field(default=None, max_length=30)
    registro: Optional[str] = Field(default=None, max_length=50)
    formacao: Optional[str] = Field(default=None, max_length=200)
    matricula: Optional[str] = Field(default=None, max_length=50)
    turma_id: Optional[int] = None


class ResetSenhaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    senha: str = Field(min_length=8, max_length=128)


class AtribuirEscolaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    escola_id: Optional[int] = None


class TicketSuporteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titulo: str = Field(min_length=3, max_length=200)
    categoria: str = Field(min_length=2, max_length=100)
    descricao: str = Field(min_length=10, max_length=3000)
    prioridade: str = Field(default="media", max_length=20)
    # Se True, o ticket nao aparece para o diretor da escola (so para o
    # proprio criador e o admin global) - uso para assuntos pessoais do
    # funcionario/aluno que nao sao administrativos/escolares.
    pessoal: bool = False


class TicketSuporteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Optional[str] = Field(default=None, max_length=20)
    resposta_admin: Optional[str] = Field(default=None, max_length=3000)


class ChamadoSaudeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categoria: str = Field(default="acolhimento", max_length=100)
    descricao: str = Field(min_length=10, max_length=3000)


class ChamadoSaudeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(max_length=20)


# ── Cantina ───────────────────────────────────────────────────────────────────
class CantinaProdutoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=2, max_length=200)
    descricao: Optional[str] = Field(default=None, max_length=1000)
    categoria: Optional[str] = Field(default=None, max_length=100)
    valor: float = Field(gt=0, le=1000)
    quantidade_disponivel: int = Field(default=0, ge=0, le=100000)


class CantinaProdutoOut(CantinaProdutoCreate):
    id: int
    ativo: bool

    class Config:
        from_attributes = True


# ── Turma ─────────────────────────────────────────────────────────────────────
class TurmaBase(BaseModel):
    nome: str
    serie: str
    turno: str
    ano_letivo: int
    sala: Optional[str] = None


class TurmaCreate(TurmaBase):
    pass


class TurmaOut(TurmaBase):
    id: int
    escola_id: Optional[int] = None
    ativo: bool

    class Config:
        from_attributes = True


# ── Disciplina ────────────────────────────────────────────────────────────────
class DisciplinaBase(BaseModel):
    nome: str
    turma_id: int
    professor_id: Optional[int] = None
    carga_horaria: Optional[int] = None


class DisciplinaCreate(DisciplinaBase):
    pass


class DisciplinaOut(DisciplinaBase):
    id: int
    ativo: bool

    class Config:
        from_attributes = True


# ── Aluno ─────────────────────────────────────────────────────────────────────
class AlunoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=3, max_length=200)
    email: str = Field(min_length=5, max_length=200)
    senha: str = Field(min_length=8, max_length=128)
    matricula: str = Field(min_length=1, max_length=50)
    turma_id: Optional[int] = None
    data_nascimento: Optional[str] = Field(default=None, max_length=20)
    cpf: Optional[str] = Field(default=None, max_length=14)
    endereco: Optional[str] = Field(default=None, max_length=500)
    telefone: Optional[str] = Field(default=None, max_length=30)


class AlunoOut(BaseModel):
    id: int
    matricula: str
    codigo_responsavel: Optional[str] = None
    turma_id: Optional[int]
    usuario: UsuarioOut

    class Config:
        from_attributes = True


class TurmaEstruturaOut(BaseModel):
    id: int
    nome: str
    serie: str
    turno: str
    ano_letivo: int
    sala: Optional[str] = None
    quantidade_alunos: int = 0
    professores: List[str] = []
    disciplinas: List[str] = []
    horarios: List[str] = []


class AlunoConsultaOut(BaseModel):
    id: int
    nome: str
    email: Optional[str] = None
    matricula: str
    turma_id: Optional[int] = None
    turma_nome: Optional[str] = None
    responsavel_nome: Optional[str] = None
    responsavel_email: Optional[str] = None
    vinculo_responsavel: str
    frequencia_geral: Optional[float] = None
    media_geral: Optional[float] = None
    status: str = "ativo"


class CentralCardOut(BaseModel):
    chave: str
    titulo: str
    valor: int
    descricao: str


class CentralPedagogicaOut(BaseModel):
    cards: List[CentralCardOut]
    alunos_em_risco: List[dict]
    alunos_em_atencao: List[dict] = []
    professores_pendentes: List[dict]
    justificativas_pendentes: List[dict]
    reservas_pendentes: List[dict]
    responsaveis_nao_vinculados: List[dict]
    turmas: List[dict] = []
    turma_id: Optional[int] = None


# ── Professor ─────────────────────────────────────────────────────────────────
class ProfessorCreate(BaseModel):
    nome: str
    email: str
    senha: str
    registro: str
    formacao: Optional[str] = None
    telefone: Optional[str] = None


class ProfessorOut(BaseModel):
    id: int
    registro: str
    formacao: Optional[str]
    usuario: UsuarioOut

    class Config:
        from_attributes = True


# ── Nota ──────────────────────────────────────────────────────────────────────
class NotaBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aluno_id: int
    disciplina_id: int
    bimestre: int
    nota_1: Optional[float] = None
    nota_2: Optional[float] = None
    # nota_recuperacao = recuperacao da nota_1; nota_recuperacao_2 = recuperacao da nota_2.
    # Regra: vale o maior dos dois (nota x sua recuperacao), cada par avaliado separado.
    nota_recuperacao: Optional[float] = None
    nota_recuperacao_2: Optional[float] = None
    observacao: Optional[str] = Field(default=None, max_length=1000)
    ano_letivo: int


class NotaCreate(NotaBase):
    pass


class NotaUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nota_1: Optional[float] = None
    nota_2: Optional[float] = None
    nota_recuperacao: Optional[float] = None
    nota_recuperacao_2: Optional[float] = None
    observacao: Optional[str] = Field(default=None, max_length=1000)


class NotaOut(NotaBase):
    id: int
    media: Optional[float]
    disciplina_nome: Optional[str] = None
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── Frequência ────────────────────────────────────────────────────────────────
class FrequenciaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aluno_id: int
    disciplina_id: int
    data: str = Field(min_length=8, max_length=20)
    presente: bool = True
    observacao: Optional[str] = Field(default=None, max_length=1000)


class FrequenciaOut(FrequenciaCreate):
    id: int
    disciplina_nome: Optional[str] = None
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


class FrequenciaBatchRegistro(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aluno_id: int
    presente: bool = True
    justificado: bool = False
    observacao: Optional[str] = Field(default=None, max_length=1000)


class FrequenciaBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disciplina_id: int
    data: str = Field(min_length=8, max_length=20)
    registros: List[FrequenciaBatchRegistro] = Field(min_length=1, max_length=200)


# ── Comunicado ────────────────────────────────────────────────────────────────
class ComunicadoCreate(BaseModel):
    titulo: str
    conteudo: str
    segmento: str = "geral"
    turma_id: Optional[int] = None
    fixado: bool = False


class ComunicadoOut(ComunicadoCreate):
    id: int
    autor_id: int
    arquivo_url: Optional[str]
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── Chat ──────────────────────────────────────────────────────────────────────
class MensagemOut(BaseModel):
    id: int
    turma_id: int
    usuario_id: int
    conteudo: str
    tipo: str
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── Livro ─────────────────────────────────────────────────────────────────────
class LivroCreate(BaseModel):
    titulo: str
    autor: Optional[str] = ""
    descricao: Optional[str] = Field(default=None, max_length=3000)
    isbn: Optional[str] = None
    categoria: Optional[str] = None
    editora: Optional[str] = None
    ano_publicacao: Optional[int] = None
    quantidade_total: int = 1
    # None = disponivel para todas as turmas da escola; preenchido = restrito aquela turma.
    turma_id: Optional[int] = None


class LivroOut(LivroCreate):
    id: int
    quantidade_disponivel: int
    capa_url: Optional[str]

    class Config:
        from_attributes = True


class EmprestimoCreate(BaseModel):
    livro_id: int
    aluno_id: Optional[int] = None
    data_emprestimo: str
    data_devolucao_prevista: str


class EmprestimoOut(EmprestimoCreate):
    id: int
    status: str
    data_devolucao_real: Optional[str]
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── Evento ────────────────────────────────────────────────────────────────────
_COR_HEX_RE = re.compile(r"^#[0-9a-fA-F]{3,8}$")


class EventoCreate(BaseModel):
    titulo: str = Field(..., max_length=200)
    descricao: Optional[str] = None
    tipo: str
    cor: Optional[str] = "#3D5F97"

    @field_validator("cor", mode="before")
    @classmethod
    def _cor_hexadecimal(cls, v):
        # A cor vai para um atributo style no frontend: so aceita #hex. Valor
        # invalido (inclusive legado no banco) vira a cor padrao em vez de erro.
        if v is None or (isinstance(v, str) and _COR_HEX_RE.match(v.strip())):
            return v.strip() if isinstance(v, str) else v
        return "#3D5F97"
    data_inicio: str
    data_fim: Optional[str] = None
    turma_id: Optional[int] = None
    disciplina_id: Optional[int] = None
    turma_ids: List[int] = Field(default_factory=list)
    target_all: bool = False


class EventoOut(EventoCreate):
    id: int
    criado_por: int
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── Laboratório ───────────────────────────────────────────────────────────────
class LaboratorioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(min_length=2, max_length=120)
    tipo: str = Field(min_length=2, max_length=50)
    capacidade: Optional[int] = None
    descricao: Optional[str] = Field(default=None, max_length=500)


class LaboratorioOut(LaboratorioCreate):
    id: int
    ativo: bool

    class Config:
        from_attributes = True


class ReservaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    laboratorio_id: int
    data: str = Field(min_length=8, max_length=20)
    horario_inicio: str = Field(min_length=4, max_length=10)
    horario_fim: str = Field(min_length=4, max_length=10)
    turma_id: Optional[int] = None
    objetivo: Optional[str] = Field(default=None, max_length=1000)


class ReservaOut(ReservaCreate):
    id: int
    professor_id: int
    solicitante_nome: Optional[str] = None
    solicitante_perfil: Optional[str] = None
    status: str
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── Notificação ───────────────────────────────────────────────────────────────
class NotificacaoOut(BaseModel):
    id: int
    titulo: str
    mensagem: str
    tipo: Optional[str]
    lida: bool
    link: Optional[str]
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── Justificativa ─────────────────────────────────────────────────────────────
class JustificativaCreate(BaseModel):
    aluno_id: Optional[int] = None
    frequencia_id: Optional[int] = None
    descricao: str


class JustificativaOut(JustificativaCreate):
    id: int
    aluno_id: int
    criado_por: Optional[int] = None
    arquivo_url: Optional[str]
    status: str
    coordenador_obs: Optional[str]
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


class CronogramaAulaItem(BaseModel):
    dia_semana: int
    aula: int
    horario: Optional[str] = None
    disciplina: Optional[str] = None
    professor_id: Optional[int] = None


class CronogramaSave(BaseModel):
    ano_letivo: int
    turma_id: Optional[int] = None
    aulas: List[CronogramaAulaItem]


class CronogramaAulaOut(CronogramaAulaItem):
    id: int
    turma_id: Optional[int] = None
    ano_letivo: int
    criado_por: int
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ── Ranking ───────────────────────────────────────────────────────────────────
class RankingOut(BaseModel):
    posicao: int
    aluno_id: int
    nome_aluno: str
    media_geral: Optional[float]
    frequencia_percentual: Optional[float]
    mes_referencia: str

    class Config:
        from_attributes = True


# ── LGPD ─────────────────────────────────────────────────────────────────────
class ConsentimentoUpdate(BaseModel):
    consentimento: bool
