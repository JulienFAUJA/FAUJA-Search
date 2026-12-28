# SPDX-License-Identifier: MPL-2.0
"""Localized constants for a named, finite set of built-in field choices.

The spelling tables apply inside their declared fields only. File names, free
text, Python parameters and third-party module data never pass through them.
"""
from __future__ import annotations

from dataclasses import replace
from functools import lru_cache


_CODES = ("FR", "EN", "ES", "JA", "NL", "SV")
_ROWS = """
NORMAL NORMAL NORMAL NORMAL 通常 NORMAAL NORMAL
STORE STOCKER STORE GUARDAR 保存 OPSLAAN SPARA
RETURN_STORE RETOURNER_ET_STOCKER RETURN_STORE DEVOLVER_Y_GUARDAR 返して保存 TERUGGEVEN_EN_OPSLAAN RETURNERA_OCH_SPARA
CONSOLE_ACTIF CONSOLE_ACTIF ACTIVE_CONSOLE CONSOLA_ACTIVA アクティブコンソール ACTIEVE_CONSOLE AKTIV_KONSOL
DEBUG_IDE DEBUG_IDE DEBUG_IDE DEPURAR_IDE IDEデバッグ IDE_FOUTOPSPORING IDE_FELSÖKNING
LOGICIELS LOGICIELS APPLICATIONS APLICACIONES アプリ TOEPASSINGEN PROGRAM
ZONES ZONES ZONES ZONAS 領域 ZONES ZONER
COMMANDES COMMANDES COMMANDS COMANDOS コマンド OPDRACHTEN KOMMANDON
ACTIONS ACTIONS ACTIONS ACCIONES 操作一覧 ACTIES ÅTGÄRDER
LOGS LOGS LOGS REGISTROS ログ LOGBOEKEN LOGGAR
SUIVI SUIVI FOLLOW_UP SEGUIMIENTO 追加質問 VERVOLG UPPFÖLJNING
VISAGE VISAGE FACE ROSTRO 顔 GEZICHT ANSIKTE
OUI OUI YES SÍ はい JA JA
NON NON NO NO いいえ NEE NEJ
VRAI VRAI TRUE VERDADERO 真 WAAR SANT
FAUX FAUX FALSE FALSO 偽 ONWAAR FALSKT
FONCTION FONCTION FUNCTION FUNCIÓN 関数 FUNCTIE FUNKTION
CLASSE CLASSE CLASS CLASE クラス KLASSE KLASS
MODULE MODULE MODULE MÓDULO モジュール MODULE MODUL
ALIAS ALIAS ALIAS ALIAS 別名 ALIAS ALIAS
IMAGE IMAGE IMAGE IMAGEN 画像 AFBEELDING BILD
VIDEO VIDEO VIDEO VÍDEO 動画 VIDEO VIDEO
TEXT TEXTE TEXT TEXTO テキスト TEKST TEXT
LANDSCAPE PAYSAGE LANDSCAPE HORIZONTAL 横向き LIGGEND LIGGANDE
PORTRAIT PORTRAIT PORTRAIT VERTICAL 縦向き STAAND STÅENDE
LAISSER LAISSER KEEP CONSERVAR そのまま BEHOUDEN BEHÅLL
SUPPRIMER SUPPRIMER REMOVE QUITAR 削除 VERWIJDEREN TA_BORT
ENGLOBER_RESULTAT_ENTRE ENGLOBER_RESULTAT_ENTRE QUOTE_RESULT ENTRECOMILLAR_RESULTADO 結果を引用符で囲む RESULTAAT_TUSSEN_AANHALINGSTEKENS SÄTT_RESULTATET_INOM_CITATTECKEN
PHRASES_AUDIO PHRASES_AUDIO AUDIO_PHRASES FRASES_DE_AUDIO 音声フレーズ AUDIOZINNEN LJUDFRASER
VOIX VOIX VOICE VOZ 声 STEM RÖST
JOUER JOUER PLAY REPRODUCIR 再生 AFSPELEN SPELA_UPP
PREPARER PREPARER PREPARE PREPARAR 準備 VOORBEREIDEN FÖRBERED
BANQUE BANQUE BANK BANCO バンク BANK BANK
TOUS TOUS ALL TODOS すべて ALLE ALLA
CONNECTES CONNECTES CONNECTED CONECTADOS 接続中 VERBONDEN ANSLUTNA
DECONNECTES DECONNECTES DISCONNECTED DESCONECTADOS 未接続 NIET_VERBONDEN FRÅNKOPPLADE
ACTIVES ACTIVES ACTIVE ACTIVAS 有効 ACTIEF AKTIVA
RESUME RESUME SUMMARY RESUMEN 概要 SAMENVATTING SAMMANFATTNING
PROTOCOLES PROTOCOLES PROTOCOLS PROTOCOLOS プロトコル PROTOCOLLEN PROTOKOLL
CONVERSATIONS CONVERSATIONS CONVERSATIONS CONVERSACIONES 通信セッション GESPREKKEN KONVERSATIONER
RETRANSMISSIONS RETRANSMISSIONS RETRANSMISSIONS RETRANSMISIONES 再送 HERTRANSMISSIES ÅTERSÄNDNINGAR
PAQUETS PAQUETS PACKETS PAQUETES パケット PAKKETTEN PAKET
WIDGETS WIDGETS WIDGETS WIDGETS ウィジェット WIDGETS WIDGETAR
INDEX INDEX INDEX ÍNDICE インデックス INDEX INDEX
AUTO AUTO AUTO AUTO 自動 AUTO AUTO
CONSOLE CONSOLE CONSOLE CONSOLA コンソール CONSOLE KONSOL
LIVE DIRECT LIVE EN_VIVO ライブ LIVE DIREKT
micro MICRO MICROPHONE MICRÓFONO マイク MICROFOON MIKROFON
string CHAÎNE STRING CADENA 文字列 TEKENREEKS STRÄNG
"""


