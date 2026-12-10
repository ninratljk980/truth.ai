import io
import json
import os
from ai_module import factcheck_image_bytes, factcheck_text
from cloudinary import config as cloudinary_config
from cloudinary.uploader import upload
from cloudinary.utils import cloudinary_url
from dotenv import load_dotenv
from flask import Flask, abort, request
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    ApiClient,
    Configuration,
    FlexContainer,
    FlexMessage,
    MessagingApi,
    MessagingApiBlob,
    ReplyMessageRequest,
    ShowLoadingAnimationRequest,
    TextMessage,
)
from linebot.v3.webhooks import ImageMessageContent, MessageEvent, FollowEvent, TextMessageContent
from PIL import Image
from linkpreview import link_preview

load_dotenv()

REQUIRED_ENV_VARS = (
    "LINE_CHANNEL_ACCESS_TOKEN",
    "LINE_CHANNEL_SECRET",
    "OPENAI_API_KEY",
    "CLOUDINARY_CLOUD_NAME",
    "CLOUDINARY_API_KEY",
    "CLOUDINARY_API_SECRET",
)

app = Flask(__name__)

configuration = Configuration(access_token=os.getenv("LINE_CHANNEL_ACCESS_TOKEN") or "")
handler = WebhookHandler(os.getenv("LINE_CHANNEL_SECRET") or "")

cloudinary_config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True,
)

_IMAGE_VERDICTS = (
    (0.7, "ภาพนี้น่าจะเป็นภาพจาก AI", "#D32F2F"),
    (0.4, "ภาพนี้อาจสร้างด้วย AI", "#F57C00"),
    (0.0, "ภาพนี้ไม่น่าใช่ภาพจาก AI", "#2E7D32"),
)

_TEXT_VERDICTS = (
    (0.7, "ข้อความนี้อาจมีข้อมูลเท็จ", "#D32F2F"),
    (0.4, "ควรตรวจสอบข้อมูลเพิ่มเติม", "#F57C00"),
    (0.0, "ข้อมูลนี้มีแนวโน้มน่าเชื่อถือ", "#2E7D32"),
)

def validate_config() -> None:
    """Validate that all required environment variables are configured."""
    missing = [name for name in REQUIRED_ENV_VARS if not (os.getenv(name) or "").strip()]
    if missing:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")


def _select_verdict(probability: float, tiers) -> tuple[str, str]:
    """Return the Thai verdict label and hex color for a probability in [0, 1]."""
    clamped = max(0.0, min(1.0, float(probability)))
    for threshold, label, color in tiers:
        if clamped >= threshold:
            return label, color
    return tiers[-1][1], tiers[-1][2]


def _make_section(label: str, value: str, bold_value: bool = False) -> list[dict]:
    """Build a labeled text section for a LINE Flex Message body."""
    value_block = {
        "type": "text",
        "text": value,
        "contents": [],
        "size": "lg",
        "margin": "sm",
        "wrap": True,
        "weight": "bold" if bold_value else "regular",
    }
    return [
        {
            "type": "box",
            "layout": "baseline",
            "spacing": "sm",
            "contents": [
                {
                    "type": "text",
                    "text": label,
                    "color": "#6b6b6b",
                    "size": "lg",
                    "flex": 15,
                    "wrap": True,
                    "decoration": "underline",
                }
            ],
        },
        value_block,
    ]


def _build_flex_message(
    *,
    alt_text: str,
    verdict_text: str,
    verdict_color: str,
    probability_label: str,
    probability_value: float,
    description_label: str,
    description: str,
    clarification: str,
    image_url: str | None = None,
) -> FlexMessage:
    """Build a LINE FlexMessage bubble for image or text fact-check results."""
    clamped_prob = max(0.0, min(1.0, float(probability_value)))
    body_contents = [
        *_make_section(probability_label, f"{round(clamped_prob * 100)}%", bold_value=True),
        {"type": "separator", "margin": "lg"},
        *_make_section(description_label, description),
        {"type": "separator", "margin": "lg"},
        *_make_section("คำชี้แจง", clarification),
    ]

    bubble = {
        "type": "bubble",
        "body": {
            "type": "box",
            "layout": "vertical",
            "contents": [
                {
                    "type": "text",
                    "text": verdict_text,
                    "color": verdict_color,
                    "weight": "bold",
                    "size": "xl",
                    "wrap": True,
                },
                {
                    "type": "box",
                    "layout": "vertical",
                    "margin": "lg",
                    "spacing": "sm",
                    "contents": body_contents,
                },
            ],
        },
    }

    if image_url:
        bubble["hero"] = {
            "type": "image",
            "url": image_url,
            "size": "full",
            "aspectRatio": "20:10",
            "aspectMode": "cover",
            "action": {"type": "uri", "uri": image_url},
        }

    return FlexMessage(
        alt_text=alt_text,
        contents=FlexContainer.from_json(json.dumps(bubble)),
    )


