import base64

import pytest

from roundtable.providers.base import ProviderError
from roundtable.providers.chat_images import picture_from_message


def test_picture_is_read_from_the_chat_answer():
    png = b"\x89PNG\r\n\x1a\nfake"

    class Msg:
        images = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()}}]

    class Extra:
        images = None
        model_extra = {"images": [{"image_url": {"url": "data:image/webp;base64," + base64.b64encode(b"w").decode()}}]}

    assert picture_from_message(Msg()) == (png, "png")
    assert picture_from_message(Extra()) == (b"w", "webp")

    class Empty:
        images = []
        model_extra = {}

    with pytest.raises(ProviderError):
        picture_from_message(Empty())


def test_a_refused_see_through_background_is_asked_again_with_the_key_colour(monkeypatch):
    """OpenRouter's GPT image endpoint said 'background "transparent" is not supported' (29 November 2026):
    the picture is asked for once more with the plain key colour and cut out here, not failed."""
    from roundtable.providers import chat_images as ci

    calls = []

    def fake(self, model, prompt, options, transparent, how):
        calls.append(how)
        if how == "model":
            raise ProviderError('openrouter_images: bad request (background "transparent" is not supported by '
                                'this endpoint. Accepted: auto, opaque)')
        return b"png", "png", ci.Usage(cost_usd=0.2)

    monkeypatch.setattr(ci.ChatImagesProvider, "_generate", fake)
    p = ci.ChatImagesProvider.__new__(ci.ChatImagesProvider)
    p.name = "openrouter_images"
    data, ext, u = p.generate("openai/gpt-5.4-image-2", "a desk", {"transparent": True, "transparent_native": True})
    assert calls == ["model", "cut-out"] and data == b"png"
