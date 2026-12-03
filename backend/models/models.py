import enum
from sqlalchemy import (
    Column, Integer, String, Float, Boolean,
    DateTime, Text, ForeignKey, JSON, Enum, UniqueConstraint, Index, text
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base


class PerfilEnum(str, enum.Enum):
    aluno = "aluno"
    professor = "professor"
    coordenador = "coordenador"
    diretor = "diretor"
    responsavel = "responsavel"
    admin = "admin"


class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(200), nullable=False)
    email = Column(String(200), unique=True, index=True, nullable=False)
    senha_hash = Column(String(255), nullable=False)
    perfil = Column(Enum(PerfilEnum), nullable=False)
    ativo = Column(Boolean, default=True)
    foto_url = Column(String(500), nullable=True)
    telefone = Column(String(20), nullable=True)
    consentimento_lgpd = Column(Boolean, default=False)
    email_verificado = Column(Boolean, default=False)
    session_version = Column(Integer, default=0)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True)
    escola_vinculada_em = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    escola = relationship("Escola", back_populates="usuarios")
    aluno = relationship("Aluno", back_populates="usuario", uselist=False)
    professor = relationship("Professor", back_populates="usuario", uselist=False)
    coordenador = relationship("Coordenador", back_populates="usuario", uselist=False)
    responsavel = relationship("Responsavel", back_populates="usuario", uselist=False)
    notificacoes = relationship("Notificacao", back_populates="usuario", cascade="all, delete-orphan")
    auditoria = relationship("Auditoria", back_populates="usuario")
    suporte_sessoes_admin = relationship("SuporteSessao", foreign_keys="SuporteSessao.admin_id", back_populates="admin")
    suporte_sessoes_usuario = relationship("SuporteSessao", foreign_keys="SuporteSessao.usuario_id", back_populates="usuario")
    email_verification_tokens = relationship("EmailVerificationToken", back_populates="usuario")
    mfa_enabled = Column(Boolean, default=False)
    mfa_secret_enc = Column(String(500), nullable=True)
    mfa_pending_secret_enc = Column(String(500), nullable=True)
    mfa_pending_created_at = Column(DateTime(timezone=True), nullable=True)
    provider = Column(String(50), nullable=True)
    provider_sub = Column(String(500), nullable=True)
    refresh_tokens = relationship("RefreshToken", back_populates="usuario", cascade="all, delete-orphan")
    mfa_backup_codes = relationship("MFABackupCode", back_populates="usuario", cascade="all, delete-orphan")
    password_reset_tokens = relationship("PasswordResetToken", back_populates="usuario", cascade="all, delete-orphan")
    magic_link_tokens = relationship("MagicLinkToken", back_populates="usuario", cascade="all, delete-orphan")
    email_otp_tokens = relationship("EmailOtpToken", back_populates="usuario", cascade="all, delete-orphan")


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    token_hash = Column(String(255), unique=True, nullable=False, index=True)
    codigo_responsavel = Column(String(20), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="email_verification_tokens")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    # SHA-256 do token bruto (64 hex chars). Nunca armazenar o token em texto puro.
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    # Agrupa toda a cadeia de rotações de uma mesma sessão de login.
    family_id = Column(String(36), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    # Aponta para o token que substituiu este após rotação.
    replaced_by_id = Column(Integer, nullable=True)
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="refresh_tokens")


class EmailOtpToken(Base):
    """Segundo fator extra (email) exigido apenas para admin, depois do TOTP.
    Codigo de 6 digitos, hash SHA-256, curta duracao, uso unico."""
    __tablename__ = "email_otp_tokens"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    code_hash = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    attempts = Column(Integer, default=0)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="email_otp_tokens")


class MFABackupCode(Base):
    __tablename__ = "mfa_backup_codes"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    code_hash = Column(String(64), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="mfa_backup_codes")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="password_reset_tokens")


class MagicLinkToken(Base):
    __tablename__ = "magic_link_tokens"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    # SHA-256 hex of the raw token. Raw token is never persisted.
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="magic_link_tokens")




class Turma(Base):
    __tablename__ = "turmas"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    nome = Column(String(100), nullable=False)
    serie = Column(String(50), nullable=False)
    turno = Column(String(20), nullable=False)
    ano_letivo = Column(Integer, nullable=False)
    sala = Column(String(20), nullable=True)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    alunos = relationship("Aluno", back_populates="turma")
    disciplinas = relationship("Disciplina", back_populates="turma")
    chat_mensagens = relationship("ChatMensagem", back_populates="turma")
    eventos = relationship("Evento", back_populates="turma")


