import os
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
    TextMessage,
    ImageMessage,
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
        api_instance = MessagingApiBlob(api_client)
        msg_content = api_instance.get_message_content(event.message.id)
        print("Message content received")
        print(msg_content.decode("utf-8"))

        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=event.message.text)]
            )
        )

@handler.add(MessageEvent, message=ImageMessageContent)
def handle_message(event):
    print("Image message received")
    print(event.message)
    with ApiClient(configuration) as api_client:
        api_instance = MessagingApiBlob(api_client)
        msg_content = api_instance.get_message_content(event.message.id)
        print("Message content received")
        print(msg_content.decode("utf-8"))
    #    line_bot_api = MessagingApi(api_client)
    #    line_bot_api.reply_message_with_http_info(
    #        ReplyMessageRequest(
    #            reply_token=event.reply_token,
    #            messages=[ImageMessage(text=event.message)]
    #        )
    #    )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=25990)
