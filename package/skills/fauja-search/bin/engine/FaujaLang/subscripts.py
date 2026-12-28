# SPDX-License-Identifier: MPL-2.0
"""Définitions nommées de sous-scripts et validation de leurs liaisons, sans effet.

Les signatures viennent des fournisseurs. Ce module ne lance aucune commande :
il produit un plan dont l'exécution appartiendra à SoftHUB.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field
import hashlib
import json
from typing import Mapping

from .core import _valid_script_name
from .types import is_assignable


@dataclass(frozen=True)
class CommandSignature:
    command: str
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]
    required: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    effects: tuple[str, ...] = ()
    definition: Mapping[str, object] = field(default_factory=dict)
    provenance: Mapping[str, object] = field(default_factory=dict)
    dependencies: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self):
        # Frozen dataclasses do not freeze their dictionaries. Detach public
        # descriptions on construction; registries also take their own copy.
        for name in ("inputs", "outputs", "definition", "provenance", "dependencies"):
            object.__setattr__(self, name, deepcopy(dict(getattr(self, name))))

    @property
    def input_schema(self) -> dict | None:
        return deepcopy(self.definition.get("inputs", self.definition.get("input_schema")))

    @property
    def attribute_fields(self):
        """Keep local editor choices, repeated actions and recursive word paths."""
        if self.command.startswith("fauja.local.") and "parameters" in self.definition:
            return deepcopy(self.definition["parameters"])
        schema = self.input_schema
        if schema is not None:
            return schema.get("properties", {})
        return deepcopy(self.definition.get("parameters", self.inputs))

    @property
    def output_schema(self) -> dict | None:
        return deepcopy(self.definition.get("outputs", self.definition.get("result")))

    @property
    def fingerprint(self) -> str:
        return _fingerprint(asdict(self))

    def describe(self) -> dict:
        """Return detached manifest data; this does not validate its constraints."""
        description = asdict(self)
        description["fingerprint"] = self.fingerprint
        return description


@dataclass(frozen=True)
class ReturnRef:
    alias: str


@dataclass(frozen=True)
class Literal:
    value: str | int | float | bool | list | dict | None


@dataclass
class Step:
    command: str
    inputs: dict[str, ReturnRef | Literal]
    returns: dict[str, str]


@dataclass
class SubscriptDefinition:
    command: str
    trigger: str
    inputs: dict[str, str]
    steps: tuple[Step, ...]
    returns: dict[str, str]


@dataclass(frozen=True)
class CommandAlias:
    command: str
    target: str
    trigger: str
    defaults: dict[str, object] = field(default_factory=dict)
    locked: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class CompiledSubscript:
    command: str
    trigger: str
    inputs: dict[str, str]
    steps: tuple[Step, ...]
    outputs: dict[str, str]
    permissions: tuple[str, ...]
    signature_fingerprints: dict[str, str] = field(default_factory=dict)
    returns: dict[str, str] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        return _fingerprint(asdict(self))


def _fingerprint(description: object) -> str:
    try:
        encoded = json.dumps(description, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as error:
        raise ValueError("description de commande JSON invalide") from error
    return hashlib.sha256(encoded).hexdigest()


def _declared_strings(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if not isinstance(value, (tuple, list)) or not all(isinstance(item, str) for item in value):
        raise ValueError("liste de noms de contrat invalide")
    return tuple(value)


def _required_names(value: object, inputs: Mapping[str, str]) -> tuple[str, ...]:
    if (not isinstance(value, (tuple, list)) or
            not all(isinstance(name, str) and name in inputs for name in value)):
        raise ValueError("paramètres obligatoires de contrat invalides")
    return tuple(value)


def _schema_type(schema: object) -> str:
    if isinstance(schema, str):
        return schema
    if not isinstance(schema, dict):
        raise ValueError("type de contrat invalide")
    variants = schema.get("anyOf")
    if isinstance(variants, list):
        if not all(isinstance(item, dict) for item in variants):
            raise ValueError("union de types invalide")
        non_null = [item for item in variants if item.get("type") != "null"]
        if len(non_null) != 1:
            raise ValueError("union de types non prise en charge")
        return _schema_type(non_null[0])
    name = schema.get("x-softhub-type") or schema.get("type")
    if not isinstance(name, str):
        raise ValueError("type de contrat manquant")
    return name


def signatures_from_contracts(contracts: list[dict]) -> dict[str, CommandSignature]:
    """Lit les deux formats de manifeste SoftHUB sans importer les logiciels."""
    if not isinstance(contracts, list) or not all(isinstance(contract, dict) for contract in contracts):
        raise ValueError("liste de contrats attendue")
    signatures: dict[str, CommandSignature] = {}
    identities = set()
    for contract in contracts:
        for collection in ("commands", "capabilities"):
            if not isinstance(contract.get(collection, {}), dict):
                raise ValueError(f"dictionnaire {collection} attendu")
        provenance = {name: deepcopy(contract[name]) for name in
                      ("app", "format", "schema_version", "software_version") if name in contract}

        def publish(signature):
            command = signature.command
            if (not isinstance(command, str) or "." not in command or
                    not all(part.isidentifier() for part in command.split("."))):
                raise ValueError("identité de commande invalide")
            if signature.definition.get("name", command) != command:
                raise ValueError(f"identités de commande contradictoires : {command}")
            owner = contract.get("app")
            if owner is not None and (not isinstance(owner, str) or
                    not command.casefold().startswith(owner.casefold() + ".")):
                raise ValueError(f"propriétaire incompatible : {command}")
            if command.casefold() in identities:
                raise ValueError(f"commande déjà publiée : {command}")
            # Validate serializability, not provider JSON-schema constraints.
            signature.fingerprint
            identities.add(command.casefold())
            signatures[command] = signature

        for command, entry in contract.get("commands", {}).items():
            if (not isinstance(entry, dict) or not isinstance(entry.get("inputs"), dict)
                    or not isinstance(entry.get("outputs"), dict)
                    or not isinstance(entry["inputs"].get("properties", {}), dict)
                    or not isinstance(entry["outputs"].get("properties", {}), dict)
                    or not isinstance(entry.get("execution", {}), dict)):
                raise ValueError(f"description de commande invalide : {command}")
            input_schema = entry["inputs"]
            output_schema = entry["outputs"]
            inputs = {name: _schema_type(schema)
                      for name, schema in input_schema.get("properties", {}).items()}
            outputs = {name: _schema_type(schema)
                       for name, schema in output_schema.get("properties", {}).items()}
            if output_schema.get("x-softhub-type") or not outputs:
                outputs["result"] = _schema_type(output_schema)
            signature = CommandSignature(command, inputs, outputs,
                                         _required_names(input_schema.get("required", ()), inputs),
                                         _declared_strings(entry.get("execution", {}).get("permissions")),
                                         _declared_strings(entry.get("execution", {}).get("effects")),
                                         entry, provenance)
            publish(signature)
        for command, entry in contract.get("capabilities", {}).items():
            if (not isinstance(entry, dict) or not isinstance(entry.get("parameters", {}), dict)
                    or not isinstance(entry.get("result", {}), dict)
                    or not isinstance(entry.get("result", {}).get("properties", {}), dict)
                    or ("input_schema" in entry and not isinstance(entry["input_schema"], dict))):
                raise ValueError(f"description de capacité invalide : {command}")
            if "input_schema" in entry:
                input_schema = entry["input_schema"]
                if not isinstance(input_schema.get("properties", {}), dict):
                    raise ValueError(f"description des entrées invalide : {command}")
                inputs = {name: _schema_type(schema)
                          for name, schema in input_schema.get("properties", {}).items()}
                required = _required_names(input_schema.get("required", ()), inputs)
            else:
                inputs = {name: _schema_type(schema)
                          for name, schema in entry.get("parameters", {}).items()}
                required = _required_names(entry.get("required", ()), inputs)
            result = entry.get("result", {})
            outputs = {name: _schema_type(schema)
                       for name, schema in result.get("properties", {}).items()}
            if not outputs:
                outputs["result"] = _schema_type(result)
            signature = CommandSignature(command, inputs, outputs,
                                         required,
                                         _declared_strings(entry.get("permissions", entry.get("permission"))),
                                         _declared_strings(entry.get("effects")), entry, provenance)
            publish(signature)
    return signatures


def _literal_type(value: object) -> str:
    # Transport literals must remain finite JSON values, including nested data.
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("JSON invalide : valeur littérale finie attendue") from error
    def check_json(item, depth=0):
        if depth > 32:
            raise ValueError("valeur littérale trop imbriquée")
        if isinstance(item, dict):
            if not all(isinstance(name, str) for name in item):
                raise ValueError("clés JSON textuelles attendues")
            for child in item.values():
                check_json(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                check_json(child, depth + 1)
        elif item is not None and not isinstance(item, (str, int, float, bool)):
            raise ValueError("valeur littérale JSON attendue")
    check_json(value)
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "string"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    raise ValueError("valeur littérale non prise en charge")


def _binding_type(binding: ReturnRef | Literal, available: dict[str, str]) -> str:
    if isinstance(binding, ReturnRef):
        if binding.alias not in available:
            raise ValueError(f"retour inconnu : {binding.alias}")
        return available[binding.alias]
    if isinstance(binding, Literal):
        return _literal_type(binding.value)
    raise ValueError("liaison d'entrée invalide")


def compile_subscript(definition: SubscriptDefinition,
                      commands: Mapping[str, CommandSignature]) -> CompiledSubscript:
    """Vérifie toutes les étapes avant de produire un plan exécutable ailleurs."""
    name = definition.command.strip().upper()
    if not _valid_script_name(name):
        raise ValueError("nom de sous-script invalide")
    if not definition.trigger.strip():
        raise ValueError("déclencheur obligatoire")
    if not definition.steps:
        raise ValueError("un sous-script exige au moins une étape")
    available = dict(definition.inputs)
    permissions: list[str] = []
    fingerprints: dict[str, str] = {}
    for step in definition.steps:
        signature = commands.get(step.command)
        if signature is None:
            raise ValueError(f"commande inconnue : {step.command}")
        for command, fingerprint in ((signature.command, signature.fingerprint),
                                     *signature.dependencies.items()):
            if command in fingerprints and fingerprints[command] != fingerprint:
                raise ValueError(f"signatures incompatibles entre étapes : {command}")
            fingerprints[command] = fingerprint
        unknown = set(step.inputs) - set(signature.inputs)
        forbidden = set(step.inputs) & set(signature.definition.get("locked_parameters", ()))
        if forbidden:
            raise ValueError(f"paramètre verrouillé : {sorted(forbidden)[0]}")
        if unknown:
            raise ValueError(f"paramètre inconnu : {sorted(unknown)[0]}")
        missing = set(signature.required) - set(step.inputs)
        if missing:
            raise ValueError(f"paramètre obligatoire absent : {sorted(missing)[0]}")
        for parameter, binding in step.inputs.items():
            actual = _binding_type(binding, available)
            expected = signature.inputs[parameter]
            compatible = is_assignable(actual, expected)
            if isinstance(binding, Literal) and isinstance(binding.value, list):
                from .commands import _word_value_matches
                compatible = _word_value_matches(binding.value, expected)
            if not compatible:
                raise ValueError(f"type incompatible pour {parameter} : {actual} → {expected}")
        for output, alias in step.returns.items():
            if output not in signature.outputs:
                raise ValueError(f"sortie inconnue : {output}")
            if not alias.isidentifier() or alias in available:
                raise ValueError(f"alias de retour déjà défini ou invalide : {alias}")
            available[alias] = signature.outputs[output]
        permissions.extend(signature.permissions)
    outputs = {}
    for public_name, alias in definition.returns.items():
        if not public_name.isidentifier() or alias not in available:
            raise ValueError(f"retour inconnu ou invalide : {alias}")
        outputs[public_name] = available[alias]
    plan = CompiledSubscript(name, definition.trigger, dict(definition.inputs),
                            deepcopy(definition.steps), outputs, tuple(dict.fromkeys(permissions)),
                            fingerprints, deepcopy(definition.returns))
    plan.fingerprint  # A prepared plan must be finite JSON before it is stored.
    return plan


class SubscriptRegistry:
    """Conserve des plans réutilisables et leurs signatures dans une session FAUJA."""

    def __init__(self, commands: Mapping[str, CommandSignature]):
        self._commands = deepcopy(dict(commands))
        self._plans: dict[str, CompiledSubscript] = {}
        self._aliases: dict[str, CommandAlias] = {}
        self._alias_interfaces: dict[str, dict] = {}

    def define_alias(self, definition: CommandAlias) -> CommandSignature:
        """Register a detached, nominally checked alias of an existing command.

        Complete provider schema validation remains an SDK execution gate.
        Defaults are data here; they are only applied when preparing a plan.
        """
        from .catalog import Catalog
        from .commands import _word_value_matches

        if (not isinstance(definition, CommandAlias) or not isinstance(definition.command, str)
                or not isinstance(definition.target, str)
                or not isinstance(definition.trigger, str) or not definition.trigger.strip()
                or not isinstance(definition.defaults, dict) or not isinstance(definition.locked, dict)):
            raise ValueError("définition d’alias invalide ou déclencheur absent")
        definition = deepcopy(definition)
        name = definition.command.strip().upper()
        if not _valid_script_name(name):
            raise ValueError("nom d’alias invalide")
        if any(command.casefold() == name.casefold() for command in self._commands):
            raise ValueError(f"commande déjà définie : {name}")
        target = self._commands.get(definition.target)
        if target is None:
            raise ValueError(f"commande cible inconnue : {definition.target}")
        if set(definition.defaults) & set(definition.locked):
            raise ValueError("paramètre à la fois par défaut et verrouillé")
        inherited_locks = tuple(target.definition.get("locked_parameters", ()))
        configured = {**definition.defaults, **definition.locked}
        for parameter in configured:
            if parameter in inherited_locks:
                raise ValueError(f"paramètre verrouillé : {parameter}")
            if parameter not in target.inputs:
                raise ValueError(f"paramètre inconnu : {parameter}")
        target_fingerprint = target.fingerprint
        interface = self._alias_interfaces.get(target_fingerprint)
        if interface is None:
            projection = Catalog()
            projection.load_signatures([target])
            verb = next(item for item in projection.verbs() if item.contract_fingerprint == target_fingerprint)
            # Attribute definitions are immutable. This bounded, per-registry
            # memo never stores supplied argument values or a live provider.
            interface = {attribute.canonical.casefold(): attribute for attribute in projection.attributes(verb)}
        for parameter, value in configured.items():
            attribute = interface.get(parameter.casefold())
            if attribute is None or not _word_value_matches(value, attribute.value_type):
                raise ValueError(f"type incompatible pour le paramètre : {parameter}")
            choice = str(value).lower() if isinstance(value, bool) else str(value)
            if attribute.choices and choice not in attribute.choices:
                raise ValueError(f"valeur incompatible pour le paramètre : {parameter}")
        snapshot = CommandAlias(name, definition.target, definition.trigger,
                                deepcopy(definition.defaults), deepcopy(definition.locked))
        visible = {parameter: kind for parameter, kind in target.inputs.items() if parameter not in snapshot.locked}
        required = tuple(parameter for parameter in target.required if parameter not in configured)
        description = {"alias": asdict(snapshot),
                       "locked_parameters": list(dict.fromkeys((*inherited_locks, *snapshot.locked)))}
        schema = target.input_schema
        if isinstance(schema, dict):
            properties = {parameter: deepcopy(schema.get("properties", {})[parameter]) for parameter in visible}
            for parameter, value in snapshot.defaults.items():
                if isinstance(properties.get(parameter), dict):
                    properties[parameter]["default"] = deepcopy(value)
            # This is the alias's public interface. The unchanged provider
            # schema stays on its own pinned target signature.
            description["inputs"] = {"type": "object", "properties": properties,
                                     "required": list(required), "additionalProperties": False}
        else:
            parameters = target.definition.get("parameters", target.inputs)
            description["parameters"] = {parameter: deepcopy(parameters[parameter]) for parameter in visible}
        if target.output_schema is not None:
            description["outputs"] = target.output_schema
        dependencies = dict(target.dependencies)
        if dependencies.get(target.command, target_fingerprint) != target_fingerprint:
            raise ValueError(f"signatures incompatibles : {target.command}")
        dependencies[target.command] = target_fingerprint
        signature = CommandSignature(name, visible, target.outputs, required,
                                     target.permissions, target.effects, description,
                                     {"app": "fauja", "format": "fauja.alias", "schema_version": 1},
                                     dependencies)
        signature.fingerprint  # Refuse non-finite/non-JSON definitions before mutation.
        if target_fingerprint not in self._alias_interfaces:
            if len(self._alias_interfaces) >= 128:
                self._alias_interfaces.pop(next(iter(self._alias_interfaces)))
            self._alias_interfaces[target_fingerprint] = interface
        self._aliases[name] = snapshot
        self._commands[name] = signature
        return deepcopy(signature)

    def get_alias(self, command: str) -> CommandAlias | None:
        return deepcopy(self._aliases.get(command.strip().upper()))

    def define(self, definition: SubscriptDefinition) -> CompiledSubscript:
        plan = compile_subscript(definition, self._commands)
        if any(command.casefold() == plan.command.casefold() for command in self._commands):
            raise ValueError(f"commande déjà définie : {plan.command}")
        self._plans[plan.command] = plan
        self._commands[plan.command] = CommandSignature(
            plan.command, plan.inputs, plan.outputs, tuple(plan.inputs), plan.permissions,
            definition={"subscript": asdict(plan)}, dependencies=plan.signature_fingerprints,
        )
        return deepcopy(plan)

    def get(self, command: str) -> CompiledSubscript | None:
        plan = self._plans.get(command.strip().upper())
        return deepcopy(plan) if plan is not None else None

    def signatures(self) -> dict[str, CommandSignature]:
        """A detached snapshot, suitable for inspection and further preparation."""
        return deepcopy(self._commands)

    def assert_current(self, command: str, current: Mapping[str, CommandSignature]) -> None:
        """Reject stale dependencies; this is not execution authorization."""
        plan = self._plans.get(command.strip().upper())
        alias = self._aliases.get(command.strip().upper())
        if plan is None and alias is None:
            raise ValueError(f"sous-script inconnu : {command}")
        fingerprints = (plan.signature_fingerprints if plan is not None
                        else self._commands[alias.command].dependencies)
        for identity, fingerprint in fingerprints.items():
            actual = current.get(identity)
            if actual is None:
                raise ValueError(f"signature absente : {identity}")
            if actual.fingerprint != fingerprint:
                raise ValueError(f"signature modifiée : {identity}")