class Aluno(Base):
    __tablename__ = "alunos"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), unique=True, nullable=False)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=True)
    matricula = Column(String(20), unique=True, nullable=False)
    codigo_responsavel = Column(String(20), unique=True, index=True, nullable=True)
    data_nascimento = Column(String(20), nullable=True)
    cpf = Column(String(14), nullable=True)
    endereco = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    usuario = relationship("Usuario", back_populates="aluno")
    turma = relationship("Turma", back_populates="alunos")
    notas = relationship("Nota", back_populates="aluno")
    frequencias = relationship("Frequencia", back_populates="aluno")
    responsaveis = relationship("Responsavel", back_populates="aluno")
    emprestimos = relationship("Emprestimo", back_populates="aluno")
    justificativas = relationship("Justificativa", back_populates="aluno")
    documentos = relationship("Documento", back_populates="aluno")


class Professor(Base):
    __tablename__ = "professores"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), unique=True, nullable=False)
    registro = Column(String(20), unique=True, nullable=False)
    formacao = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    usuario = relationship("Usuario", back_populates="professor")
    disciplinas = relationship("Disciplina", back_populates="professor")
    reservas = relationship("Reserva", back_populates="professor")


class Coordenador(Base):
    __tablename__ = "coordenadores"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), unique=True, nullable=False)
    registro = Column(String(20), unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    usuario = relationship("Usuario", back_populates="coordenador")


class Responsavel(Base):
    __tablename__ = "responsaveis"
    __table_args__ = (
        UniqueConstraint("aluno_id", name="uq_responsaveis_aluno_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), unique=True, nullable=False)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=True)
    parentesco = Column(String(50), nullable=True)
    cpf = Column(String(14), nullable=True)
    # Tipos de alerta automatico que o responsavel desligou (ex: ["alerta_tarefa"]).
    alertas_desligados = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    usuario = relationship("Usuario", back_populates="responsavel")
    aluno = relationship("Aluno", back_populates="responsaveis")


class Disciplina(Base):
    __tablename__ = "disciplinas"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(100), nullable=False)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=False)
    professor_id = Column(Integer, ForeignKey("professores.id"), nullable=True)
    carga_horaria = Column(Integer, nullable=True)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    turma = relationship("Turma", back_populates="disciplinas")
    professor = relationship("Professor", back_populates="disciplinas")
    notas = relationship("Nota", back_populates="disciplina")
    frequencias = relationship("Frequencia", back_populates="disciplina")
    eventos = relationship("Evento", back_populates="disciplina")


class Nota(Base):
    __tablename__ = "notas"
    id = Column(Integer, primary_key=True, index=True)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=False)
    disciplina_id = Column(Integer, ForeignKey("disciplinas.id"), nullable=False)
    bimestre = Column(Integer, nullable=False)
    nota_1 = Column(Float, nullable=True)
    nota_2 = Column(Float, nullable=True)
    # nota_recuperacao = recuperacao da nota_1; nota_recuperacao_2 = recuperacao
    # da nota_2. Vale o maior de cada par (services/notas_service.py).
    nota_recuperacao = Column(Float, nullable=True)
    nota_recuperacao_2 = Column(Float, nullable=True)
    media = Column(Float, nullable=True)
    observacao = Column(Text, nullable=True)
    ano_letivo = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    aluno = relationship("Aluno", back_populates="notas")
    disciplina = relationship("Disciplina", back_populates="notas")

    @property
    def disciplina_nome(self) -> str | None:
        return self.disciplina.nome if self.disciplina else None


class NotaComponente(Base):
    """Nota individual de uma entrega de Tarefa ou Atividade (Mural) que conta
    na media do bimestre. Cada entrega graduada gera/atualiza uma linha aqui;
    a media da Nota (aluno+disciplina+bimestre+ano_letivo) e recalculada
    somando nota_1/nota_2 com todos os componentes (services/notas_service.py)."""
    __tablename__ = "notas_componentes"
    __table_args__ = (
        UniqueConstraint("origem", "origem_entrega_id", name="uq_nota_componente_origem"),
    )
    id = Column(Integer, primary_key=True, index=True)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=False, index=True)
    disciplina_id = Column(Integer, ForeignKey("disciplinas.id"), nullable=False, index=True)
    bimestre = Column(Integer, nullable=False)
    ano_letivo = Column(Integer, nullable=False)
    origem = Column(String(20), nullable=False)  # "tarefa" ou "atividade"
    origem_entrega_id = Column(Integer, nullable=False)  # id da EntregaTarefa ou AtividadeEntrega
    valor = Column(Float, nullable=False)  # normalizado em escala 0-10
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    aluno = relationship("Aluno")
    disciplina = relationship("Disciplina")


