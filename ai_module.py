import os
import base64
import json
import requests
from urlextract import URLExtract
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url="https://api.deepseek.com"
)

extractor = URLExtract()

def factcheck_text(text): # VERY WIP
    urls = extractor.find_urls(text)

    if len(urls) > 0:
        for url in urls:
            response = client.chat.completions.create(
            model="deepseek-flash",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Make a JSON response (no markdowns and do not generate texts outside the structure) with the following structure based on this image. DO NOT leave any fields blank (null). The contents of the fields should be in the Thai language {
                            json.dumps({
                                "ai_generated_probability": 0.0,
                                "short_description": "This is a short description of what is inside this picture. (Required)",
                                "short_clarification": "This is a short clarification to correct the misinformation if there is any (Required).",
                            })
                        }"},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{base64_image}"
                            }
                        }
                    ]
                }
            ]
        )
    return json.loads(response.choices[0].message.content)

def factcheck_image(image_path):
    with open(image_path, "rb") as f:
        base64_image = base64.b64encode(f.read()).decode("utf-8")
    
    response = client.chat.completions.create(
        model="deepseek-flash",
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Make a JSON response (no markdowns and do not generate texts outside the structure) with the following structure based on this image. DO NOT leave any fields blank (null). The contents of the fields should be in the Thai language {
                        json.dumps({
                            "ai_generated_probability": 0.0,
                            "short_description": "This is a short description of what is inside this picture. (Required)",
                            "short_clarification": "This is a short clarification to correct the misinformation if there is any (Required).",
                        })
                    }"},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_image}"
                        }
                    }
                ]
            }
        ]
    )
    return json.loads(response.choices[0].message.content)