def _labels():
    result = {}
    for row in _ROWS.strip().splitlines():
        key, *names = row.split()
        result[key] = dict(zip(_CODES, names, strict=True))
    return result


_LABELS = _labels()

# Original alternatives do not represent additional choices.
_EQUIVALENT = {
    "STOCKER": "STORE", "RETOURNER_ET_STOCKER": "RETURN_STORE",
    "FUNCTION": "FONCTION", "CLASS": "CLASSE",
    "HORIZONTAL": "LANDSCAPE", "VERTICAL": "PORTRAIT",
    "TRUE": "VRAI", "FALSE": "FAUX", "YES": "OUI", "NO": "NON",
}


@lru_cache(maxsize=128)
def _values(choices):
    """Build the input and output vocabulary once for each finite choice set."""
    source = {}
    aliases = {}
    for word in choices:
        concept = _EQUIVALENT.get(word, word)
        if concept not in _LABELS:
            continue
        source.setdefault(concept, word)
        for label in (word, *_LABELS[concept].values()):
            if aliases.setdefault(label.upper(), concept) != concept:
                raise ValueError(f"{label} identifies two choices in {choices}")
    return source, aliases


def interval_word(language):
    return _LABELS["NORMAL"][language]


def normal_interval(value):
    return isinstance(value, str) and value.upper() in _LABELS["NORMAL"].values()


def translate_choice(field, value, language):
    if (not field or not field.choices or not field.translated_names
            or type(value) is not str or field.value_type == "NUDENET_CLASS"):
        return None
    source, aliases = _values(field.choices)
    concept = aliases.get(value.upper())
    if not concept:
        return None
    return source[concept], _LABELS[concept][language]


def translated_options(field, language):
    """Return one label per concept, keeping technical constants intact."""
    if field.value_type == "NUDENET_CLASS":
        from .nudenet_classes import localized_class
        return tuple(localized_class(name, language) for name in field.choices)
    return tuple(dict.fromkeys(
        translated[1] if (translated := translate_choice(field, value, language)) else value
        for value in field.choices
    ))


def canonical_choice(field, value):
    if isinstance(value, str) and value in field.choices:
        return value
    translated = translate_choice(field, value, "FR")
    return translated[0] if translated else value


def resolve_choices(catalog, verb, item):
    """Bind the values of a parsed instruction, keeping its source available to the editor."""
    if verb.origin != "builtin":
        return item

    def resolve(fields, parent):
        result = None
        for index, attribute in enumerate(fields):
            if not attribute.children and (not isinstance(attribute.value, str) or attribute.quoted):
                continue
            definition = catalog.resolve_attribute(verb, parent, attribute.name)
            if not definition:
                continue
            value = (canonical_choice(definition, attribute.value) if definition.choices and not attribute.quoted
                     else attribute.value)
            children = attribute.children
            if children and definition.children:
                children = resolve(children, (*parent, definition.canonical))
            if value != attribute.value or children is not attribute.children:
                if result is None:
                    result = list(fields)
                result[index] = replace(attribute, value=value, children=children)
        return fields if result is None else result

    attributes = resolve(item.attributes, ())
    return item if attributes is item.attributes else replace(item, attributes=attributes)
