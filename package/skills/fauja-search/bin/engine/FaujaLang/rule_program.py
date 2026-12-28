# SPDX-License-Identifier: MPL-2.0
"""Adaptateur entre instructions FAUJA et plans de règles partagés par Modux."""
from dataclasses import replace
from pathlib import Path
import sqlite3
from time import perf_counter_ns

from .core import RULE_DECLARATIONS, RULE_QUERIES, ExecutionCancelled, FaujaError
from .rule_compiler import (Node, Group, compile_graph, identifier, require, text, unique, scalar, duration)
from .rule_store import Registry, RuleSession
from .rule_evaluation import Evaluation
from .rule_sources import add_facts, add_mapping, observations
from .rule_pose import PoseFacts

FIELDS = {
    "QUAND": {"ALORS", "DECLENCHEMENT"},
    "CONNAISSANCES": {"SOURCE"},
    "ASSOCIATION": {"SOURCE", "CRITERE", "SI_AMBIGUITE"},
    "ARBITRAGE": {"MOTEUR", "FOURNISSEUR", "MODE", "QUESTION", "TRANSMETTRE", "RESULTAT", "DEFAUT"},
    "MOTEUR_REGLES": {"EVALUATION", "COMPILATION", "CACHE", "OPTIMISATION", "TRAITEMENT", "PERFORMANCES",
                      "RACCOURCIS", "MUTUALISATION", "DECISION_MAKER"},
}


def engine_settings(fields):
    """Only expose the supported execution policy, rejecting unimplemented alternatives."""
    fixed = {"COMPILATION": "AUTOMATIQUE", "EVALUATION": "ON_DEMAND", "OPTIMISATION": "AUTOMATIQUE",
             "MUTUALISATION": "VRAI", "RACCOURCIS": "AUTOMATIQUE", "CACHE": "VRAI"}
    for key, expected in fixed.items():
        if key in fields:
            require(text(fields[key]) == expected, fields[key], f".{key} attend {expected}")
    for key, options in (
        ("TRAITEMENT", {"PAR_PERSONNE": "VRAI", "PAR_OBSERVATION": "VRAI"}),
        ("DECISION_MAKER", {"ACTIVATION": "SI_AMBIGUITE", "ASYNCHRONE": "VRAI", "BLOQUER_VIDEO": "FAUX",
                            "SI_INDISPONIBLE": "INDETERMINE", "SI_RESULTAT_PERIME": "IGNORER"}),
    ):
        if key in fields:
            require(fields[key].children, fields[key], f".{key} attend un bloc")
            for k, a in unique(fields[key].children, options).items():
                require(text(a) == options[k], a, f".{k} attend {options[k]}")
    if "PERFORMANCES" not in fields:
        return None
    settings = unique(fields["PERFORMANCES"].children, {"MESURER", "BUDGET_REGLES"})
    budget = duration(settings.get("BUDGET_REGLES"))
    if "MESURER" in settings:
        flag = text(settings["MESURER"])
        require(flag in {"VRAI", "FAUX"}, settings["MESURER"], "Booléen attendu")
        if flag == "VRAI":
            return budget
    return None


def split(item, attributes):
    names = [a for a in attributes if a.name in {"NOM", "NAME"}]
    require(len(names) == 1, item, f"{item.verb} attend un nom unique")
    return identifier(names[0]), [a for a in attributes if a not in names]


def query_return(item, catalog):
    from .return_values import return_options
    verb = catalog.resolve_verb(item.verb)
    fields = [a for a in item.attributes if
              (field := catalog.resolve_attribute(verb, (), a.name)) is not None and field.canonical == "RETURN"]
    require(len(fields) <= 1, item, "Bloc de retour répété")
    returned = fields[0] if fields else None
    return returned, *return_options(returned, catalog, verb, item.line)


def time_ms(value, line):
    if value is None:
        return None
    if isinstance(value, str) and value.isdecimal():
        value = int(value)
    if type(value) is not int or value < 0:
        raise FaujaError(line, 1, ".TEMPS attend des millisecondes entières positives ou nulles")
    return value


