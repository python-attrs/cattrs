"""Opt-in type validation when unstructuring values."""

from collections.abc import Callable
from typing import Any, get_origin

from typing_extensions import is_protocol, is_typeddict

from ..converters import BaseConverter


def _checked_hook(cl: type, hook: Callable[[Any], Any]) -> Callable[[Any], Any]:
    def checked(value: Any) -> Any:
        if not isinstance(value, cl):
            raise TypeError(
                f"Expected {cl.__qualname__}, got {type(value).__qualname__}"
            )
        return hook(value)

    return checked


def validate_unstructure(converter: BaseConverter, *types: type) -> None:
    """Validate instances of selected runtime classes before unstructuring.

    Existing unstructure hooks for the selected classes are preserved for valid
    inputs. Validation uses isinstance, so subclasses are accepted. Hook
    registration follows the converter's usual class-based dispatch rules.

    :param converter: The converter to configure.
    :param types: Concrete classes to validate (not protocols or typing forms).

    Apply the strategy after registering custom hooks and before generating or
    retaining hooks for containing classes. Validation checks only the selected
    type at each invocation, not every value recursively.
    """
    for cl in types:
        if (
            get_origin(cl) is not None
            or not isinstance(cl, type)
            or cl is Any
            or is_protocol(cl)
            or is_typeddict(cl)
        ):
            raise TypeError("Expected a concrete runtime class")

    # Resolve all original hooks before changing dispatch, so a registered
    # base-class hook cannot replace the original hook for a selected subclass.
    hooks = [(cl, converter.get_unstructure_hook(cl)) for cl in dict.fromkeys(types)]
    for cl, hook in hooks:
        converter.register_unstructure_hook(cl, _checked_hook(cl, hook))
