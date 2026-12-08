"""Tests for raster style custom color palettes (geomanager.models.raster_style, geomanager.utils)."""
import math
import os
import random
import tempfile
import unittest

from geomanager.utils import STEP_PALETTE_SIZE, build_step_palette, palette_index_for_value

# GDAL writes an .aux.xml metadata file next to a raster when it closes it. The render test's
# temporary folder is already gone by then, which makes GDAL print warnings, so turn those files off.
os.environ.setdefault("GDAL_PAM_ENABLED", "NO")

try:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    import large_image
    import large_image_source_rasterio
except ImportError:  # pragma: no cover
    large_image_source_rasterio = None

CLASS_COLORS = ["#ff0000", "#00ff00", "#0000ff", "#ffff00", "#00ffff", "#ff00ff"]
REST_COLOR = "#000000"


def hex_to_rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def discrete_color(value, min_value, max_value, palette):
    """Pure-python copy of the color lookup in large_image's "discrete" scheme."""
    delta = max_value - min_value if max_value != min_value else 1
    band = (value - min_value) / delta
    index = min(max(math.floor(band * len(palette)), 0), len(palette) - 1)
    return palette[index]


class BuildStepPaletteTest(unittest.TestCase):
    def test_palette_size(self):
        palette = build_step_palette(0, 6, [(3, "#ff0000")], REST_COLOR)
        self.assertEqual(len(palette), STEP_PALETTE_SIZE)

    def test_values_above_last_threshold_get_rest_color(self):
        palette = build_step_palette(0, 10, [(5, "#ff0000")], REST_COLOR)
        self.assertEqual(discrete_color(7, 0, 10, palette), REST_COLOR)
        self.assertEqual(discrete_color(10, 0, 10, palette), REST_COLOR)

    def test_threshold_order_does_not_matter(self):
        thresholds = list(zip(range(1, 7), CLASS_COLORS))
        shuffled = thresholds[::-1]
        self.assertEqual(
            build_step_palette(0, 6, thresholds, REST_COLOR),
            build_step_palette(0, 6, shuffled, REST_COLOR),
        )

    def test_index_is_clamped(self):
        self.assertEqual(palette_index_for_value(-5, 0, 10), 0)
        self.assertEqual(palette_index_for_value(10, 0, 10), STEP_PALETTE_SIZE - 1)
        self.assertEqual(palette_index_for_value(50, 0, 10), STEP_PALETTE_SIZE - 1)

    def test_values_on_thresholds_get_their_own_color(self):
        # Many random styles, as long as no two thresholds share a palette slot
        rng = random.Random(0)
        for _ in range(2000):
            min_value = rng.randint(-50, 50)
            max_value = min_value + rng.randint(1, 500)
            thresholds = sorted(rng.sample(range(min_value, max_value + 1), min(rng.randint(1, 12),
                                                                                  max_value - min_value + 1)))
            slots = [palette_index_for_value(t, min_value, max_value) for t in thresholds]
            if len(set(slots)) != len(slots):
                continue

            pairs = [(t, f"#{i:06x}") for i, t in enumerate(thresholds)]
            palette = build_step_palette(min_value, max_value, pairs, REST_COLOR)
            for threshold, color in pairs:
                self.assertEqual(discrete_color(threshold, min_value, max_value, palette), color,
                                 msg=f"min={min_value} max={max_value} threshold={threshold}")


@unittest.skipIf(large_image_source_rasterio is None, "large_image rasterio source not installed")
class RenderCategoricalRasterTest(unittest.TestCase):
    """
    Render through large_image itself, as the tile views do.
    Reproduces https://github.com/wmo-raf/geomanager/issues/50
    """

    def render(self, data, min_value, max_value):
        thresholds = list(zip(range(1, 7), CLASS_COLORS))
        style = {
            "bands": [
                {
                    "band": 1,
                    "min": min_value,
                    "max": max_value,
                    "palette": build_step_palette(min_value, max_value, thresholds, REST_COLOR),
                    "scheme": "discrete",
                }
            ]
        }

        with tempfile.TemporaryDirectory() as tmp_dir:
            path = os.path.join(tmp_dir, "classes.tif")
            with rasterio.open(path, "w", driver="GTiff", height=data.shape[0], width=data.shape[1], count=1,
                               dtype=data.dtype, crs="EPSG:4326",
                               transform=from_origin(0, data.shape[0], 1, 1)) as dst:
                dst.write(data, 1)

            source = large_image_source_rasterio.open(path, style=style)
            rendered, _ = source.getRegion(format=large_image.constants.TILE_FORMAT_NUMPY)
        return rendered

    def assert_classes_rendered(self, dtype, min_value, max_value):
        data = np.array([[1, 2, 3], [4, 5, 6]], dtype=dtype)
        rendered = self.render(data, min_value, max_value)
        for (row, col), value in np.ndenumerate(data):
            expected = hex_to_rgb(CLASS_COLORS[int(value) - 1])
            self.assertEqual(tuple(int(c) for c in rendered[row, col, :3]), expected,
                             msg=f"class {int(value)} ({dtype}, min={min_value}, max={max_value})")

    def test_six_classes(self):
        for dtype in ("uint8", "int16", "float32", "float64"):
            for min_value, max_value in ((0, 6), (1, 6), (0, 10), (0, 100)):
                self.assert_classes_rendered(dtype, min_value, max_value)


if __name__ == "__main__":
    unittest.main()