class Frequencia(Base):
    __tablename__ = "frequencia"
    id = Column(Integer, primary_key=True, index=True)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=False)
    disciplina_id = Column(Integer, ForeignKey("disciplinas.id"), nullable=False)
    data = Column(String(20), nullable=False)
    presente = Column(Boolean, default=True)
    observacao = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    aluno = relationship("Aluno", back_populates="frequencias")
    disciplina = relationship("Disciplina", back_populates="frequencias")
    justificativa = relationship("Justificativa", back_populates="frequencia", uselist=False)

    @property
    def disciplina_nome(self) -> str | None:
        return self.disciplina.nome if self.disciplina else None


class Justificativa(Base):
    __tablename__ = "justificativas"
    id = Column(Integer, primary_key=True, index=True)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=False)
    frequencia_id = Column(Integer, ForeignKey("frequencia.id"), nullable=True)
    criado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    descricao = Column(Text, nullable=False)
    arquivo_url = Column(String(500), nullable=True)
    status = Column(String(20), default="pendente")
    coordenador_obs = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    aluno = relationship("Aluno", back_populates="justificativas")
    frequencia = relationship("Frequencia", back_populates="justificativa")


class Comunicado(Base):
    __tablename__ = "comunicados"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    titulo = Column(String(200), nullable=False)
    conteudo = Column(Text, nullable=False)
    autor_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    segmento = Column(String(50), nullable=False, default="geral")
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=True)
    arquivo_url = Column(String(500), nullable=True)
    fixado = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class ChatMensagem(Base):
    __tablename__ = "chat_mensagens"
    id = Column(Integer, primary_key=True, index=True)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=False)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    conteudo = Column(Text, nullable=False)
    arquivo_url = Column(String(500), nullable=True)
    tipo = Column(String(20), default="texto")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    turma = relationship("Turma", back_populates="chat_mensagens")
    usuario = relationship("Usuario")


class Livro(Base):
    __tablename__ = "biblioteca_livros"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    # turma_id nulo = livro disponivel para todas as turmas da escola (mesma
    # convencao usada em MuralPost.turma_id); preenchido = restrito aquela turma.
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=True, index=True)
    titulo = Column(String(300), nullable=False)
    autor = Column(String(200), nullable=False, default="")
    descricao = Column(Text, nullable=True)
    isbn = Column(String(20), nullable=True)
    categoria = Column(String(100), nullable=True)
    editora = Column(String(200), nullable=True)
    ano_publicacao = Column(Integer, nullable=True)
    quantidade_total = Column(Integer, default=1)
    quantidade_disponivel = Column(Integer, default=1)
    capa_url = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    turma = relationship("Turma")
    emprestimos = relationship("Emprestimo", back_populates="livro")


class Emprestimo(Base):
    __tablename__ = "emprestimos"
    id = Column(Integer, primary_key=True, index=True)
    livro_id = Column(Integer, ForeignKey("biblioteca_livros.id"), nullable=False)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=False)
    data_emprestimo = Column(String(20), nullable=False)
    data_devolucao_prevista = Column(String(20), nullable=False)
    data_devolucao_real = Column(String(20), nullable=True)
    status = Column(String(20), default="ativo")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    livro = relationship("Livro", back_populates="emprestimos")
    aluno = relationship("Aluno", back_populates="emprestimos")


class Evento(Base):
    __tablename__ = "eventos"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    titulo = Column(String(200), nullable=False)
    descricao = Column(Text, nullable=True)
    tipo = Column(String(50), nullable=False)
    cor = Column(String(10), nullable=True, default="#3D5F97")
    data_inicio = Column(String(30), nullable=False)
    data_fim = Column(String(30), nullable=True)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=True)
    target_all = Column(Boolean, default=False)
    disciplina_id = Column(Integer, ForeignKey("disciplinas.id"), nullable=True)
    criado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    turma = relationship("Turma", back_populates="eventos")
    disciplina = relationship("Disciplina", back_populates="eventos")
    turmas_alvo = relationship("EventoTurma", back_populates="evento", cascade="all, delete-orphan")