class RuleProgram:
    def __init__(self, instructions, variables=None, cancel=None, origin=None, *, session=None):
        self.cancel, self.origin = cancel, origin
        if variables is not None and variables.rule_session is None:
            variables.rule_session = RuleSession()
        self.session = variables.rule_session if variables is not None else (session or RuleSession())
        self.triggers, self.arbiters = {}, {}
        self.associations = []
        self.events = []
        self.budget = None
        try:
            self.registry = Registry(self.session)
            self.prepare(instructions)
        except (OSError, sqlite3.Error, ValueError, TypeError) as exc:
            if isinstance(exc, FaujaError):
                raise
            raise FaujaError(1, 1, f"Catalogue de règles invalide : {exc}") from exc

    def prepare(self, instructions):
        seen = set()
        for item in instructions:
            if item.verb not in RULE_DECLARATIONS:
                continue
            name, args = split(item, item.attributes)
            kind = "REGLE" if item.verb == "RULE" else item.verb
            require((kind, name) not in seen, item, f"Définition en double : {name}")
            seen.add((kind, name))
            self.registry.declare(kind, name, tuple(map(Node.from_attr, args)), item.line)

        graph = {}
        for key, (meta, nodes) in self.registry.entries.items():
            kind, name = key.split(":", 1)
            if kind in {"REGLE", "DECISION"}:
                require(name not in graph, nodes[0], f"Nom ambigu : {name}")
                graph[name] = (name, kind, nodes, meta["LIFETIME"])
                continue
            fields = unique(nodes, FIELDS[kind], {"SOURCE", "CRITERE"})
            if kind == "ASSOCIATION":
                sources = {identifier(a) for a in nodes if a.name == "SOURCE"}
                require(len(sources) >= 2, nodes[0], "Deux sources distinctes attendues")
                for a in nodes:
                    if a.name == "CRITERE":
                        require(len(a.children) == 1 and text(a.children[0]) == "VRAI", a, "Critère positif attendu")
                        self.associations.append((sources, a.children[0].name))
                if "SI_AMBIGUITE" in fields:
                    require(text(fields["SI_AMBIGUITE"]) == "INDETERMINE", nodes[0], "INDETERMINE attendu")
            elif kind == "CONNAISSANCES":
                for a in nodes:
                    source = unique(a.children, {"LOGICIEL", "ALIAS"})
                    require(len(source) == 2, a, "Logiciel et alias attendus")
                    identifier(source["ALIAS"])
                    text(source["LOGICIEL"])
            elif kind == "QUAND":
                require("ALORS" in fields and fields["ALORS"].children, nodes[0], "Bloc .ALORS attendu")
                once = "DECLENCHEMENT" in fields
                if once:
                    require(text(fields["DECLENCHEMENT"]) == "UNE_FOIS", nodes[0], "UNE_FOIS attendu")
                actions = fields["ALORS"].children
                for action in actions:
                    text(action)
                self.triggers[name] = (once, actions)
            elif kind == "ARBITRAGE":
                require("MOTEUR" in fields and text(fields["MOTEUR"]) == "DECISION_MAKER",
                        nodes[0], ".MOTEUR DECISION_MAKER attendu")
                for k, expected in (("MODE", "SI_AMBIGUITE"), ("DEFAUT", "INDETERMINE"),
                                    ("FOURNISSEUR", "MEDIAPIPE")):
                    if k in fields:
                        require(text(fields[k]) == expected, fields[k], f"{expected} attendu")
                if "QUESTION" in fields:
                    text(fields["QUESTION"])
                if "TRANSMETTRE" in fields:
                    for a in fields["TRANSMETTRE"].children:
                        require(text(a) in {"VRAI", "FAUX"}, a, "Booléen attendu")
                self.arbiters[name] = fields
            elif kind == "MOTEUR_REGLES":
                self.budget = engine_settings(fields)
        declared = frozenset(n for k, n in seen if k in {"REGLE", "DECISION"})
        self.graphs = compile_graph(tuple(sorted(graph.values())), declared)
        for kind, name in seen:
            if kind in {"QUAND", "ARBITRAGE"}:
                nodes = self.registry.entries[kind + ":" + name][1]
                require(name in self.graphs[0] and isinstance(self.graphs[0][name], Group) == (kind == "ARBITRAGE"),
                        nodes[0], f"Cible incompatible ou absente : {name}")
        self.signature = (tuple(sorted(graph.values())), tuple(self.triggers.items()),
                          self.session.caller, self.session.lan)
        if any(v[-1] == "SCRIPT" for v in graph.values()):
            self.session = replace(self.session, history={}, memo={})
        for item in instructions:
            if item.verb in RULE_QUERIES:
                name, args = split(item, item.attributes)
                require(name in self.graphs[0], item, f"Règle inconnue ou indisponible : {name}")
                require(not any(a.instructions for a in args), item, "Instruction inattendue dans les faits")

    def commit(self):
        if self.cancel is not None and self.cancel.is_set():
            raise ExecutionCancelled("Déduction annulée")
        try:
            self.registry.commit()
        except (OSError, sqlite3.Error) as exc:
            raise FaujaError(1, 1, f"Enregistrement des règles impossible : {exc}") from exc

    def query(self, item, attributes):
        name, args = split(item, attributes)
        explain = item.verb in {"EXPLIQUER", "EXPLAIN"}
        aliases = {"TIME": "TEMPS", "TRACK": "PISTE", "REPORT": "RAPPORT", "FACTS": "FAITS"}
        args = [replace(a, name=aliases[a.name]) if a.name in aliases else a for a in args]
        reserved = {"TEMPS", "PISTE", "SESSION", "RAPPORT"}
        opts = unique([a for a in args if a.name in reserved], reserved)
        values = {k: a.value for k, a in opts.items()}
        try:
            facts = PoseFacts()
            add_facts(facts, [a for a in args if a.name not in reserved], item.line)
            if "RAPPORT" in opts:
                require(not self.session.isolated, item, "Rapport indisponible dans ce contexte")
                require(not facts and len(opts) == 1, item, "Le rapport fournit ses propres personnes et observations")
                path = Path(values["RAPPORT"])
                if self.origin and not path.is_absolute():
                    path = self.origin(item.line).parent / path
                replay = replace(self.session, history={}, memo={})
                rows = []
                for source, track, t, data, reset in observations(path, self.cancel, item.line):
                    scope = (source, track)
                    if reset:
                        replay.history.pop(scope, None)
                    result = self.evaluate(replay, name, data, scope, time_ms(t, item.line), item.line, explain)
                    rows.append({"session_id": source, "track_id": track, "timestamp_ms": t, "value": result})
                return rows
            scope = (str(values.get("SESSION", "default")), str(values.get("PISTE", "single")))
            return self.evaluate(self.session, name, facts, scope, time_ms(values.get("TEMPS"), item.line),
                                 item.line, explain)
        except (OSError, ValueError, TypeError) as exc:
            if isinstance(exc, FaujaError):
                raise
            raise FaujaError(item.line, 1, f"Déduction impossible : {exc}") from exc

    def observe(self, name, facts, *, source="default", track="single", timestamp_ms=None, explain=False):
        """Fast host path for a prepared program, with no reparsing or catalogue I/O."""
        normalized = PoseFacts()
        self.events.clear()
        add_mapping(normalized, facts, 1)
        return self.evaluate(self.session, name.upper(), normalized, (str(source), str(track)),
                             time_ms(timestamp_ms, 1), 1, explain)

    def evaluate(self, session, name, facts, scope, now, line, explain):
        started = perf_counter_ns() if explain and self.budget is not None else None
        # A supplied bundle represents one already-associated person. An explicit
        # failed/unknown association invalidates identity, never anonymous posture.
        for sources, criterion in self.associations:
            if "VISAGE" in sources and facts.get(criterion, True) is not True:
                facts.pop("VISAGE.IDENTITE", None)
            if "VISAGE" in sources and facts.get("ASSOCIATION." + criterion, True) is not True:
                facts.pop("VISAGE.IDENTITE", None)
        previous = session.history.get(scope, {})
        if (previous.get("@signature") != self.signature
                or now is not None and now < previous.get("@time", 0)):
            session.history.pop(scope, None)
        if session.memo.get("@graph") != self.signature:
            session.memo.clear()
            session.memo["@graph"] = self.signature
        ev = Evaluation(self.graphs, session, facts, scope, now, line, self.cancel, explain, self.arbiters)
        value = ev.get(name)
        if self.cancel is not None and self.cancel.is_set():
            raise ExecutionCancelled("Déduction annulée")
        ev.finish()
        if not explain and name in self.triggers and value is not None:
            once, actions = self.triggers[name]
            key = "@trigger:" + name
            if value and (not once or not session.history.get(scope, {}).get(key)):
                self.events.extend({"rule": name, "action": a.name, "value": scalar(a.value, a.quoted),
                                    "session_id": scope[0], "track_id": scope[1], "timestamp_ms": now}
                                   for a in actions)
            if once:
                if scope not in session.history and len(session.history) >= 512:
                    session.history.pop(next(iter(session.history)))
                session.history.setdefault(scope, {})[key] = value
        if scope in session.history:
            session.history[scope]["@signature"] = self.signature
        if explain:
            result = {"name": name, "value": value, "rules": ev.values, "facts": ev.read,
                      "decisions": ev.groups, "metadata": self.metadata(name)}
            if started is not None:
                result["elapsed_ms"] = (perf_counter_ns() - started) / 1e6
                if self.budget:
                    result["budget_ms"] = self.budget
            return result
        return value

    def metadata(self, name):
        kind = "DECISION" if isinstance(self.graphs[0][name], Group) else "REGLE"
        return dict(self.registry.entries[kind + ":" + name][0])
