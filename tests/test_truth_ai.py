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

            class _FakeResponse:
                def __init__(self, body, status_code=200):
                    self._body = body
                    self.status_code = status_code

                def get_data(self, as_text=False):
                    return self._body if isinstance(self._body, str) else json.dumps(self._body)

                def get_json(self):
                    return self._body if isinstance(self._body, dict) else json.loads(self._body)

            class _FakeTestClient:
                def __init__(self, app):
                    self.app = app

                def get(self, path):
                    return self._dispatch(path, "", {})

                def post(self, path, data="", headers=None):
                    return self._dispatch(path, data, headers or {})

                def _dispatch(self, path, data, headers):
                    flask_mod.request.headers = headers
                    flask_mod.request._data = data
                    try:
                        res = self.app.routes[path]()
                    except _AbortException as exc:
                        return _FakeResponse("", exc.code)
                    if isinstance(res, tuple):
                        return _FakeResponse(res[0], res[1])
                    return _FakeResponse(res, 200)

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

                def test_client(self):
                    return _FakeTestClient(self)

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

            wh.FollowEvent = type("FollowEvent", (), {})
            wh.MessageEvent = type("MessageEvent", (), {})
            wh.TextMessageContent = type("TextMessageContent", (), {})
            wh.ImageMessageContent = type("ImageMessageContent", (), {})

            sys.modules["linebot"] = lb
            sys.modules["linebot.v3"] = v3
            sys.modules["linebot.v3.exceptions"] = exc
            sys.modules["linebot.v3.messaging"] = msg
            sys.modules["linebot.v3.webhooks"] = wh

    if "linkpreview" not in sys.modules:
        try:
            import linkpreview  # noqa: F401
        except ImportError:
            lp_mod = types.ModuleType("linkpreview")
            lp_mod.link_preview = MagicMock(return_value=types.SimpleNamespace(absolute_image=None))
            sys.modules["linkpreview"] = lp_mod


_ensure_stub_dependencies()
reach_client = importlib.import_module("reach_client")
ai_module = importlib.import_module("ai_module")
index = importlib.import_module("index")


def _fake_completion(payload_str: str, tool_calls=None, reasoning_content=None):
    msg = types.SimpleNamespace(content=payload_str, tool_calls=tool_calls, reasoning_content=reasoning_content)
    choice = types.SimpleNamespace(message=msg)
    return types.SimpleNamespace(choices=[choice])


def _fake_tool_call(tc_id: str, name: str, arguments: dict | str):
    raw_args = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
    return types.SimpleNamespace(
        id=tc_id,
        type="function",
        function=types.SimpleNamespace(name=name, arguments=raw_args),
    )


