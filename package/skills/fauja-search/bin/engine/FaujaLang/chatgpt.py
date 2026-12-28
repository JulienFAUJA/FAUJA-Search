# SPDX-License-Identifier: MPL-2.0
"""Requête texte explicite à l’API OpenAI Responses."""

from contextlib import closing
import json
import os
from threading import Lock


_DEFAULT_MODEL = "gpt-5.4-mini"
_MAX_RESPONSE_BYTES = 512 * 1024
_MAX_QUESTION_LENGTH = 24_000
_MAX_HISTORY_LENGTH = 48_000
_MAX_HISTORY_TURNS = 4
_MAX_HISTORY_ANSWER_LENGTH = 12_000


class ChatGPTConversation:
    """Recent successful exchanges for one local FAUJA session."""

    def __init__(self):
        self._lock = Lock()
        self._turns: list[tuple[str, str]] = []

    def ask(self, text: str, *, follow_up: bool, check_cancelled, on_text=None) -> str:
        _check_question(text)
        with self._lock:
            check_cancelled()
            turns = self._turns if follow_up else []
            payload = text
            if follow_up:
                if not turns:
                    raise ValueError("CHATGPT MODE SUIVI exige une première réponse dans cette session.")
                payload = []
                for question, answer in turns:
                    payload.extend(({"role": "user", "content": question},
                                    {"role": "assistant", "content": answer}))
                payload.append({"role": "user", "content": text})
            answer = _request_chatgpt(payload, check_cancelled=check_cancelled, on_text=on_text)
            check_cancelled()
            recent = [*turns, (text, answer[:_MAX_HISTORY_ANSWER_LENGTH])][-_MAX_HISTORY_TURNS:]
            while sum(len(question) + len(reply) for question, reply in recent) > _MAX_HISTORY_LENGTH:
                recent.pop(0)
            self._turns = recent
            return answer


def _check_question(text):
    if not text.strip():
        raise ValueError("CHATGPT exige une question ou un texte.")
    if len(text) > _MAX_QUESTION_LENGTH:
        raise ValueError("Le texte transmis à ChatGPT dépasse 24 000 caractères.")


def ask_chatgpt(text, *, check_cancelled):
    _check_question(text)
    return _request_chatgpt(text, check_cancelled=check_cancelled)


def _read_stream(response, check_cancelled, on_text):
    remaining = 4 * _MAX_RESPONSE_BYTES
    data = []
    parts = []
    while True:
        check_cancelled()
        line = response.readline(remaining + 1)
        check_cancelled()
        if not line:
            raise ValueError("ChatGPT n’a pas terminé la réponse.")
        remaining -= len(line)
        if remaining < 0:
            raise ValueError("La réponse ChatGPT dépasse la taille maximale.")
        line = line.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            data.append(line[5:].removeprefix(b" "))
        elif not line and data:
            event = json.loads(b"\n".join(data))
            data.clear()
            kind = event["type"]
            if kind == "response.output_text.delta":
                parts.append(event["delta"])
                on_text("".join(parts))
            elif kind == "response.completed":
                return event["response"]
            elif kind in {"response.failed", "response.incomplete", "error"}:
                raise ValueError("ChatGPT n’a pas terminé la réponse.")


def _request_chatgpt(payload, *, check_cancelled, on_text=None):
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("Configurez OPENAI_API_KEY dans l’environnement de lancement FAUJA.")
    if any(not 33 <= ord(character) <= 126 for character in api_key):
        raise ValueError("La variable OPENAI_API_KEY contient des caractères invalides.")
    model = os.environ.get("FAUJA_OPENAI_MODEL", "").strip() or _DEFAULT_MODEL
    request = {
        "model": model,
        "input": payload,
        "max_output_tokens": 1024,
        "store": False,
    }
    if on_text is not None:
        request["stream"] = True
    body = json.dumps(request, ensure_ascii=False).encode("utf-8")
    check_cancelled()
    from http.client import HTTPException, HTTPSConnection

    try:
        with closing(HTTPSConnection("api.openai.com", timeout=30)) as connection:
            connection.request("POST", "/v1/responses", body, {
                "Authorization": "Bearer " + api_key,
                "Content-Type": "application/json",
            })
            response = connection.getresponse()
            check_cancelled()
            if response.status != 200:
                details = {
                    401: "Clé API OpenAI refusée.",
                    403: "Accès OpenAI ou modèle non autorisé.",
                    429: "Quota ou limite de requêtes OpenAI atteint.",
                }
                raise ValueError(details.get(response.status, f"Erreur OpenAI (HTTP {response.status})."))
            if on_text is not None:
                result = _read_stream(response, check_cancelled, on_text)
            else:
                raw = response.read(_MAX_RESPONSE_BYTES + 1)
                if len(raw) > _MAX_RESPONSE_BYTES:
                    raise ValueError("La réponse ChatGPT dépasse la taille maximale.")
                result = json.loads(raw)
    except (KeyError, TypeError, AttributeError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Réponse ChatGPT illisible.") from error
    except (OSError, HTTPException) as error:
        raise ValueError("Connexion à OpenAI interrompue ou délai dépassé.") from error
    check_cancelled()
    try:
        if result["status"] != "completed":
            raise ValueError("ChatGPT n’a pas terminé la réponse.")
        parts = [part["text"] for item in result["output"] if item.get("type") == "message"
                 for part in item["content"] if part.get("type") == "output_text"]
        answer = "\n".join(parts)
    except (KeyError, TypeError, AttributeError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Réponse ChatGPT illisible.") from error
    if not answer.strip():
        raise ValueError("ChatGPT n’a renvoyé aucun texte.")
    return answer
