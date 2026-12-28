# SPDX-License-Identifier: MPL-2.0
"""Preview a prepared command without submitting it or invoking a worker."""
from dataclasses import replace
from pathlib import Path

from FaujaLang.commands import expand_word_contexts
from FaujaLang.execution_plan import simulation_fields
from FaujaLang.local_commands import compile_local_command
from FaujaLang.simulation import simulate_steps
from FaujaLang.operations import MUTATIONS
from .command_pipeline import qualify


def with_file_preview(prepared, verb, catalog):
    """Keep local file identities outside the serializable SoftHUB plan."""
    if not prepared.executable or not verb or (verb.based_on or verb.canonical) not in MUTATIONS:
        return prepared
    snapshot = []
    step = simulate_prepared(prepared, catalog, snapshot=snapshot)["steps"][0]
    description = prepared.description
    if step["status"] == "would_change":
        changes = {"absent": "absent", "file": "fichier", "directory": "dossier"}
        message = " · ".join(f"{changes[c['before']]} → {changes[c['after']]}" for c in step["changes"])
    else:
        message = step.get("reason", "Effet indéterminé")
    description["summary"]["description"] = "Simulation · " + message
    return replace(prepared, _description=description,
                   file_state=(step["status"], tuple(snapshot)),
                   file_targets=tuple(step.get("targets", ())))


def simulate_prepared(prepared, catalog, *, snapshot=None):
    summary = prepared.description["summary"]
    if prepared.ftp:
        return simulate_steps([dict(verb="RESEAU.FTP." + prepared.ftp.action,
                                    declared_effects=summary["effects"], permissions=summary["permissions"])])
    if not prepared.executable:
        return simulate_steps([dict(verb="EXTERNAL", owner=None, declared_effects=summary["effects"],
                                    permissions=summary["permissions"])])
    stages = prepared.pipeline
    if not stages:
        text, _ = qualify(prepared.source, catalog)
        stages = [(compile_local_command(expand_word_contexts(text, catalog), catalog), None)]
    return _simulate_stages(stages, catalog, prepared.base_dir, personal=prepared.personal,
                            summary=summary, snapshot=snapshot)


def simulate_local_command(source):
    """Preview one local Modux command without desktop contracts or user profiles."""
    from FaujaLang import Catalog
    catalog = Catalog()
    text, _ = qualify(source, catalog)
    instruction = compile_local_command(expand_word_contexts(text, catalog), catalog)
    return _simulate_stages([(instruction, None)], catalog, Path.cwd())


def _simulate_stages(stages, catalog, base_dir, *, personal=False, summary=None, snapshot=None):
    steps = []
    for item, _ in stages:
        verb = catalog.resolve_verb(item.verb)
        if personal and (verb.based_on or verb.canonical) in catalog.personal_builtins:
            steps.append(dict(verb=verb.canonical, declared_effects=summary["effects"],
                              permissions=summary["permissions"]))
            continue
        steps.append(dict(**simulation_fields(catalog, verb, item.attributes),
                          origin=str(base_dir / "__command__.fja"),
                          declared_effects=list(verb.effects), permissions=list(verb.permissions)))
    return simulate_steps(steps, snapshot=snapshot)


def simulate_command(source, base_dir=None, *, workspace=None):
    from .command_workspace import CommandWorkspace
    workspace = workspace or CommandWorkspace()
    prepared = workspace.prepare(source, base_dir, console=True)
    return simulate_prepared(prepared, workspace.catalog_snapshot())