def _flex_dict(msg) -> dict:
    return msg.contents.to_dict() if hasattr(msg.contents, "to_dict") else msg.contents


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
        result, urls = ai_module.factcheck_text("ดื่มน้ำมะนาวรักษาทุกโรคได้")
        self.assertEqual(result["misinformation_probability"], 0.85)
        self.assertIn("น้ำมะนาว", result["short_description"])
        self.assertIsNone(urls)
        self.mock_client.chat.completions.create.assert_called_once()

    def test_factcheck_text_with_urls_strips_markdown_fences_and_clamps(self):
        self.mock_client.chat.completions.create.return_value = _fake_completion(
            '```json\n{"misinformation_probability": 1.5, "short_description": "สรุป", "short_clarification": "ชี้แจง"}\n```'
        )
        with patch.object(
            ai_module,
            "fetch_urls_context",
            return_value=[
                {
                    "url": "https://youtu.be/abc123",
                    "channel": "youtube",
                    "title": "วิดีโอทดสอบ",
                    "author": "Test Channel",
                    "published_at": "2026-12-01",
                    "text": "คำอธิบายวิดีโอ",
                    "transcript": "เนื้อหาคำบรรยายในคลิป",
                }
            ],
        ) as mock_fetch:
            result, returned_urls = ai_module.factcheck_text("ตรวจสอบข่าว https://youtu.be/abc123 และ https://example.com/b")
        mock_fetch.assert_called_once_with(["https://youtu.be/abc123", "https://example.com/b"])
        self.assertEqual(result["misinformation_probability"], 1.0)
        self.assertEqual(returned_urls, ["https://youtu.be/abc123", "https://example.com/b"])
        sent_msgs = self.mock_client.chat.completions.create.call_args.kwargs["messages"]
        self.assertEqual(sent_msgs[0]["role"], "system")
        self.assertIn("แมวดูAI", sent_msgs[0]["content"])
        self.assertIn("search_web", sent_msgs[0]["content"])
        sent_prompt = sent_msgs[1]["content"]
        self.assertIn("https://youtu.be/abc123", sent_prompt)
        self.assertIn("https://example.com/b", sent_prompt)
        self.assertIn("วิดีโอทดสอบ", sent_prompt)
        self.assertIn("เนื้อหาคำบรรยายในคลิป", sent_prompt)

    def test_factcheck_text_succeeds_when_agent_reach_returns_empty(self):
        self.mock_client.chat.completions.create.return_value = _fake_completion(
            json.dumps({
                "misinformation_probability": 0.3,
                "short_description": "สรุปข่าว",
                "short_clarification": "ข้อมูลเบื้องต้น",
            })
        )
        with patch.object(ai_module, "fetch_urls_context", return_value=[]):
            result, urls = ai_module.factcheck_text("เช็กข่าว https://example.com/offline")
        self.assertEqual(result["misinformation_probability"], 0.3)
        self.assertIsNone(urls)
        sent_prompt = self.mock_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        self.assertNotIn("Fetched link content:", sent_prompt)
        self.assertIn("0.40 to 0.69", sent_prompt)

    def test_format_url_contexts_marks_missing_youtube_transcript(self):
        formatted = ai_module._format_url_contexts(
            [
                {
                    "url": "https://www.youtube.com/watch?v=xyz",
                    "channel": "youtube",
                    "title": "Sample Video",
                    "text": "Description only",
                    "transcript": "",
                }
            ]
        )
        self.assertIn("Transcript: (unavailable", formatted)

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
        sent_content = self.mock_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        image_url = sent_content[1]["image_url"]["url"]
        self.assertTrue(image_url.startswith("data:image/jpeg;base64,"))

    def test_factcheck_image_bytes_detects_png_and_rejects_empty(self):
        with self.assertRaises(ValueError):
            ai_module.factcheck_image_bytes(b"")

        self.mock_client.chat.completions.create.return_value = _fake_completion(
            json.dumps({
                "ai_generated_probability": 0.75,
                "short_description": "ภาพ PNG",
                "short_clarification": "มีรายละเอียดสร้างด้วย AI",
            })
        )
        result = ai_module.factcheck_image_bytes(b"\x89PNG\r\n\x1a\nfake-png")
        self.assertEqual(result["ai_generated_probability"], 0.75)
        sent_content = self.mock_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        self.assertTrue(sent_content[1]["image_url"]["url"].startswith("data:image/png;base64,"))

    def test_get_client_uses_configured_timeout_and_validates_invalid_values(self):
        ai_module.client = None
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "DEEPSEEK_TIMEOUT_SECONDS": "12.5"}, clear=False):
            with patch.object(ai_module, "OpenAI") as mock_openai:
                ai_module._get_client()
                mock_openai.assert_called_once_with(
                    api_key="test-key",
                    base_url=ai_module.DEEPSEEK_BASE_URL,
                    timeout=12.5,
                )

        with patch.dict(os.environ, {"DEEPSEEK_TIMEOUT_SECONDS": "0"}, clear=False):
            with self.assertRaises(ValueError):
                ai_module._get_timeout_seconds()

        with patch.dict(os.environ, {"DEEPSEEK_TIMEOUT_SECONDS": "abc"}, clear=False):
            with self.assertRaises(ValueError):
                ai_module._get_timeout_seconds()

    def test_factcheck_text_executes_search_and_read_tool_calls(self):
        self.mock_client.chat.completions.create.side_effect = [
            _fake_completion(
                "",
                tool_calls=[
                    _fake_tool_call("call_1", "search_web", {"query": "WHO lemon cancer", "limit": 2}),
                    _fake_tool_call("call_2", "read_url", {"url": "https://example.com/factcheck"}),
                ],
                reasoning_content="need to verify claim",
            ),
            _fake_completion(
                json.dumps({
                    "misinformation_probability": 0.9,
                    "short_description": "ข่าวอ้างน้ำมะนาวรักษามะเร็ง",
                    "short_clarification": "ไม่เป็นความจริง ไม่มีหลักฐานทางการแพทย์รองรับ",
                })
            ),
        ]

        with (
            patch.object(
                ai_module,
                "search_web",
                return_value=[{"channel": "web", "title": "Fact Check", "url": "https://example.com/factcheck", "author": "", "published_at": "", "text": "No evidence."}],
            ) as mock_search,
            patch.object(
                ai_module,
                "fetch_url_context",
                return_value={"url": "https://example.com/factcheck", "channel": "web", "title": "Fact Check", "author": "", "published_at": "", "text": "Full article", "transcript": ""},
            ) as mock_read,
        ):
            result, urls = ai_module.factcheck_text("น้ำมะนาวรักษามะเร็งได้จริงไหม")

        mock_search.assert_called_once_with("WHO lemon cancer", limit=2)
        mock_read.assert_called_once_with("https://example.com/factcheck")
        self.assertIsNone(urls)
        self.assertEqual(result["misinformation_probability"], 0.9)
        self.assertEqual(self.mock_client.chat.completions.create.call_count, 2)
        second_call_msgs = self.mock_client.chat.completions.create.call_args_list[1].kwargs["messages"]
        self.assertEqual(second_call_msgs[0]["role"], "system")
        self.assertEqual(second_call_msgs[2]["role"], "assistant")
        self.assertEqual(second_call_msgs[2]["reasoning_content"], "need to verify claim")
        self.assertEqual(second_call_msgs[3]["role"], "tool")
        self.assertEqual(second_call_msgs[3]["tool_call_id"], "call_1")
        self.assertTrue(json.loads(second_call_msgs[3]["content"])["ok"])
        self.assertEqual(second_call_msgs[4]["tool_call_id"], "call_2")
        self.assertTrue(json.loads(second_call_msgs[4]["content"])["ok"])

    def test_factcheck_image_can_trigger_youtube_search_tool(self):
        self.mock_client.chat.completions.create.side_effect = [
            _fake_completion(
                "",
                tool_calls=[_fake_tool_call("yt_1", "search_youtube", {"query": "clip claim", "limit": 1})],
            ),
            _fake_completion(
                json.dumps({
                    "ai_generated_probability": 0.15,
                    "short_description": "ภาพหน้าจอข่าวลือ",
                    "short_clarification": "ข้อมูลในภาพไม่ตรงกับข้อเท็จจริง",
                })
            ),
        ]

        with patch.object(
            ai_module,
            "search_youtube",
            return_value=[{"channel": "youtube", "title": "Debunk", "url": "https://youtube.com/watch?v=1", "author": "Chan", "published_at": "", "text": "Debunked"}],
        ) as mock_yt:
            result = ai_module.factcheck_image_bytes(b"\x89PNG\r\n\x1a\nfake-png")

        mock_yt.assert_called_once_with("clip claim", limit=1)
        self.assertEqual(result["ai_generated_probability"], 0.15)
        self.assertEqual(self.mock_client.chat.completions.create.call_count, 2)

    def test_factcheck_tool_loop_enforces_max_rounds_and_handles_bad_tool_calls(self):
        self.mock_client.chat.completions.create.side_effect = [
            _fake_completion(
                "",
                tool_calls=[
                    _fake_tool_call("bad_json", "search_web", "{not-json"),
                    _fake_tool_call("unknown", "nope_tool", {}),
                ],
            ),
            _fake_completion(
                json.dumps({
                    "misinformation_probability": 0.5,
                    "short_description": "ข้ออ้างรอตรวจสอบ",
                    "short_clarification": "ยังไม่พบหลักฐานยืนยันชัดเจน",
                })
            ),
        ]

        with patch.dict(os.environ, {"FACTCHECK_MAX_TOOL_ROUNDS": "1"}, clear=False):
            result, _ = ai_module.factcheck_text("ข่าวลือที่ยังไม่มีแหล่งอ้างอิง")

        self.assertEqual(result["misinformation_probability"], 0.5)
        self.assertEqual(self.mock_client.chat.completions.create.call_count, 2)
        first_kwargs = self.mock_client.chat.completions.create.call_args_list[0].kwargs
        second_kwargs = self.mock_client.chat.completions.create.call_args_list[1].kwargs
        self.assertIn("tools", first_kwargs)
        self.assertNotIn("tools", second_kwargs)
        self.assertEqual(second_kwargs["messages"][-1]["role"], "user")
        self.assertFalse(json.loads(second_kwargs["messages"][3]["content"])["ok"])
        self.assertFalse(json.loads(second_kwargs["messages"][4]["content"])["ok"])

    def test_search_tools_disabled_omits_tools_and_validates_rounds_env(self):
        self.mock_client.chat.completions.create.return_value = _fake_completion(
            json.dumps({
                "misinformation_probability": 0.2,
                "short_description": "สรุป",
                "short_clarification": "ชี้แจง",
            })
        )
        with patch.dict(os.environ, {"FACTCHECK_SEARCH_ENABLED": "false"}, clear=False):
            ai_module.factcheck_text("ทดสอบข้อความ")
        call_kwargs = self.mock_client.chat.completions.create.call_args.kwargs
        self.assertNotIn("tools", call_kwargs)
        self.assertEqual(call_kwargs["messages"][0]["role"], "system")
        self.assertNotIn("When and how to use tools", call_kwargs["messages"][0]["content"])

        with patch.dict(os.environ, {"FACTCHECK_MAX_TOOL_ROUNDS": "-1"}, clear=False):
            with self.assertRaises(ValueError):
                ai_module._get_max_tool_rounds()