class EventoTurma(Base):
    __tablename__ = "evento_turmas"
    id = Column(Integer, primary_key=True, index=True)
    evento_id = Column(Integer, ForeignKey("eventos.id"), nullable=False, index=True)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=False, index=True)

    evento = relationship("Evento", back_populates="turmas_alvo")
    turma = relationship("Turma")


class CronogramaAula(Base):
    __tablename__ = "cronograma_aulas"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=True)
    dia_semana = Column(Integer, nullable=False)
    aula = Column(Integer, nullable=False)
    horario = Column(String(20), nullable=True)
    disciplina = Column(String(100), nullable=True)
    professor_id = Column(Integer, ForeignKey("professores.id"), nullable=True)
    ano_letivo = Column(Integer, nullable=False)
    criado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Laboratorio(Base):
    __tablename__ = "laboratorios"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    nome = Column(String(100), nullable=False)
    tipo = Column(String(50), nullable=False)
    capacidade = Column(Integer, nullable=True)
    descricao = Column(Text, nullable=True)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    reservas = relationship("Reserva", back_populates="laboratorio")


class Reserva(Base):
    __tablename__ = "reservas"
    id = Column(Integer, primary_key=True, index=True)
    laboratorio_id = Column(Integer, ForeignKey("laboratorios.id"), nullable=False)
    professor_id = Column(Integer, ForeignKey("professores.id"), nullable=False)
    data = Column(String(20), nullable=False)
    horario_inicio = Column(String(10), nullable=False)
    horario_fim = Column(String(10), nullable=False)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=True)
    objetivo = Column(Text, nullable=True)
    status = Column(String(20), default="confirmada")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    laboratorio = relationship("Laboratorio", back_populates="reservas")
    professor = relationship("Professor", back_populates="reservas")


class Ranking(Base):
    __tablename__ = "ranking"
    id = Column(Integer, primary_key=True, index=True)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=False)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=False)
    posicao = Column(Integer, nullable=False)
    media_geral = Column(Float, nullable=True)
    frequencia_percentual = Column(Float, nullable=True)
    mes_referencia = Column(String(7), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Auditoria(Base):
    __tablename__ = "auditoria"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    acao = Column(String(100), nullable=False)
    tabela_afetada = Column(String(100), nullable=True)
    registro_id = Column(Integer, nullable=True)
    ip = Column(String(50), nullable=True)
    dados_anteriores = Column(JSON, nullable=True)
    dados_novos = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="auditoria")


class TransferenciaAluno(Base):
    __tablename__ = "transferencias_aluno"
    __table_args__ = (
        # So permite uma transferencia pendente por aluno por vez. Igual ao
        # padrao usado em AgendamentoReuniao (uq_agendamentos_reuniao_slot_ativo):
        # recusada/aprovada nao apagam a linha, entao o indice unico parcial
        # so trava enquanto o status ainda for 'pendente'.
        Index(
            "uq_transferencias_aluno_pendente",
            "aluno_id",
            unique=True,
            sqlite_where=text("status = 'pendente'"),
            postgresql_where=text("status = 'pendente'"),
        ),
    )
    id = Column(Integer, primary_key=True, index=True)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=False, index=True)
    escola_origem_id = Column(Integer, ForeignKey("escolas.id"), nullable=False)
    escola_destino_id = Column(Integer, ForeignKey("escolas.id"), nullable=False)
    iniciado_por_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    decidido_por_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    status = Column(String(20), default="pendente", index=True)
    motivo = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    decidido_em = Column(DateTime(timezone=True), nullable=True)

    aluno = relationship("Aluno")
    escola_origem = relationship("Escola", foreign_keys=[escola_origem_id])
    escola_destino = relationship("Escola", foreign_keys=[escola_destino_id])
    iniciado_por = relationship("Usuario", foreign_keys=[iniciado_por_id])
    decidido_por = relationship("Usuario", foreign_keys=[decidido_por_id])


class SuporteSessao(Base):
    __tablename__ = "suporte_sessoes"
    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    perfil = Column(String(50), nullable=False)
    motivo = Column(Text, nullable=True)
    iniciado_em = Column(DateTime(timezone=True), server_default=func.now())
    finalizado_em = Column(DateTime(timezone=True), nullable=True)
    ip = Column(String(100), nullable=True)
    user_agent = Column(Text, nullable=True)

    admin = relationship("Usuario", foreign_keys=[admin_id], back_populates="suporte_sessoes_admin")
    usuario = relationship("Usuario", foreign_keys=[usuario_id], back_populates="suporte_sessoes_usuario")