def generate_flex_message(data: dict, image_url: str) -> FlexMessage:
    """Create a FlexMessage summarizing an image AI-detection and fact-check result."""
    probability = float(data["ai_generated_probability"])
    verdict_text, verdict_color = _select_verdict(probability, _IMAGE_VERDICTS)
    return _build_flex_message(
        alt_text=f"ผลการตรวจสอบภาพ: {verdict_text}",
        verdict_text=verdict_text,
        verdict_color=verdict_color,
        probability_label="ความเป็นไปได้ของ AI",
        probability_value=probability,
        description_label="คำอธิบายภาพ",
        description=data["short_description"],
        clarification=data["short_clarification"],
        image_url=image_url,
    )


def _get_preview_image_url(urls: list[str] | None) -> str | None:
    """Best-effort OpenGraph preview image lookup for the first URL."""
    if not urls:
        return None
    try:
        return link_preview(urls[0]).absolute_image or None
    except Exception:
        app.logger.warning("Failed to fetch link preview for %s", urls[0])
        return None


def generate_text_flex_message(data: dict, urls: list[str] | None = None) -> FlexMessage:
    """Create a FlexMessage summarizing a text fact-check result."""
    probability = float(data["misinformation_probability"])
    verdict_text, verdict_color = _select_verdict(probability, _TEXT_VERDICTS)
    print(urls)
    print(link_preview(urls[0]) if urls else None)
    print(link_preview(urls[0]).absolute_image if urls else None)
    return _build_flex_message(
        alt_text=f"ผลการตรวจสอบข้อความ: {verdict_text}",
        verdict_text=verdict_text,
        verdict_color=verdict_color,
        probability_label="ความเป็นไปได้ของข้อมูลเท็จ",
        probability_value=probability,
        description_label="สรุปข้อความ",
        description=data["short_description"],
        clarification=data["short_clarification"],
        image_url=_get_preview_image_url(urls),
    )


def _show_loading_if_user(line_bot_api: MessagingApi, event) -> None:
    """Display LINE loading animation for 1-on-1 user chats."""
    user_id = getattr(event.source, "user_id", None)
    if user_id:
        line_bot_api.show_loading_animation(ShowLoadingAnimationRequest(chat_id=user_id))


def _reply_messages(line_bot_api: MessagingApi, reply_token: str, messages: list) -> None:
    """Send reply messages via LINE Messaging API."""
    line_bot_api.reply_message_with_http_info(
        ReplyMessageRequest(reply_token=reply_token, messages=messages)
    )


def _encode_jpeg_bytes(raw_bytes: bytes) -> bytes:
    """Convert raw image bytes to RGB JPEG bytes in-memory."""
    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb_img = img.convert("RGB") if img.mode != "RGB" else img
        buffer = io.BytesIO()
        rgb_img.save(buffer, format="JPEG")
        return buffer.getvalue()


@app.route("/health", methods=["GET"])
def health():
    return {"status": "ok"}, 200


@app.route("/callback", methods=["POST"])
def callback():
    if not (os.getenv("LINE_CHANNEL_SECRET") or "").strip():
        app.logger.error("LINE_CHANNEL_SECRET is not configured.")
        abort(500)

    signature = request.headers.get("X-Line-Signature")
    if not signature:
        abort(400)

    body = request.get_data(as_text=True)
    app.logger.info("Request body: %s", body)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        app.logger.info("Invalid signature. Please check your channel access token/channel secret.")
        abort(400)

    return "OK"

