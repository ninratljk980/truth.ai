import os
import io
import base64
import json
from ai_module import factcheck_image
from PIL import Image
from cloudinary import config as cloudinary_config
from cloudinary.uploader import upload
from cloudinary.utils import cloudinary_url
from dotenv import load_dotenv
from flask import Flask, request, abort
from linebot.v3 import (
    WebhookHandler
)
from linebot.v3.exceptions import (
    InvalidSignatureError
)
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    MessagingApiBlob,
    ReplyMessageRequest,
    ShowLoadingAnimationRequest,
    TextMessage,
    ImageMessage,
    FlexMessage,
    FlexContainer
)
from linebot.v3.webhooks import (
    MessageEvent,
    TextMessageContent,
    ImageMessageContent,
)

load_dotenv()

app = Flask(__name__)

configuration = Configuration(access_token=os.getenv('LINE_CHANNEL_ACCESS_TOKEN'))
handler = WebhookHandler(os.getenv('LINE_CHANNEL_SECRET'))

cloudinary_config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True
)

def generate_flex_message(data, image_url):
    return FlexMessage(
        alt_text="Flex Message",
        contents=FlexContainer.from_json(json.dumps({
            "type": "bubble",
            "hero": {
                "type": "image",
                "url": image_url,
                "size": "full",
                "aspectRatio": "20:10",
                "aspectMode": "cover",
                "action": {
                "type": "uri",
                "uri": "https://line.me/"
                }
            },
            "body": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                {
                    "type": "text",
                    "text": "ภาพนี้ไม่ใช่ภาพจาก AI", # to do: change text based on probability
                    "weight": "bold",
                    "size": "xl",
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
                            "text": "ความเป็นไปได้ของ AI",
                            "color": "#6b6b6b",
                            "size": "lg",
                            "flex": 15,
                            "wrap": True,
                            "decoration": "underline"
                        }
                        ]
                    },
                    {
                        "type": "text",
                        "text": f"{round(data["ai_generated_probability"] * 100)}%",
                        "contents": [],
                        "weight": "bold",
                        "size": "lg",
                        "margin": "sm",
                        "wrap": True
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
                            "text": "คำอธิบายภาพ",
                            "color": "#6b6b6b",
                            "size": "lg",
                            "flex": 15,
                            "decoration": "underline",
                            "wrap": True
                        }
                        ]
                    },
                    {
                        "type": "text",
                        "text": data["short_description"],
                        "contents": [],
                        "size": "lg",
                        "margin": "sm",
                        "wrap": True,
                        "weight": "regular"
                    },
                    {
                        "type": "separator",
                        "margin": "lg"
                    },
                    {
                        "type": "box",
                        "layout": "baseline",
                        "contents": [
                        {
                            "type": "text",
                            "text": "คำชี้แจง",
                            "contents": [],
                            "flex": 15,
                            "wrap": True,
                            "size": "lg",
                            "color": "#6b6b6b",
                            "decoration": "underline"
                        }
                        ]
                    },
                    {
                        "type": "text",
                        "text": data["short_clarification"],
                        "contents": [],
                        "margin": "sm",
                        "size": "lg",
                        "wrap": True
                    }
                    ]
                }
                ]
            }
        }))
    )

@app.route("/callback", methods=['POST'])
def callback():
    signature = request.headers['X-Line-Signature']

    body = request.get_data(as_text=True)
    app.logger.info("Request body: " + body)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        app.logger.info("Invalid signature. Please check your channel access token/channel secret.")
        abort(400)

    return 'OK'


@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    with ApiClient(configuration) as api_client:
        # test
        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[ generate_flex_message(event.message.text) ]
            )
        )

@handler.add(MessageEvent, message=ImageMessageContent)
def handle_image_message(event):
    with ApiClient(configuration) as api_client:
        MessagingApi(api_client).show_loading_animation(ShowLoadingAnimationRequest(chat_id=event.source.user_id))
        
        api_instanceBlob = MessagingApiBlob(api_client)
        msg_content = api_instanceBlob.get_message_content(event.message.id)
        
        image = Image.open(io.BytesIO(msg_content))
        image.save(f"{event.message.id}.jpg")
        with open(f"{event.message.id}.jpg", "rb") as fd:
            image = fd.read()

        image_url = upload(image, public_id=f"{event.message.id}")["secure_url"]
        optimize_url, _ = cloudinary_url(f"{event.message.id}", fetch_format="auto", quality="auto")
        
        factcheck_result = factcheck_image(f"{event.message.id}.jpg")
        
        os.remove(f"{event.message.id}.jpg")

        print(factcheck_result)

        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[ generate_flex_message(factcheck_result, optimize_url) ]
                    #ImageMessage(original_content_url=image_url, preview_image_url=optimize_url )]
            )
        )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=25990)
