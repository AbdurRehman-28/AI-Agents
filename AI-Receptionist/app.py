
import os
import requests

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from elevenlabs.client import ElevenLabs
from elevenlabs.errors import BadRequestError

app = FastAPI()

elevenlabs = ElevenLabs(
    api_key=os.getenv("ELEVENLABS_API_KEY")
)

WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
WEB_APP_URL = os.getenv("WEB_APP_URL")
SECRET_TOKEN = os.getenv("SECRET_TOKEN")


def get_collected_value(results, field_name):
    if isinstance(results, dict):
        items = results.values()
    elif isinstance(results, list):
        items = results
    else:
        return ""

    for item in items:
        if isinstance(item, dict):
            if item.get("name") == field_name:
                return item.get("value") or ""

    return ""


@app.get("/")
def home():
    return {"status": "Webhook server is running"}


@app.post("/webhook")
async def receive_webhook(request: Request):

    if not WEBHOOK_SECRET:
        return JSONResponse(
            {"error": "Webhook secret not configured"},
            status_code=500
        )

    payload = await request.body()
    signature = request.headers.get("elevenlabs-signature")

    try:
        event = elevenlabs.webhooks.construct_event(
            rawBody=payload.decode("utf-8"),
            sig_header=signature,
            secret=WEBHOOK_SECRET
        )

    except BadRequestError:
        return JSONResponse(
            {"error": "Invalid webhook signature"},
            status_code=401
        )

    if event.get("type") != "post_call_transcription":
        return {"status": "ignored"}

    if not WEB_APP_URL or not SECRET_TOKEN:
        return JSONResponse(
            {"error": "Google Sheets credentials not configured"},
            status_code=500
        )

    data = event.get("data", {})
    analysis = data.get("analysis", {})
    results = analysis.get("data_collection_results", {})

    caller_name = get_collected_value(results, "caller_name")
    caller_phone = get_collected_value(results, "caller_phone")
    preferred_language = get_collected_value(results, "preferred_language")
    inquiry_type = get_collected_value(results, "inquiry_type")
    consultation_reason = get_collected_value(results, "consultation_reason")
    appointment_date_time = get_collected_value(results, "appointment_date_time")
    urgency_level = get_collected_value(results, "urgency_level")

    sheet_payload = {
        "token": SECRET_TOKEN,
        "name": caller_name,
        "contact": caller_phone,
        "address": "",
        "reason": consultation_reason,
        "preferred_language": preferred_language,
        "inquiry_type": inquiry_type,
        "consultation_reason": consultation_reason,
        "appointment_date_time": appointment_date_time,
        "urgency_level": urgency_level,
        "conversation_id": data.get("conversation_id", ""),
        "call_summary": analysis.get("transcript_summary", "")
    }

    try:
        response = requests.post(
            WEB_APP_URL,
            json=sheet_payload,
            timeout=15
        )

        response.raise_for_status()
        result = response.json()

        if not result.get("success"):
            return JSONResponse(
                {"error": "Google Sheets rejected the data"},
                status_code=502
            )

        print("Caller details successfully sent to Google Sheets.")

    except (requests.RequestException, ValueError) as error:
        print("Google Sheets connection error:", str(error))

        return JSONResponse(
            {"error": "Could not save caller details"},
            status_code=502
        )

    return {"status": "received", "saved": True}
