from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from typing import List, Optional
from utils.security import get_current_user, normalizar_escola_id_usuario
from models.models import Usuario
from config import settings
import httpx
import json
from pathlib import Path

router = APIRouter(tags=["ATLAS AI"])

ALLOWED_HISTORY_ROLES = {"user", "assistant"}
MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_CONTENT_CHARS = 1000
MAX_MESSAGE_CHARS = 2000

FAQ = {
    "nota": "Para ver suas notas, acesse o menu Turmas > Notas.",
    "frequencia": "Sua frequência pode ser consultada no menu Frequência.",
    "horario": "O horário das aulas está disponível no menu Turmas.",
    "calendario": "O calendário escolar está no menu Calendário.",
    "biblioteca": "O acervo da biblioteca está disponível no menu Biblioteca.",
    "wifi": "Para conectar ao Wi-Fi da escola, acesse Menu > Rede Wi-Fi.",
    "rematricula": "A rematrícula deve ser feita na secretaria ou pelo portal SEED.",
    "falta": "Faltas podem ser justificadas enviando documentação à coordenação pelo menu Frequência.",
    "boletim": "Seu boletim completo está disponível em Turmas > Notas > Baixar Boletim.",
    "contato": "Os contatos da escola estão disponíveis em Ajuda > Contatos.",
}


class HistoryMessage(BaseModel):
    role: str
    content: str


class MessageRequest(BaseModel):
    mensagem: str
    historico: Optional[List[HistoryMessage]] = None

    @field_validator("historico", mode="before")
    @classmethod
    def sanitize_history_payload(cls, value):
        if not isinstance(value, list):
            return []
        safe_items = []
        for item in value[-MAX_HISTORY_MESSAGES:]:
            if not isinstance(item, dict):
                continue
            role = item.get("role")
            content = item.get("content")
            if not isinstance(role, str) or not isinstance(content, str):
                continue
            role = role.strip().lower()
            if role not in ALLOWED_HISTORY_ROLES:
                continue
            content = content.strip()
            if not content:
                continue
            safe_items.append({"role": role, "content": _limit_text(content, MAX_HISTORY_CONTENT_CHARS)})
        return safe_items


def _limit_text(value: str, max_chars: int) -> str:
    return value[:max_chars]


def _safe_history_items(historico: Optional[List[HistoryMessage]]) -> list[dict]:
    safe_items = []
    for item in (historico or [])[-MAX_HISTORY_MESSAGES:]:
        role = (item.role or "").strip().lower()
        content = item.content
        if role not in ALLOWED_HISTORY_ROLES or not isinstance(content, str):
            continue
        content = _limit_text(content.strip(), MAX_HISTORY_CONTENT_CHARS)
        if not content:
            continue
        safe_items.append({"role": role, "content": content})
    return safe_items


@router.post("/chat")
async def atlas_ai_chat(
    body: MessageRequest,
    current_user: Usuario = Depends(get_current_user),
):
    cfg_path = Path(__file__).resolve().parents[1] / "atlas_ai_config.json"
    escola_id = normalizar_escola_id_usuario(current_user)
    if cfg_path.exists() and escola_id is not None:
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            escola_cfg = cfg.get("escolas", {}).get(str(escola_id))
            if escola_cfg and escola_cfg.get("bloqueado"):
                raise HTTPException(403, "Atlas AI bloqueada para esta escola pelo Administrador.")
        except HTTPException:
            raise
        except Exception:
            pass

    user_message = _limit_text((body.mensagem or "").strip(), MAX_MESSAGE_CHARS)
    msg_lower = user_message.lower()

    # Local FAQ matching
    for keyword, resposta in FAQ.items():
        if keyword in msg_lower:
            return {"resposta": resposta, "fonte": "faq"}

    # OpenAI fallback if key configured
    if settings.OPENAI_API_KEY:
        try:
            messages = [
                {"role": "system", "content": (
                    "Você é o ATLAS AI, assistente do sistema escolar ATLAS. "
                    "Responda em português, de forma educada e objetiva. "
                    "Ajude com dúvidas sobre notas, frequência, calendário escolar, "
                    "matérias como matemática, português, ciências, história e geografia."
                )},
            ]
            messages.extend(_safe_history_items(body.historico))
            messages.append({"role": "user", "content": user_message})

            async with httpx.AsyncClient() as client:
                r = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    json={"model": "gpt-3.5-turbo", "messages": messages, "max_tokens": 500},
                    timeout=15.0,
                )
                data = r.json()
                resposta = data["choices"][0]["message"]["content"]
                return {"resposta": resposta, "fonte": "openai"}
        except Exception:
            pass

    return {
        "resposta": (
            "Olá! Sou o ATLAS AI. Posso ajudá-lo com informações sobre notas, frequência, "
            "horários, calendário escolar e dúvidas pedagógicas. "
            "Como posso ajudar você hoje?"
        ),
        "fonte": "local",
    }