class TicketSuporte(Base):
    __tablename__ = "tickets_suporte"
    id = Column(Integer, primary_key=True, index=True)
    protocolo = Column(String(30), unique=True, nullable=False, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    criador_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    titulo = Column(String(200), nullable=False)
    categoria = Column(String(100), nullable=False)
    descricao = Column(Text, nullable=False)
    prioridade = Column(String(20), default="media")
    status = Column(String(20), default="aberto", index=True)
    resposta_admin = Column(Text, nullable=True)
    # Ticket marcado como pessoal pelo proprio criador nao aparece na listagem
    # do diretor da escola (que ve tickets escolares/administrativos por
    # padrao) - so o admin global e o proprio criador enxergam o conteudo.
    pessoal = Column(Boolean, default=False)
    encerrado_em = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    criador = relationship("Usuario")


class CantinaProduto(Base):
    __tablename__ = "cantina_produtos"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    nome = Column(String(200), nullable=False)
    descricao = Column(Text, nullable=True)
    categoria = Column(String(100), nullable=True)
    valor = Column(Float, nullable=False)
    quantidade_disponivel = Column(Integer, default=0)
    # Soft delete: produto removido pelo coordenador/diretor fica ativo=False
    # em vez de apagado, para nao perder o historico se algo ja referenciar
    # o produto no futuro (ex.: relatorio de vendas).
    ativo = Column(Boolean, default=True, index=True)
    criado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class CantinaConfig(Base):
    __tablename__ = "cantina_config"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), unique=True, nullable=False, index=True)
    pix_key = Column(String(200), nullable=True)
    pix_key_type = Column(String(20), nullable=True)
    updated_by = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())


class CantinaPedido(Base):
    __tablename__ = "cantina_pedidos"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=False, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    # Snapshot dos itens no momento do pedido: [{produto_id, nome, valor, quantidade}, ...].
    # Nao referencia CantinaProduto ao vivo pois o preco/nome do produto pode
    # mudar depois que o pedido ja foi feito.
    itens = Column(JSON, nullable=False)
    valor_total = Column(Float, nullable=False)
    status = Column(String(20), default="pendente", index=True)
    criado_em = Column(DateTime(timezone=True), server_default=func.now())
    confirmado_em = Column(DateTime(timezone=True), nullable=True)
    confirmado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)


