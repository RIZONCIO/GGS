"""Memory-only image inspection and conservative compression helpers."""

import io
import warnings

from PIL import Image, ImageOps

MAX_IMAGE_BYTES = 50 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000


def _open_image(data):
    if not data:
        raise ValueError("O arquivo de imagem está vazio.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("A imagem excede o limite de importação de 50 MiB.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(io.BytesIO(data)) as source:
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise ValueError("A imagem excede o limite de 40 megapixels.")
                if getattr(source, "n_frames", 1) > 1:
                    raise ValueError(
                        "Imagens animadas não são suportadas pela galeria."
                    )
                source.load()
                image_format = source.format
                processed = ImageOps.exif_transpose(source.copy())
                processed.format = image_format
                return processed
        except Image.DecompressionBombError as error:
            raise ValueError("A imagem excede o limite de pixels permitido.") from error
        except Image.DecompressionBombWarning as error:
            raise ValueError("A imagem excede o limite de pixels permitido.") from error
        except OSError as error:
            raise ValueError("O arquivo não é uma imagem válida ou está corrompido.") from error


def inspect_image(data):
    with _open_image(data) as image:
        return {
            "format": image.format or "Desconhecido",
            "width": str(image.width),
            "height": str(image.height),
            "size": str(len(data)),
        }


def optimize_lossless(data, preserve_metadata=True):
    with _open_image(data) as image:
        image_format = image.format
        if image_format not in {"PNG", "WEBP"}:
            return data, inspect_image(data)

        output = io.BytesIO()
        options = {"optimize": True}
        if image_format == "WEBP":
            options = {"lossless": True, "method": 6}
        save_options = {}
        for key in ("icc_profile", "exif"):
            if preserve_metadata and key in image.info:
                save_options[key] = image.info[key]
        image.save(output, format=image_format, **options, **save_options)
        candidate = output.getvalue()
        if len(candidate) >= len(data):
            candidate = data
    return candidate, inspect_image(candidate)


def compress_lossy_jpeg(data, quality, preserve_metadata=True):
    if not 35 <= int(quality) <= 95:
        raise ValueError("A qualidade JPEG deve estar entre 35 e 95.")
    with _open_image(data) as original:
        image_info = dict(original.info)
        if original.mode in ("RGBA", "LA") or "transparency" in original.info:
            rgba = original.convert("RGBA")
            background = Image.new("RGB", rgba.size, "white")
            background.paste(rgba, mask=rgba.getchannel("A"))
            image = background
            rgba.close()
        else:
            image = original.convert("RGB")

        image.info.update(image_info)
        save_options = {"quality": int(quality), "optimize": True}
        for key in ("icc_profile", "exif", "dpi"):
            if preserve_metadata and key in image_info:
                save_options[key] = image_info[key]
        output = io.BytesIO()
        image.save(output, format="JPEG", **save_options)
        candidate = output.getvalue()
        image.close()
    return candidate, inspect_image(candidate)
