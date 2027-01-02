"""Exercise workspace and attachment routes inside a temporary data directory."""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from public.api import attachments as attachment_routes
from public.api import app as module
from public.config.model_config import WorkspaceConfig
from public.contracts.messages import ModelReply, TextPart
from public.contracts.tools import ToolResult
from public.contracts.workspace import Usage
from public.llm.streaming import TEXT, TOOL_DELTA, TOOL_START, StreamEvent
from public.llm import resolver
from public.runtime import reply as runtime_reply
from public.storage import chats, projects
from public.tools.registry import Registry, Tool
from pydantic import BaseModel

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
CSV = "元素,能量\nSi,-4.6\n".encode("utf-8")
HEADER = {"X-File-Name": "structure.png", "Content-Type": "image/png"}


def fake_stream(*args, **kwargs):
    """Stand in for a streamed completion that returns one text event."""
    yield StreamEvent(TEXT, text="A reply.")


def frames(response) -> list:
    """Decode the server-sent events of a streaming response.

    Args:
        response: TestClient response with an event-stream body.

    Returns:
        list: Parsed events in order.
    """
    return [json.loads(line[5:]) for line in response.text.split("\n\n") if line.startswith("data:")]


def upload(client: TestClient, url: str, data: bytes, name: str) -> dict:
    """Upload raw bytes to an attachment route.

    Args:
        client (TestClient): API client.
        url (str): Attachment route of an existing chat.
        data (bytes): File content.
        name (str): URL-encoded file name.

    Returns:
        dict: Parsed response.
    """
    response = client.post(url, content=data, headers={"X-File-Name": name})
    return {"status": response.status_code, "body": response.json()}


