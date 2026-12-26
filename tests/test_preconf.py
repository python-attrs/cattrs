# ruff: noqa: PLC0415
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Iterator, Set
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum, IntEnum, unique
from json import dumps as json_dumps
from json import loads as json_loads
from platform import python_implementation
from typing import (
    Any,
    Dict,
    Final,
    Generic,
    List,
    Literal,
    NamedTuple,
    NewType,
    TypedDict,
    TypeVar,
    Union,
)

import pytest
from attrs import define, field, fields
from bson import CodecOptions, ObjectId
from hypothesis import given, settings
from hypothesis.strategies import (
    DrawFn,
    binary,
    booleans,
    builds,
    characters,
    composite,
    dates,
    datetimes,
    dictionaries,
    floats,
    frozensets,
    integers,
    just,
    lists,
    one_of,
    sampled_from,
    sets,
    text,
)

from cattrs import Converter, IterableValidationError, transform_error
from cattrs._compat import (
    Counter,
    FrozenSet,
    Mapping,
    MutableMapping,
    MutableSequence,
    MutableSet,
    Sequence,
    TupleSubscriptable,
)
from cattrs.errors import CattrsError
from cattrs.fns import identity
from cattrs.preconf.bson import make_converter as bson_make_converter
from cattrs.preconf.json import make_converter as json_make_converter
from cattrs.preconf.msgpack import make_converter as msgpack_make_converter
from cattrs.preconf.pyyaml import make_converter as pyyaml_make_converter
from cattrs.preconf.tomlkit import make_converter as tomlkit_make_converter
from cattrs.preconf.tomllib import make_converter as tomllib_make_converter
from cattrs.preconf.ujson import make_converter as ujson_make_converter

NO_MSGSPEC: Final = python_implementation() == "PyPy"
NO_ORJSON: Final = python_implementation() == "PyPy"

try:
    __import__("cbor2")
except ImportError:  # pragma: no cover
    NO_CBOR2 = True
else:
    NO_CBOR2 = False

if not NO_CBOR2:
    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter
if not NO_ORJSON:
    from cattrs.preconf.orjson import make_converter as orjson_make_converter
if not NO_MSGSPEC:
    from cattrs.preconf.msgspec import make_converter as msgspec_make_converter


@pytest.mark.skipif(sys.version_info < (3, 15), reason="sentinels require Python 3.15+")
@pytest.mark.parametrize(
    "converter_factory",
    [
        pytest.param(bson_make_converter, id="bson"),
        pytest.param(json_make_converter, id="json"),
        pytest.param(msgpack_make_converter, id="msgpack"),
        pytest.param(pyyaml_make_converter, id="pyyaml"),
        pytest.param(tomlkit_make_converter, id="tomlkit"),
        pytest.param(tomllib_make_converter, id="tomllib"),
        pytest.param(ujson_make_converter, id="ujson"),
        pytest.param(
            None if NO_CBOR2 else cbor2_make_converter,
            marks=pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available"),
            id="cbor2",
        ),
        pytest.param(
            None if NO_ORJSON else orjson_make_converter,
            marks=pytest.mark.skipif(NO_ORJSON, reason="orjson not available"),
            id="orjson",
        ),
        pytest.param(
            None if NO_MSGSPEC else msgspec_make_converter,
            marks=pytest.mark.skipif(NO_MSGSPEC, reason="msgspec not available"),
            id="msgspec",
        ),
    ],
)
@pytest.mark.parametrize("detailed_validation", [True, False])
def test_sentinels(
    converter_factory: Callable[..., Converter], detailed_validation: bool
):
    """All backends serialize sentinel names and restore singleton fields and unions."""
    from builtins import sentinel

    missing = sentinel("MISSING")
    unset = sentinel("UNSET")

    @define
    class Example:
        single: missing = missing
        number: int | missing = missing
        text: str | missing = missing
        multiple: missing | unset = unset
        values: list[int | missing] = field(factory=lambda: [missing, 1])

    converter = converter_factory(detailed_validation=detailed_validation)
    assert converter.unstructure(missing) == "MISSING"
    assert converter.structure("MISSING", missing) is missing

    for original in (Example(), Example(number=1, text="other")):
        unstructured = converter.unstructure(original)
        assert unstructured == {
            "single": "MISSING",
            "number": "MISSING" if original.number is missing else 1,
            "text": "MISSING" if original.text is missing else "other",
            "multiple": "UNSET",
            "values": ["MISSING", 1],
        }
        restored = converter.loads(converter.dumps(original), Example)
        assert restored == original
        assert restored.single is missing
        assert restored.multiple is unset
        assert restored.values[0] is missing


@define
class A:
    a: int


@define
class B:
    b: str


class C(NamedTuple):
    c: float


