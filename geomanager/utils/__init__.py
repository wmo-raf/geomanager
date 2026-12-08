import json
import math
from uuid import UUID

from django.utils.translation import gettext_lazy as _


class UUIDEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, UUID):
            # if the obj is uuid, we simply return the value of uuid
            return str(obj)
        return json.JSONEncoder.default(self, obj)


DATE_FORMAT_CHOICES = (
    ("yyyy-MM-dd HH:mm", _("Hour minute:second - (E.g 2023-01-01 00:00)")),
    ("yyyy-MM-dd", _("Day - (E.g 2023-01-01)")),
    ("pentadal", _("Pentadal - (E.g Jan 2023 - P1 1-5th)")),
    ("dekadal", _("Dekadal - (E.g Jan 2023 - D1 1-10th)")),
    ("yyyy-MM", _("Month number - (E.g 2023-01)")),
    ("MMMM yyyy", _("Month name - (E.g January 2023)")),
    ("yyyy", _("Year - (E.g 2023)")),
)


def significant_digits(step, number):
    """
    This function calculates the number of significant digits to keep after the decimal
    point based on a given step value.

    Args:
        step: The minimum absolute difference between two values considered significant.
        number: The number to analyze.


    Returns:
        The number of significant digits to keep.
    """
    if number == 0:
        return 1  # Handle zero case

    # Convert the number to absolute value and handle negatives
    abs_number = abs(number)
    # Get the integer part (number of leading zeros not considered significant)
    exponent = int(math.floor(math.log10(abs_number)))

    # If the number is less than 1 (between 0 and 1), consider the leading zero
    if abs_number < 1:
        exponent -= 1

    # Calculate significant digits based on exponent and step
    sign_digits = max(0, exponent + 1)  # At least 1 significant digit
    if step > 0:
        sign_digits = max(sign_digits, int(math.ceil(math.log10(abs_number) / math.log10(step))))

    return sign_digits


def round_to_precision(precision=None):
    """
    This function creates and returns another function that rounds numbers to a specified precision.

    Args:
        precision: The desired number of decimal places for rounding (optional).

    Returns:
        A function that rounds numbers to the specified precision.
    """
    if precision is None:
        def inner(n):
            return n  # No rounding if precision is not specified

        return inner

    multiplier = 10 ** precision

    def inner(n):
        """
        Inner function that performs rounding based on the multiplier.
        """
        return round(n * multiplier) / multiplier

    return inner


# Size of the palette generated for custom raster style colors.
# large_image's "discrete" scheme spreads a palette evenly between the style's min and max,
# and picks a color with floor((value - min) / (max - min) * len(palette)).
# See large_image.tilesource.base.TileSource._applyStyle
STEP_PALETTE_SIZE = 256

# Small nudge (in palette slots) so that a value sitting exactly on a threshold keeps its slot
# even if the renderer's arithmetic (e.g. float32 rasters) rounds slightly differently from ours.
_PALETTE_INDEX_TOLERANCE = 1e-6


def palette_index_for_value(value, min_value, max_value, size=STEP_PALETTE_SIZE):
    """
    Return the palette index that large_image's "discrete" scheme will use for a value.

    Args:
        value: The data value.
        min_value: The style's minimum value.
        max_value: The style's maximum value.
        size: Number of colors in the palette.

    Returns:
        The palette index, clamped to the range [0, size - 1], as the renderer does.
    """
    delta = max_value - min_value if max_value != min_value else 1
    index = math.floor((value - min_value) / delta * size + _PALETTE_INDEX_TOLERANCE)
    return min(max(index, 0), size - 1)


def build_step_palette(min_value, max_value, thresholds, rest_color, size=STEP_PALETTE_SIZE):
    """
    Build a palette for large_image's "discrete" scheme from threshold/color pairs.

    Each color is assigned to values less than or equal to its threshold, and greater than the
    previous threshold. Values above the last threshold get the rest color.

    Args:
        min_value: The style's minimum value.
        max_value: The style's maximum value.
        thresholds: Iterable of (threshold, color) pairs.
        rest_color: Color for values above the last threshold.
        size: Number of colors in the palette.

    Returns:
        A list of `size` colors.
    """
    slots = [
        (palette_index_for_value(threshold, min_value, max_value, size), color)
        for threshold, color in sorted(thresholds, key=lambda item: item[0])
    ]

    palette = []
    for index in range(size):
        color = next((slot_color for slot, slot_color in slots if index <= slot), rest_color)
        palette.append(color)

    return palette