class ChamadoSaude(Base):
    __tablename__ = "chamados_saude"
    id = Column(Integer, primary_key=True, index=True)
    protocolo = Column(String(30), unique=True, nullable=False, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    solicitante_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)
    categoria = Column(String(100), nullable=False)
    descricao = Column(Text, nullable=False)
    status = Column(String(20), default="pendente", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    solicitante = relationship("Usuario")


class Notificacao(Base):
    __tablename__ = "notificacoes"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    titulo = Column(String(200), nullable=False)
    mensagem = Column(Text, nullable=False)
    tipo = Column(String(50), nullable=True)
    lida = Column(Boolean, default=False)
    oculta = Column(Boolean, default=False)
    link = Column(String(500), nullable=True)
    comunicado_id = Column(Integer, ForeignKey("comunicados.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="notificacoes")


class AtualizacaoSistema(Base):
    __tablename__ = "atualizacoes_sistema"
    id = Column(Integer, primary_key=True, index=True)
    versao = Column(String(40), unique=True, nullable=False, index=True)
    titulo = Column(String(200), nullable=False)
    descricao = Column(Text, nullable=False)
    data_implementacao = Column(String(30), nullable=False)
    created_by = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    autor = relationship("Usuario")


class Documento(Base):
    __tablename__ = "documentos"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=True)
    titulo = Column(String(200), nullable=False)
    tipo = Column(String(50), nullable=False)
    conteudo = Column(Text, nullable=True)
    arquivo_url = Column(String(500), nullable=True)
    assinado = Column(Boolean, default=False)
    data_assinatura = Column(String(30), nullable=True)
    assinatura_hash = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    aluno = relationship("Aluno", back_populates="documentos")


class Tarefa(Base):
    __tablename__ = "tarefas"
    id             = Column(Integer, primary_key=True, index=True)
    escola_id      = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    disciplina_id  = Column(Integer, ForeignKey("disciplinas.id"), nullable=False)
    turma_id       = Column(Integer, ForeignKey("turmas.id"), nullable=True)
    criado_por     = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    titulo         = Column(String(200), nullable=False)
    descricao      = Column(Text, nullable=True)
    prazo          = Column(String(30), nullable=True)
    arquivo_url    = Column(String(500), nullable=True)
    pontuacao_max  = Column(Float, nullable=True, default=10.0)
    # Quando preenchidos, a nota da entrega corrigida entra na media do
    # boletim do aluno (services/notas_service.py). Nulo = tarefa antiga ou
    # sem valor de boletim, so conta como atividade normal.
    bimestre       = Column(Integer, nullable=True)
    ano_letivo     = Column(Integer, nullable=True)
    # Quando preenchido, a nota da entrega corrigida SUBSTITUI o valor dessa
    # coluna em Nota (nota_1/nota_2/nota_recuperacao/nota_recuperacao_2) em
    # vez de somar como um NotaComponente aditivo (services/notas_service.py).
    slot_nota      = Column(String(30), nullable=True)
    ativo          = Column(Boolean, default=True)
    created_at     = Column(DateTime(timezone=True), server_default=func.now())
    updated_at     = Column(DateTime(timezone=True), onupdate=func.now())

    disciplina  = relationship("Disciplina")
    turma       = relationship("Turma")
    entregas    = relationship("EntregaTarefa", back_populates="tarefa", cascade="all, delete-orphan")


class EntregaTarefa(Base):
    __tablename__ = "entregas_tarefa"
    id            = Column(Integer, primary_key=True, index=True)
    tarefa_id     = Column(Integer, ForeignKey("tarefas.id"), nullable=False)
    aluno_id      = Column(Integer, ForeignKey("alunos.id"), nullable=False)
    conteudo      = Column(Text, nullable=True)
    arquivo_url   = Column(String(500), nullable=True)
    nota          = Column(Float, nullable=True)
    corrigido     = Column(Boolean, default=False)
    feedback      = Column(Text, nullable=True)
    data_entrega  = Column(DateTime(timezone=True), server_default=func.now())
    created_at    = Column(DateTime(timezone=True), server_default=func.now())
    updated_at    = Column(DateTime(timezone=True), onupdate=func.now())

    tarefa = relationship("Tarefa", back_populates="entregas")
    aluno  = relationship("Aluno")


class Atividade(Base):
    __tablename__ = "atividades"
    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    autor_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    titulo = Column(String(200), nullable=False)
    descricao = Column(String(30), nullable=False)
    link = Column(String(500), nullable=True)
    link_preview_titulo = Column(String(200), nullable=True)
    link_preview_icone_url = Column(String(500), nullable=True)
    # Quando preenchidos, a nota da entrega avaliada entra na media do
    # boletim do aluno (services/notas_service.py). So faz sentido para
    # atividade postada numa turma especifica (nao em "todas as turmas"),
    # ja que uma disciplina pertence a uma unica turma.
    disciplina_id = Column(Integer, ForeignKey("disciplinas.id"), nullable=True)
    bimestre = Column(Integer, nullable=True)
    ano_letivo = Column(Integer, nullable=True)
    # Quando preenchido, a nota da entrega avaliada SUBSTITUI o valor dessa
    # coluna em Nota (nota_1/nota_2/nota_recuperacao/nota_recuperacao_2) em
    # vez de somar como um NotaComponente aditivo (services/notas_service.py).
    slot_nota = Column(String(30), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    turmas = relationship("AtividadeTurma", back_populates="atividade", cascade="all, delete-orphan")
    entregas = relationship("AtividadeEntrega", back_populates="atividade", cascade="all, delete-orphan")
    disciplina = relationship("Disciplina")


class AtividadeTurma(Base):
    __tablename__ = "atividade_turmas"
    __table_args__ = (
        UniqueConstraint("atividade_id", "turma_id", name="uq_atividade_turma"),
    )
    id = Column(Integer, primary_key=True, index=True)
    atividade_id = Column(Integer, ForeignKey("atividades.id"), nullable=False, index=True)
    turma_id = Column(Integer, ForeignKey("turmas.id"), nullable=False, index=True)

    atividade = relationship("Atividade", back_populates="turmas")
    turma = relationship("Turma")


class AtividadeEntrega(Base):
    __tablename__ = "atividade_entregas"
    __table_args__ = (
        UniqueConstraint("atividade_id", "aluno_id", name="uq_atividade_aluno"),
    )
    id = Column(Integer, primary_key=True, index=True)
    atividade_id = Column(Integer, ForeignKey("atividades.id"), nullable=False, index=True)
    aluno_id = Column(Integer, ForeignKey("alunos.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="pendente")  # pendente|entregue|avaliado
    nota = Column(Float, nullable=True)  # 0 a 10
    entregue_em = Column(DateTime(timezone=True), nullable=True)
    avaliado_em = Column(DateTime(timezone=True), nullable=True)
    avaliado_por = Column(Integer, ForeignKey("usuarios.id"), nullable=True)

    atividade = relationship("Atividade", back_populates="entregas")
    aluno = relationship("Aluno")
    arquivos = relationship("AtividadeEntregaArquivo", back_populates="entrega", cascade="all, delete-orphan")


class AtividadeEntregaArquivo(Base):
    __tablename__ = "atividade_entrega_arquivos"
    id = Column(Integer, primary_key=True, index=True)
    entrega_id = Column(Integer, ForeignKey("atividade_entregas.id"), nullable=False, index=True)
    nome_original = Column(String(255), nullable=False)
    caminho_armazenado = Column(String(500), nullable=False)
    mime_type = Column(String(100), nullable=False)
    tamanho_bytes = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    entrega = relationship("AtividadeEntrega", back_populates="arquivos")


class Conquista(Base):
    __tablename__ = "conquistas"
    id             = Column(Integer, primary_key=True, index=True)
    aluno_id       = Column(Integer, ForeignKey("alunos.id"), nullable=False)
    tipo           = Column(String(50), nullable=False)
    titulo         = Column(String(200), nullable=False)
    descricao      = Column(Text, nullable=True)
    icone          = Column(String(10), nullable=True)
    data_conquista = Column(String(20), nullable=False)
    created_at     = Column(DateTime(timezone=True), server_default=func.now())

    aluno = relationship("Aluno")


class MuralPost(Base):
    __tablename__ = "mural_posts"
    id          = Column(Integer, primary_key=True, index=True)
    escola_id   = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    turma_id    = Column(Integer, ForeignKey("turmas.id"), nullable=True)
    autor_id    = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    titulo      = Column(String(200), nullable=False)
    conteudo    = Column(Text, nullable=False)
    tipo        = Column(String(30), default="recado")
    arquivo_url = Column(String(500), nullable=True)
    fixado      = Column(Boolean, default=False)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    updated_at  = Column(DateTime(timezone=True), onupdate=func.now())

    turma = relationship("Turma")


class SlotReuniao(Base):
    __tablename__ = "slots_reuniao"
    id           = Column(Integer, primary_key=True, index=True)
    professor_id = Column(Integer, ForeignKey("professores.id"), nullable=False)
    escola_id    = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    data         = Column(String(20), nullable=False)
    horario      = Column(String(10), nullable=False)
    disponivel   = Column(Boolean, default=True)
    created_at   = Column(DateTime(timezone=True), server_default=func.now())

    professor    = relationship("Professor")
    agendamento  = relationship("AgendamentoReuniao", back_populates="slot", uselist=False)
    # Todos os agendamentos do slot (inclui cancelados). Um slot pode ter varios
    # ao longo do tempo; use o ativo (status != cancelado) para exibir.
    agendamentos = relationship("AgendamentoReuniao", viewonly=True, order_by="AgendamentoReuniao.id")


class AgendamentoReuniao(Base):
    __tablename__ = "agendamentos_reuniao"
    __table_args__ = (
        # Unico por slot apenas entre agendamentos NAO cancelados: cancelar()
        # so marca status="cancelado" (nao apaga a linha), entao um slot
        # cancelado precisa poder ser reagendado sem colidir com o historico.
        # Sem isso, dois responsaveis clicando "agendar" no mesmo slot ao
        # mesmo tempo geravam dois agendamentos confirmados para o mesmo horario.
        Index(
            "uq_agendamentos_reuniao_slot_ativo",
            "slot_id",
            unique=True,
            sqlite_where=text("status != 'cancelado'"),
            postgresql_where=text("status != 'cancelado'"),
        ),
    )
    id              = Column(Integer, primary_key=True, index=True)
    slot_id         = Column(Integer, ForeignKey("slots_reuniao.id"), nullable=False)
    responsavel_id  = Column(Integer, ForeignKey("responsaveis.id"), nullable=False)
    aluno_id        = Column(Integer, ForeignKey("alunos.id"), nullable=True)
    motivo          = Column(Text, nullable=True)
    status          = Column(String(20), default="confirmado")
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    updated_at      = Column(DateTime(timezone=True), onupdate=func.now())

    slot        = relationship("SlotReuniao", back_populates="agendamento")
    responsavel = relationship("Responsavel")
    aluno       = relationship("Aluno")


class DiarioClasse(Base):
    __tablename__ = "diario_classe"
    id                   = Column(Integer, primary_key=True, index=True)
    escola_id            = Column(Integer, ForeignKey("escolas.id"), nullable=True, index=True)
    disciplina_id        = Column(Integer, ForeignKey("disciplinas.id"), nullable=False)
    turma_id             = Column(Integer, ForeignKey("turmas.id"), nullable=False)
    criado_por           = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    data                 = Column(String(20), nullable=False)
    conteudo_ministrado  = Column(Text, nullable=False)
    observacoes          = Column(Text, nullable=True)
    aula_numero          = Column(Integer, nullable=True)
    created_at           = Column(DateTime(timezone=True), server_default=func.now())
    updated_at           = Column(DateTime(timezone=True), onupdate=func.now())

    disciplina = relationship("Disciplina")
    turma      = relationship("Turma")


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"
    id          = Column(Integer, primary_key=True, index=True)
    usuario_id  = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    endpoint    = Column(Text, nullable=False)
    p256dh      = Column(Text, nullable=False)
    auth_key    = Column(Text, nullable=False)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario")


class Escola(Base):
    __tablename__ = "escolas"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(200), nullable=False)
    codigo = Column(String(20), unique=True, nullable=False)
    cnpj = Column(String(18), nullable=True)
    cidade = Column(String(100), nullable=True)
    estado = Column(String(2), nullable=True)
    endereco = Column(String(500), nullable=True)
    telefone = Column(String(20), nullable=True)
    email_contato = Column(String(200), nullable=True)
    logo_url = Column(String(500), nullable=True)
    plano = Column(String(50), default="basico")
    pacotes = Column(JSON, nullable=True)
    pacote_redes_sociais_links = Column(JSON, nullable=True)
    max_alunos = Column(Integer, default=500)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    usuarios = relationship("Usuario", back_populates="escola")


class EscolaPlano(Base):
    """Plano adicional contratado por uma escola, somado ao plano principal
    (Escola.plano) para compor o limite total de alunos/professores/responsaveis."""
    __tablename__ = "escola_planos"
    __table_args__ = (UniqueConstraint("escola_id", "plano_id", name="uq_escola_plano"),)

    id = Column(Integer, primary_key=True, index=True)
    escola_id = Column(Integer, ForeignKey("escolas.id"), nullable=False)
    plano_id = Column(Integer, ForeignKey("planos_sistema.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    escola = relationship("Escola")
    plano = relationship("PlanoSistema")


class PlanoSistema(Base):
    __tablename__ = "planos_sistema"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(80), unique=True, nullable=False)
    descricao = Column(Text, nullable=True)
    valor_mensal = Column(Float, default=0)
    valor_anual = Column(Float, default=0)
    limite_alunos = Column(Integer, default=0)
    limite_professores = Column(Integer, default=0)
    limite_responsaveis = Column(Integer, default=0)
    limite_armazenamento_mb = Column(Integer, default=0)
    recursos = Column(JSON, nullable=True)
    links_sociais = Column(JSON, nullable=True)
    link_personalizado = Column(JSON, nullable=True)
    posicoes_links = Column(JSON, nullable=True)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class ContractLead(Base):
    __tablename__ = "contract_leads"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(200), nullable=False)
    cargo = Column(String(120), nullable=False)
    escola = Column(String(200), nullable=False)
    email = Column(String(200), nullable=False, index=True)
    telefone = Column(String(20), nullable=False)
    tipo_escola = Column(String(100), nullable=False)
    plano_interesse = Column(String(80), nullable=False)
    quantidade_alunos = Column(Integer, nullable=True)
    mensagem = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="novo", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class RateLimitBucket(Base):
    """Contador de tentativas/lockout compartilhado entre processos.

    Substitui os dicts em memoria usados antes para rate limit e lockout
    (login, MFA, reset de senha, magic link, endpoints sensiveis). Em memoria,
    cada instancia do Render tinha seu proprio contador — bastava a requisicao
    cair em outra instancia pra burlar o limite. Aqui o contador vive no banco,
    entao vale pra todas as instancias.
    """
    __tablename__ = "rate_limit_buckets"
    key = Column(String(255), primary_key=True)
    attempts = Column(Integer, nullable=False, default=0)
    first_at = Column(DateTime, nullable=False)
