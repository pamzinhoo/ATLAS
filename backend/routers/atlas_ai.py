from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from utils.security import get_current_user
from models.models import Usuario
from config import settings
import httpx
import json
from pathlib import Path

router = APIRouter(tags=["ATLAS AI"])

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


class MessageRequest(BaseModel):
    mensagem: str
    historico: Optional[List[dict]] = []


@router.post("/chat")
async def atlas_ai_chat(
    body: MessageRequest,
    current_user: Usuario = Depends(get_current_user),
):
    cfg_path = Path(__file__).resolve().parents[1] / "atlas_ai_config.json"
    if cfg_path.exists() and current_user.escola_id is not None:
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            escola_cfg = cfg.get("escolas", {}).get(str(current_user.escola_id))
            if escola_cfg and escola_cfg.get("bloqueado"):
                raise HTTPException(403, "Atlas AI bloqueada para esta escola pelo Administrador.")
        except HTTPException:
            raise
        except Exception:
            pass

    msg_lower = body.mensagem.lower()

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
            for h in (body.historico or [])[-6:]:
                messages.append(h)
            messages.append({"role": "user", "content": body.mensagem})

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
