import os
import sys
import json
import unittest
from types import SimpleNamespace
from boto3.dynamodb.types import TypeDeserializer
from urllib.parse import urlparse, parse_qs

os.environ["TABLE_NAME"] = "mock-secret-santa"

sys.path.insert(0, os.path.abspath("backend/functions"))
import app


class FakeTable:
    def __init__(self):
        self.items = {}
        self.meta = SimpleNamespace(
            client=SimpleNamespace(transact_write_items=self.transact_write_items)
        )
        self.deserializer = TypeDeserializer()

    def transact_write_items(self, TransactItems):
        pending_puts = []
        pending_update = None

        for action in TransactItems:
            if "Put" in action:
                item = {
                    key: self.deserializer.deserialize(value)
                    for key, value in action["Put"]["Item"].items()
                }
                key = (item["PK"], item["SK"])
                if key in self.items:
                    raise Exception("ConditionalCheckFailedException")
                pending_puts.append((key, item))

            elif "Update" in action:
                update = action["Update"]
                key = (
                    self.deserializer.deserialize(update["Key"]["PK"]),
                    self.deserializer.deserialize(update["Key"]["SK"])
                )
                item = self.items.get(key)
                values = {
                    name: self.deserializer.deserialize(value)
                    for name, value in update["ExpressionAttributeValues"].items()
                }
                if not item or item.get("status") != values[":open"]:
                    raise Exception("ConditionalCheckFailedException")
                pending_update = (key, values)

        # Apply only after all transaction conditions pass.
        for key, item in pending_puts:
            self.items[key] = item

        if pending_update:
            key, values = pending_update
            self.items[key]["status"] = values[":assigned"]
            self.items[key]["assigned_at"] = values[":now"]

        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def put_item(self, Item):
        self.items[(Item["PK"], Item["SK"])] = dict(Item)
        return {}

    def get_item(self, Key):
        item = self.items.get((Key["PK"], Key["SK"]))
        return {"Item": dict(item)} if item else {}

    def query(self, **kwargs):
        return {"Items": [dict(item) for item in self.items.values()]}

    def update_item(
        self, Key, UpdateExpression,
        ExpressionAttributeValues, **kwargs
    ):
        key = (Key["PK"], Key["SK"])
        item = self.items.get(key)

        if not item:
            raise AssertionError(f"Missing item: {key}")

        if "wishlist" in UpdateExpression:
            item["wishlist"] = ExpressionAttributeValues[":wishlist"]

        if "#st" in UpdateExpression:
            if item.get("status") != ExpressionAttributeValues[":open"]:
                raise Exception("ConditionalCheckFailedException")
            item["status"] = ExpressionAttributeValues[":assigned"]
            item["assigned_at"] = ExpressionAttributeValues[":now"]

        return {"Attributes": dict(item)}


class SecretSantaWorkflowTests(unittest.TestCase):

    def setUp(self):
        self.table = FakeTable()
        app.table = self.table

    def call_api(self, method, path, body=None, headers=None):
        event = {
            "httpMethod": method,
            "path": path,
            "headers": headers or {},
            "body": json.dumps(body) if body is not None else None
        }
        result = app.lambda_handler(event, None)
        return result["statusCode"], json.loads(result["body"])

    def create_event(self):
        status, data = self.call_api(
            "POST",
            "/events",
            {
                "event_name": "Winter Hacks Test",
                "organizer_name": "Test Organiser",
                "budget": 500,
                "exchange_date": "2026-12-25"
            }
        )
        self.assertEqual(status, 201)
        self.assertIn("organizer_token", data)
        return data

    def add_participant(self, event_id, organizer_token, name):
        return self.call_api(
            "POST",
            f"/events/{event_id}/participants",
            {"name": name, "email": ""},
            {"x-organizer-token": organizer_token}
        )

    def test_complete_workflow_and_private_access(self):
        created = self.create_event()
        event_id = created["event_id"]
        organizer_token = created["organizer_token"]

        # Invalid organiser token must be rejected.
        status, _ = self.add_participant(
            event_id, "incorrect-token", "Unauthorised"
        )
        self.assertEqual(status, 401)

        participants = []
        for name in ["Alice", "Bob", "Charlie"]:
            status, data = self.add_participant(
                event_id, organizer_token, name
            )
            self.assertEqual(status, 201)
            self.assertIn("private_link", data)
            participants.append(data)

        # Assignment must not be possible with a wrong organiser token.
        status, _ = self.call_api(
            "POST",
            f"/events/{event_id}/assign",
            {},
            {"x-organizer-token": "wrong-token"}
        )
        self.assertEqual(status, 401)

        # Generate assignments.
        status, data = self.call_api(
            "POST",
            f"/events/{event_id}/assign",
            {},
            {"x-organizer-token": organizer_token}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["participant_count"], 3)

        # Read each participant's private page.
        assignments = {}
        for participant in participants:
            link = participant["private_link"]
            token = parse_qs(urlparse(link).query)["token"][0]

            status, data = self.call_api(
                "GET", f"/participant/{token}"
            )
            self.assertEqual(status, 200)
            self.assertIn("your_recipient", data)
            assignments[data["your_name"]] = data["your_recipient"]["name"]

        # Everyone gets one unique recipient, never themselves.
        self.assertEqual(set(assignments), {"Alice", "Bob", "Charlie"})
        self.assertEqual(set(assignments.values()), {"Alice", "Bob", "Charlie"})
        for giver, recipient in assignments.items():
            self.assertNotEqual(giver, recipient)

        # Participant can update their own wishlist.
        first_link = participants[0]["private_link"]
        first_token = parse_qs(urlparse(first_link).query)["token"][0]

        status, data = self.call_api(
            "PUT",
            f"/participant/{first_token}",
            {"wishlist": "Books and coffee"}
        )
        self.assertEqual(status, 200)

        status, data = self.call_api(
            "GET", f"/participant/{first_token}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["wishlist"], "Books and coffee")

        # Invalid and expired links must be rejected.
        status, _ = self.call_api(
            "GET", "/participant/invalid-token"
        )
        self.assertEqual(status, 401)

        digest = app.token_hash(first_token)
        access = self.table.items[(f"TOKEN#{digest}", "ACCESS")]
        access["expires_at"] = 0

        status, _ = self.call_api(
            "GET", f"/participant/{first_token}"
        )
        self.assertEqual(status, 401)

    def test_event_validation(self):
        status, _ = self.call_api(
            "POST",
            "/events",
            {
                "event_name": "",
                "organizer_name": "Test",
                "budget": 500,
                "exchange_date": "2026-12-25"
            }
        )
        self.assertEqual(status, 400)

    def test_assignment_requires_two_participants(self):
        created = self.create_event()

        self.add_participant(
            created["event_id"],
            created["organizer_token"],
            "Alice"
        )

        status, _ = self.call_api(
            "POST",
            f"/events/{created['event_id']}/assign",
            {},
            {"x-organizer-token": created["organizer_token"]}
        )
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
