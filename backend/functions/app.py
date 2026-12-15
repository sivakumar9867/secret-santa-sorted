import os
import json
import uuid
import hashlib
import secrets
import random
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from boto3.dynamodb.types import TypeSerializer

import boto3
from boto3.dynamodb.conditions import Key

TABLE_NAME = os.environ.get("TABLE_NAME", "")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "")
TOKEN_TTL_DAYS = 30
MAX_PARTICIPANTS = 40

dynamodb = boto3.resource("dynamodb") if TABLE_NAME else None
table = dynamodb.Table(TABLE_NAME) if dynamodb else None


def response(status, payload):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": FRONTEND_URL or "*",
            "Access-Control-Allow-Headers": "Content-Type,X-Organizer-Token",
            "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
            "Cache-Control": "no-store",
        },
        "body": json.dumps(payload, default=lambda value: int(value) if isinstance(value, Decimal) else str(value)),
    }


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def parse_body(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except (TypeError, json.JSONDecodeError):
        return None


def get_event_items(event_id):
    result = table.query(KeyConditionExpression=Key("PK").eq(f"EVENT#{event_id}"))
    return result.get("Items", [])


def get_meta(event_id):
    result = table.get_item(Key={"PK": f"EVENT#{event_id}", "SK": "META"})
    return result.get("Item")


def organizer_authorized(event_id, event):
    meta = get_meta(event_id)
    supplied = (event.get("headers") or {}).get("x-organizer-token") or (event.get("headers") or {}).get("X-Organizer-Token")
    if not meta or not supplied:
        return None
    if not secrets.compare_digest(meta.get("organizer_token_hash", ""), token_hash(supplied)):
        return None
    return meta


def participant_from_token(token):
    if not token or len(token) < 30:
        return None
    digest = token_hash(token)
    result = table.query(
        IndexName="" if False else None,
        KeyConditionExpression=Key("PK").eq("__never__"),
    ) if False else None
    # Token records are stored under their event partition. Scan is avoided by
    # using a dedicated token partition key for direct lookup.
    result = table.get_item(Key={"PK": f"TOKEN#{digest}", "SK": "ACCESS"})
    access = result.get("Item")
    if not access or int(access.get("expires_at", 0)) < int(datetime.now(timezone.utc).timestamp()):
        return None
    return access


def handler(event, context):
    if not table:
        return response(500, {"error": "TABLE_NAME environment variable is not configured."})

    method = event.get("httpMethod", "GET").upper()
    path = event.get("path", "/").rstrip("/") or "/"
    if method == "OPTIONS":
        return response(200, {"message": "CORS preflight"})

    if method == "GET" and path == "/health":
        return response(200, {"status": "ok", "application": "Secret Santa, Sorted"})

    body = parse_body(event)
    if body is None:
        return response(400, {"error": "Request body must be a valid JSON object."})

    # Create a new exchange. The organiser token is shown only once.
    if method == "POST" and path == "/events":
        event_name = str(body.get("event_name", "")).strip()
        organizer_name = str(body.get("organizer_name", "")).strip()
        budget = body.get("budget")
        exchange_date = str(body.get("exchange_date", "")).strip()
        if not event_name or not organizer_name or budget in (None, "") or not exchange_date:
            return response(400, {"error": "event_name, organizer_name, budget and exchange_date are required."})
        try:
            budget_value = Decimal(str(budget))
            if budget_value <= 0 or budget_value > Decimal("1000000"):
                raise ValueError()
            datetime.strptime(exchange_date, "%Y-%m-%d")
        except (ValueError, TypeError):
            return response(400, {"error": "Enter a positive budget and exchange_date in YYYY-MM-DD format."})

        event_id = str(uuid.uuid4())
        organizer_token = secrets.token_urlsafe(32)
        now = int(datetime.now(timezone.utc).timestamp())
        table.put_item(Item={
            "PK": f"EVENT#{event_id}", "SK": "META", "event_id": event_id,
            "event_name": event_name, "organizer_name": organizer_name,
            "budget": budget_value, "exchange_date": exchange_date,
            "status": "OPEN", "organizer_token_hash": token_hash(organizer_token),
            "created_at": now,
        })
        return response(201, {
            "message": "Event created. Save the organiser token securely; it will not be shown again.",
            "event_id": event_id, "event_name": event_name,
            "organizer_token": organizer_token,
        })

    # Add participants to an event.
    if method == "POST" and path.startswith("/events/") and path.endswith("/participants"):
        event_id = path.split("/")[2]
        meta = organizer_authorized(event_id, event)
        if not meta:
            return response(401, {"error": "Invalid or missing organiser token."})
        if meta.get("status") != "OPEN":
            return response(409, {"error": "Participants cannot be changed after assignments are generated."})
        name = str(body.get("name", "")).strip()
        email = str(body.get("email", "")).strip().lower()
        if not name or len(name) > 100:
            return response(400, {"error": "A participant name (up to 100 characters) is required."})
        if email and (len(email) > 254 or "@" not in email):
            return response(400, {"error": "Enter a valid email address or leave it blank."})
        items = get_event_items(event_id)
        participants = [item for item in items if item.get("SK", "").startswith("PARTICIPANT#")]
        if len(participants) >= MAX_PARTICIPANTS:
            return response(400, {"error": f"An event can have at most {MAX_PARTICIPANTS} participants in this version."})
        if email and any(item.get("email", "").lower() == email for item in participants):
            return response(409, {"error": "That email address is already in this event."})
        participant_id = str(uuid.uuid4())
        token = secrets.token_urlsafe(32)
        expires = int((datetime.now(timezone.utc) + timedelta(days=TOKEN_TTL_DAYS)).timestamp())
        table.put_item(Item={
            "PK": f"EVENT#{event_id}", "SK": f"PARTICIPANT#{participant_id}",
            "participant_id": participant_id, "name": name, "email": email,
            "wishlist": "", "created_at": int(datetime.now(timezone.utc).timestamp()),
        })
        table.put_item(Item={
            "PK": f"TOKEN#{token_hash(token)}", "SK": "ACCESS",
            "event_id": event_id, "participant_id": participant_id,
            "expires_at": expires, "ttl": expires,
        })
        base = FRONTEND_URL.rstrip("/")
        private_link = f"{base}/participant.html?token={token}" if base else f"/participant.html?token={token}"
        return response(201, {"message": "Participant added.", "participant": {"id": participant_id, "name": name, "email": email}, "private_link": private_link})

    # Generate a random derangement (nobody draws themselves).
    if method == "POST" and path.startswith("/events/") and path.endswith("/assign"):
        event_id = path.split("/")[2]
        meta = organizer_authorized(event_id, event)
        if not meta:
            return response(401, {"error": "Invalid or missing organiser token."})
        if meta.get("status") != "OPEN":
            return response(409, {"error": "Assignments have already been generated."})
        items = get_event_items(event_id)
        participants = [item for item in items if item.get("SK", "").startswith("PARTICIPANT#")]
        if len(participants) < 2:
            return response(400, {"error": "Add at least two participants before generating assignments."})
        ids = [item["participant_id"] for item in participants]
        recipients = ids[:]
        rng = random.SystemRandom()
        for _ in range(1000):
            rng.shuffle(recipients)
            if all(giver != recipient for giver, recipient in zip(ids, recipients)):
                break
        else:
            return response(500, {"error": "Could not generate a valid assignment. Please retry."})

        created_keys = []

        try:
            for giver_id, recipient_id in zip(ids, recipients):
                assignment = {
                    "PK": f"EVENT#{event_id}",
                    "SK": f"ASSIGNMENT#{giver_id}",
                    "giver_id": giver_id,
                    "recipient_id": recipient_id,
                }

                table.put_item(
                    Item=assignment,
                    ConditionExpression="attribute_not_exists(PK) AND attribute_not_exists(SK)",
                )
                created_keys.append({
                    "PK": assignment["PK"],
                    "SK": assignment["SK"],
                })

            table.update_item(
                Key={"PK": f"EVENT#{event_id}", "SK": "META"},
                UpdateExpression="SET #st = :assigned, assigned_at = :now",
                ConditionExpression="#st = :open",
                ExpressionAttributeNames={"#st": "status"},
                ExpressionAttributeValues={
                    ":assigned": "ASSIGNED",
                    ":open": "OPEN",
                    ":now": int(datetime.now(timezone.utc).timestamp()),
                },
            )

        except Exception:
            for key in created_keys:
                table.delete_item(Key=key)
            raise


        links = []
        for participant in participants:
            # The raw participant token is deliberately not recoverable from storage.
            # Save each private link when the participant is added.
            links.append({
                "name": participant["name"],
                "email": participant.get("email", ""),
                "private_link": "Use the private link returned when this participant was added."
            })
        return response(200, {"message": "Assignments generated. Each participant can view only their own draw using their private link.", "participant_count": len(participants), "participants": links})

    # Participant reads their draw or updates their wishlist using the private token.
    if path.startswith("/participant/"):
        token = path.split("/")[2] if len(path.split("/")) > 2 else ""
        access = participant_from_token(token)
        if not access:
            return response(401, {"error": "This private link is invalid or expired."})
        event_id = access["event_id"]
        participant_id = access["participant_id"]
        own = table.get_item(Key={"PK": f"EVENT#{event_id}", "SK": f"PARTICIPANT#{participant_id}"}).get("Item")
        if not own:
            return response(404, {"error": "Participant not found."})
        meta = get_meta(event_id)
        if method == "PUT":
            wishlist = str(body.get("wishlist", "")).strip()
            if len(wishlist) > 2000:
                return response(400, {"error": "Wishlist must be 2,000 characters or fewer."})
            table.update_item(
                Key={"PK": f"EVENT#{event_id}", "SK": f"PARTICIPANT#{participant_id}"},
                UpdateExpression="SET wishlist = :wishlist",
                ExpressionAttributeValues={":wishlist": wishlist},
            )
            own["wishlist"] = wishlist
            return response(200, {"message": "Gift preferences saved."})
        if method == "GET":
            result = {"event_name": meta["event_name"], "budget": meta["budget"], "exchange_date": meta["exchange_date"], "your_name": own["name"], "wishlist": own.get("wishlist", ""), "status": meta["status"]}
            if meta.get("status") == "ASSIGNED":
                assignment = table.get_item(Key={"PK": f"EVENT#{event_id}", "SK": f"ASSIGNMENT#{participant_id}"}).get("Item")
                if assignment:
                    recipient = table.get_item(Key={"PK": f"EVENT#{event_id}", "SK": f"PARTICIPANT#{assignment['recipient_id']}"}).get("Item")
                    if recipient:
                        result["your_recipient"] = {"name": recipient["name"], "wishlist": recipient.get("wishlist", "")}
            return response(200, result)
        return response(405, {"error": "Method not allowed."})

    return response(404, {"error": "Route not found."})


# AWS Lambda entry point
def lambda_handler(event, context):
    try:
        return handler(event, context)
    except Exception as exc:
        print(f"Unhandled application error: {type(exc).__name__}: {exc}")
        cancellation_reasons = getattr(exc, "response", {}).get(
            "CancellationReasons", []
        )
        if cancellation_reasons:
            print(f"DynamoDB transaction cancellation reasons: {cancellation_reasons}")
        return response(500, {"error": "An unexpected server error occurred."})