@define
class Everything:
    @unique
    class AnIntEnum(IntEnum):
        A = 1

    @unique
    class AStringEnum(str, Enum):
        A = "a"

    class ABareEnum(Enum):
        B = "b"

    string: str
    bytes: bytes
    an_int: int
    a_float: float
    a_dict: Dict[str, int]
    a_bare_dict: dict
    a_list: List[int]
    a_homogenous_tuple: TupleSubscriptable[int, ...]
    a_hetero_tuple: TupleSubscriptable[str, int, float]
    a_counter: Counter[str]
    a_mapping: Mapping[int, float]
    a_mutable_mapping: MutableMapping[float, str]
    a_sequence: Sequence[float]
    a_mutable_sequence: MutableSequence[str]
    a_set: Set[float]
    a_mutable_set: MutableSet[int]
    a_frozenset: FrozenSet[str]
    an_int_enum: AnIntEnum
    a_str_enum: AStringEnum
    a_bare_enum: ABareEnum
    a_datetime: datetime
    a_date: date
    a_string_enum_dict: Dict[AStringEnum, int]
    a_bytes_dict: Dict[bytes, bytes]
    native_union: Union[int, float, str]
    native_union_with_spillover: Union[int, str, Set[str]]
    native_union_with_union_spillover: Union[int, str, A, B]
    a_namedtuple: C
    a_literal: Literal[1, AStringEnum.A]
    a_literal_with_bare: Literal[1, ABareEnum.B]


@composite
def everythings(
    draw: DrawFn,
    min_int=None,
    max_int=None,
    allow_inf=True,
    allow_null_bytes_in_keys=True,
    allow_control_characters_in_values=True,
    min_key_length=0,
    allow_datetime_microseconds=True,
    key_blacklist_characters=[],
):
    """
    Args:
        min_key_length: The minimum key length for keys in dicts.
    """
    key_text = text(
        characters(
            blacklist_categories=("Cs",) if allow_null_bytes_in_keys else ("Cs", "Cc"),
            blacklist_characters=key_blacklist_characters,
        ),
        min_size=min_key_length,
    )
    strings = text(
        characters(
            blacklist_categories=(
                ("Cs",) if allow_control_characters_in_values else ("Cs", "Cc")
            )
        )
    )
    dts = datetimes(
        min_value=datetime(1970, 1, 1),
        max_value=datetime(2038, 1, 1),
        timezones=just(timezone.utc),
    )
    if not allow_datetime_microseconds:
        dts = dts.map(
            lambda d: datetime(
                d.year, d.month, d.day, d.hour, d.minute, d.second, tzinfo=d.tzinfo
            )
        )
    fs = floats(allow_nan=False, allow_infinity=allow_inf)
    ints = integers(min_value=min_int, max_value=max_int)

    return Everything(
        string=draw(strings),
        bytes=draw(binary()),
        an_int=draw(ints),
        a_float=draw(fs),
        a_dict=draw(dictionaries(key_text, ints)),
        a_bare_dict=draw(dictionaries(key_text, strings)),
        a_list=draw(lists(ints)),
        a_homogenous_tuple=draw(lists(ints).map(tuple)),
        a_hetero_tuple=(draw(strings), draw(ints), draw(fs)),
        a_counter=Counter(draw(dictionaries(key_text, ints))),
        a_mapping=draw(dictionaries(ints, fs)),
        a_mutable_mapping=draw(dictionaries(fs, strings)),
        a_sequence=draw(lists(fs).map(tuple)),
        a_mutable_sequence=draw(lists(strings)),
        a_set=draw(sets(fs)),
        a_mutable_set=draw(sets(ints)),
        a_frozenset=draw(frozensets(strings)),
        an_int_enum=Everything.AnIntEnum.A,
        a_str_enum=Everything.AStringEnum.A,
        a_bare_enum=Everything.ABareEnum.B,
        a_datetime=draw(dts),
        a_date=draw(dates(min_value=date(1970, 1, 1), max_value=date(2038, 1, 1))),
        a_string_enum_dict=draw(dictionaries(just(Everything.AStringEnum.A), ints)),
        a_bytes_dict=draw(dictionaries(binary(min_size=min_key_length), binary())),
        native_union=draw(one_of(ints, fs, strings)),
        native_union_with_spillover=draw(one_of(ints, strings, sets(strings))),
        native_union_with_union_spillover=draw(
            one_of(ints, strings, ints.map(A), strings.map(B))
        ),
        a_namedtuple=draw(fs.map(C)),
        a_literal=draw(one_of(just(1), just(Everything.AStringEnum.A))),
        a_literal_with_bare=draw(one_of(just(1), just(Everything.ABareEnum.B))),
    )


NewStr = NewType("NewStr", str)
NewInt = NewType("NewInt", int)
NewBool = NewType("NewBool", bool)


