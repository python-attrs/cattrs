"""Utilities for type aliases."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any

from ._compat import is_generic
from ._generics import deep_copy_with
from .dispatch import StructureHook, UnstructureHook
from .gen._generics import generate_mapping

if TYPE_CHECKING:
    from .converters import BaseConverter

__all__ = [
    "get_type_alias_base",
    "is_type_alias",
    "type_alias_structure_factory",
    "type_alias_unstructure_factory",
]

if sys.version_info >= (3, 12):
    from types import GenericAlias
    from typing import TypeAliasType

    def is_type_alias(type: Any) -> bool:
        """Is this a PEP 695 type alias?"""
        return isinstance(
            type.__origin__ if type.__class__ is GenericAlias else type, TypeAliasType
        )

else:

    def is_type_alias(type: Any) -> bool:
        """Is this a PEP 695 type alias?"""
        return False


def get_type_alias_base(type: Any) -> Any:
    """
    What is this a type alias of?

    Works only on 3.12+.
    """
    return type.__value__


def _resolve_type_alias(type: Any) -> Any:
    """Substitute a generic alias's type arguments into its value."""
    base = get_type_alias_base(type)
    if is_generic(type):
        mapping = generate_mapping(type)
        if getattr(base, "__name__", None) in mapping:
            # Probably just type T = T
            return mapping[base.__name__]
        return deep_copy_with(base, mapping)
    return base


def type_alias_unstructure_factory(
    type: Any, converter: BaseConverter
) -> UnstructureHook:
    return converter.get_unstructure_hook(_resolve_type_alias(type))


def type_alias_structure_factory(type: Any, converter: BaseConverter) -> StructureHook:
    base = _resolve_type_alias(type)
    res = converter.get_structure_hook(base)
    if res == converter._structure_call:
        # we need to replace the type arg of `structure_call`
        return lambda v, _, __base=base: __base(v)
    return lambda v, _, __base=base: res(v, __base)
