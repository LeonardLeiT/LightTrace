"""Verify project and chat file storage inside a temporary data directory."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from public.contracts.branches import active_entries
from public.contracts.workspace import MessageEntry
from public.storage import chats, projects

LATER = datetime(2030, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
QUESTION = "SiO2 的内聚能怎么算？"


def message(
    role: str = "user",
    content: str = QUESTION,
) -> MessageEntry:
    """Build a message entry ready to append.

    Args:
        role (str): "user" or "assistant".
        content (str): Message text.

    Returns:
        MessageEntry: Entry with a fresh ID.
    """
    return MessageEntry(id=str(uuid4()), role=role, content=content, at=datetime.now(timezone.utc))


class WorkspaceStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        """Redirect both storage roots to a temporary directory."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.chats_root = self.root / "chats"
        self.projects_root = self.root / "projects"
        for patcher in (patch.object(chats, "CHATS", self.chats_root), patch.object(projects, "PROJECTS", self.projects_root)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_branches(self) -> None:
        """Chain entries behind the head, start sibling versions and switch between branches."""
        chat = chats.create_chat()
        question, answer = message(), message("assistant", "First answer.")
        chats.append_entries(chat.id, [question, answer])
        stored = chats.get_chat(chat.id)
        self.assertEqual([(entry.id, entry.parent) for entry in stored.entries], [(question.id, ""), (answer.id, question.id)])
        self.assertEqual(stored.head, answer.id)

        # A regenerated answer follows the question, not the earlier answer.
        second = message("assistant", "Second answer.")
        chats.set_head(chat.id, question.id)
        chats.append_entries(chat.id, [second])
        stored = chats.get_chat(chat.id)
        self.assertEqual((stored.entries[-1].parent, stored.head), (question.id, second.id))
        self.assertEqual([entry.id for entry in active_entries(stored)], [question.id, second.id])

        # Later turns attach to the version shown at the time.
        follow_up, reply = message("user", "Follow-up"), message("assistant", "Follow-up answer.")
        chats.append_entries(chat.id, [follow_up, reply])
        self.assertEqual([entry.content for entry in active_entries(chats.get_chat(chat.id))][2:], ["Follow-up", "Follow-up answer."])

        # Selecting the earlier answer shows its branch, which has nothing after it.
        switched = chats.select_entry(chat.id, answer.id)
        self.assertEqual([entry.id for entry in active_entries(switched)], [question.id, answer.id])
        self.assertEqual(switched.head, answer.id)

        # Selecting the second answer again shows the follow-up it leads to.
        self.assertEqual(chats.select_entry(chat.id, second.id).head, reply.id)

        # An edited question takes the place of the original at the same branch point.
        edited = message("user", "Edited question")
        chats.append_entries(chat.id, [edited], after=question.parent)
        stored = chats.get_chat(chat.id)
        self.assertEqual((edited.parent, stored.head), ("", edited.id))
        self.assertEqual([entry.id for entry in active_entries(stored)], [edited.id])

        with self.assertRaises(FileNotFoundError):
            chats.select_entry(chat.id, str(uuid4()))
        with self.assertRaises(ValueError):
            chats.select_entry(chat.id, "not-an-id")
        with self.assertRaises(FileNotFoundError):
            chats.set_head(chat.id, str(uuid4()))
        with self.assertRaises(FileNotFoundError):
            chats.append_entries(chat.id, [message()], after=str(uuid4()))

    def test_project_lifecycle(self) -> None:
        """Create, read, order, locate and delete projects."""
        first = projects.create_project("SiO2", "mlp")
        second = projects.create_project("数据集", "mlp")
        self.assertTrue((self.projects_root / first.id / "project.json").is_file())
        self.assertTrue((self.projects_root / first.id / "chats").is_dir())
        self.assertEqual(projects.get_project(first.id).name, "SiO2")
        with patch.object(projects, "utc_now", return_value=LATER):
            projects.touch_project(first.id)
        self.assertEqual([item.id for item in projects.list_projects()], [first.id, second.id])
        self.assertEqual(projects.project_dir(first.id), self.projects_root / first.id)
        chats.create_chat(project_id=first.id)
        chats.create_chat(project_id=first.id)
        self.assertEqual(projects.delete_project(first.id), 2)
        self.assertFalse((self.projects_root / first.id).exists())
        with self.assertRaises(FileNotFoundError):
            projects.delete_project(first.id)
        with self.assertRaises(ValueError):
            projects.create_project("", "mlp")
        with self.assertRaises(ValueError):
            projects.create_project("x", "bad agent!")

    def test_chat_scopes(self) -> None:
        """Keep personal and project chats apart and enforce scope rules."""
        project = projects.create_project("SiO2", "mlp")
        personal = chats.create_chat()
        scoped = chats.create_chat(project_id=project.id)
        self.assertEqual(personal.agent, "")
        self.assertEqual(scoped.agent, "mlp")
        self.assertTrue((self.chats_root / personal.id / "meta.json").is_file())
        self.assertTrue((self.projects_root / project.id / "chats" / scoped.id / "meta.json").is_file())
        self.assertEqual(chats.get_chat(personal.id).id, personal.id)
        self.assertEqual(chats.get_chat(scoped.id, project_id=project.id).id, scoped.id)
        with self.assertRaises(FileNotFoundError):
            chats.get_chat(scoped.id)
        with self.assertRaises(FileNotFoundError):
            chats.get_chat(personal.id, project_id=project.id)
        with self.assertRaisesRegex(ValueError, "Task chats"):
            chats.create_chat(kind="task")
        with self.assertRaises(FileNotFoundError):
            chats.create_chat(project_id=str(uuid4()))
        task = chats.create_chat(project_id=project.id, kind="task")
        self.assertEqual(task.kind, "task")
        self.assertEqual([item.id for item in chats.list_chats()], [personal.id])
        self.assertEqual({item.id for item in chats.list_chats(project_id=project.id)}, {scoped.id, task.id})

    def test_append_persists_and_touches_project(self) -> None:
        """Append entries, refresh timestamps and mark the project as updated."""
        project = projects.create_project("SiO2", "mlp")
        before = projects.get_project(project.id).updated_at
        chat = chats.create_chat(project_id=project.id)
        with patch.object(chats, "utc_now", return_value=LATER), patch.object(projects, "utc_now", return_value=LATER):
            updated = chats.append_entries(chat.id, [message()], project_id=project.id)
        self.assertEqual(len(updated.entries), 1)
        self.assertEqual(updated.updated_at, LATER)
        self.assertEqual(chats.get_chat(chat.id, project_id=project.id).entries[0].content, QUESTION)
        self.assertGreater(projects.get_project(project.id).updated_at, before)

    def test_concurrent_appends_keep_every_entry(self) -> None:
        """Serialize writers so that no appended entry is lost."""
        chat = chats.create_chat()

        def append(worker: int) -> None:
            """Append ten entries from one worker thread.

            Args:
                worker (int): Worker number used to label the entries.
            """
            entries = [message(content=f"message {worker}-{number}") for number in range(10)]
            chats.append_entries(chat.id, entries)

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(append, range(8)))
        stored = chats.get_chat(chat.id)
        self.assertEqual(len(stored.entries), 80)
        self.assertEqual(len({entry.id for entry in stored.entries}), 80)

    def test_failed_write_keeps_previous_content(self) -> None:
        """Leave the chat usable and no temporary file behind when the meta write fails.

        The entry is already in the log at that point; the head, and with it the
        branch shown to the user, stays where it was.
        """
        chat = chats.create_chat()
        chats.append_entries(chat.id, [message()])
        before = chats.get_chat(chat.id)
        with patch("public.storage.jsonio.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                chats.append_entries(chat.id, [message()])
        after = chats.get_chat(chat.id)
        self.assertEqual((after.head, after.updated_at), (before.head, before.updated_at))
        self.assertEqual(sorted(item.name for item in (self.chats_root / chat.id).iterdir()), ["entries.jsonl", "meta.json"])

    def test_log_survives_an_interrupted_write(self) -> None:
        """Skip the last line of the log when a crash left it unfinished, but refuse a damaged log."""
        chat = chats.create_chat()
        chats.append_entries(chat.id, [message(), message("assistant", "Answer.")])
        log = self.chats_root / chat.id / "entries.jsonl"
        complete = log.read_text(encoding="utf-8")
        with log.open("a", encoding="utf-8") as handle:
            handle.write('{"type": "message", "id": "not-uuid')
        self.assertEqual([entry.role for entry in chats.get_chat(chat.id).entries], ["user", "assistant"])
        chats.append_entries(chat.id, [message("user", "Next question.")])
        self.assertEqual(len(chats.get_chat(chat.id).entries), 3)
        with log.open("ab") as handle:
            handle.write(b'{"content":"\xe4\xb8')
        self.assertEqual(len(chats.get_chat(chat.id).entries), 3)
        chats.append_entries(chat.id, [message("assistant", "Next answer.")])
        self.assertEqual(len(chats.get_chat(chat.id).entries), 4)
        log.write_bytes(log.read_bytes().rstrip(b"\n"))
        chats.append_entries(chat.id, [message()])
        self.assertEqual(len(chats.get_chat(chat.id).entries), 5)
        log.write_text('{"type": "message", "id": "not-uuid"}\n' + complete, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "damaged"):
            chats.get_chat(chat.id)
        self.assertEqual(chats.list_chats()[0].preview, QUESTION[:80])

    def test_rename_sets_title_without_touching_updated_at(self) -> None:
        """Store a generated title and reject titles that are too long."""
        chat = chats.create_chat()
        renamed = chats.rename_chat(chat.id, "内聚能计算方案")
        self.assertEqual(renamed.title, "内聚能计算方案")
        self.assertEqual(renamed.updated_at, chat.updated_at)
        with self.assertRaises(ValueError):
            chats.rename_chat(chat.id, "x" * 201)
        self.assertEqual(chats.get_chat(chat.id).title, "内聚能计算方案")

    def test_ids_cannot_escape_their_directory(self) -> None:
        """Reject identifiers that are not lowercase UUIDs before touching the filesystem."""
        for bad_id in ("../escape", "..\\escape", "", "not-a-uuid", str(uuid4()).upper()):
            with self.assertRaises(ValueError):
                projects.get_project(bad_id)
            with self.assertRaises(ValueError):
                chats.get_chat(bad_id)
        self.assertFalse((self.root / "escape").exists())
        self.assertFalse(self.chats_root.exists())

    def test_attachment_folder_follows_its_chat(self) -> None:
        """Create the folder on demand and remove it together with the chat."""
        personal = chats.create_chat()
        folder = chats.attachment_dir(personal.id)
        self.assertEqual(folder, self.chats_root / personal.id / "attachments")
        (folder / "note.txt").write_text("x", encoding="utf-8")
        project = projects.create_project("SiO2", "mlp")
        scoped = chats.create_chat(project_id=project.id)
        self.assertEqual(
            chats.attachment_dir(scoped.id, project_id=project.id),
            self.projects_root / project.id / "chats" / scoped.id / "attachments",
        )
        with self.assertRaises(FileNotFoundError):
            chats.attachment_dir(str(uuid4()))
        chats.delete_chat(personal.id)
        chats.delete_chat(scoped.id, project_id=project.id)
        self.assertFalse(folder.exists())
        self.assertEqual(list((self.projects_root / project.id / "chats").iterdir()), [])
        with self.assertRaises(FileNotFoundError):
            chats.delete_chat(personal.id)

    def test_stored_files_are_readable_json(self) -> None:
        """Write human-readable JSON with ISO timestamps and unescaped Chinese text."""
        chat = chats.create_chat()
        chats.append_entries(chat.id, [message()])
        folder = self.chats_root / chat.id
        data = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 2)
        self.assertEqual(datetime.fromisoformat(data["created_at"]).tzinfo, timezone.utc)
        self.assertNotIn("entries", data)
        self.assertNotIn("project", data)
        log = (folder / "entries.jsonl").read_text(encoding="utf-8")
        self.assertIn(QUESTION, log)
        self.assertEqual(json.loads(log.splitlines()[0])["type"], "message")


if __name__ == "__main__":
    unittest.main()