@composite
def native_unions(
    draw: DrawFn,
    include_strings=True,
    include_floats=True,
    include_nones=True,
    include_bytes=True,
    include_datetimes=True,
    include_objectids=False,
    include_literals=True,
) -> tuple[Any, Any]:
    types = [bool, int]
    strats = {bool: booleans(), int: integers()}
    if include_strings:
        types.append(str)
        strats[str] = text()
    if include_floats:
        types.append(float)
        strats[float] = floats(allow_nan=False)
    if include_nones:
        types.append(None)
        strats[None] = just(None)
    if include_bytes:
        types.append(bytes)
        strats[bytes] = binary()
    if include_datetimes:
        types.append(datetime)
        strats[datetime] = datetimes(
            min_value=datetime(1970, 1, 1), max_value=datetime(2038, 1, 1)
        )
    if include_objectids:
        types.append(ObjectId)
        strats[ObjectId] = builds(ObjectId)

    chosen_types = draw(sets(sampled_from(types), min_size=2))

    if include_literals:
        from typing import Literal

        # We can replace some of the types with 1+ literal types.
        if str in chosen_types:
            strat = draw(sampled_from(["leave", "literal", "newtype"]))
            if strat == "literal":
                chosen_types.remove(str)
                vals = draw(sets(text(), min_size=1, max_size=2))
                for lit in vals:
                    t = Literal[lit]
                    chosen_types.add(t)
                    strats[t] = just(lit)
            elif strat == "newtype":
                chosen_types.remove(str)
                chosen_types.add(NewStr)
                strats[NewStr] = strats.pop(str)
        if bool in chosen_types:
            strat = draw(sampled_from(["leave", "literal", "newtype"]))
            if strat == "literal":
                chosen_types.remove(bool)
                val = draw(booleans())
                t = Literal[val]
                chosen_types.add(t)
                strats[t] = just(val)
            elif strat == "newtype":
                chosen_types.remove(bool)
                chosen_types.add(NewBool)
                strats[NewBool] = strats.pop(bool)
        if int in chosen_types:
            strat = draw(sampled_from(["leave", "literal", "newtype"]))
            if strat == "literal":
                chosen_types.remove(int)
                vals = draw(sets(integers(), min_size=1, max_size=2))
                for val in vals:
                    t = Literal[val]
                    chosen_types.add(t)
                    strats[t] = just(val)
            elif strat == "newtype":
                # NewTypes instead.
                chosen_types.remove(int)
                chosen_types.add(NewInt)
                strats[NewInt] = strats.pop(int)

    return Union[tuple(chosen_types)], draw(one_of(*[strats[t] for t in chosen_types]))


@given(everythings())
def test_stdlib_json(everything: Everything):
    converter = json_make_converter()
    assert (
        converter.structure(
            json_loads(json_dumps(converter.unstructure(everything))), Everything
        )
        == everything
    )


@given(everythings())
def test_stdlib_json_converter(everything: Everything):
    converter = json_make_converter()
    assert converter.loads(converter.dumps(everything), Everything) == everything


@given(everythings())
def test_stdlib_json_converter_unstruct_collection_overrides(everything: Everything):
    converter = json_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@given(
    union_and_val=native_unions(include_bytes=False, include_datetimes=False),
    detailed_validation=...,
)
@settings(max_examples=1000)
def test_stdlib_json_unions(union_and_val: tuple, detailed_validation: bool):
    """Native union passthrough works."""
    converter = json_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(val, type) == val


@given(
    union_and_val=native_unions(include_strings=False, include_bytes=False),
    detailed_validation=...,
)
def test_stdlib_json_unions_with_spillover(
    union_and_val: tuple, detailed_validation: bool
):
    """Native union passthrough works and can handle spillover.

    The stdlib json converter cannot handle datetimes natively.
    """
    converter = json_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(converter.unstructure(val), type) == val


def test_stdlib_json_native_enums():
    """Bare, string and int enums are handled correctly."""
    converter = json_make_converter()
    assert (
        json_loads(converter.dumps(Everything.AnIntEnum.A))
        == Everything.AnIntEnum.A.value
    )
    assert (
        json_loads(converter.dumps(Everything.AStringEnum.A))
        == Everything.AStringEnum.A.value
    )
    assert (
        json_loads(converter.dumps(Everything.ABareEnum.B))
        == Everything.ABareEnum.B.value
    )


def test_stdlib_json_efficient_enum():
    """`str` and `int` enums are handled efficiently."""
    converter = json_make_converter()

    assert converter.get_unstructure_hook(Everything.AnIntEnum) == identity
    assert converter.get_unstructure_hook(Everything.AStringEnum) == identity
    assert converter.get_unstructure_hook(fields(Everything).a_literal) == identity


@given(
    everythings(
        min_int=-9223372036854775808, max_int=9223372036854775807, allow_inf=False
    )
)
def test_ujson(everything: Everything):
    from ujson import dumps as ujson_dumps
    from ujson import loads as ujson_loads

    converter = ujson_make_converter()
    raw = ujson_dumps(converter.unstructure(everything))
    assert converter.structure(ujson_loads(raw), Everything) == everything


@given(
    everythings(
        min_int=-9223372036854775808, max_int=9223372036854775807, allow_inf=False
    )
)
def test_ujson_converter(everything: Everything):
    converter = ujson_make_converter()
    raw = converter.dumps(everything)
    assert converter.loads(raw, Everything) == everything


@given(
    everythings(
        min_int=-9223372036854775808, max_int=9223372036854775807, allow_inf=False
    )
)
def test_ujson_converter_unstruct_collection_overrides(everything: Everything):
    converter = ujson_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@given(
    union_and_val=native_unions(include_bytes=False, include_datetimes=False),
    detailed_validation=...,
)
def test_ujson_unions(union_and_val: tuple, detailed_validation: bool):
    """Native union passthrough works."""
    converter = ujson_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(val, type) == val


def test_ujson_native_enums():
    """Bare, string and int enums are handled correctly."""
    converter = ujson_make_converter()
    assert (
        json_loads(converter.dumps(Everything.AnIntEnum.A))
        == Everything.AnIntEnum.A.value
    )
    assert (
        json_loads(converter.dumps(Everything.AStringEnum.A))
        == Everything.AStringEnum.A.value
    )
    assert (
        json_loads(converter.dumps(Everything.ABareEnum.B))
        == Everything.ABareEnum.B.value
    )


