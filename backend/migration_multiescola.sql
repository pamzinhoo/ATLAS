-- ============================================================
-- ATLAS — Migração Multi-Escola
-- Adiciona escola_id nas tabelas raiz e cria índices
-- Compatible com MySQL e PostgreSQL
-- ============================================================

-- 1. Criar escola padrão se não existir (para dados legados)
INSERT INTO escolas (nome, codigo, plano, ativo, created_at, updated_at)
SELECT 'Escola Padrão', 'ESCOLA001', 'basico', true, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM escolas WHERE codigo = 'ESCOLA001');

-- 2. Adicionar escola_id nas tabelas (IF NOT EXISTS não existe em todos os dialetos)
--    Execute apenas as que ainda não possuem a coluna.

ALTER TABLE turmas          ADD COLUMN escola_id INTEGER REFERENCES escolas(id);
ALTER TABLE comunicados     ADD COLUMN escola_id INTEGER REFERENCES escolas(id);
ALTER TABLE eventos         ADD COLUMN escola_id INTEGER REFERENCES escolas(id);
ALTER TABLE biblioteca_livros ADD COLUMN escola_id INTEGER REFERENCES escolas(id);
ALTER TABLE laboratorios    ADD COLUMN escola_id INTEGER REFERENCES escolas(id);
ALTER TABLE cronograma_aulas ADD COLUMN escola_id INTEGER REFERENCES escolas(id);
ALTER TABLE auditoria       ADD COLUMN escola_id INTEGER REFERENCES escolas(id);

-- 3. Preencher escola_id nos registros antigos com a escola padrão
UPDATE turmas           SET escola_id = (SELECT id FROM escolas WHERE codigo = 'ESCOLA001') WHERE escola_id IS NULL;
UPDATE comunicados      SET escola_id = (SELECT id FROM escolas WHERE codigo = 'ESCOLA001') WHERE escola_id IS NULL;
UPDATE eventos          SET escola_id = (SELECT id FROM escolas WHERE codigo = 'ESCOLA001') WHERE escola_id IS NULL;
UPDATE biblioteca_livros SET escola_id = (SELECT id FROM escolas WHERE codigo = 'ESCOLA001') WHERE escola_id IS NULL;
UPDATE laboratorios     SET escola_id = (SELECT id FROM escolas WHERE codigo = 'ESCOLA001') WHERE escola_id IS NULL;
UPDATE cronograma_aulas SET escola_id = (SELECT id FROM escolas WHERE codigo = 'ESCOLA001') WHERE escola_id IS NULL;
UPDATE auditoria        SET escola_id = (SELECT id FROM escolas WHERE codigo = 'ESCOLA001') WHERE escola_id IS NULL;
UPDATE usuarios         SET escola_id = (SELECT id FROM escolas WHERE codigo = 'ESCOLA001') WHERE escola_id IS NULL AND perfil != 'admin';

-- 4. Criar índices para performance
CREATE INDEX IF NOT EXISTS idx_turmas_escola_id          ON turmas(escola_id);
CREATE INDEX IF NOT EXISTS idx_comunicados_escola_id     ON comunicados(escola_id);
CREATE INDEX IF NOT EXISTS idx_eventos_escola_id         ON eventos(escola_id);
CREATE INDEX IF NOT EXISTS idx_biblioteca_escola_id      ON biblioteca_livros(escola_id);
CREATE INDEX IF NOT EXISTS idx_laboratorios_escola_id    ON laboratorios(escola_id);
CREATE INDEX IF NOT EXISTS idx_cronograma_escola_id      ON cronograma_aulas(escola_id);
CREATE INDEX IF NOT EXISTS idx_auditoria_escola_id       ON auditoria(escola_id);
CREATE INDEX IF NOT EXISTS idx_usuarios_escola_id        ON usuarios(escola_id);

-- 5. Unicidade por escola (matrícula única dentro da escola, não global)
-- MySQL:
--   ALTER TABLE alunos DROP INDEX matricula;
--   ALTER TABLE alunos ADD UNIQUE KEY uq_aluno_matricula_escola (escola_id_via_usuario, matricula);
--
-- Nota: a unicidade de matrícula por escola é gerenciada pela aplicação via join com usuarios.escola_id.

-- ============================================================
-- FIM DA MIGRAÇÃO
-- ============================================================
