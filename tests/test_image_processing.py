import io

from PIL import Image

from utils.image_processing import (
    MAX_IMAGE_BYTES,
    compress_lossy_jpeg,
    inspect_image,
    optimize_lossless,
)


def _png_image():
    output = io.BytesIO()
    Image.new("RGB", (64, 48), color=(30, 120, 200)).save(output, format="PNG")
    return output.getvalue()


def test_lossless_optimization_never_expands_or_changes_dimensions():
    original = _png_image()

    optimized, metadata = optimize_lossless(original)

    assert len(optimized) <= len(original)
    assert metadata["format"] == "PNG"
    assert (metadata["width"], metadata["height"]) == ("64", "48")


def test_lossy_jpeg_candidate_is_decodable_and_keeps_dimensions():
    original = _png_image()

    candidate, metadata = compress_lossy_jpeg(original, 85)

    assert inspect_image(candidate)["format"] == "JPEG"
    assert metadata["width"] == "64"
    assert metadata["height"] == "48"


def test_image_size_limit_is_reported():
    try:
        inspect_image(b"x" * (MAX_IMAGE_BYTES + 1))
    except ValueError as error:
        assert "50 MiB" in str(error)
    else:
        raise AssertionError("Oversized image data should be rejected.")