def test_ujson_efficient_enum():
    """Bare, `str` and `int` enums are handled efficiently."""
    converter = ujson_make_converter()

    assert converter.get_unstructure_hook(Everything.AnIntEnum) == identity
    assert converter.get_unstructure_hook(Everything.AStringEnum) == identity
    assert converter.get_unstructure_hook(fields(Everything).a_literal.type) == identity


@pytest.mark.skipif(NO_ORJSON, reason="orjson not available")
@given(
    everythings(
        min_int=-9223372036854775808, max_int=9223372036854775807, allow_inf=False
    ),
    booleans(),
)
def test_orjson(everything: Everything, detailed_validation: bool):
    from orjson import dumps as orjson_dumps
    from orjson import loads as orjson_loads

    from cattrs.preconf.orjson import make_converter as orjson_make_converter

    converter = orjson_make_converter(detailed_validation=detailed_validation)
    raw = orjson_dumps(converter.unstructure(everything))
    assert converter.structure(orjson_loads(raw), Everything) == everything


@pytest.mark.skipif(NO_ORJSON, reason="orjson not available")
@given(
    everythings(
        min_int=-9223372036854775808, max_int=9223372036854775807, allow_inf=False
    ),
    booleans(),
)
def test_orjson_converter(everything: Everything, detailed_validation: bool):
    from cattrs.preconf.orjson import make_converter as orjson_make_converter

    converter = orjson_make_converter(detailed_validation=detailed_validation)
    raw = converter.dumps(everything)
    assert converter.loads(raw, Everything) == everything


@pytest.mark.skipif(NO_ORJSON, reason="orjson not available")
@given(
    everythings(
        min_int=-9223372036854775808, max_int=9223372036854775807, allow_inf=False
    )
)
def test_orjson_converter_unstruct_collection_overrides(everything: Everything):
    from cattrs.preconf.orjson import make_converter as orjson_make_converter

    converter = orjson_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@pytest.mark.skipif(NO_ORJSON, reason="orjson not available")
@given(
    union_and_val=native_unions(include_bytes=False, include_datetimes=False),
    detailed_validation=...,
)
def test_orjson_unions(union_and_val: tuple, detailed_validation: bool):
    """Native union passthrough works."""
    from cattrs.preconf.orjson import make_converter as orjson_make_converter

    converter = orjson_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(val, type) == val


@pytest.mark.skipif(NO_ORJSON, reason="orjson not available")
def test_orjson_native_enums():
    """Bare, string and int enums are handled correctly."""
    from cattrs.preconf.orjson import make_converter as orjson_make_converter

    converter = orjson_make_converter()

    assert (
        json_loads(converter.dumps(Everything.AnIntEnum.A))
        == Everything.AnIntEnum.A.value
    )
    assert (
        json_loads(converter.dumps(Everything.AStringEnum.A))
        == Everything.AStringEnum.A.value
    )
    assert (
        json_loads(converter.dumps(Everything.ABareEnum.B))
        == Everything.ABareEnum.B.value
    )


@pytest.mark.skipif(NO_ORJSON, reason="orjson not available")
def test_orjson_efficient_enum():
    """Bare, `str` and `int` enums are handled efficiently."""
    from cattrs.preconf.orjson import make_converter as orjson_make_converter

    converter = orjson_make_converter()

    assert converter.get_unstructure_hook(Everything.AnIntEnum) == identity
    assert converter.get_unstructure_hook(Everything.AStringEnum) == identity
    assert converter.get_unstructure_hook(Everything.ABareEnum) == identity
    assert converter.get_unstructure_hook(fields(Everything).a_literal.type) == identity
    assert (
        converter.get_unstructure_hook(fields(Everything).a_literal_with_bare.type)
        == identity
    )


@given(everythings(min_int=-9223372036854775808, max_int=18446744073709551615))
def test_msgpack(everything: Everything):
    from msgpack import dumps as msgpack_dumps
    from msgpack import loads as msgpack_loads

    converter = msgpack_make_converter()
    raw = msgpack_dumps(converter.unstructure(everything))
    assert (
        converter.structure(msgpack_loads(raw, strict_map_key=False), Everything)
        == everything
    )


@given(everythings(min_int=-9223372036854775808, max_int=18446744073709551615))
def test_msgpack_converter(everything: Everything):
    converter = msgpack_make_converter()
    raw = converter.dumps(everything)
    assert converter.loads(raw, Everything, strict_map_key=False) == everything


@given(everythings(min_int=-9223372036854775808, max_int=18446744073709551615))
def test_msgpack_converter_unstruct_collection_overrides(everything: Everything):
    converter = msgpack_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@given(union_and_val=native_unions(include_datetimes=False), detailed_validation=...)
def test_msgpack_unions(union_and_val: tuple, detailed_validation: bool):
    """Native union passthrough works."""
    converter = msgpack_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(val, type) == val


def test_msgpack_native_enums():
    """Bare, string and int enums are handled correctly."""

    converter = msgpack_make_converter()

    assert converter.dumps(Everything.AnIntEnum.A) == converter.dumps(
        Everything.AnIntEnum.A.value
    )
    assert converter.dumps(Everything.AStringEnum.A) == converter.dumps(
        Everything.AStringEnum.A.value
    )
    assert converter.dumps(Everything.ABareEnum.B) == converter.dumps(
        Everything.ABareEnum.B.value
    )


