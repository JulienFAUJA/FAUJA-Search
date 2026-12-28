# SPDX-License-Identifier: MPL-2.0
"""Évaluation à la demande sur une observation, sans boucle de fond."""
from dataclasses import dataclass
import operator

from .core import ExecutionCancelled, FaujaError
from .rule_compiler import Group
from .value_expressions import Condition

OPS = {"EGAL": operator.eq, "DIFFERENT": operator.ne, "INFERIEUR": operator.lt,
       "INFERIEUR_OU_EGAL": operator.le, "SUPERIEUR": operator.gt, "SUPERIEUR_OU_EGAL": operator.ge}


def compare(actual, op, expected):
    if actual is None:
        return None
    if isinstance(expected, Condition):
        try:
            if op in {"EGAL", "DIFFERENT"}:
                return expected.matches(actual) != (op == "DIFFERENT")
            return expected.matches(actual, OPS[op])
        except (ValueError, TypeError):
            return None
    numeric = type(expected) in (float, int)
    if numeric and type(actual) not in (float, int) or not numeric and type(expected) is not type(actual):
        return None
    return OPS[op](actual, expected)


def combine(values, conjunction=True):
    unknown = False
    for value in values:
        if value is (not conjunction):
            return value
        unknown |= value is None
    return None if unknown else conjunction


@dataclass
class Progress:
    index: int = 0
    start: int | None = None
    since: int | None = None
    previous: int | None = None
    until: int | None = None


class Evaluation:
    def __init__(self, graphs, session, facts, scope, now, line, cancel, explain, arbiters):
        self.plans = graphs[0 if explain else 1]
        self.cache_fields = {} if explain else graphs[2]
        self.inputs = graphs[2]
        self.facts, self.session, self.scope = facts, session, scope
        self.now, self.line, self.cancel = now, line, cancel
        self.arbiters = arbiters
        self.values, self.tests, self.groups = {}, {}, {}
        self.read = {}
        self.pending = {}

    def condition(self, expr):
        op = expr[0]
        if op == "ref":
            return self.get(expr[1])
        if op == "test":
            key = id(expr)
            if key not in self.tests:
                _, field, comparator, expected = expr
                name, _, suffix = field.partition(".")
                if isinstance(self.plans.get(name), Group):
                    self.get(name)
                    observed = self.groups[name].get(suffix)
                else:
                    observed = self.facts.get(field)
                self.read[field] = observed
                self.tests[key] = compare(observed, comparator, expected)
            return self.tests[key]
        if op == "not":
            value = self.condition(expr[1])
            return None if value is None else not value
        return combine((self.condition(e) for e in expr[1:]), op == "and")

    def get(self, name):
        if self.cancel is not None and self.cancel.is_set():
            raise ExecutionCancelled("Déduction annulée")
        if name in self.values:
            return self.values[name]
        plan = self.plans.get(name)
        if plan is None:
            raise FaujaError(self.line, 1, f"Règle inconnue ou indisponible : {name}")
        if isinstance(plan, Group):
            value = self.decide(name, plan)
        elif plan.temporal:
            value = self.sequence(name, plan)
        else:
            value = self.static_rule(name, plan)
        self.values[name] = value
        return value

    def static_rule(self, name, plan):
        def value():
            if not plan.guards:
                return self.condition(plan.steps[0].expr)
            return combine(self.condition(x) for x in (*plan.guards, plan.steps[0].expr))
        # Cache only pure subtrees, scoped to this source, person and session.
        # Keep each input's type because True and 1 compare equal in Python.
        fields = self.cache_fields.get(name)
        if not fields or self.session.isolated or len(fields) == 1:
            return value()
        key = self.scope, name
        inputs = tuple((type(self.facts.get(k)), self.facts.get(k)) for k in fields)
        memo = self.session.memo
        old = memo.get(key)
        if old is not None and old[0] == inputs:
            return old[1]
        result = value()
        if len(memo) >= 1024:
            memo.pop(next(k for k in memo if k != "@graph"))
        memo[key] = inputs, result
        return result

    def decide(self, name, plan):
        states = {c: self.get(c) for c in plan.candidates}
        winners = [c for c, v in states.items() if v is True]
        unknown = [c for c, v in states.items() if v is None]
        stats = {"NOMBRE_VALIDEES": len(winners), "NOMBRE_INDETERMINEES": len(unknown),
                 "CONTRADICTION": not plan.multiple and len(winners) > 1}
        self.groups[name] = stats
        if plan.multiple:
            return winners
        if len(winners) == 1:
            return winners[0]
        candidates = winners or unknown
        arbiter = self.session.arbiter
        if (not candidates or not arbiter or name not in self.arbiters
                or self.facts.get("CORPS.OBSERVATION_SUFFISANTE") is not True):
            return None
        # The host may supply an already available answer or queue a request.
        # Never pass names, photographs, or other cross-software evidence.
        used = {k for c in plan.candidates for k in self.inputs.get(c, ())}
        used.update(self.read)
        context = {k: self.facts[k] for k in used if k.startswith("CORPS.")
                   and type(self.facts.get(k)) in (bool, float, int)}
        fields = self.arbiters[name]
        question = fields["QUESTION"].value if "QUESTION" in fields else name
        if "TRANSMETTRE" in fields:
            allowed = {a.name for a in fields["TRANSMETTRE"].children if a.value.upper() == "VRAI"}
            if "FAITS_ANATOMIQUES" not in allowed:
                context.clear()
            keys = {True: "REGLES_VALIDEES", False: "REGLES_REFUSEES", None: "REGLES_INDETERMINEES"}
            states = {k: v for k, v in states.items() if keys[v] in allowed}
        choice = arbiter(name, tuple(candidates), states, context, self.scope, self.now, question)
        return choice if choice in candidates else None

    def sequence(self, name, plan):
        t = self.now
        if t is None:
            raise FaujaError(self.line, 1, f".TEMPS en millisecondes obligatoire pour {name}")
        previous = self.session.history.get(self.scope, {})
        last = previous.get("@last:" + name)
        if last is not None and last[0] == t:
            return last[1]
        state = previous.get(name, Progress())
        state = Progress(**vars(state))
        self.pending[name] = state
        guard = combine(self.condition(x) for x in plan.guards)
        if guard is not True:
            self.pending[name] = Progress()
            return guard
        if state.until is not None and t < state.until:
            return True
        step = plan.steps[state.index]
        if ((state.start is not None and plan.deadline and t - state.start > plan.deadline)
                or (state.previous is not None and step.deadline and t - state.previous > step.deadline)):
            state = self.pending[name] = Progress()
            step = plan.steps[0]
        hit = self.condition(step.expr)
        if hit is None:
            self.pending[name] = Progress()
            return None
        if not hit:
            state.since = None
            if state.index == 0:
                state.start = None
            return False
        if state.since is None:
            state.since = t
        if state.start is None:
            state.start = t
        if t - state.since < step.hold:
            return False
        if len(plan.steps) == 1 and not plan.active:
            return True
        if state.index + 1 == len(plan.steps):
            self.pending[name] = Progress(until=t + plan.active)
            return True
        state.index += 1
        state.previous, state.since = t, None
        return False

    def finish(self):
        if self.pending:
            history = self.session.history
            if self.scope not in history and len(history) >= 512:
                history.pop(next(iter(history)))
            history.setdefault(self.scope, {}).update(self.pending)
            for name in self.pending:
                history[self.scope]["@last:" + name] = (self.now, self.values[name])
            history[self.scope]["@time"] = self.now