class WorkspaceApiTests(unittest.TestCase):
    def setUp(self) -> None:
        """Serve the API against temporary storage roots."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for patcher in (patch.object(chats, "CHATS", root / "chats"), patch.object(projects, "PROJECTS", root / "projects")):
            patcher.start()
            self.addCleanup(patcher.stop)
        settings = WorkspaceConfig.model_validate({"initialized": True, "defaultModel": "custom-test/chat-model", "providers": [
            {"id": "custom-test", "name": "Test", "host": "https://example.org", "enabled": True,
             "models": [{"id": "chat-model"}, {"id": "no-vision", "capabilities": {"vision": False}}]},
        ]})
        answer = ModelReply(text="A reply.", usage=Usage(input_tokens=12, output_tokens=3))
        for patcher in (patch.object(resolver, "load_config", return_value=settings),
                        patch.object(runtime_reply, "get_secret", return_value="sample-key"),
                        patch.object(runtime_reply, "complete", return_value=answer),
                        patch.object(runtime_reply, "stream_complete", side_effect=fake_stream)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(module.app)

    def test_workspace_lists_projects_and_chats(self) -> None:
        """Create projects and chats under the scope rules and list them together."""
        self.assertEqual(self.client.get("/api/workspace").json(), {"projects": [], "chats": []})
        self.assertEqual(self.client.post("/api/projects", json={"name": "SiO2", "agent": "nobody"}).status_code, 422)
        project = self.client.post("/api/projects", json={"name": "SiO2", "agent": "mlp"})
        self.assertEqual(project.status_code, 201)
        project_id = project.json()["id"]
        scoped = self.client.post(f"/api/projects/{project_id}/chats", json={"kind": "chat"})
        task = self.client.post(f"/api/projects/{project_id}/chats", json={"kind": "task"})
        personal = self.client.post("/api/chats", json={})
        self.assertEqual((scoped.status_code, task.status_code, personal.status_code), (201, 201, 201))
        self.assertEqual(scoped.json()["agent"], "mlp")
        self.assertEqual(personal.json()["agent"], "")
        self.assertEqual(task.json()["kind"], "task")
        self.assertEqual(self.client.post("/api/chats", json={"kind": "task"}).status_code, 422)
        listed = self.client.get("/api/workspace").json()
        self.assertEqual([item["id"] for item in listed["projects"]], [project_id])
        self.assertEqual([(item["id"], item["project"]) for item in listed["chats"]],
                         [(personal.json()["id"], None), (task.json()["id"], project_id), (scoped.json()["id"], project_id)])
        # The sidebar lists chats without their entries; search runs on the server.
        self.assertNotIn("entries", listed["chats"][0])
        self.assertIn("preview", listed["chats"][0])
        personal_id, scoped_id = personal.json()["id"], scoped.json()["id"]
        frames(self.client.post(f"/api/chats/{personal_id}/messages/stream", json={"content": "quartz hardness"}))
        frames(self.client.post(f"/api/projects/{project_id}/chats/{scoped_id}/messages/stream", json={"content": "quartz in a project"}))
        self.assertEqual(self.client.get(f"/api/chats/{personal_id}").json()["entries"][0]["content"], "quartz hardness")
        self.assertEqual(next(item for item in self.client.get("/api/workspace").json()["chats"] if item["id"] == personal_id)["preview"], "quartz hardness")
        self.assertEqual([item["id"] for item in self.client.get("/api/workspace/search", params={"q": "QUARTZ"}).json()["chats"]],
                         [personal_id])
        self.assertEqual([item["id"] for item in self.client.get("/api/workspace/search", params={"q": "quartz", "project": project_id}).json()["chats"]],
                         [scoped_id])
        self.assertEqual(self.client.get("/api/workspace/search", params={"q": "quartz", "project": "not-a-uuid"}).status_code, 422)
        self.assertEqual(self.client.get("/api/workspace/search", params={"q": "   "}).status_code, 422)
        self.assertEqual(self.client.get("/api/workspace/search", params={"q": "nothing here"}).json(), {"chats": []})

    def test_lookup_and_delete_rules(self) -> None:
        """Report missing, malformed and misplaced identifiers, and cascade project deletion."""
        project = self.client.post("/api/projects", json={"name": "SiO2", "agent": "mlp"}).json()
        chat = self.client.post(f"/api/projects/{project['id']}/chats", json={}).json()
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}/chats/{chat['id']}").json()["id"], chat["id"])
        self.assertEqual(self.client.get(f"/api/chats/{chat['id']}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}/chats/not-a-uuid").status_code, 422)
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}/chats/{uuid4()}").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/projects/{project['id']}/chats/{chat['id']}").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/projects/{project['id']}/chats/{chat['id']}").status_code, 404)
        self.client.post(f"/api/projects/{project['id']}/chats", json={})
        self.assertEqual(self.client.delete(f"/api/projects/{project['id']}").status_code, 204)
        self.assertEqual(self.client.get("/api/workspace").json(), {"projects": [], "chats": []})

    def test_upload_and_download(self) -> None:
        """Store uploads judged by content and serve them with a safe disposition."""
        chat = self.client.post("/api/chats", json={}).json()
        url = f"/api/chats/{chat['id']}/attachments"
        image = upload(self.client, url, PNG, "structure.png")
        self.assertEqual(image["status"], 201)
        self.assertEqual((image["body"]["type"], image["body"]["mime_type"], image["body"]["size"]), ("image", "image/png", len(PNG)))
        table = upload(self.client, url, CSV, "energies.csv")
        self.assertEqual((table["body"]["type"], table["body"]["mime_type"], table["body"]["text_chars"]), ("text", "text/csv", len(CSV.decode())))
        self.assertEqual(self.client.post(url, content=PNG).status_code, 422)
        self.assertEqual(self.client.post(url, content=b"\x00\x01", headers=HEADER).status_code, 422)
        self.assertEqual(self.client.post(url, content=b"", headers=HEADER).status_code, 422)
        self.assertEqual(self.client.post(f"/api/chats/00000000-0000-0000-0000-000000000000/attachments", content=PNG, headers=HEADER).status_code, 404)
        with patch.object(attachment_routes, "MAX_UPLOAD_BYTES", 8):
            self.assertEqual(self.client.post(url, content=PNG, headers=HEADER).status_code, 413)
        served = self.client.get(f"{url}/{image['body']['id']}")
        self.assertEqual((served.status_code, served.headers["content-type"]), (200, "image/png"))
        self.assertTrue(served.headers["content-disposition"].startswith("inline"))
        self.assertEqual(served.content, PNG)
        downloaded = self.client.get(f"{url}/{table['body']['id']}")
        self.assertEqual(downloaded.headers["content-type"], "application/octet-stream")
        self.assertTrue(downloaded.headers["content-disposition"].startswith("attachment"))
        self.assertEqual(self.client.get(f"{url}/not-a-uuid").status_code, 422)
        self.assertEqual(self.client.get(f"{url}/{chat['id']}").status_code, 404)

    def test_project_files_survive_source_deletion(self) -> None:
        """Reuse a saved file only inside its project and protect live references."""
        project = self.client.post("/api/projects", json={"name": "SiO2", "agent": "mlp"}).json()
        base = f"/api/projects/{project['id']}"
        source = self.client.post(f"{base}/chats", json={}).json()["id"]
        chat = f"{base}/chats/{source}"
        item = upload(self.client, f"{chat}/attachments", CSV, "table.csv")["body"]
        ref = {"id": item["id"], "name": item["name"]}
        body = {"content": "Read", "attachments": [ref]}
        saved = {"chat_id": source, "attachment_id": item["id"]}
        self.assertEqual(self.client.post(f"{base}/files", json=saved).status_code, 404)
        self.assertEqual(self.client.post(f"{chat}/messages", json=body).status_code, 200)
        for _ in range(2):
            self.assertEqual(self.client.post(f"{base}/files", json=saved).json(), item)
        self.client.delete(chat)
        self.assertEqual(self.client.get(f"{base}/files/{item['id']}").content, CSV)
        target = self.client.post(f"{base}/chats", json={"kind": "task"}).json()["id"]
        task = f"{base}/chats/{target}"
        result = self.client.post(f"{task}/messages", json=body).json()
        self.assertNotIn("error", result)
        self.assertEqual(result["entries"][0]["attachments"], [item])
        self.assertEqual(self.client.get(f"{task}/attachments/{item['id']}").content, CSV)
        records = self.client.get(f"{base}/files").json()
        self.assertEqual([r["id"] for r in records[0]["references"]], [target])
        self.assertEqual(self.client.delete(f"{base}/files/{item['id']}").status_code, 409)
        other = self.client.post("/api/projects", json={"name": "Other", "agent": "mlp"}).json()
        other_url = f"/api/projects/{other['id']}/chats"
        other_chat = self.client.post(other_url, json={}).json()["id"]
        self.assertEqual(self.client.post(f"{other_url}/{other_chat}/messages", json=body).status_code, 422)
        self.client.delete(task)
        self.assertEqual(self.client.delete(f"{base}/files/{item['id']}").status_code, 204)

    def test_text_preview_pages(self) -> None:
        """Page through the original document with normalized line breaks."""
        chat = self.client.post("/api/chats", json={}).json()
        url = f"/api/chats/{chat['id']}/attachments"
        data = ("能" * 40_000 + "\r\n<svg>").encode("gb18030")
        item = upload(self.client, url, data, "note.txt")["body"]
        preview = f"{url}/{item['id']}/text"
        page = self.client.get(preview).json()
        self.assertEqual(page["next"], 40_000)
        self.assertEqual(self.client.get(preview, params={"offset": page["next"]}).json()["text"], "\n<svg>")
        self.assertEqual(self.client.get(preview, params={"full": True}).headers["content-type"], "text/plain; charset=utf-8")
        image = upload(self.client, url, PNG, "a.png")["body"]
        self.assertEqual(self.client.get(f"{url}/{image['id']}/text").status_code, 422)

    def test_message_references_uploaded_attachments(self) -> None:
        """Derive attachment metadata from the stored files and answer the message."""
        chat = self.client.post("/api/chats", json={}).json()
        url = f"/api/chats/{chat['id']}/attachments"
        image = upload(self.client, url, PNG, "structure.png")["body"]
        table = upload(self.client, url, CSV, "energies.csv")["body"]
        messages = f"/api/chats/{chat['id']}/messages"
        sent = self.client.post(messages, json={"content": "看一下", "attachments": [
            {"id": image["id"], "name": "rename-does-not-matter.pdf"}, {"id": table["id"], "name": "energies.csv"},
        ]})
        self.assertEqual(sent.status_code, 200)
        self.assertNotIn("error", sent.json())
        entry = sent.json()["entries"][0]
        self.assertEqual([(item["type"], item["name"]) for item in entry["attachments"]], [("image", "rename-does-not-matter.pdf"), ("text", "energies.csv")])
        self.assertEqual(entry["attachments"][0]["mime_type"], "image/png")
        answered = sent.json()["entries"][1]
        self.assertEqual((answered["role"], answered["content"], answered["model"]), ("assistant", "A reply.", "custom-test/chat-model"))
        self.assertEqual([c["name"] for c in answered["citations"]], ["energies.csv"])
        self.assertEqual(sent.json()["title"], "A reply")
        self.assertEqual(self.client.post(messages, json={"content": "hello"}).json()["entries"][-1]["content"], "A reply.")
        refused = self.client.post(messages, json={"content": "hello", "model": "custom-test/missing"})
        self.assertEqual((refused.status_code, refused.json()["entries"][-1]["role"]), (200, "user"))
        self.assertIn("Unknown chat model", refused.json()["error"])
        self.assertNotIn("error", self.client.post(messages, json={"content": "hello", "model": "custom-test/chat-model"}).json())
        unknown = str(uuid4())
        self.assertEqual(self.client.post(messages, json={"content": "hello", "attachments": [{"id": unknown, "name": "x.png"}]}).status_code, 422)
        self.assertEqual(self.client.post(messages, json={"content": "   "}).status_code, 422)
        self.assertEqual(self.client.post(f"/api/chats/{unknown}/messages", json={"content": "hello"}).status_code, 404)
        self.assertEqual(len(self.client.get(f"/api/chats/{chat['id']}").json()["entries"]), 7)

    def test_reply_errors_keep_the_user_message(self) -> None:
        """Store the user message even when the model fails or cannot view the attached image."""
        chat = self.client.post("/api/chats", json={}).json()
        messages = f"/api/chats/{chat['id']}/messages"
        with patch.object(runtime_reply, "stream_complete", side_effect=httpx.ConnectTimeout("slow")):
            failed = self.client.post(messages, json={"content": "hello"})
        self.assertEqual((failed.status_code, [e["role"] for e in failed.json()["entries"]]), (200, ["user"]))
        self.assertEqual(failed.json()["error"], "The model request timed out.")
        image = upload(self.client, f"/api/chats/{chat['id']}/attachments", PNG, "structure.png")["body"]
        settings = WorkspaceConfig.model_validate({"initialized": True, "defaultModel": "custom-test/no-vision", "providers": [
            {"id": "custom-test", "name": "Test", "host": "https://example.org", "enabled": True,
             "models": [{"id": "no-vision", "capabilities": {"vision": False}}]},
        ]})
        with patch.object(resolver, "load_config", return_value=settings):
            refused = self.client.post(messages, json={"content": "look", "attachments": [{"id": image["id"], "name": "structure.png"}]})
        self.assertEqual([e["role"] for e in refused.json()["entries"]], ["user", "user"])
        self.assertIn("cannot view images", refused.json()["error"])

    def test_stream_endpoint(self) -> None:
        """Stream the reply as server-sent events and end with the stored chat."""
        chat = self.client.post("/api/chats", json={}).json()
        url = f"/api/chats/{chat['id']}/messages/stream"
        response = self.client.post(url, json={"content": "hello"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
        events = frames(response)
        self.assertEqual([event["type"] for event in events], ["user", "delta", "done"])
        self.assertEqual(events[0]["entry"]["content"], "hello")
        self.assertEqual("".join(event["text"] for event in events if event["type"] == "delta"), "A reply.")
        self.assertEqual(events[-1]["chat"]["entries"][-1]["model"], "custom-test/chat-model")
        self.assertEqual(events[-1]["chat"]["title"], "A reply")
        with patch.object(runtime_reply, "stream_complete", side_effect=ValueError("The model returned no text.")):
            failed = frames(self.client.post(url, json={"content": "again"}))
        self.assertEqual([event["type"] for event in failed], ["user", "error"])
        self.assertEqual(failed[-1]["message"], "The model returned no text.")
        self.assertEqual(self.client.post(f"/api/chats/{uuid4()}/messages/stream", json={"content": "x"}).status_code, 404)
        self.assertEqual(self.client.post(url, json={"content": "hello", "effort": "medium"}).status_code, 422)
        self.assertEqual(self.client.post(url, json={"content": "hello", "effort": "low"}).status_code, 200)
        renamed = self.client.patch(f"/api/chats/{chat['id']}", json={"title": "  Renamed chat  "})
        self.assertEqual((renamed.status_code, renamed.json()["title"]), (200, "Renamed chat"))
        self.assertEqual(self.client.get(f"/api/chats/{chat['id']}").json()["title"], "Renamed chat")
        self.assertEqual(self.client.patch(f"/api/chats/{chat['id']}", json={"title": "   "}).status_code, 422)
        self.assertEqual(self.client.patch(f"/api/chats/{chat['id']}", json={"title": "x" * 201}).status_code, 422)
        self.assertEqual(self.client.patch(f"/api/chats/{uuid4()}", json={"title": "Missing"}).status_code, 404)
        project = self.client.post("/api/projects", json={"name": "P", "agent": "mlp"}).json()
        scoped = self.client.post(f"/api/projects/{project['id']}/chats", json={}).json()
        self.assertEqual(self.client.patch(f"/api/projects/{project['id']}/chats/{scoped['id']}", json={"title": "Project chat"}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/chats/{chat['id']}/stop").status_code, 204)
        self.assertEqual(self.client.post(f"/api/chats/{uuid4()}/stop").status_code, 404)

    def test_branches_from_regenerate_and_edit(self) -> None:
        """Regenerate answers, switch branches and edit a question while keeping every version."""
        chat = self.client.post("/api/chats", json={}).json()
        base = f"/api/chats/{chat['id']}"
        seen: list = []

        def answering(text: str):
            """Build a stream that records the context it receives.

            Args:
                text (str): Answer the stream returns.

            Returns:
                A generator function standing in for stream_complete.
            """

            def stream(*args, **kwargs):
                seen.append(args[3])
                yield StreamEvent(TEXT, text=text)

            return stream

        def spoken(messages) -> list:
            """List the text of every non-system message.

            Args:
                messages: Context sent to the model.

            Returns:
                list: Text parts in order.
            """
            return [part.text for message in messages[1:] for part in message.parts if isinstance(part, TextPart)]

        def select(entry_id: str) -> dict:
            """Show the branch that starts at an entry.

            Args:
                entry_id (str): Stored entry.

            Returns:
                dict: Updated chat.
            """
            response = self.client.post(f"{base}/entries/{entry_id}/select")
            self.assertEqual(response.status_code, 200)
            return response.json()

        with patch.object(runtime_reply, "stream_complete", side_effect=answering("A reply.")):
            first = frames(self.client.post(base + "/messages/stream", json={"content": "hello"}))[-1]["chat"]
        question, old_answer = first["entries"]
        self.assertEqual((old_answer["parent"], first["head"]), (question["id"], old_answer["id"]))

        # Regenerating adds a second answer under the same question.
        seen.clear()
        with patch.object(runtime_reply, "stream_complete", side_effect=answering("Better reply.")):
            events = frames(self.client.post(base + "/regenerate", json={"model": "custom-test/chat-model"}))
        self.assertEqual([event["type"] for event in events], ["chat", "delta", "done"])
        self.assertEqual(events[0]["chat"]["head"], question["id"])
        regenerated = events[-1]["chat"]
        new_answer = regenerated["entries"][-1]
        self.assertEqual((new_answer["parent"], regenerated["head"]), (question["id"], new_answer["id"]))
        self.assertEqual(spoken(seen[0]), ["hello"])

        # A follow-up attaches to the answer shown at the time.
        seen.clear()
        with patch.object(runtime_reply, "stream_complete", side_effect=answering("Next reply.")):
            followed = frames(self.client.post(base + "/messages/stream", json={"content": "and now?"}))[-1]["chat"]
        self.assertEqual(spoken(seen[0]), ["hello", "Better reply.", "and now?"])
        follow_up, follow_up_answer = followed["entries"][-2:]
        self.assertEqual(follow_up["parent"], new_answer["id"])

        # Switching to the earlier answer shows its branch, which ends there.
        self.assertEqual(select(old_answer["id"])["head"], old_answer["id"])
        # Switching back shows the follow-up that the later answer leads to.
        self.assertEqual(select(new_answer["id"])["head"], follow_up_answer["id"])
        self.assertEqual(select(follow_up_answer["id"])["head"], follow_up_answer["id"])

        # A regeneration that produces nothing returns the head to the earlier answer.
        with patch.object(runtime_reply, "stream_complete", side_effect=ValueError("The model returned no text.")):
            failed = frames(self.client.post(base + "/regenerate", json={}))
        self.assertEqual([event["type"] for event in failed], ["chat", "error", "chat"])
        self.assertEqual(failed[0]["chat"]["head"], follow_up["id"])
        self.assertEqual(failed[-1]["chat"]["head"], follow_up_answer["id"])

        # Editing the first question starts a new branch at the same point.
        seen.clear()
        with patch.object(runtime_reply, "stream_complete", side_effect=answering("Edited reply.")):
            events = frames(self.client.post(f"{base}/messages/{question['id']}/edit", json={"content": "hello there"}))
        self.assertEqual([event["type"] for event in events], ["chat", "delta", "done"])
        edited_question = events[0]["chat"]["entries"][-1]
        self.assertEqual((edited_question["role"], edited_question["parent"], events[0]["chat"]["head"]),
                         ("user", "", edited_question["id"]))
        self.assertEqual(spoken(seen[0]), ["hello there"])
        self.assertEqual(events[-1]["chat"]["head"], events[-1]["chat"]["entries"][-1]["id"])

        # Selecting the original question shows its branch again.
        restored = select(question["id"])
        self.assertEqual(restored["head"], follow_up_answer["id"])
        self.assertEqual([entry["id"] for entry in restored["entries"][:2]], [question["id"], old_answer["id"]])

        # Attachments of an edited question are the ones submitted with it.
        image = upload(self.client, f"{base}/attachments", PNG, "structure.png")["body"]
        with patch.object(runtime_reply, "stream_complete", side_effect=answering("Seen.")):
            attached = frames(self.client.post(base + "/messages/stream", json={
                "content": "look", "attachments": [{"id": image["id"], "name": "structure.png"}]}))[-1]["chat"]
        attached_question = attached["entries"][-2]
        self.assertEqual(len(attached_question["attachments"]), 1)
        with patch.object(runtime_reply, "stream_complete", side_effect=answering("Edited.")):
            events = frames(self.client.post(f"{base}/messages/{attached_question['id']}/edit", json={"content": "look again"}))
        self.assertEqual(events[0]["chat"]["entries"][-1]["attachments"], [])
        self.assertEqual(self.client.post(f"{base}/messages/{attached_question['id']}/edit", json={
            "content": "x", "attachments": [{"id": str(uuid4()), "name": "missing.png"}]}).status_code, 422)

        self.assertEqual(self.client.post(base + f"/entries/{uuid4()}/select").status_code, 404)
        self.assertEqual(self.client.post(base + "/entries/not-an-id/select").status_code, 422)
        self.assertEqual(self.client.post(f"{base}/messages/{uuid4()}/edit", json={"content": "x"}).status_code, 404)
        self.assertEqual(self.client.post(f"{base}/messages/{old_answer['id']}/edit", json={"content": "x"}).status_code, 404)
        self.assertEqual(self.client.post(f"{base}/messages/{question['id']}/edit", json={"content": "  "}).status_code, 422)
        self.assertEqual(self.client.post(f"/api/chats/{uuid4()}/regenerate", json={}).status_code, 404)
        empty = self.client.post("/api/chats", json={}).json()
        self.assertEqual(self.client.post(f"/api/chats/{empty['id']}/regenerate", json={}).status_code, 422)
        self.assertEqual(self.client.post(f"/api/chats/{uuid4()}/messages/{uuid4()}/edit", json={"content": "x"}).status_code, 404)

        project = self.client.post("/api/projects", json={"name": "P", "agent": "mlp"}).json()
        scoped = self.client.post(f"/api/projects/{project['id']}/chats", json={}).json()
        scoped_base = f"/api/projects/{project['id']}/chats/{scoped['id']}"
        frames(self.client.post(scoped_base + "/messages/stream", json={"content": "in project"}))
        events = frames(self.client.post(scoped_base + "/regenerate", json={}))
        self.assertEqual([event["type"] for event in events], ["chat", "delta", "done"])
        self.assertEqual(len(events[-1]["chat"]["entries"]), 3)
        scoped_question = events[-1]["chat"]["entries"][0]["id"]
        events = frames(self.client.post(f"{scoped_base}/messages/{scoped_question}/edit", json={"content": "in project, edited"}))
        self.assertEqual(([event["type"] for event in events], len(events[-1]["chat"]["entries"])), (["chat", "delta", "done"], 5))
        self.assertEqual(self.client.post(f"{scoped_base}/entries/{uuid4()}/select").status_code, 404)

    def test_regenerate_restores_after_tool_calls_without_an_answer(self) -> None:
        """Return to the earlier answer when a regenerated reply stored tool calls but no text."""

        class Echo(BaseModel):
            text: str

        def run(args, context):
            """Echo the text.

            Args:
                args: Validated arguments.
                context: Unused call context.
            """
            return ToolResult(output=f"echo:{args.text}")

        rounds: list = []

        def streams(*args, **kwargs):
            """Call a tool once, then fail before producing text."""
            if not rounds:
                rounds.append(1)
                yield StreamEvent(TOOL_START, index=0, call_id="c1", name="echo")
                yield StreamEvent(TOOL_DELTA, index=0, text='{"text": "x"}')
            else:
                raise ValueError("The model returned no text.")

        chat = self.client.post("/api/chats", json={}).json()
        base = f"/api/chats/{chat['id']}"
        question, answer = frames(self.client.post(base + "/messages/stream", json={"content": "hello"}))[-1]["chat"]["entries"]
        with patch.object(module.messages, "platform_tools", return_value=Registry((Tool("echo", "Echo", Echo, run),))), \
             patch.object(runtime_reply, "stream_complete", side_effect=streams):
            events = frames(self.client.post(base + "/regenerate", json={}))
        self.assertEqual([event["type"] for event in events], ["chat", "tool_start", "step", "error", "chat"])
        self.assertEqual(events[0]["chat"]["head"], question["id"])
        self.assertEqual(events[-1]["chat"]["head"], answer["id"])
        stored = self.client.get(base).json()
        self.assertEqual([(entry["type"], entry["parent"]) for entry in stored["entries"][-1:]], [("tool_call", question["id"])])
        self.assertFalse(runtime_reply.reply_running(chat["id"]))

    def test_text_pieces_are_sent_together(self) -> None:
        """Send the text collected within a few dozen milliseconds as one event."""

        def drops(*args, **kwargs):
            """Drip the answer one character at a time."""
            for piece in "a" * 200:
                yield StreamEvent(TEXT, text=piece)

        chat = self.client.post("/api/chats", json={}).json()
        with patch.object(runtime_reply, "stream_complete", side_effect=drops):
            events = frames(self.client.post(f"/api/chats/{chat['id']}/messages/stream", json={"content": "hello"}))
        kinds = [event["type"] for event in events]
        self.assertEqual((kinds[0], kinds[-1]), ("user", "done"))
        self.assertLess(kinds.count("delta"), 10)
        self.assertEqual(events[1]["text"], "a")
        self.assertEqual("".join(event["text"] for event in events if event["type"] == "delta"), "a" * 200)

    def test_reply_runs_without_its_reader_and_can_be_joined_again(self) -> None:
        """Finish and store a reply after its reader has gone, and let a new reader catch up."""

        def gate(*args, **kwargs):
            """Wait until the test releases the model, then answer."""
            entered.set()
            release.wait(5)
            yield StreamEvent(TEXT, text="A slow reply.")

        entered, release = threading.Event(), threading.Event()
        chat = self.client.post("/api/chats", json={}).json()
        base = f"/api/chats/{chat['id']}"

        def listed() -> dict:
            """Find the chat in the sidebar listing.

            Returns:
                dict: The chat's summary.
            """
            return next(item for item in self.client.get("/api/workspace").json()["chats"] if item["id"] == chat["id"])

        def leave_early() -> None:
            """Read the first frame of the reply, then go away as a reloaded page does."""
            with self.client.stream("POST", base + "/messages/stream", json={"content": "hello"}) as response:
                for line in response.iter_lines():
                    if line.startswith("data:") and json.loads(line[5:])["type"] == "user":
                        break

        def join_again(collected: list) -> None:
            """Attach to the reply while it runs and read it to the end."""
            collected.extend(frames(self.client.get(base + "/stream")))

        with patch.object(runtime_reply, "stream_complete", side_effect=gate):
            reader = threading.Thread(target=leave_early, daemon=True)
            reader.start()
            self.assertTrue(entered.wait(5))
            joined: list = []
            joining = threading.Thread(target=join_again, args=(joined,), daemon=True)
            joining.start()
            time.sleep(0.2)
            # The first reader has gone; the reply keeps going and the sidebar says so.
            self.assertTrue(listed()["generating"])
            self.assertTrue(self.client.get(base).json()["generating"])
            self.assertEqual(self.client.delete(base).status_code, 409)
            for path in ("/messages", "/messages/stream"):
                duplicate = self.client.post(base + path, json={"content": "duplicate"})
                self.assertEqual(duplicate.status_code, 409)
            self.assertEqual(len(self.client.get(base).json()["entries"]), 1)
            release.set()
            joining.join(5)
            reader.join(5)
        self.assertEqual([event["type"] for event in joined], ["user", "delta", "done"])
        self.assertEqual(joined[-1]["chat"]["entries"][-1]["content"], "A slow reply.")
        self.assertEqual([entry["content"] for entry in self.client.get(base).json()["entries"]], ["hello", "A slow reply."])
        self.assertFalse(listed()["generating"])
        self.assertFalse(self.client.get(base).json()["generating"])
        self.assertEqual(self.client.get(base + "/stream").status_code, 404)
        self.assertEqual(self.client.get(f"/api/chats/{uuid4()}/stream").status_code, 404)
        self.assertEqual(self.client.get(base + "/stream?after=-1").status_code, 422)
        self.assertFalse(runtime_reply.reply_running(chat["id"]))

    def test_project_delete_rejects_running_reply(self) -> None:
        """A running project chat protects the entire project, including idle siblings."""
        project = self.client.post("/api/projects", json={"name": "SiO2", "agent": "mlp"}).json()
        base = f"/api/projects/{project['id']}"
        urls = [base + "/chats/" + self.client.post(base + "/chats", json={}).json()["id"] for _ in range(2)]
        entered, release = threading.Event(), threading.Event()

        def gate(*args, **kwargs):
            """Pause the model while the delete requests arrive."""
            entered.set()
            release.wait(5)
            yield StreamEvent(TEXT, text="Answer.")

        with patch.object(runtime_reply, "stream_complete", side_effect=gate):
            worker = threading.Thread(target=self.client.post, args=(urls[0] + "/messages",),
                                      kwargs={"json": {"content": "hello"}})
            worker.start()
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(self.client.delete(urls[0]).status_code, 409)
                self.assertEqual(self.client.delete(base).status_code, 409)
                for url in urls:
                    self.assertEqual(self.client.get(url).status_code, 200)
            finally:
                release.set()
                worker.join(5)
        self.assertEqual(self.client.get(urls[0]).json()["entries"][-1]["content"], "Answer.")
        self.assertEqual(self.client.delete(base).status_code, 204)

    def test_stream_with_tools(self) -> None:
        """Store tool calls as steps between the user message and the answer."""

        class Echo(BaseModel):
            text: str

        def run(args, context):
            """Echo the text and name a source.

            Args:
                args: Validated arguments.
                context: Unused call context.
            """
            return ToolResult(output=f"echo:{args.text}", sources=(("https://example.org/a", "A"),))

        def streams(*args, **kwargs):
            """Call the tool on the first turn, then answer."""
            if kwargs.get("tools") and not any(entry.type == "tool_call" for entry in chats.get_chat(chat["id"]).entries):
                yield StreamEvent(TOOL_START, index=0, call_id="c1", name="echo")
                yield StreamEvent(TOOL_DELTA, index=0, text='{"text": "x"}')
            else:
                yield StreamEvent(TEXT, text="A reply.")

        chat = self.client.post("/api/chats", json={}).json()
        with patch.object(module.messages, "platform_tools", return_value=Registry((Tool("echo", "Echo", Echo, run),))), \
             patch.object(runtime_reply, "stream_complete", side_effect=streams):
            events = frames(self.client.post(f"/api/chats/{chat['id']}/messages/stream", json={"content": "hello"}))
        self.assertEqual([event["type"] for event in events], ["user", "tool_start", "step", "delta", "done"], events)
        self.assertEqual(events[1]["name"], "echo")
        self.assertEqual(events[2]["entries"][0]["type"], "tool_call")
        self.assertEqual(events[-1]["chat"]["entries"][1]["output"], "echo:x")
        self.assertEqual([c["url"] for c in events[-1]["chat"]["entries"][-1]["citations"]], ["https://example.org/a"])


if __name__ == "__main__":
    unittest.main()
