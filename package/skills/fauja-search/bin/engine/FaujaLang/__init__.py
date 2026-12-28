# SPDX-License-Identifier: MPL-2.0
"""Cœur du langage FAUJA, indépendant de Qt."""

from .core import ExecutionCancelled, FaujaError, Instruction, Token, analyze, execute, lex, parse
from .catalog import Catalog
from .semantic import validate
from .completion import complete
from .euclidean_writing import EuclideanWriting, KeyboardGeometry
from .subscripts import (CommandAlias, CommandSignature, CompiledSubscript, Literal, ReturnRef, Step,
                         SubscriptDefinition, SubscriptRegistry, compile_subscript,
                         signatures_from_contracts)
from .script_files import ScriptFileError, ScriptInspection, export_script, inspect_script, run_script
from .execution_plan import plan_script
from .translation import translate_script
from .simulation import simulate_script
from .safety import execute_restricted
from .search import stream_search
from .search_contract import SearchReturn, SearchResult
from .rule_program import RuleProgram
from .rule_store import RuleSession

__all__ = ["Catalog", "EuclideanWriting", "ExecutionCancelled", "FaujaError", "Instruction", "KeyboardGeometry", "Token",
           "analyze", "execute", "lex", "parse", "validate", "complete",
           "CommandAlias", "CommandSignature", "CompiledSubscript", "Literal", "ReturnRef", "Step",
           "SubscriptDefinition", "SubscriptRegistry", "compile_subscript",
           "signatures_from_contracts", "ScriptFileError", "ScriptInspection",
           "export_script", "inspect_script", "run_script", "plan_script", "translate_script",
           "simulate_script", "execute_restricted", "stream_search", "SearchReturn", "SearchResult",
           "RuleProgram", "RuleSession"]
