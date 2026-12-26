from collections import defaultdict
from collections.abc import Callable, Mapping, MutableMapping
from datetime import datetime, timezone
from enum import Enum
from functools import partial
from typing import Any, ParamSpec, TypeVar, get_args, get_origin

from .._compat import is_counter, is_mapping, is_subclass, is_typeddict
from ..cols import is_defaultdict, mapping_structure_factory
from ..converters import BaseConverter, Converter
from ..dispatch import StructureHook, UnstructureHook
from ..errors import CattrsError
from ..fns import identity


def validate_datetime(v, _):
    if not isinstance(v, datetime):
        raise CattrsError(f"Expected datetime, got {v}")
    return v


def _structure_bool_key(v, _) -> bool:
    if isinstance(v, bool):
        return v
    if v in ("True", "true"):
        return True
    if v in ("False", "false"):
        return False
    raise ValueError(f"Cannot structure {v!r} as a bool")


def _structure_datetime_key(v, t) -> datetime:
    return datetime.fromisoformat(v) if isinstance(v, str) else validate_datetime(v, t)


def is_mapping_for_key_conversion(cl: Any) -> bool:
    """Skip generic TypedDicts whose type parameters describe field values."""
    return is_mapping(cl) and not (is_typeddict(cl) and get_args(cl))


def configure_mapping_key_hooks(
    converter: BaseConverter, *, datetime_keys: bool = False
) -> None:
    """Parse stringified mapping keys without changing value or custom hooks."""
    key_types = (bool, datetime) if datetime_keys else (bool,)

    def matches(cl: Any) -> bool:
        args = get_args(cl)
        if not args or args[0] not in key_types:
            return False
        return is_counter(cl) or (len(args) == 2 and is_mapping_for_key_conversion(cl))

    @converter.register_structure_hook_factory(matches)
    def gen_structure_mapping(cl: Any, converter: BaseConverter) -> StructureHook:
        args = get_args(cl)
        key_handler = converter.get_structure_hook(args[0], cache_result=False)
        if args[0] is bool and key_handler is converter._structure_call:
            key_handler = _structure_bool_key
        elif args[0] is datetime and key_handler is validate_datetime:
            key_handler = _structure_datetime_key

        val_type = int if is_counter(cl) else args[1]
        structure_to = get_origin(cl) or cl
        if structure_to in (Mapping, MutableMapping):
            structure_to = dict
        elif is_defaultdict(cl):
            structure_to = partial(defaultdict, val_type)
        return mapping_structure_factory(
            cl, converter, structure_to, val_type=val_type, _key_handler=key_handler
        )


def unstructure_datetime_as_timestamp(v: datetime) -> float:
    """Unstructure a datetime into a UNIX timestamp.

    `datetime.timestamp` interprets naive datetimes as local time, which would
    make the result depend on the timezone of the machine unstructuring them.
    The matching structure hooks read timestamps back as UTC, so naive
    datetimes are treated as UTC here too, keeping both ends of the round-trip
    in agreement.
    """
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.timestamp()


T = TypeVar("T")
P = ParamSpec("P")


def wrap(_: Callable[P, Any]) -> Callable[[Callable[..., T]], Callable[P, T]]:
    """Wrap a `Converter` `__init__` in a type-safe way."""

    def impl(x: Callable[..., T]) -> Callable[P, T]:
        return x

    return impl


def is_primitive_enum(type: Any, include_bare_enums: bool = False) -> bool:
    """Is this a string or int enum that can be passed through?"""
    return is_subclass(type, Enum) and (
        is_subclass(type, (str, int))
        or (include_bare_enums and type.mro()[1:] == Enum.mro())
    )


def literals_with_enums_unstructure_factory(
    typ: Any, converter: Converter
) -> UnstructureHook:
    """An unstructure hook factory for literals containing enums.

    If all contained enums can be passed through (their unstructure hook is `identity`),
    the entire literal can also be passed through.
    """
    if all(
        converter.get_unstructure_hook(type(arg)) == identity for arg in get_args(typ)
    ):
        return identity
    return converter.unstructure
