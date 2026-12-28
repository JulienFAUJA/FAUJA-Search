# SPDX-License-Identifier: MPL-2.0
"""Stateless operations and argument binding shared by the interpreter and previews."""
from .core import FaujaError
from .collection_ops import calculate, NUMERIC_VERBS
from .basic_ops import length_of
from .legacy_verbs import concatenate_text, read_text


_TEXT = {
    "UPPER": str.upper,
    "LOWER": str.lower,
    "CAPITALIZE": lambda text: text[:1].upper() + text[1:],
    "WORDCOUNT": lambda text: len(text.split()),
}
VALUE_OPERATIONS = frozenset(_TEXT) | NUMERIC_VERBS | {"LEN", "CONCATENATE"}
FILE_OPERATIONS = frozenset({"WRITE", "MOVE", "DELETE", "ZIP", "UNZIP", "COMPRESS", "DECOMPRESS", "READ"})


def evaluate_value(operation, values, *, quoted=False):
    if operation in NUMERIC_VERBS:
        return calculate(operation, values.get("LIST"))
    if operation == "LEN":
        return length_of(values.get("VALUE"), quoted=quoted)
    if operation == "CONCATENATE":
        return concatenate_text(values)
    if set(values) - {"TEXT", "RETURN"} or values.get("TEXT") is None:
        raise ValueError("une propriété .TEXT ou .TEXTE est requise")
    if not isinstance(values["TEXT"], str):
        raise ValueError(f"{operation} exige un texte")
    return _TEXT[operation](values["TEXT"])


def run_file_operation(operation, values, base_dir, check_cancelled):
    from .file_ops import delete_file, move_path, write_text_file
    if operation == "READ":
        return read_text(values, base_dir)
    if operation == "WRITE":
        return write_text_file(values.get("FILEPATH"), values.get("TEXT"), base_dir, check_cancelled)
    if operation == "DELETE":
        return delete_file(values.get("FILEPATH"), base_dir)
    source, destination = values.get("SOURCE"), values.get("DESTINATION")
    if operation == "MOVE":
        return move_path(source, destination, base_dir)
    from .archive_ops import create_zip, extract_zip, gzip_file
    if operation == "ZIP":
        return create_zip(source, destination, base_dir)
    if operation == "UNZIP":
        return extract_zip(source, destination, base_dir)
    if operation not in {"COMPRESS", "DECOMPRESS"}:
        raise ValueError(f"Opération de fichier inconnue : {operation}")
    return gzip_file(source, destination, base_dir, decompress=operation == "DECOMPRESS")


def bind_arguments(definition, attributes, item):
    arguments: dict[str, object] = {}
    for parameter in definition.parameters:
        value_attr = next((attr for attr in attributes
                           if attr.name.upper() == parameter.name.upper()), None)
        if value_attr is None or value_attr.value is None:
            if not parameter.has_default:
                raise FaujaError(item.line, 1,
                                 f"attribut requis manquant : .{parameter.name.upper()}")
            raw_value: object = parameter.default
        else:
            raw_value = value_attr.value
        type_name = parameter.type_name.upper()
        try:
            if type_name in {"TEXT", "TEXTE"}:
                if not isinstance(raw_value, str):
                    raise ValueError("une chaîne est attendue")
            elif type_name in {"NUMBER", "NOMBRE"}:
                if isinstance(raw_value, bool):
                    raise ValueError("un nombre est attendu")
                raw_value = (float(raw_value) if any(marker in str(raw_value).casefold()
                                                    for marker in (".", "e"))
                             else int(raw_value))
                import math
                if isinstance(raw_value, float) and not math.isfinite(raw_value):
                    raise ValueError("un nombre fini est attendu")
            elif type_name in {"BOOLEAN", "BOOLEEN"}:
                if isinstance(raw_value, str) and raw_value.casefold() in {"true", "vrai"}:
                    raw_value = True
                elif isinstance(raw_value, str) and raw_value.casefold() in {"false", "faux"}:
                    raw_value = False
                elif not isinstance(raw_value, bool):
                    raise ValueError("un booléen FAUJA est attendu")
            elif type_name in {"LIST", "LISTE"}:
                if isinstance(raw_value, str):
                    import ast
                    raw_value = ast.literal_eval(raw_value)
                if not isinstance(raw_value, list):
                    raise ValueError("une liste est attendue")
        except (SyntaxError, TypeError, ValueError) as error:
            raise FaujaError(value_attr.line if value_attr else item.line, 1,
                             f"paramètre .{parameter.name.upper()} invalide : {error}") from error
        arguments[parameter.name.upper()] = raw_value
    return arguments
