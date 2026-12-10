import importlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _ensure_stub_dependencies():
    """Install lightweight module stubs only when third-party packages are absent."""
    if "dotenv" not in sys.modules:
        try:
            import dotenv  # noqa: F401
        except ImportError:
            mod = types.ModuleType("dotenv")
            mod.load_dotenv = lambda *a, **kw: False
            sys.modules["dotenv"] = mod

    if "openai" not in sys.modules:
        try:
            import openai  # noqa: F401
        except ImportError:
            mod = types.ModuleType("openai")
            mod.OpenAI = MagicMock()
            sys.modules["openai"] = mod

    if "urlextract" not in sys.modules:
        try:
            import urlextract  # noqa: F401
        except ImportError:
            mod = types.ModuleType("urlextract")

            class _URLExtract:
                def find_urls(self, text):
                    return [tok for tok in text.split() if tok.startswith(("http://", "https://"))]

            mod.URLExtract = _URLExtract
            sys.modules["urlextract"] = mod

    if "cloudinary" not in sys.modules:
        try:
            import cloudinary  # noqa: F401
        except ImportError:
            c_mod = types.ModuleType("cloudinary")
            c_mod.config = MagicMock()
            c_up = types.ModuleType("cloudinary.uploader")
            c_up.upload = MagicMock(return_value={"secure_url": "https://res.cloudinary.com/demo/img.jpg"})
            c_ut = types.ModuleType("cloudinary.utils")
            c_ut.cloudinary_url = MagicMock(return_value=("https://res.cloudinary.com/demo/opt.jpg", {}))
            sys.modules["cloudinary"] = c_mod
            sys.modules["cloudinary.uploader"] = c_up
            sys.modules["cloudinary.utils"] = c_ut

    if "PIL" not in sys.modules:
        try:
            import PIL.Image  # noqa: F401
        except ImportError:
            pil_mod = types.ModuleType("PIL")
            img_mod = types.ModuleType("PIL.Image")
            img_mod.open = MagicMock()
            pil_mod.Image = img_mod
            sys.modules["PIL"] = pil_mod
            sys.modules["PIL.Image"] = img_mod

    if "flask" not in sys.modules:
        try:
            import flask  # noqa: F401
        except ImportError:
            flask_mod = types.ModuleType("flask")

            class _AbortException(Exception):
                def __init__(self, code):
                    super().__init__(f"HTTP {code}")
                    self.code = code

            class _FakeRequest:
                headers = {}
                _data = ""

                def get_data(self, as_text=False):
                    return self._data

            class _FakeFlask:
                def __init__(self, name):
                    self.name = name
                    self.logger = MagicMock()
                    self.routes = {}

                def route(self, path, methods=None):
                    def decorator(fn):
                        self.routes[path] = fn
                        return fn

                    return decorator

                def run(self, *a, **kw):
                    pass

            def _abort(code):
                raise _AbortException(code)

            flask_mod.Flask = _FakeFlask
            flask_mod.abort = _abort
            flask_mod.request = _FakeRequest()
            flask_mod._AbortException = _AbortException
            sys.modules["flask"] = flask_mod

    if "linebot" not in sys.modules:
        try:
            import linebot.v3  # noqa: F401
        except ImportError:
            lb = types.ModuleType("linebot")
            v3 = types.ModuleType("linebot.v3")
            exc = types.ModuleType("linebot.v3.exceptions")
            msg = types.ModuleType("linebot.v3.messaging")
            wh = types.ModuleType("linebot.v3.webhooks")

            class _InvalidSignatureError(Exception):
                pass

            class _WebhookHandler:
                def __init__(self, secret):
                    self.secret = secret
                    self.handlers = {}

                def add(self, event_cls, message=None):
                    def decorator(fn):
                        self.handlers[message] = fn
                        return fn

                    return decorator

                def handle(self, body, signature):
                    pass

            class _DataObj:
                def __init__(self, **kwargs):
                    for k, v in kwargs.items():
                        setattr(self, k, v)

            class _FlexContainer:
                @classmethod
                def from_json(cls, raw):
                    return json.loads(raw)

            class _ApiClient:
                def __init__(self, config):
                    self.config = config

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            v3.WebhookHandler = _WebhookHandler
            exc.InvalidSignatureError = _InvalidSignatureError

            msg.ApiClient = _ApiClient
            msg.Configuration = _DataObj
            msg.FlexContainer = _FlexContainer
            msg.FlexMessage = _DataObj
            msg.MessagingApi = MagicMock()
            msg.MessagingApiBlob = MagicMock()
            msg.ReplyMessageRequest = _DataObj
            msg.ShowLoadingAnimationRequest = _DataObj
            msg.TextMessage = _DataObj

            wh.MessageEvent = type("MessageEvent", (), {})
            wh.TextMessageContent = type("TextMessageContent", (), {})
            wh.ImageMessageContent = type("ImageMessageContent", (), {})

            sys.modules["linebot"] = lb
            sys.modules["linebot.v3"] = v3
            sys.modules["linebot.v3.exceptions"] = exc
            sys.modules["linebot.v3.messaging"] = msg
            sys.modules["linebot.v3.webhooks"] = wh