def test_msgpack_efficient_enum():
    """`str` and `int` enums are handled efficiently."""
    converter = msgpack_make_converter()

    assert converter.get_unstructure_hook(Everything.AnIntEnum) == identity
    assert converter.get_unstructure_hook(Everything.AStringEnum) == identity
    assert converter.get_unstructure_hook(fields(Everything).a_literal.type) == identity


@given(
    everythings(
        min_int=-9223372036854775808,
        max_int=9223372036854775807,
        allow_null_bytes_in_keys=False,
        allow_datetime_microseconds=False,
    ),
    booleans(),
)
def test_bson(everything: Everything, detailed_validation: bool):
    from bson import decode as bson_loads
    from bson import encode as bson_dumps

    converter = bson_make_converter(detailed_validation=detailed_validation)
    raw = bson_dumps(
        converter.unstructure(everything), codec_options=CodecOptions(tz_aware=True)
    )
    assert (
        converter.structure(
            bson_loads(raw, codec_options=CodecOptions(tz_aware=True)), Everything
        )
        == everything
    )


@given(
    everythings(
        min_int=-9223372036854775808,
        max_int=9223372036854775807,
        allow_null_bytes_in_keys=False,
        allow_datetime_microseconds=False,
    ),
    booleans(),
)
def test_bson_converter(everything: Everything, detailed_validation: bool):
    converter = bson_make_converter(detailed_validation=detailed_validation)
    raw = converter.dumps(everything, codec_options=CodecOptions(tz_aware=True))
    assert (
        converter.loads(raw, Everything, codec_options=CodecOptions(tz_aware=True))
        == everything
    )


@given(
    everythings(
        min_int=-9223372036854775808,
        max_int=9223372036854775807,
        allow_null_bytes_in_keys=False,
        allow_datetime_microseconds=False,
    )
)
def test_bson_converter_unstruct_collection_overrides(everything: Everything):
    converter = bson_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@given(union_and_val=native_unions(include_objectids=True), detailed_validation=...)
def test_bson_unions(union_and_val: tuple, detailed_validation: bool):
    """Native union passthrough works."""
    converter = bson_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(val, type) == val


def test_bson_objectid():
    """BSON ObjectIds are supported by default."""
    converter = bson_make_converter()
    o = ObjectId()
    assert o == converter.structure(str(o), ObjectId)
    assert o == converter.structure(o, ObjectId)


def test_bson_native_enums():
    """Bare, string and int enums are handled correctly."""

    converter = bson_make_converter()

    assert converter.dumps({"a": Everything.AnIntEnum.A}) == converter.dumps(
        {"a": Everything.AnIntEnum.A.value}
    )
    assert converter.dumps({"a": Everything.AStringEnum.A}) == converter.dumps(
        {"a": Everything.AStringEnum.A.value}
    )
    assert converter.dumps({"a": Everything.ABareEnum.B}) == converter.dumps(
        {"a": Everything.ABareEnum.B.value}
    )


def test_bson_efficient_enum():
    """`str` and `int` enums are handled efficiently."""
    converter = bson_make_converter()

    assert converter.get_unstructure_hook(Everything.AnIntEnum) == identity
    assert converter.get_unstructure_hook(Everything.AStringEnum) == identity
    assert converter.get_unstructure_hook(fields(Everything).a_literal.type) == identity


@given(
    everythings(
        min_key_length=1,
        allow_null_bytes_in_keys=False,
        key_blacklist_characters=['"', "\\"],
        allow_control_characters_in_values=False,
    ),
    booleans(),
)
def test_tomlkit(everything: Everything, detailed_validation: bool):
    from tomlkit import dumps as tomlkit_dumps
    from tomlkit import loads as tomlkit_loads

    converter = tomlkit_make_converter(detailed_validation=detailed_validation)
    unstructured = converter.unstructure(everything)
    raw = tomlkit_dumps(unstructured)

    loaded = tomlkit_loads(raw)
    # Check if we're unstructuring dates to native toml dates
    assert isinstance(loaded["a_date"], date)

    assert converter.structure(loaded, Everything) == everything


@given(
    everythings(
        min_key_length=1,
        allow_null_bytes_in_keys=False,
        key_blacklist_characters=['"', "\\"],
        allow_control_characters_in_values=False,
    ),
    booleans(),
)
def test_tomlkit_converter(everything: Everything, detailed_validation: bool):
    converter = tomlkit_make_converter(detailed_validation=detailed_validation)
    raw = converter.dumps(everything)
    assert converter.loads(raw, Everything) == everything


@given(
    everythings(
        min_key_length=1,
        allow_null_bytes_in_keys=False,
        key_blacklist_characters=['"', "\\"],
        allow_control_characters_in_values=False,
    )
)
def test_tomlkit_converter_unstruct_collection_overrides(everything: Everything):
    converter = tomlkit_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@given(
    union_and_val=native_unions(
        include_nones=False, include_bytes=False, include_datetimes=False
    ),
    detailed_validation=...,
)
def test_tomlkit_unions(union_and_val: tuple, detailed_validation: bool):
    """Native union passthrough works."""
    converter = tomlkit_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(val, type) == val


def test_tomlkit_date_strings():
    """Dates represented as strings in toml work."""
    converter = tomlkit_make_converter()

    @define
    class A:
        a_date: date

    data = 'a_date = "2023-01-01"'
    assert converter.loads(data, A) == A(date(2023, 1, 1))