class TestIndexApp(unittest.TestCase):
    def test_validate_config_reports_missing_and_passes_when_complete(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                index.validate_config()
            self.assertIn("LINE_CHANNEL_ACCESS_TOKEN", str(ctx.exception))
            self.assertIn("CLOUDINARY_API_SECRET", str(ctx.exception))

        complete_env = {name: "val" for name in index.REQUIRED_ENV_VARS}
        with patch.dict(os.environ, complete_env, clear=True):
            index.validate_config()

    def test_health_endpoint_returns_ok(self):
        res = index.app.test_client().get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"status": "ok"})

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
            bubble = _flex_dict(msg)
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
        bubble = _flex_dict(msg)
        self.assertNotIn("hero", bubble)
        self.assertEqual(bubble["body"]["contents"][0]["text"], "ข้อความนี้อาจมีข้อมูลเท็จ")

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
            return_value=(
                {
                    "misinformation_probability": 0.1,
                    "short_description": "สรุป",
                    "short_clarification": "ชี้แจง",
                },
                None,
            ),
        ) as mock_fc:
            index.handle_message(event)

        mock_fc.assert_called_once_with("ข่าวลือ")
        req = mock_api.reply_message_with_http_info.call_args.args[0]
        self.assertEqual(req.reply_token, "tok-1")
        self.assertEqual(len(req.messages), 1)
        self.assertEqual(_flex_dict(req.messages[0])["body"]["contents"][0]["text"], "ข้อมูลนี้มีแนวโน้มน่าเชื่อถือ")

    def test_handle_image_message_uses_in_memory_jpeg_and_falls_back_on_error(self):
        event = types.SimpleNamespace(
            reply_token="tok-2",
            source=types.SimpleNamespace(user_id="U123"),
            message=types.SimpleNamespace(id="M2"),
        )
        mock_api = MagicMock()
        mock_blob_api = MagicMock()
        mock_blob_api.get_message_content.return_value = b"raw-image-bytes"

        class _FakeImage:
            mode = "RGBA"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def convert(self, mode):
                self.converted_to = mode
                return self

            def save(self, buffer, format=None):
                buffer.write(b"\xff\xd8\xff\xe0in-memory-jpeg")

        fake_img = _FakeImage()
        with (
            patch.object(index, "MessagingApi", return_value=mock_api),
            patch.object(index, "MessagingApiBlob", return_value=mock_blob_api),
            patch.object(index.Image, "open", return_value=fake_img),
            patch.object(index, "upload", return_value={"secure_url": "https://cdn/x.jpg"}) as mock_upload,
            patch.object(index, "cloudinary_url", return_value=("https://cdn/opt.jpg", {})),
            patch.object(
                index,
                "factcheck_image_bytes",
                return_value={
                    "ai_generated_probability": 0.9,
                    "short_description": "ภาพ AI",
                    "short_clarification": "สังเกตพื้นผิว",
                },
            ) as mock_fc,
        ):
            index.handle_image_message(event)

        self.assertEqual(fake_img.converted_to, "RGB")
        mock_upload.assert_called_once_with(b"\xff\xd8\xff\xe0in-memory-jpeg", public_id="M2")
        mock_fc.assert_called_once_with(b"\xff\xd8\xff\xe0in-memory-jpeg", mime_type="image/jpeg")
        req = mock_api.reply_message_with_http_info.call_args.args[0]
        self.assertEqual(_flex_dict(req.messages[0])["body"]["contents"][0]["text"], "ภาพนี้น่าจะเป็นภาพจาก AI")

        with (
            patch.object(index, "MessagingApi", return_value=mock_api),
            patch.object(index, "MessagingApiBlob", return_value=mock_blob_api),
            patch.object(index.Image, "open", return_value=fake_img),
            patch.object(index, "upload", return_value={"secure_url": "https://cdn/x.jpg"}),
            patch.object(index, "cloudinary_url", return_value=("https://cdn/opt.jpg", {})),
            patch.object(index, "factcheck_image_bytes", side_effect=RuntimeError("API down")),
        ):
            index.handle_image_message(event)

        err_req = mock_api.reply_message_with_http_info.call_args.args[0]
        self.assertIn("ไม่สามารถตรวจสอบรูปภาพนี้ได้", err_req.messages[0].text)

    def test_callback_signature_validation_paths(self):
        client = index.app.test_client()

        with patch.dict(os.environ, {"LINE_CHANNEL_SECRET": ""}, clear=False):
            res = client.post("/callback", data="{}", headers={"X-Line-Signature": "sig"})
        self.assertEqual(res.status_code, 500)

        with patch.dict(os.environ, {"LINE_CHANNEL_SECRET": "test-secret"}, clear=False):
            res = client.post("/callback", data="{}", headers={})
            self.assertEqual(res.status_code, 400)

            with patch.object(index.handler, "handle", side_effect=index.InvalidSignatureError()):
                res = client.post("/callback", data="{}", headers={"X-Line-Signature": "bad-sig"})
            self.assertEqual(res.status_code, 400)

            with patch.object(index.handler, "handle") as mock_handle:
                res = client.post("/callback", data="{}", headers={"X-Line-Signature": "valid-sig"})
            mock_handle.assert_called_once_with("{}", "valid-sig")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.get_data(as_text=True), "OK")

    def test_on_follow_sends_welcome_flex_message(self):
        event = types.SimpleNamespace(reply_token="follow-tok")
        mock_api = MagicMock()
        with patch.object(index, "MessagingApi", return_value=mock_api):
            index.on_follow(event)

        req = mock_api.reply_message_with_http_info.call_args.args[0]
        self.assertEqual(req.reply_token, "follow-tok")
        self.assertEqual(len(req.messages), 1)
        self.assertIn("แมวดูAI", req.messages[0].alt_text)
        bubble = _flex_dict(req.messages[0])
        self.assertEqual(bubble["body"]["contents"][1]["text"], "แมวดูAI")