_ensure_stub_dependencies()
ai_module = importlib.import_module("ai_module")
index = importlib.import_module("index")


def _fake_completion(payload_str: str):
    msg = types.SimpleNamespace(content=payload_str)
    choice = types.SimpleNamespace(message=msg)
    return types.SimpleNamespace(choices=[choice])


class TestAiModule(unittest.TestCase):
    def setUp(self):
        self.mock_client = MagicMock()
        ai_module.client = self.mock_client

    def tearDown(self):
        ai_module.client = None

    def test_factcheck_text_without_urls_succeeds(self):
        self.mock_client.chat.completions.create.return_value = _fake_completion(
            json.dumps({
                "misinformation_probability": 0.85,
                "short_description": "ข้อความอ้างว่าดื่มน้ำมะนาวรักษาทุกโรค",
                "short_clarification": "ไม่มีหลักฐานทางวิทยาศาสตร์รองรับ",
            })
        )
        result = ai_module.factcheck_text("ดื่มน้ำมะนาวรักษาทุกโรคได้")
        self.assertEqual(result["misinformation_probability"], 0.85)
        self.assertIn("น้ำมะนาว", result["short_description"])
        self.mock_client.chat.completions.create.assert_called_once()

    def test_factcheck_text_with_urls_strips_markdown_fences_and_clamps(self):
        self.mock_client.chat.completions.create.return_value = _fake_completion(
            '```json\n{"misinformation_probability": 1.5, "short_description": "สรุป", "short_clarification": "ชี้แจง"}\n```'
        )
        result = ai_module.factcheck_text("ตรวจสอบข่าว https://example.com/a และ https://example.com/b")
        self.assertEqual(result["misinformation_probability"], 1.0)
        sent_prompt = self.mock_client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
        self.assertIn("https://example.com/a", sent_prompt)
        self.assertIn("https://example.com/b", sent_prompt)

    def test_factcheck_text_empty_raises(self):
        with self.assertRaises(ValueError):
            ai_module.factcheck_text("   ")

    def test_factcheck_image_uses_jpeg_mime_for_jpeg_bytes(self):
        self.mock_client.chat.completions.create.return_value = _fake_completion(
            json.dumps({
                "ai_generated_probability": 0.2,
                "short_description": "ภาพถ่ายทิวทัศน์",
                "short_clarification": "ไม่พบความผิดปกติ",
            })
        )
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"\xff\xd8\xff\xe0fake-jpeg-bytes")
            path = tmp.name
        try:
            result = ai_module.factcheck_image(path)
        finally:
            os.remove(path)

        self.assertEqual(result["ai_generated_probability"], 0.2)
        sent_content = self.mock_client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
        image_url = sent_content[1]["image_url"]["url"]
        self.assertTrue(image_url.startswith("data:image/jpeg;base64,"))