@given(
    everythings(
        allow_null_bytes_in_keys=False,
        key_blacklist_characters=['"', "\\"],
        allow_control_characters_in_values=False,
    ),
    booleans(),
)
def test_tomllib_converter(everything: Everything, detailed_validation: bool):
    converter = tomllib_make_converter(detailed_validation=detailed_validation)
    raw = converter.dumps(everything)

    assert converter.loads(raw, Everything) == everything


@given(
    everythings(
        allow_null_bytes_in_keys=False,
        key_blacklist_characters=['"', "\\"],
        allow_control_characters_in_values=False,
    ),
    booleans(),
)
def test_tomllib_converter_dumps(everything: Everything, detailed_validation: bool):
    converter = tomllib_make_converter(detailed_validation=detailed_validation)
    raw = converter.dumps(everything)
    assert converter.loads(raw, Everything) == everything


@given(
    everythings(
        allow_null_bytes_in_keys=False,
        key_blacklist_characters=['"', "\\"],
        allow_control_characters_in_values=False,
    )
)
def test_tomllib_converter_unstruct_collection_overrides(everything: Everything):
    converter = tomllib_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available")
@given(everythings(min_int=-9223372036854775808, max_int=18446744073709551615))
def test_cbor2(everything: Everything):
    from cbor2 import dumps as cbor2_dumps
    from cbor2 import loads as cbor2_loads

    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter

    converter = cbor2_make_converter()
    raw = cbor2_dumps(converter.unstructure(everything))
    assert converter.structure(cbor2_loads(raw), Everything) == everything


@pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available")
@given(everythings(min_int=-9223372036854775808, max_int=18446744073709551615))
def test_cbor2_converter(everything: Everything):
    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter

    converter = cbor2_make_converter()
    raw = converter.dumps(everything)
    assert converter.loads(raw, Everything) == everything


@pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available")
@given(everythings(min_int=-9223372036854775808, max_int=18446744073709551615))
def test_cbor2_converter_unstruct_collection_overrides(everything: Everything):
    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter

    converter = cbor2_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available")
@given(union_and_val=native_unions(include_datetimes=False), detailed_validation=...)
def test_cbor2_unions(union_and_val: tuple, detailed_validation: bool):
    """Native union passthrough works."""
    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter

    converter = cbor2_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(val, type) == val


@pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available")
def test_cbor2_native_enums():
    """Bare, string and int enums are handled correctly."""

    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter

    converter = cbor2_make_converter()

    assert converter.dumps(Everything.AnIntEnum.A) == converter.dumps(
        Everything.AnIntEnum.A.value
    )
    assert converter.dumps(Everything.AStringEnum.A) == converter.dumps(
        Everything.AStringEnum.A.value
    )
    assert converter.dumps(Everything.ABareEnum.B) == converter.dumps(
        Everything.ABareEnum.B.value
    )


@pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available")
def test_cbor2_efficient_enum():
    """`str` and `int` enums are handled efficiently."""
    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter

    converter = cbor2_make_converter()

    assert converter.get_unstructure_hook(Everything.AnIntEnum) == identity
    assert converter.get_unstructure_hook(Everything.AStringEnum) == identity
    assert converter.get_unstructure_hook(fields(Everything).a_literal.type) == identity


@pytest.mark.skipif(NO_MSGSPEC, reason="msgspec not available")
@given(everythings(allow_inf=False))
def test_msgspec_json_converter(everything: Everything):
    from cattrs.preconf.msgspec import make_converter as msgspec_make_converter

    converter = msgspec_make_converter()
    raw = converter.dumps(everything)
    assert converter.loads(raw, Everything) == everything


@pytest.mark.skipif(NO_MSGSPEC, reason="msgspec not available")
@given(everythings(allow_inf=False))
def test_msgspec_json_unstruct_collection_overrides(everything: Everything):
    """Ensure collection overrides work."""
    from cattrs.preconf.msgspec import make_converter as msgspec_make_converter

    converter = msgspec_make_converter(unstruct_collection_overrides={Set: sorted})
    raw = converter.unstructure(everything)
    assert raw["a_set"] == sorted(raw["a_set"])
    assert raw["a_mutable_set"] == sorted(raw["a_mutable_set"])
    assert raw["a_frozenset"] == sorted(raw["a_frozenset"])


@pytest.mark.skipif(NO_MSGSPEC, reason="msgspec not available")
@given(
    union_and_val=native_unions(include_datetimes=False, include_bytes=False),
    detailed_validation=...,
)
def test_msgspec_json_unions(union_and_val: tuple, detailed_validation: bool):
    """Native union passthrough works."""
    from cattrs.preconf.msgspec import make_converter as msgspec_make_converter

    converter = msgspec_make_converter(detailed_validation=detailed_validation)
    type, val = union_and_val

    assert converter.structure(val, type) == val


@pytest.mark.skipif(NO_MSGSPEC, reason="msgspec not available")
def test_msgspec_native_enums():
    """Bare, string and int enums are handled correctly."""
    from cattrs.preconf.msgspec import make_converter as msgspec_make_converter

    converter = msgspec_make_converter()

    assert converter.dumps(Everything.AnIntEnum.A) == converter.dumps(
        Everything.AnIntEnum.A.value
    )
    assert converter.dumps(Everything.AStringEnum.A) == converter.dumps(
        Everything.AStringEnum.A.value
    )
    assert converter.dumps(Everything.ABareEnum.B) == converter.dumps(
        Everything.ABareEnum.B.value
    )


