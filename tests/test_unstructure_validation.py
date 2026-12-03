from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Any, Protocol, TypedDict

import pytest
from attrs import define

from cattrs import BaseConverter, Converter
from cattrs.strategies import validate_unstructure


class Flavor(Enum):
    SIMPLE = "simple"


class Other(Enum):
    SIMPLE = "simple"


@define
class Site:
    flavor: Flavor


@dataclass
class DataSite:
    flavor: Flavor


@pytest.mark.parametrize("cls", [Site, DataSite])
@pytest.mark.parametrize("invalid", ["simple", Other.SIMPLE, None, 1])
def test_invalid_enum(cls, invalid):
    c = Converter()
    validate_unstructure(c, Flavor)
    with pytest.raises(TypeError, match="Expected Flavor, got"):
        c.unstructure(cls(invalid))


@pytest.mark.parametrize("cls", [Site, DataSite])
def test_valid_enum(cls):
    c = Converter()
    validate_unstructure(c, Flavor)
    assert c.unstructure(cls(Flavor.SIMPLE)) == {"flavor": "simple"}
    assert c.structure({"flavor": "simple"}, cls) == cls(Flavor.SIMPLE)


def test_existing_hook():
    c = Converter()
    c.register_unstructure_hook(Flavor, lambda e: e.name)
    validate_unstructure(c, Flavor)
    assert c.unstructure(Flavor.SIMPLE) == "SIMPLE"
    with pytest.raises(TypeError, match="Expected Flavor, got str"):
        c.unstructure("simple", unstructure_as=Flavor)


def test_default_unchanged():
    c = Converter()
    with pytest.raises(AttributeError):
        c.unstructure(Site("simple"))


def test_list_of_enums():
    c = Converter()
    validate_unstructure(c, Flavor)
    assert c.unstructure([Flavor.SIMPLE], unstructure_as=list[Flavor]) == ["simple"]
    with pytest.raises(TypeError, match="Expected Flavor, got str"):
        c.unstructure(["simple"], unstructure_as=list[Flavor])


def test_multiple_types():
    c = Converter()
    validate_unstructure(c, Flavor, int)
    assert c.unstructure(1, unstructure_as=int) == 1
    with pytest.raises(TypeError, match="Expected int, got str"):
        c.unstructure("1", unstructure_as=int)


@pytest.mark.parametrize("invalid", [list[int], int | str, 42])
def test_only_concrete_types(invalid):
    c = Converter()
    with pytest.raises(TypeError, match="concrete runtime class"):
        validate_unstructure(c, Flavor, invalid)
    with pytest.raises(AttributeError):
        c.unstructure(Site("simple"))


def test_related_types_preserve_original_hooks():
    class Number(IntEnum):
        ONE = 1

    c = Converter()
    expected = c.get_unstructure_hook(Number)(Number.ONE)
    validate_unstructure(c, int, Number)
    assert c.unstructure(Number.ONE, unstructure_as=Number) == expected
    with pytest.raises(TypeError, match=r"Expected .*Number, got int"):
        c.unstructure(1, unstructure_as=Number)


def test_typing_forms_rejected():
    class P(Protocol):
        pass

    class TD(TypedDict):
        value: int

    c = Converter()
    for invalid in (Any, P, TD):
        with pytest.raises(TypeError, match="concrete runtime class"):
            validate_unstructure(c, Flavor, invalid)
    with pytest.raises(AttributeError):
        c.unstructure(Site("simple"))


def test_isolated_converters():
    c = Converter()
    validate_unstructure(c, Flavor)
    with pytest.raises(TypeError, match="Expected Flavor, got str"):
        c.unstructure(Site("simple"))
    with pytest.raises(AttributeError):
        Converter().unstructure(Site("simple"))


def test_copy():
    c = Converter()
    validate_unstructure(c, Flavor)
    copied = c.copy()
    assert copied.unstructure(Site(Flavor.SIMPLE)) == {"flavor": "simple"}
    with pytest.raises(TypeError, match="Expected Flavor, got str"):
        copied.unstructure(Site("simple"))


def test_base_converter():
    c = BaseConverter()
    validate_unstructure(c, Flavor)
    assert c.unstructure(Flavor.SIMPLE) == "simple"
    with pytest.raises(TypeError, match="Expected Flavor, got str"):
        c.unstructure("simple", unstructure_as=Flavor)


def test_subclass_accepted():
    class Parent:
        pass

    class Child(Parent):
        pass

    c = Converter()
    c.register_unstructure_hook(Parent, lambda _: "parent")
    validate_unstructure(c, Parent)
    assert c.unstructure(Child(), unstructure_as=Parent) == "parent"


def test_typed_enum_preserves_value_hook():
    class TypedNumber(Enum):
        _value_: int
        ONE = 1

    c = Converter()
    c.register_unstructure_hook(int, lambda value: str(value))
    validate_unstructure(c, TypedNumber)
    assert c.unstructure(TypedNumber.ONE) == "1"
    with pytest.raises(TypeError, match=r"Expected .*TypedNumber, got int"):
        c.unstructure(1, unstructure_as=TypedNumber)


def test_empty_selection_leaves_hooks_unchanged():
    c = Converter()
    original = c.get_unstructure_hook(Flavor)
    validate_unstructure(c)
    assert c.get_unstructure_hook(Flavor) is original
