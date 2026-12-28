# SPDX-License-Identifier: MPL-2.0
"""Compilation d'un catalogue FAUJA. Aucun accès aux faits ni aux fournisseurs."""
from dataclasses import dataclass
from functools import lru_cache
import math
import re

from .core import FaujaError


@dataclass(frozen=True)
class Node:
    name: str
    value: object
    children: tuple
    line: int
    quoted: bool = False

    @classmethod
    def from_attr(cls, a):
        if a.instructions:
            raise FaujaError(a.line, 1, "Instructions interdites dans une règle")
        if isinstance(a.value, dict):
            require(len(a.value) == 1, a, "Une propriété attendue")
            key, value = next(iter(a.value.items()))
            require(isinstance(value, (str, bool, int, float)), a, "Valeur scalaire attendue")
            literal = cls(key.upper(), str(value), (), a.line, isinstance(value, str))
            return cls(a.name, None, (literal,), a.line)
        require(a.value is None or isinstance(a.value, str), a, "Une chaîne ou un contexte attendu")
        return cls(a.name, a.value, tuple(map(cls.from_attr, a.children)), a.line, a.quoted)


@dataclass(frozen=True)
class Stage:
    expr: tuple
    hold: int = 0
    deadline: int = 0


@dataclass(frozen=True)
class Plan:
    steps: tuple
    guards: tuple = ()
    deadline: int = 0
    active: int = 0

    @property
    def temporal(self):
        return len(self.steps) > 1 or self.steps[0].hold or self.active


@dataclass(frozen=True)
class Group:
    candidates: tuple
    multiple: bool


def require(ok, node, message):
    if not ok:
        raise FaujaError(node.line, 1, message)


def scalar(raw, quoted=False):
    if quoted or not isinstance(raw, str):
        return raw
    constants = {"VRAI": True, "TRUE": True, "FAUX": False, "FALSE": False,
                 "INDETERMINE": None, "NULL": None}
    if raw.upper() in constants:
        return constants[raw.upper()]
    if re.fullmatch(r"[+-]?\d+(\.\d+)?", raw):
        number = float(raw) if "." in raw else int(raw)
        if isinstance(number, float) and not math.isfinite(number):
            raise ValueError("Nombre non fini")
        return number
    return raw


def unique(nodes, allowed, repeated=()):
    result = {}
    for a in nodes:
        require(a.name in allowed, a, f".{a.name} incompatible")
        require(a.name not in result or a.name in repeated, a, f".{a.name} répété")
        result[a.name] = a
    return result


def text(a):
    require(isinstance(a.value, str) and a.value.strip() and not a.children, a,
            f".{a.name} attend une valeur simple")
    return a.value.strip().upper()


def identifier(a):
    name = text(a)
    require(name.isidentifier(), a, f"Identifiant de règle invalide : {name}")
    return name


def duration(a):
    if a is None:
        return 0
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(MS|S|MIN)", text(a))
    require(match, a, "Durée attendue en ms, s ou min")
    value = float(match[1]) * {"MS": 1, "S": 1000, "MIN": 60000}[match[2]]
    require(1 <= value <= 2**53, a, "Durée hors limites")
    return round(value)


COMPARISONS = {"EGAL", "DIFFERENT", "INFERIEUR", "SUPERIEUR", "INFERIEUR_OU_EGAL", "SUPERIEUR_OU_EGAL"}


def predicate(a):
    if a.value is not None:
        return ("ref", identifier(a))
    require(len(a.children) == 1, a, "Une condition ou une référence attendue")
    field = a.children[0]
    if field.name == "REGLE":
        return ("ref", identifier(field))
    value, op = field, "EGAL"
    if field.children:
        require(len(field.children) == 1 and field.value is None, field, "Un comparateur attendu")
        value = field.children[0]
        op = value.name
        require(op in COMPARISONS and not value.children, value, f"Comparateur inconnu : {op}")
    require(value.value is not None, value, f"Valeur manquante pour .{value.name}")
    from .value_expressions import compile_value, is_expression, scalar_kind

    if is_expression(value.value, value.quoted):
        try:
            kind = scalar_kind(value.value)
            require(op in {"EGAL", "DIFFERENT"} or kind == "NUMBER", value, "Comparaison numérique attendue")
            return ("test", field.name, op, compile_value(value.value, kind, ordered=op == "EGAL"))
        except ValueError as error:
            raise FaujaError(value.line, 1, str(error)) from error
    literal = scalar(value.value, value.quoted)
    require(literal is not None and not (not value.quoted and str(literal).startswith("%")), value,
            "Une règle attend une constante. Fournir les variables lors de la déduction.")
    if op not in {"EGAL", "DIFFERENT"}:
        require(type(literal) in (float, int), value, "Comparaison numérique attendue")
    return ("test", field.name, op, literal)


