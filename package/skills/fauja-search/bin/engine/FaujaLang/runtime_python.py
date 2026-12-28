# SPDX-License-Identifier: MPL-2.0
"""Bind explicitly trusted Python imports and invoke their resolved parameters."""
from pathlib import Path

from .core import ExecutionCancelled, FaujaError


def image_filter_settings(fields, base, interpreter=None):
    """Resolve the same local script and Python environment for preview and execution."""
    import sys
    from .environment import load_environment
    from .python_runtime import resolve_venv_interpreter

    reference = fields.get("SCRIPT")
    if not isinstance(reference, str) or Path(reference).suffix.lower() != ".py":
        raise ValueError("SCRIPT exige un fichier Python .py")
    environment = load_environment()
    module = environment.module_path(reference, base)
    if not module.is_file():
        raise ValueError(f"Script Python introuvable · {module}")
    function = fields.get("FUNCTION", "garder")
    if not isinstance(function, str) or not function.isidentifier():
        raise ValueError("FONCTION exige un nom de fonction Python")
    if "ENVIRONMENT" in fields:
        _, interpreter = resolve_venv_interpreter(fields["ENVIRONMENT"], base)
    automatic = environment.interpreter_for(module)
    if automatic and interpreter and automatic != interpreter:
        raise ValueError("Le venv choisi contredit l’environnement associé au script Python")
    if not (automatic or interpreter) and getattr(sys, "frozen", False):
        raise ValueError("Indiquez ENVIRONNEMENT avec le dossier du venv Python contenant Pillow")
    return module, function, automatic or interpreter or Path(sys.executable)


def filter_images(fields, base, interpreter, cancel_event):
    import mimetypes
    from .python_runtime import _run_request

    module, function, executable = image_filter_settings(fields, base, interpreter)
    source = fields.get("SOURCE")
    if not isinstance(source, list) or not all(isinstance(item, str) for item in source):
        raise ValueError("SOURCE attend une liste de chemins d’images")
    paths = [path for path in source if (mimetypes.guess_type(Path(path).name)[0] or "").startswith("image/")]
    if not paths:
        return []
    request = {"module": str(module), "function": function,
               "images": [str(base / path) for path in paths]}
    try:
        indices = _run_request(executable, request, cancel_event, cwd=base)
    except ExecutionCancelled:
        raise
    except RuntimeError as error:
        raise ValueError(f"{module.name} · {function} · {error}") from error
    if not isinstance(indices, list) or not all(type(i) is int and 0 <= i < len(paths) for i in indices):
        raise ValueError("Réponse du filtre Python invalide")
    return [paths[i] for i in indices]


def bind_import(item, catalog, base, python_interpreter, python_callables, cancel_event):
    try:
        import importlib.util
        from .python_imports import prepare_import
        definitions = prepare_import(item, catalog, base)
        module_path = Path(catalog.python_imports[definitions[0].alias][0])
        from .environment import load_environment
        automatic_interpreter = load_environment().interpreter_for(module_path)
        if (automatic_interpreter is not None and python_interpreter is not None
                and automatic_interpreter != python_interpreter):
            raise ValueError("l'environnement associé à ce module contredit CONFIGURER")
        import_interpreter = automatic_interpreter or python_interpreter
        if import_interpreter is None:
            spec = importlib.util.spec_from_file_location(
                f"fauja_import_{definitions[0].alias.lower()}", module_path)
            if spec is None or spec.loader is None:
                raise ImportError("chargeur Python indisponible")
            module = importlib.util.module_from_spec(spec)
            # Un import local éditable doit lire la source actuelle,
            # même si un ancien pyc a la même taille et la même date.
            # Conserver le chemin en processus pour ses objets Python
            # non JSON ; ne pas le remplacer par le worker du venv.
            exec(compile(module_path.read_bytes(), str(module_path), "exec"), module.__dict__)
            for definition in definitions:
                function = getattr(module, definition.class_name) if definition.class_name else module
                if definition.class_name:
                    function = getattr(function(), definition.target)
                else:
                    function = getattr(function, definition.target)
                if not callable(function):
                    raise TypeError("l'objet importé n'est pas appelable")
                python_callables[definition.alias] = function
        else:
            from .python_runtime import call_imported_function

            def make_external_call(target, class_name, module_reference, interpreter):
                def call(**arguments):
                    return call_imported_function(interpreter, module_reference, target,
                                                  class_name, arguments, cancel_event)
                return call

            for definition in definitions:
                python_callables[definition.alias] = make_external_call(
                    definition.target, definition.class_name, module_path,
                    import_interpreter)
    except (OSError, ImportError, AttributeError, TypeError, ValueError) as error:
        raise FaujaError(item.line, 1, f"import Python impossible : {error}") from error
    return definitions


def invoke(item, verb, attributes, catalog, python_callables):
    function = python_callables.get(verb.canonical)
    if function is None:
        raise FaujaError(item.line, 1, f"fonction importée indisponible : {verb.canonical}")
    parameters = catalog.python_parameters.get(verb.canonical, ())
    arguments = {}
    for alias, python_name, required in parameters:
        attribute = next((attr for attr in attributes
                          if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                          and definition.canonical == alias.upper()), None)
        if attribute is None or attribute.value is None:
            if required:
                raise FaujaError(item.line, 1, f"attribut requis manquant : .{alias.upper()}")
            continue
        arguments[python_name] = attribute.value
    try:
        return function(**arguments)
    except ExecutionCancelled:
        raise
    except Exception as error:
        raise FaujaError(item.line, 1, f"échec de {verb.canonical} : {error}") from error