class TestReachClient(unittest.TestCase):
    def setUp(self):
        reach_client.clear_cache()

    def tearDown(self):
        reach_client.clear_cache()

    def test_fetch_url_context_disabled_or_non_http_returns_none(self):
        with patch.dict(os.environ, {"AGENT_REACH_ENABLED": "false"}, clear=False):
            self.assertIsNone(reach_client.fetch_url_context("https://youtube.com/watch?v=123"))
        self.assertIsNone(reach_client.fetch_url_context("ftp://example.com/file"))

    def test_fetch_url_context_in_process_youtube_reads_metadata_and_subtitles(self):
        yt_channel = types.SimpleNamespace(
            name="youtube",
            can_handle=lambda url: "youtube.com" in url or "youtu.be" in url,
        )
        web_channel = types.SimpleNamespace(
            name="web",
            can_handle=lambda url: True,
        )

        ar_pkg = types.ModuleType("agent_reach")
        ar_channels = types.ModuleType("agent_reach.channels")
        ar_channels.get_all_channels = lambda: [yt_channel, web_channel]
        ar_runtime = types.ModuleType("agent_reach.runtime")
        ar_dispatch = types.ModuleType("agent_reach.runtime.dispatch")
        ar_dispatch.find_action = lambda ch, name: object() if name in ("read", "subtitle") else None

        calls = []

        def _fake_run_action(ch, action, params, timeout=15.0):
            calls.append((ch.name, action, params, timeout))
            if action == "read":
                return {
                    "ok": True,
                    "channel": "youtube",
                    "items": [
                        {
                            "title": "ข่าวด่วนวันนี้",
                            "url": params["target"],
                            "author": "NewsChannel",
                            "published_at": "2026-12-01",
                            "text": "รายละเอียดวิดีโอ",
                        }
                    ],
                }
            return {
                "ok": True,
                "channel": "youtube",
                "items": [{"title": "ข่าวด่วนวันนี้", "text": "คำบรรยายภาษาไทยจากคลิป"}],
            }

        ar_dispatch.run_action = _fake_run_action

        with patch.dict(
            sys.modules,
            {
                "agent_reach": ar_pkg,
                "agent_reach.channels": ar_channels,
                "agent_reach.runtime": ar_runtime,
                "agent_reach.runtime.dispatch": ar_dispatch,
            },
        ), patch.dict(
            os.environ,
            {"AGENT_REACH_ENABLED": "true", "AGENT_REACH_TIMEOUT_SECONDS": "9.0", "AGENT_REACH_SUBTITLE_LANGS": "th,en"},
            clear=False,
        ):
            ctx = reach_client.fetch_url_context("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

        self.assertIsNotNone(ctx)
        self.assertEqual(ctx["channel"], "youtube")
        self.assertEqual(ctx["title"], "ข่าวด่วนวันนี้")
        self.assertEqual(ctx["author"], "NewsChannel")
        self.assertEqual(ctx["text"], "รายละเอียดวิดีโอ")
        self.assertEqual(ctx["transcript"], "คำบรรยายภาษาไทยจากคลิป")
        self.assertEqual(calls[0][1], "read")
        self.assertEqual(calls[1][1], "subtitle")
        self.assertEqual(calls[1][2]["lang"], "th,en")

    def test_fetch_url_context_cli_fallback_and_truncation(self):
        long_body = "ก" * (reach_client.MAX_URL_CONTEXT_CHARS + 50)
        cli_proc = types.SimpleNamespace(
            stdout=json.dumps({
                "ok": True,
                "channel": "web",
                "items": [{"title": "บทความ", "url": "https://example.com/news", "text": long_body}],
            })
        )
        with (
            patch.object(reach_client, "_run_in_process_read", return_value=None),
            patch.object(reach_client.shutil, "which", return_value="/usr/local/bin/agent-reach"),
            patch.object(reach_client.subprocess, "run", return_value=cli_proc) as mock_run,
        ):
            ctx = reach_client.fetch_url_context("https://example.com/news")

        self.assertIsNotNone(ctx)
        self.assertEqual(ctx["channel"], "web")
        self.assertEqual(ctx["title"], "บทความ")
        self.assertTrue(ctx["text"].endswith("..."))
        self.assertEqual(len(ctx["text"]), reach_client.MAX_URL_CONTEXT_CHARS + 3)
        self.assertEqual(mock_run.call_args.args[0][1], "read")

    def test_fetch_urls_context_deduplicates_caps_and_handles_cli_errors(self):
        with patch.object(
            reach_client,
            "fetch_url_context",
            side_effect=[
                {"url": "https://a.com", "channel": "web", "title": "A", "author": "", "published_at": "", "text": "x", "transcript": ""},
                None,
                {"url": "https://c.com", "channel": "web", "title": "C", "author": "", "published_at": "", "text": "z", "transcript": ""},
            ],
        ) as mock_single:
            items = reach_client.fetch_urls_context(
                ["https://a.com", "https://a.com", "https://b.com", "https://c.com", "https://d.com"],
                max_urls=2,
            )
        self.assertEqual([i["url"] for i in items], ["https://a.com", "https://c.com"])
        self.assertEqual(mock_single.call_count, 3)

        with (
            patch.object(reach_client, "_run_in_process_read", return_value=None),
            patch.object(reach_client.shutil, "which", return_value="/usr/local/bin/agent-reach"),
            patch.object(reach_client.subprocess, "run", side_effect=OSError("boom")),
        ):
            self.assertIsNone(reach_client.fetch_url_context("https://example.com/fail"))

    def test_invalid_timeout_env_raises(self):
        with patch.dict(os.environ, {"AGENT_REACH_TIMEOUT_SECONDS": "-1"}, clear=False):
            with self.assertRaises(ValueError):
                reach_client._get_timeout_seconds()

    def test_fetch_url_context_caches_successful_result_and_respects_ttl_zero(self):
        envelope = {
            "ok": True,
            "channel": "web",
            "items": [{"title": "Cached Page", "url": "https://example.com/cached", "text": "Body"}],
        }
        with patch.object(reach_client, "_run_in_process_read", return_value=envelope) as mock_read:
            first = reach_client.fetch_url_context("https://example.com/cached")
            second = reach_client.fetch_url_context("https://example.com/cached")
        self.assertEqual(mock_read.call_count, 1)
        self.assertEqual(first, second)
        self.assertIsNot(first, second)

        reach_client.clear_cache()
        with patch.dict(os.environ, {"AGENT_REACH_CACHE_TTL_SECONDS": "0"}, clear=False):
            with patch.object(reach_client, "_run_in_process_read", return_value=envelope) as mock_uncached:
                reach_client.fetch_url_context("https://example.com/cached")
                reach_client.fetch_url_context("https://example.com/cached")
        self.assertEqual(mock_uncached.call_count, 2)

        with patch.dict(os.environ, {"AGENT_REACH_CACHE_TTL_SECONDS": "-5"}, clear=False):
            with self.assertRaises(ValueError):
                reach_client._get_cache_ttl_seconds()

    def test_rate_limited_youtube_triggers_channel_cooldown_without_blocking_web(self):
        rate_limit_env = {
            "ok": False,
            "channel": "youtube",
            "error": {
                "code": "RATE_LIMITED",
                "message": "Platform reported a rate limit",
                "hint": "Wait 120 seconds before retrying this channel.",
            },
        }
        web_env = {
            "ok": True,
            "channel": "web",
            "items": [{"title": "Web Article", "url": "https://example.com/article", "text": "Content"}],
        }

        def _fake_read(url, timeout):
            return rate_limit_env if "youtube.com" in url else web_env

        with patch.object(reach_client, "_run_in_process_read", side_effect=_fake_read) as mock_read:
            self.assertIsNone(reach_client.fetch_url_context("https://www.youtube.com/watch?v=first"))
            self.assertIsNone(reach_client.fetch_url_context("https://www.youtube.com/watch?v=second"))
            web_ctx = reach_client.fetch_url_context("https://example.com/article")

        self.assertEqual(mock_read.call_count, 2)
        self.assertIsNotNone(web_ctx)
        self.assertEqual(web_ctx["title"], "Web Article")

    def test_search_web_in_process_normalizes_truncates_and_caches(self):
        web_ch = types.SimpleNamespace(name="web")
        ar_pkg = types.ModuleType("agent_reach")
        ar_channels = types.ModuleType("agent_reach.channels")
        ar_channels.get_all_channels = lambda: [web_ch]
        ar_runtime = types.ModuleType("agent_reach.runtime")
        ar_dispatch = types.ModuleType("agent_reach.runtime.dispatch")
        ar_dispatch.find_action = lambda ch, action: object() if action == "search" else None

        long_snippet = "A" * (reach_client.MAX_SEARCH_ITEM_CHARS + 40)
        calls = []

        def _fake_run_action(ch, action, params, timeout=15.0):
            calls.append((ch.name, action, params, timeout))
            return {
                "ok": True,
                "channel": "web",
                "items": [
                    {
                        "title": "Fact Check Result",
                        "url": "https://example.com/fc",
                        "author": "Reporter",
                        "published_at": "2026-12-01",
                        "text": long_snippet,
                    }
                ],
            }

        ar_dispatch.run_action = _fake_run_action

        with patch.dict(
            sys.modules,
            {
                "agent_reach": ar_pkg,
                "agent_reach.channels": ar_channels,
                "agent_reach.runtime": ar_runtime,
                "agent_reach.runtime.dispatch": ar_dispatch,
            },
        ):
            first = reach_client.search_web("Lemon Cure Claim", limit=3)
            second = reach_client.search_web("lemon cure claim", limit=3)

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][:3], ("web", "search", {"query": "Lemon Cure Claim", "limit": 3}))
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["title"], "Fact Check Result")
        self.assertTrue(first[0]["text"].endswith("..."))
        self.assertEqual(len(first[0]["text"]), reach_client.MAX_SEARCH_ITEM_CHARS + 3)
        self.assertEqual(first, second)
        self.assertIsNot(first[0], second[0])

    def test_search_reach_cli_fallback_disabled_and_rate_limit_cooldown(self):
        with patch.dict(os.environ, {"AGENT_REACH_ENABLED": "false"}, clear=False):
            self.assertEqual(reach_client.search_web("test"), [])
        self.assertEqual(reach_client.search_web("   "), [])

        cli_proc = types.SimpleNamespace(
            stdout=json.dumps({
                "ok": True,
                "channel": "youtube",
                "items": [{"title": "YT Video", "url": "https://youtube.com/watch?v=1", "text": "Desc"}],
            })
        )
        with (
            patch.object(reach_client, "_run_in_process_search", return_value=None),
            patch.object(reach_client.shutil, "which", return_value="/usr/local/bin/agent-reach"),
            patch.object(reach_client.subprocess, "run", return_value=cli_proc) as mock_run,
        ):
            yt_items = reach_client.search_youtube("thai news", limit=2)

        self.assertEqual(len(yt_items), 1)
        self.assertEqual(yt_items[0]["channel"], "youtube")
        self.assertEqual(mock_run.call_args.args[0][1:4], ["youtube", "search", "thai news"])

        rate_limit_env = {
            "ok": False,
            "channel": "web",
            "error": {"code": "RATE_LIMITED", "retry_after_seconds": 90},
        }
        with patch.object(reach_client, "_run_in_process_search", return_value=rate_limit_env) as mock_in_proc:
            self.assertEqual(reach_client.search_web("first query"), [])
            self.assertEqual(reach_client.search_web("second query"), [])
        self.assertEqual(mock_in_proc.call_count, 1)


if __name__ == "__main__":
    unittest.main()