@handler.add(FollowEvent)
def on_follow(event):
    """Handle the LINE bot being added as a friend."""
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        try:
            _reply_messages(
                line_bot_api,
                event.reply_token,
                [
                    FlexMessage(
                        alt_text="ยินดีต้อนรับสู่... แมวดูAI ตัวช่วยตรวจจับภาพ AI ของคุณ!",
                        contents=FlexContainer.from_json(json.dumps({
                            "type": "bubble",
                            "hero": {
                                "type": "image",
                                "url": "https://user71265.na.imgto.link/public/20261209/ae8cfda5bf95ea680b508f24-aibanner.avif",
                                "size": "full",
                                "aspectRatio": "20:10",
                                "aspectMode": "cover",
                            },
                            "body": {
                                "type": "box",
                                "layout": "vertical",
                                "contents": [
                                {
                                    "type": "text",
                                    "text": "ยินดีต้อนรับสู่...",
                                    "weight": "regular",
                                    "size": "lg",
                                    "wrap": True
                                },
                                {
                                    "type": "text",
                                    "text": "แมวดูAI",
                                    "contents": [],
                                    "size": "xxl",
                                    "weight": "bold",
                                    "wrap": True
                                },
                                {
                                    "type": "box",
                                    "layout": "vertical",
                                    "margin": "lg",
                                    "spacing": "sm",
                                    "contents": [
                                    {
                                        "type": "box",
                                        "layout": "baseline",
                                        "spacing": "sm",
                                        "contents": [
                                        {
                                            "type": "text",
                                            "text": "ตัวช่วยตรวจจับภาพ AI ของคุณ!",
                                            "wrap": True,
                                            "color": "#6b6b6b",
                                            "size": "lg",
                                            "flex": 5
                                        }
                                        ]
                                    },
                                    {
                                        "type": "separator",
                                        "margin": "lg"
                                    },
                                    {
                                        "type": "box",
                                        "layout": "baseline",
                                        "spacing": "sm",
                                        "contents": [
                                        {
                                            "type": "text",
                                            "text": "วิธีใช้งาน",
                                            "color": "#6b6b6b",
                                            "size": "lg",
                                            "wrap": True,
                                            "decoration": "underline",
                                            "flex": 20
                                        }
                                        ]
                                    },
                                    {
                                        "type": "text",
                                        "text": "ส่งภาพ ข้อความ หรือลิงค์ในช่องแชต และเราจะบอกคุณว่าภาพนั้นเป็นภาพจาก AI หรือไม่",
                                        "contents": [],
                                        "wrap": True,
                                        "size": "lg"
                                    }
                                    ]
                                }
                                ]
                            }
                        }
                    )))
                ],
            )
        except Exception:
            app.logger.exception("Failed to send follow response message.")

@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        try:
            _show_loading_if_user(line_bot_api, event)
            factcheck_result, urls = factcheck_text(event.message.text)
            reply = generate_text_flex_message(factcheck_result, urls)
            _reply_messages(line_bot_api, event.reply_token, [reply])
        except Exception:
            app.logger.exception("Failed to process text message %s", getattr(event.message, "id", ""))
            _reply_messages(
                line_bot_api,
                event.reply_token,
                [TextMessage(text="ขออภัย ไม่สามารถตรวจสอบข้อความนี้ได้ในขณะนี้ กรุณาลองใหม่อีกครั้ง")],
            )


@handler.add(MessageEvent, message=ImageMessageContent)
def handle_image_message(event):
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        try:
            _show_loading_if_user(line_bot_api, event)

            blob_api = MessagingApiBlob(api_client)
            msg_content = blob_api.get_message_content(event.message.id)
            image_bytes = _encode_jpeg_bytes(msg_content)

            upload(image_bytes, public_id=f"{event.message.id}")
            optimize_url, _ = cloudinary_url(
                f"{event.message.id}", fetch_format="auto", quality="auto"
            )

            factcheck_result = factcheck_image_bytes(image_bytes, mime_type="image/jpeg")
            reply = generate_flex_message(factcheck_result, optimize_url)
            _reply_messages(line_bot_api, event.reply_token, [reply])
        except Exception:
            app.logger.exception("Failed to process image message %s", getattr(event.message, "id", ""))
            _reply_messages(
                line_bot_api,
                event.reply_token,
                [TextMessage(text="ขออภัย ไม่สามารถตรวจสอบรูปภาพนี้ได้ในขณะนี้ กรุณาลองใหม่อีกครั้ง")],
            )


if __name__ == "__main__":
    validate_config()
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "25990"))
    try:
        from waitress import serve

        serve(app, host=host, port=port)
        print(f"Server is running on http://{host}:{port}")
    except ImportError:
        app.run(host=host, port=port)