def expression(nodes):
    require(nodes[0].name in {"SI", "REGLE"}, nodes[0],
            "Condition .SI attendue")
    terms = [predicate(nodes[0])]
    for a in nodes[1:]:
        require(a.name in {"ET", "OU", "ET_NON"}, a, ".ET, .ET_NON ou .OU attendu")
        part = predicate(a)
        terms.append(("not", part) if a.name == "ET_NON" else part)
    if len(terms) == 1:
        return terms[0]
    mode = "or" if nodes[1].name == "OU" else "and"
    require(all((a.name == "OU") == (mode == "or") for a in nodes[1:]), nodes[0],
            "Séparer ET et OU dans des sous-règles explicites")
    return (mode, *terms)


def stage(node):
    if not any(a.name in {"REGLE", "PENDANT", "DANS"} for a in node.children):
        return Stage(predicate(node))
    times = unique([a for a in node.children if a.name in {"PENDANT", "DANS"}], {"PENDANT", "DANS"})
    tests = [a for a in node.children if a.name not in times]
    require(tests and tests[0].name == "REGLE", node, ".REGLE attendue dans cette étape")
    return Stage(expression(tests), duration(times.get("PENDANT")), duration(times.get("DANS")))


@lru_cache(maxsize=512)
def compile_rule(nodes):
    args = unique(nodes, {"SI", "ET", "ET_NON", "OU", "CONTINU", "PUIS", "PENDANT", "DANS", "ACTIF"},
                  {"ET", "ET_NON", "OU", "CONTINU", "PUIS"})
    require("SI" in args, nodes[0], ".SI obligatoire")
    tests = [a for a in nodes if a.name in {"SI", "ET", "ET_NON", "OU"}]
    guards = tuple(predicate(a) for a in nodes if a.name == "CONTINU")
    steps = [stage(a) for a in nodes if a.name == "PUIS"]
    if steps:
        require(nodes.index(args["SI"]) < next(i for i, a in enumerate(nodes) if a.name == "PUIS"),
                args["SI"], ".SI doit précéder .PUIS")
    hold = duration(args.get("PENDANT"))
    if steps:
        require(len(tests) == 1 and not hold, args["SI"], "Placer la durée ou le groupe dans l'étape")
        steps.insert(0, stage(args["SI"]))
    else:
        require("DANS" not in args, args["SI"], ".DANS exige une séquence")
        steps.append(Stage(expression(tests), hold))
    return Plan(tuple(steps), guards, duration(args.get("DANS")), duration(args.get("ACTIF")))


def compile_group(nodes):
    fields = unique(nodes, {"TYPE", "CANDIDAT", "DEFAUT"}, {"CANDIDAT"})
    require("TYPE" in fields and "CANDIDAT" in fields, nodes[0], "Décision sans type ou candidat")
    mode = text(fields["TYPE"])
    require(mode in {"EXCLUSIVE", "MULTIPLE"}, fields["TYPE"], "Type de décision inconnu")
    if "DEFAUT" in fields:
        require(text(fields["DEFAUT"]) == "INDETERMINE", fields["DEFAUT"], "Défaut INDETERMINE attendu")
    names = tuple(identifier(a) for a in nodes if a.name == "CANDIDAT")
    require(len(set(names)) == len(names), nodes[0], "Candidat répété")
    return Group(names, mode == "MULTIPLE")


COUNTERS = (".NOMBRE_VALIDEES", ".NOMBRE_INDETERMINEES", ".CONTRADICTION")


def dependencies(expr):
    if expr[0] == "ref":
        yield expr[1]
    elif expr[0] == "test":
        if expr[1].endswith(COUNTERS):
            yield expr[1].partition(".")[0]
    else:
        for term in expr[1:]:
            yield from dependencies(term)