@pytest.mark.skipif(NO_MSGSPEC, reason="msgspec not available")
def test_msgspec_efficient_enum():
    """Bare, `str` and `int` enums are handled efficiently."""
    from cattrs.preconf.msgspec import make_converter as msgspec_make_converter

    converter = msgspec_make_converter()

    assert converter.get_unstructure_hook(Everything.AnIntEnum) == identity
    assert converter.get_unstructure_hook(Everything.AStringEnum) == identity
    assert converter.get_unstructure_hook(Everything.ABareEnum) == identity
    assert converter.get_unstructure_hook(fields(Everything).a_literal.type) == identity
    assert (
        converter.get_unstructure_hook(fields(Everything).a_literal_with_bare.type)
        == identity
    )


@pytest.mark.parametrize(
    "converter_factory",
    [
        bson_make_converter,
        json_make_converter,
        msgpack_make_converter,
        tomlkit_make_converter,
        ujson_make_converter,
        pyyaml_make_converter,
    ],
)
def test_literal_dicts(converter_factory: Callable[[], Converter]):
    """Dicts with keys that aren't subclasses of `type` work."""
    converter = converter_factory()

    assert converter.structure({"a": 1}, Dict[Literal["a"], int]) == {"a": 1}
    assert converter.unstructure({"a": 1}, Dict[Literal["a"], int]) == {"a": 1}


@pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available")
def test_literal_dicts_cbor2():
    """Dicts with keys that aren't subclasses of `type` work."""
    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter

    test_literal_dicts(cbor2_make_converter)


@pytest.mark.skipif(NO_ORJSON, reason="orjson not available")
def test_literal_dicts_orjson():
    """Dicts with keys that aren't subclasses of `type` work."""
    from cattrs.preconf.orjson import make_converter as orjson_make_converter

    test_literal_dicts(orjson_make_converter)


@pytest.mark.skipif(NO_MSGSPEC, reason="msgspec not available")
def test_literal_dicts_msgspec():
    """Dicts with keys that aren't subclasses of `type` work."""
    from cattrs.preconf.msgspec import make_converter as msgspec_make_converter

    test_literal_dicts(msgspec_make_converter)


def test_literal_dicts_tomllib():
    """Dicts with keys that aren't subclasses of `type` work."""
    test_literal_dicts(tomllib_make_converter)


# These converters stringify keys themselves. JSON and ujson do it in the encoder.
stringifying_converters = [
    pytest.param(bson_make_converter, id="bson"),
    pytest.param(tomlkit_make_converter, id="tomlkit"),
    pytest.param(tomllib_make_converter, id="tomllib"),
    pytest.param(
        None if NO_ORJSON else orjson_make_converter,
        marks=pytest.mark.skipif(NO_ORJSON, reason="orjson not available"),
        id="orjson",
    ),
]


@pytest.mark.parametrize("converter_factory", stringifying_converters)
def test_typeddict_extra_fields(converter_factory):
    """Extra fields of a TypedDict subtype also need to be unstructured."""

    class Row(TypedDict):
        number: int

    class TaggedRow(Row):
        tags: set[str]

    converter = converter_factory()
    raw = converter.dumps(TaggedRow(number=1, tags={"tag"}), Row)
    assert converter.loads(raw, dict) == {"number": 1, "tags": ["tag"]}


@pytest.mark.parametrize("converter_factory", stringifying_converters)
def test_mapping_keys_skip_bool_fallback(converter_factory):
    """Stringifying a key or omitting a field doesn't need a bool value hook."""

    class Row(TypedDict, total=False):
        flag: bool
        number: int

    converter = converter_factory(
        unstructure_fallback_factory={int: identity}.__getitem__
    )
    assert converter.loads(converter.dumps({True: 1}), dict) == {"True": 1}
    assert converter.loads(converter.dumps({"number": 1}, Row), dict) == {"number": 1}


string_key_converters = pytest.mark.parametrize(
    "converter_factory",
    [
        *stringifying_converters,
        pytest.param(json_make_converter, id="json"),
        pytest.param(ujson_make_converter, id="ujson"),
    ],
)


@string_key_converters
def test_copied_mapping_fallback(converter_factory):
    """Both fallback factories still apply to mapping values on a copy."""
    converter = converter_factory(
        unstructure_fallback_factory={Decimal: str, bool: identity}.__getitem__,
        structure_fallback_factory={Decimal: lambda v, _: Decimal(v)}.__getitem__,
    ).copy()
    amount = Decimal("9007199254740993.00")
    raw = converter.dumps({"amount": amount})
    assert converter.loads(raw, dict) == {"amount": str(amount)}
    raw = converter.dumps({False: amount}, dict[bool, Decimal])
    assert converter.loads(raw, dict[bool, Decimal]) == {False: amount}


@string_key_converters
@pytest.mark.parametrize("detailed_validation", [True, False])
def test_mapping_keys_roundtrip(converter_factory, detailed_validation: bool):
    """Both boolean keys and the datetime offset survive serialization."""

    @define
    class Example:
        flags: dict[bool, int]
        times: dict[datetime, int]

    converter = converter_factory(detailed_validation=detailed_validation)
    original = Example(
        {True: 1, False: 2}, {datetime(2024, 1, 2, tzinfo=timezone.utc): 3}
    )
    assert converter.loads(converter.dumps(original), Example) == original