class TestIndexApp(unittest.TestCase):
    def test_generate_flex_message_verdict_tiers_and_hero_uri(self):
        cases = [
            (0.15, "ภาพนี้ไม่น่าใช่ภาพจาก AI", "#2E7D32"),
            (0.55, "ภาพนี้อาจสร้างด้วย AI", "#F57C00"),
            (0.90, "ภาพนี้น่าจะเป็นภาพจาก AI", "#D32F2F"),
        ]
        for prob, expected_text, expected_color in cases:
            msg = index.generate_flex_message(
                {
                    "ai_generated_probability": prob,
                    "short_description": "คำอธิบาย",
                    "short_clarification": "คำชี้แจง",
                },
                "https://cdn.example.com/photo.jpg",
            )
            bubble = msg.contents
            header = bubble["body"]["contents"][0]
            self.assertEqual(header["text"], expected_text)
            self.assertEqual(header["color"], expected_color)
            self.assertEqual(bubble["hero"]["action"]["uri"], "https://cdn.example.com/photo.jpg")

    def test_generate_text_flex_message_has_no_hero(self):
        msg = index.generate_text_flex_message(
            {
                "misinformation_probability": 0.8,
                "short_description": "สรุป",
                "short_clarification": "ชี้แจง",
            }
        )
        self.assertNotIn("hero", msg.contents)
        self.assertEqual(msg.contents["body"]["contents"][0]["text"], "ข้อความนี้อาจมีข้อมูลเท็จ")

    def test_handle_message_calls_factcheck_text_and_replies(self):
        event = types.SimpleNamespace(
            reply_token="tok-1",
            source=types.SimpleNamespace(user_id="U123"),
            message=types.SimpleNamespace(id="M1", text="ข่าวลือ"),
        )
        mock_api = MagicMock()
        with patch.object(index, "MessagingApi", return_value=mock_api), patch.object(
            index,
            "factcheck_text",
            return_value={
                "misinformation_probability": 0.1,
                "short_description": "สรุป",
                "short_clarification": "ชี้แจง",
            },
        ) as mock_fc:
            index.handle_message(event)

        mock_fc.assert_called_once_with("ข่าวลือ")
        req = mock_api.reply_message_with_http_info.call_args.args[0]
        self.assertEqual(req.reply_token, "tok-1")
        self.assertEqual(len(req.messages), 1)
        self.assertEqual(req.messages[0].contents["body"]["contents"][0]["text"], "ข้อมูลนี้มีแนวโน้มน่าเชื่อถือ")

    def test_handle_image_message_converts_rgba_and_cleans_temp_file_on_error(self):
        event = types.SimpleNamespace(
            reply_token="tok-2",
            source=types.SimpleNamespace(user_id="U123"),
            message=types.SimpleNamespace(id="M2"),
        )
        mock_api = MagicMock()
        mock_blob_api = MagicMock()
        mock_blob_api.get_message_content.return_value = b"raw-image-bytes"

        created_paths = []

        class _FakeImage:
            mode = "RGBA"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def convert(self, mode):
                self.converted_to = mode
                return self

            def save(self, path, format=None):
                created_paths.append(path)
                with open(path, "wb") as f:
                    f.write(b"\xff\xd8\xff\xe0jpeg")

        fake_img = _FakeImage()
        with (
            patch.object(index, "MessagingApi", return_value=mock_api),
            patch.object(index, "MessagingApiBlob", return_value=mock_blob_api),
            patch.object(index.Image, "open", return_value=fake_img),
            patch.object(index, "upload", return_value={"secure_url": "https://cdn/x.jpg"}),
            patch.object(index, "cloudinary_url", return_value=("https://cdn/opt.jpg", {})),
            patch.object(index, "factcheck_image", side_effect=RuntimeError("API down")),
        ):
            index.handle_image_message(event)

        self.assertEqual(fake_img.converted_to, "RGB")
        self.assertEqual(len(created_paths), 1)
        self.assertFalse(os.path.exists(created_paths[0]))
        req = mock_api.reply_message_with_http_info.call_args.args[0]
        self.assertIn("ไม่สามารถตรวจสอบรูปภาพนี้ได้", req.messages[0].text)

    def test_callback_missing_signature_returns_400(self):
        index.request.headers = {}
        with self.assertRaises(Exception) as ctx:
            index.callback()
        self.assertEqual(getattr(ctx.exception, "code", None), 400)


if __name__ == "__main__":
    unittest.main()