def plan_deps(plan):
    if isinstance(plan, Group):
        return plan.candidates
    return tuple(dep for expr in (*plan.guards, *(s.expr for s in plan.steps)) for dep in dependencies(expr))


@lru_cache(maxsize=32)
def compile_graph(definitions, declared=()):
    """Sort references, reject cycles, share identical predicates, inline single-use pure rules."""
    plans, lines, users = {}, {}, {}
    ranks = {}
    for name, kind, nodes, lifetime in definitions:
        lines[name] = nodes[0].line
        plans[name] = compile_group(nodes) if kind == "DECISION" else compile_rule(nodes)
        ranks[name] = {"SCRIPT": 0, "SESSION": 1}.get(lifetime, 2)
    # Expired or invisible prerequisites also hide their saved consumers.
    # A new definition, on the other hand, must always resolve completely.
    while True:
        hidden = {n for n, p in plans.items() if n not in declared and any(
            d not in plans or ranks[d] < ranks[n] for d in plan_deps(p))}
        if not hidden:
            break
        for n in hidden:
            del plans[n]
    order, visiting, finished = [], [], set()

    def visit(name):
        if name in finished:
            return
        if name in visiting or len(visiting) >= 96:
            raise FaujaError(lines[name], 1, "Cycle ou profondeur excessive : " + " → ".join(visiting + [name]))
        visiting.append(name)
        plan = plans[name]
        if isinstance(plan, Group):
            boolean, counters = set(plan.candidates), set()
        else:
            parts = (*plan.guards, *(s.expr for s in plan.steps))
            boolean = {ref for part in parts for ref in references(part)}
            counters = {field.partition(".")[0] for part in parts for field in fact_names(part)
                        if field.endswith(COUNTERS)}
        for dep in plan_deps(plan):
            if dep not in plans:
                raise FaujaError(lines[name], 1, f"Règle inconnue : {dep} dans {name}")
            if ranks[dep] < ranks[name]:
                raise FaujaError(lines[name], 1, f"{name} survivrait à sa dépendance {dep}")
            if dep in counters and not isinstance(plans[dep], Group):
                raise FaujaError(lines[name], 1, f"Compteur sans groupe de décision : {dep}")
            if dep in boolean and isinstance(plans[dep], Group):
                raise FaujaError(lines[name], 1, f"Condition booléenne attendue, décision reçue : {dep}")
            users[dep] = users.get(dep, 0) + 1
            visit(dep)
        visiting.pop()
        order.append(name)
        finished.add(name)

    for name in plans:
        visit(name)
    optimized, shared = {}, {}

    def fold(expr):
        op = expr[0]
        if op == "ref" and users.get(expr[1]) == 1:
            child = optimized[expr[1]]
            if isinstance(child, Plan) and not child.temporal and not child.guards:
                return child.steps[0].expr
        if op not in {"ref", "test"}:
            expr = (op, *(fold(part) for part in expr[1:]))
        # In Python 1 == True. Use the literal type in the interning key.
        if op == "test":
            return shared.setdefault((expr, type(expr[-1])), expr)
        return expr

    for name in order:
        plan = plans[name]
        if isinstance(plan, Plan):
            plan = Plan(tuple(Stage(fold(s.expr), s.hold, s.deadline) for s in plan.steps),
                        tuple(map(fold, plan.guards)), plan.deadline, plan.active)
        optimized[name] = plan
    fields = {}
    for name in order:
        plan = plans[name]
        if isinstance(plan, Group) or plan.temporal:
            continue
        expressions = (*plan.guards, plan.steps[0].expr)
        deps = {d for e in expressions for d in dependencies(e)}
        if deps <= fields.keys():
            used = {k for e in expressions for k in fact_names(e)}
            for d in deps:
                used.update(fields[d])
            fields[name] = tuple(sorted(used))
    return plans, optimized, fields


def fact_names(expr):
    if expr[0] == "test":
        yield expr[1]
    elif expr[0] != "ref":
        for child in expr[1:]:
            yield from fact_names(child)


def references(expr):
    if expr[0] == "ref":
        yield expr[1]
    elif expr[0] != "test":
        for child in expr[1:]:
            yield from references(child)