@string_key_converters
def test_custom_mapping_keys(converter_factory):
    """Use the copy's own hooks for both keys and values."""
    converter = converter_factory().copy(detailed_validation=False)
    converter.register_structure_hook(str, lambda v, _: v.upper())
    assert converter.structure({"false": "value"}, dict[bool, str]) == {False: "VALUE"}

    converter.register_structure_hook(bool, lambda v, _: {"yes": True, "no": False}[v])
    converter.register_structure_hook(datetime, lambda v, t: t.strptime(v, "%d/%m/%Y"))
    assert converter.structure({"no": "value"}, dict[bool, str]) == {False: "VALUE"}
    assert converter.structure({"02/01/2024": 1}, dict[datetime, int]) == {
        datetime(2024, 1, 2): 1
    }


@string_key_converters
@pytest.mark.skipif(sys.version_info < (3, 11), reason="Generic TypedDicts need 3.11+")
def test_generic_typeddict_keys(converter_factory: Callable[..., Converter]):
    """A generic TypedDict keeps its field names and required fields."""
    T = TypeVar("T")
    U = TypeVar("U")

    class Row(TypedDict, Generic[T, U]):
        flag: T
        value: U

    converter = converter_factory(detailed_validation=False)
    row = {"flag": False, "value": 1}
    assert converter.structure(row, Row[bool, int]) == row
    with pytest.raises(KeyError, match="flag"):
        converter.structure({"value": 1}, Row[bool, int])


def test_bool_mapping_types():
    """Preserve the mapping type and its value conversions."""
    converter = json_make_converter()
    assert converter.structure({"false": "2"}, Mapping[bool, int]) == {False: 2}
    counts = converter.structure({"false": "2"}, Counter[bool])
    assert isinstance(counts, Counter)
    assert counts == {False: 2}
    flags = converter.structure({"true": "1"}, defaultdict[bool, int])
    assert flags.default_factory is int
    assert flags == {True: 1}


def test_datetime_mapping_values_still_require_native_datetimes():
    """TOML's datetime validator still applies to mapping values."""
    converter = tomllib_make_converter(detailed_validation=False)
    dt = datetime(2024, 1, 2)
    assert converter.structure({dt: dt}, dict[datetime, datetime]) == {dt: dt}
    assert converter.structure({str(dt): dt}, dict[datetime, datetime]) == {dt: dt}
    with pytest.raises(CattrsError, match="Expected datetime"):
        converter.structure({str(dt): str(dt)}, dict[datetime, datetime])


@pytest.mark.parametrize(
    ("key_type", "valid_key"), [(bool, "false"), (datetime, "2024-01-02T03:04:05")]
)
def test_mapping_key_validation(key_type: type, valid_key: str):
    """Detailed errors identify the original keys and the declared target types."""
    converter = tomllib_make_converter(detailed_validation=True)
    with pytest.raises(IterableValidationError) as exc:
        converter.structure({"invalid": 1, valid_key: "bad value"}, dict[key_type, int])

    assert transform_error(exc.value) == [
        f"invalid value for type, expected {key_type.__name__} @ $['invalid']",
        f"invalid value for type, expected int @ $[{valid_key!r}]",
    ]


def test_bool_mapping_key_destringifies_both_cases():
    """Bool keys accept both spellings while values keep bool() semantics."""
    converter = json_make_converter(detailed_validation=False)
    for true, false in ((True, False), ("True", "False"), ("true", "false")):
        assert converter.structure({true: "", false: "False"}, dict[bool, bool]) == {
            True: False,
            False: True,
        }
    with pytest.raises(ValueError, match="Cannot structure"):
        converter.structure({"not a bool": 1}, dict[bool, int])


@pytest.fixture
def set_timezone(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[str], None]]:
    """Set the process timezone for the duration of a test."""

    def setter(tz: str) -> None:
        monkeypatch.setenv("TZ", tz)
        time.tzset()

    yield setter
    monkeypatch.undo()
    time.tzset()


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="tzset not available")
@pytest.mark.parametrize("converter_factory", [msgpack_make_converter])
def test_naive_datetimes_are_unstructured_as_utc(
    converter_factory: Callable[[], Converter], set_timezone: Callable[[str], None]
):
    """Naive datetimes are unstructured as UTC, not as local time.

    `datetime.timestamp` reads a naive datetime as local time, so without an
    explicit assumption the value on the wire would depend on the timezone of
    the machine doing the unstructuring. The structure hook reads timestamps
    back as UTC, so UTC is what the unstructure hook has to assume.
    """
    naive = datetime(2026, 8, 25, 12, 30)
    expected = naive.replace(tzinfo=timezone.utc).timestamp()

    for tz in ["UTC", "Asia/Tokyo", "America/Toronto"]:
        set_timezone(tz)
        assert converter_factory().unstructure(naive) == expected


@pytest.mark.skipif(NO_CBOR2, reason="cbor2 not available")
@pytest.mark.skipif(not hasattr(time, "tzset"), reason="tzset not available")
def test_naive_datetimes_are_unstructured_as_utc_cbor2(
    set_timezone: Callable[[str], None],
):
    """Naive datetimes are unstructured as UTC, not as local time."""
    from cattrs.preconf.cbor2 import make_converter as cbor2_make_converter

    test_naive_datetimes_are_unstructured_as_utc(cbor2_make_converter, set_timezone)
