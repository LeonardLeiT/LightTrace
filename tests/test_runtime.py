"""Verify protocol encoders, context assembly, model resolution and replies without external calls."""

import base64
import json
import tempfile
import unittest
from pathlib import Path
from typing import Iterator
from unittest.mock import patch
from uuid import uuid4

import httpx
from pydantic import BaseModel

from public.config.model_config import ProviderConfig, WorkspaceConfig
from public.contracts.messages import ImagePart, Message, ModelReply, TextPart
from public.contracts.tools import ToolCall, ToolContext, ToolResult, ToolSpec
from public.contracts.workspace import MessageEntry, ToolEntry, Usage
from public.files import attachments as stored_files
from public.llm.client import complete, stream_complete
from public.llm.prompts import GENERAL_INSTRUCTIONS
from public.llm.providers import PROTOCOLS
from public.llm.providers.anthropic import DEFAULT_MAX_TOKENS
from public.llm.streaming import FINISH, TEXT, THOUGHT, TOOL_DELTA, TOOL_START, USAGE, StreamEvent, StreamState, truncated
from public.llm import resolver
from public.runtime import reply as runtime_reply
from public.runtime.context import build_context
from public.storage import chats, projects
from public.storage.jsonio import utc_now
from public.tools.registry import Registry, Tool

ENCODED = base64.b64encode(b"\x89PNG image").decode("ascii")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
MODEL_NAMES = {"openai": "org/model", "anthropic": "org/model", "gemini": "gemini-pro"}
REPLIES = {
    "openai": {"choices": [{"message": {"content": "OK"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 1}},
    "anthropic": {"content": [{"type": "text", "text": "OK"}], "usage": {"input_tokens": 5, "output_tokens": 1}},
    "gemini": {"candidates": [{"content": {"parts": [{"text": "OK"}]}}],
               "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 1}},
}
STREAMS = {
    "openai": [
        {"choices": [{"delta": {"content": "Hel"}}]},
        {"choices": [{"delta": {"content": "lo"}}]},
        {"choices": [], "usage": {"prompt_tokens": 4, "completion_tokens": 2}},
        "[DONE]",
    ],
    "anthropic": [
        {"type": "message_start", "message": {"usage": {"input_tokens": 4}}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hel"}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "lo"}},
        {"type": "message_delta", "usage": {"output_tokens": 2}},
    ],
    "gemini": [
        {"candidates": [{"content": {"parts": [{"text": "Hel"}]}}]},
        {"candidates": [{"content": {"parts": [{"text": "lo"}]}}], "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2}},
    ],
}


def fake_stream(*args, **kwargs) -> Iterator[StreamEvent]:
    """Stand in for a streamed completion that splits text and usage over several events.

    Returns:
        Iterator[StreamEvent]: Text events with cumulative token counts.
    """
    yield StreamEvent(TEXT, text="A ")
    yield StreamEvent(USAGE, usage=Usage(input_tokens=3, output_tokens=1))
    yield StreamEvent(TEXT, text="reply.")
    yield StreamEvent(USAGE, usage=Usage(input_tokens=3, output_tokens=2))


def sse(events: list) -> bytes:
    """Encode events as the server-sent stream a provider would send.

    Args:
        events (list): JSON-serializable events or the "[DONE]" marker.

    Returns:
        bytes: Response body.
    """
    return "".join(f"data: {event if isinstance(event, str) else json.dumps(event)}\n\n" for event in events).encode()


def conversation() -> list[Message]:
    """Build a short conversation that ends with an image.

    Returns:
        list[Message]: System prompt, two turns and a multimodal user turn.
    """
    return [
        Message("system", [TextPart("Be brief.")]),
        Message("user", [TextPart("First question")]),
        Message("assistant", [TextPart("First answer")]),
        Message("user", [TextPart("Look at this"), ImagePart("image/png", ENCODED)]),
    ]


class EncoderTests(unittest.TestCase):
    def test_chat_request_shapes(self) -> None:
        """Encode system text, history and an image for each protocol."""
        for name, protocol in PROTOCOLS.items():
            request = protocol.chat(protocol.base("https://example.org/"), protocol.headers("key"), MODEL_NAMES[name], conversation(), 100, 0.2)
            payload = json.loads(request.content)
            self.assertIn("key", request.headers[{"openai": "authorization", "anthropic": "x-api-key", "gemini": "x-goog-api-key"}[name]])
            if name == "openai":
                self.assertEqual(str(request.url), "https://example.org/chat/completions")
                self.assertEqual(payload["messages"][0], {"role": "system", "content": "Be brief."})
                self.assertEqual(payload["messages"][3]["content"], [
                    {"type": "text", "text": "Look at this"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{ENCODED}"}},
                ])
                self.assertEqual((payload["max_tokens"], payload["temperature"]), (100, 0.2))
            elif name == "anthropic":
                self.assertEqual(str(request.url), "https://example.org/v1/messages")
                self.assertEqual(payload["system"], "Be brief.")
                self.assertEqual(payload["messages"][0], {"role": "user", "content": "First question"})
                self.assertEqual(payload["messages"][2]["content"], [
                    {"type": "text", "text": "Look at this"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": ENCODED}},
                ])
                self.assertEqual(payload["max_tokens"], 100)
            else:
                self.assertEqual(str(request.url), "https://example.org/v1beta/models/gemini-pro:generateContent")
                self.assertEqual(payload["systemInstruction"], {"parts": [{"text": "Be brief."}]})
                self.assertEqual([item["role"] for item in payload["contents"]], ["user", "model", "user"])
                self.assertEqual(payload["contents"][2]["parts"], [
                    {"text": "Look at this"},
                    {"inline_data": {"mime_type": "image/png", "data": ENCODED}},
                ])
                self.assertEqual(payload["generationConfig"], {"maxOutputTokens": 100, "temperature": 0.2})

    def test_anthropic_merges_consecutive_turns(self) -> None:
        """Keep user and assistant turns alternating as the Messages API requires."""
        messages = [Message("user", [TextPart("a")]), Message("user", [TextPart("b")]), Message("assistant", [TextPart("c")])]
        protocol = PROTOCOLS["anthropic"]
        request = protocol.chat(protocol.base("https://example.org"), protocol.headers("key"), "m", messages, None, None)
        payload = json.loads(request.content)
        self.assertEqual([(item["role"], item["content"]) for item in payload["messages"]], [("user", "a\n\nb"), ("assistant", "c")])
        self.assertEqual(payload["max_tokens"], DEFAULT_MAX_TOKENS)

    def test_stream_request_and_events(self) -> None:
        """Request a stream and reassemble text and usage from each protocol's events."""
        for name, protocol in PROTOCOLS.items():
            request = protocol.chat(protocol.base("https://example.org"), protocol.headers("key"), MODEL_NAMES[name], conversation(), 100, None, stream=True)
            if name == "openai":
                payload = json.loads(request.content)
                self.assertEqual((payload["stream"], payload["stream_options"]), (True, {"include_usage": True}))
            elif name == "anthropic":
                self.assertTrue(json.loads(request.content)["stream"])
            else:
                self.assertTrue(str(request.url).endswith(":streamGenerateContent?alt=sse"))
            provider = ProviderConfig(id="custom-" + name, name=name, host="https://example.org", protocol=name)
            with patch("public.llm.client.httpx.HTTPTransport", return_value=httpx.MockTransport(lambda r: httpx.Response(200, content=sse(STREAMS[name])))):
                events = list(stream_complete(provider, "key", MODEL_NAMES[name], conversation()))
            self.assertEqual("".join(event.text for event in events if event.kind == TEXT), "Hello")
            reported = [event.usage for event in events if event.kind == USAGE]
            self.assertEqual((max(u.input_tokens for u in reported), max(u.output_tokens for u in reported)), (4, 2))
            broken = [{"error": {"message": "quota"}}]
            with patch("public.llm.client.httpx.HTTPTransport", return_value=httpx.MockTransport(lambda r: httpx.Response(200, content=sse(broken)))):
                with self.assertRaisesRegex(ValueError, "error while streaming"):
                    list(stream_complete(provider, "key", MODEL_NAMES[name], conversation()))

    def test_complete_reads_text_and_usage(self) -> None:
        """Send a conversation through each protocol and read the normalized reply."""
        for name, protocol in PROTOCOLS.items():
            def reply(request: httpx.Request, name: str = name) -> httpx.Response:
                """Answer with the protocol's response shape."""
                self.assertEqual(request.method, "POST")
                return httpx.Response(200, json=REPLIES[name])

            provider = ProviderConfig(id="custom-" + name, name=name, host="https://example.org", protocol=name)
            with patch("public.llm.client.httpx.HTTPTransport", return_value=httpx.MockTransport(reply)):
                result = complete(provider, "key", "org/model", conversation())
            self.assertEqual((result.text, result.usage.input_tokens, result.usage.output_tokens), ("OK", 5, 1))


class RuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        """Use temporary storage, a fixed configuration and a fake model."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for patcher in (patch.object(chats, "CHATS", root / "chats"), patch.object(projects, "PROJECTS", root / "projects")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.settings = WorkspaceConfig.model_validate({"initialized": True, "defaultModel": "custom-openai/chat-model", "providers": [
            {"id": "custom-openai", "name": "OpenAI", "host": "https://example.org", "enabled": True,
             "models": [{"id": "chat-model"}, {"id": "no-vision", "capabilities": {"vision": False}}]},
        ]})
        self.answer = ModelReply(text="A reply.", usage=Usage(input_tokens=3, output_tokens=2))
        for patcher in (patch.object(resolver, "load_config", return_value=self.settings),
                        patch.object(runtime_reply, "get_secret", return_value="sample-key"),
                        patch.object(runtime_reply, "complete", return_value=self.answer),
                        patch.object(runtime_reply, "stream_complete", side_effect=fake_stream)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def chat_with_attachments(self) -> tuple:
        """Create a chat whose only message carries an image and a text file.

        Returns:
            tuple: The chat and the attachment folder.
        """
        chat = chats.create_chat()
        directory = chats.attachment_dir(chat.id)
        image = stored_files.save_attachment(PNG, "structure.png", directory)
        notes = stored_files.save_attachment("notes".encode("utf-8"), "notes.txt", directory)
        entry = MessageEntry(id=str(uuid4()), role="user", content="Look", at=utc_now(), attachments=[image, notes])
        return chats.append_entries(chat.id, [entry]), chats.attachment_dir(chat.id)

    def test_build_context(self) -> None:
        """Turn entries into messages with image data and extracted document text."""
        chat, directory = self.chat_with_attachments()
        chat = chats.append_entries(chat.id, [MessageEntry(id=str(uuid4()), role="assistant", content="Seen", at=utc_now())])
        messages = build_context(chat, instructions=GENERAL_INSTRUCTIONS, directory=directory)
        self.assertEqual([item.role for item in messages], ["system", "user", "assistant"])
        self.assertEqual(messages[0].parts, [TextPart(GENERAL_INSTRUCTIONS)])
        user = messages[1].parts
        self.assertEqual(user[0], TextPart("Look"))
        self.assertEqual(user[1], ImagePart("image/png", base64.b64encode(PNG).decode("ascii")))
        self.assertTrue(isinstance(user[2], TextPart) and user[2].text.startswith("[File: notes.txt]\nnotes"))
        self.assertEqual(messages[2].parts, [TextPart("Seen")])

    def test_build_context_follows_the_active_branch(self) -> None:
        """Send only the entries of the branch that ends at the chat's head to the model."""
        chat = chats.create_chat()
        question = MessageEntry(id=str(uuid4()), role="user", content="Ask", at=utc_now())
        chats.append_entries(chat.id, [question, MessageEntry(id=str(uuid4()), role="assistant", content="Old answer", at=utc_now())])
        call = ToolEntry(id=str(uuid4()), call_id="c1", name="web_search", output="result", at=utc_now())
        chats.append_entries(chat.id, [call, MessageEntry(id=str(uuid4()), role="assistant", content="New answer", at=utc_now())], after=question.id)
        messages = build_context(chats.get_chat(chat.id), instructions="sys", directory=chats.attachment_dir(chat.id))
        self.assertEqual([item.role for item in messages], ["system", "user", "assistant", "tool", "assistant"])
        self.assertEqual(messages[-1].parts, [TextPart("New answer")])
        self.assertNotIn("Old answer", [part.text for item in messages for part in item.parts if isinstance(part, TextPart)])

    def test_resolve_model(self) -> None:
        """Fall back to the default assistant and refuse models without vision for images."""
        provider, model = resolver.resolve_model()
        self.assertEqual((provider.id, model.id), ("custom-openai", "chat-model"))
        self.assertEqual(resolver.resolve_model("custom-openai/no-vision")[1].id, "no-vision")
        with self.assertRaisesRegex(ValueError, "cannot view images"):
            resolver.resolve_model("custom-openai/no-vision", needs_vision=True)
        with self.assertRaisesRegex(ValueError, "Unknown chat model"):
            resolver.resolve_model("custom-openai/missing")
        with patch.object(resolver, "load_config", return_value=WorkspaceConfig.model_validate({"providers": self.settings.providers})):
            with self.assertRaisesRegex(ValueError, "default assistant"):
                resolver.resolve_model()

    def test_reply_stores_entry_and_title(self) -> None:
        """Append the assistant entry with model, usage and citations, then summarize the title."""
        chat, _ = self.chat_with_attachments()
        updated, error = runtime_reply.reply(chat)
        self.assertIsNone(error)
        entry = updated.entries[-1]
        self.assertEqual((entry.role, entry.content, entry.model), ("assistant", "A reply.", "custom-openai/chat-model"))
        self.assertEqual((entry.usage.input_tokens, entry.usage.output_tokens), (3, 2))
        self.assertEqual([item.name for item in entry.citations], ["notes.txt"])
        self.assertEqual(updated.title, "A reply")
        self.assertEqual(runtime_reply.complete.call_count, 1)

    def test_reply_in_project_scope(self) -> None:
        """Store the reply and the title of a project chat inside the project."""
        project = projects.create_project("SiO2", "mlp")
        chat = chats.create_chat(project_id=project.id)
        chat = chats.append_entries(
            chat.id, [MessageEntry(id=str(uuid4()), role="user", content="Why?", at=utc_now())], project_id=project.id,
        )
        updated, error = runtime_reply.reply(chat, project_id=project.id)
        self.assertIsNone(error)
        stored = chats.get_chat(chat.id, project_id=project.id)
        self.assertEqual([item.role for item in stored.entries], ["user", "assistant"])
        self.assertEqual(stored.title, "A reply")
        with self.assertRaises(FileNotFoundError):
            chats.get_chat(chat.id)

    def test_tool_loop(self) -> None:
        """Run tools between model calls, store each step and cite the sources."""
        class Echo(BaseModel):
            text: str

        def run(args, context):
            """Return the text and name a source.

            Args:
                args: Validated arguments.
                context: Unused call context.
            """
            return ToolResult(output=f"echo:{args.text}", sources=(("https://example.org/a", "A"),))

        registry = Registry((Tool("echo", "Echo text", Echo, run),))
        chat = chats.create_chat()
        chat = chats.append_entries(chat.id, [MessageEntry(id=str(uuid4()), role="user", content="hi", at=utc_now())])
        seen = []

        def streams(*args, **kwargs):
            """Think, call the tool, then answer; record what each model call received."""
            seen.append((kwargs.get("tools"), args[3]))
            if len(seen) == 1:
                yield StreamEvent(THOUGHT, text="I should look this up. ")
                yield StreamEvent(TEXT, text="Let me look. ")
                yield StreamEvent(TOOL_START, index=0, call_id="c1", name="echo")
                yield StreamEvent(TOOL_DELTA, index=0, text='{"text": "x"}')
                yield StreamEvent(USAGE, usage=Usage(input_tokens=10, output_tokens=2))
            else:
                yield StreamEvent(TEXT, text="Answer.")
                yield StreamEvent(USAGE, usage=Usage(input_tokens=5, output_tokens=3))

        with patch.object(runtime_reply, "stream_complete", side_effect=streams):
            events = list(runtime_reply.reply_events(chat, registry=registry))
        self.assertEqual([event["type"] for event in events], ["thought", "delta", "tool_start", "step", "delta", "done"])
        self.assertEqual(events[0], {"type": "thought", "text": "I should look this up. "})
        self.assertEqual(events[2], {"type": "tool_start", "call_id": "c1", "name": "echo", "arguments": {"text": "x"}})
        self.assertNotIn("look this up", json.dumps(events[-1]["chat"].model_dump(mode="json")))
        self.assertEqual("".join(event["text"] for event in events if event["type"] == "delta"), "Let me look. Answer.")
        stored = events[-1]["chat"]
        self.assertEqual([entry.type if entry.type == "tool_call" else entry.role for entry in stored.entries],
                         ["user", "assistant", "tool_call", "assistant"])
        self.assertEqual((stored.entries[1].content.strip(), stored.entries[2].output), ("Let me look.", "echo:x"))
        final = stored.entries[3]
        self.assertEqual((final.content, final.usage.input_tokens, final.usage.output_tokens), ("Answer.", 15, 5))
        self.assertEqual([(item.kind, item.url) for item in final.citations], [("web", "https://example.org/a")])
        self.assertEqual([spec.name for tools, _ in seen for spec in tools], ["echo", "echo"])
        identity = seen[0][1][0].parts[0].text
        self.assertIn("chat-model model served by OpenAI", identity)
        self.assertIn("Answer without web search.", identity)
        replayed = seen[1][1][-2:]
        self.assertEqual([(item.role, item.tool_call_id, item.tool_name) for item in replayed], [("assistant", "", ""), ("tool", "c1", "echo")])
        self.assertEqual((replayed[0].tool_calls[0].arguments, replayed[0].parts[0].text.strip(), replayed[1].parts[0].text), ({"text": "x"}, "Let me look.", "echo:x"))

    def test_tool_limit_and_turn_exhaustion(self) -> None:
        """Refuse calls beyond the limit and force an answer when the turns run out."""
        class Echo(BaseModel):
            text: str

        registry = Registry((Tool("echo", "Echo text", Echo, lambda args, context: ToolResult("echo"), max_calls=1),))
        chat = chats.create_chat()
        chat = chats.append_entries(chat.id, [MessageEntry(id=str(uuid4()), role="user", content="hi", at=utc_now())])

        def streams(*args, **kwargs):
            """Ask for the tool as long as tools are offered, then answer."""
            if kwargs.get("tools"):
                yield StreamEvent(TOOL_START, index=0, call_id="c1", name="echo")
                yield StreamEvent(TOOL_DELTA, index=0, text='{"text": "x"}')
            else:
                yield StreamEvent(TEXT, text="Final.")

        with patch.object(runtime_reply, "stream_complete", side_effect=streams):
            events = list(runtime_reply.reply_events(chat, registry=registry))
        self.assertEqual(events[-1]["type"], "done")
        tools = [entry for entry in events[-1]["chat"].entries if entry.type == "tool_call"]
        self.assertEqual(len(tools), runtime_reply.MAX_TURNS - 1)
        self.assertEqual([entry.status for entry in tools], ["ok"] + ["error"] * (runtime_reply.MAX_TURNS - 2))
        self.assertIn("Limit reached", tools[1].output)
        self.assertEqual(events[-1]["chat"].entries[-1].content, "Final.")

    def test_context_restores_tool_calls(self) -> None:
        """Rebuild the assistant call and the tool result from stored entries."""
        chat = chats.create_chat()
        chat = chats.append_entries(chat.id, [
            MessageEntry(id=str(uuid4()), role="user", content="hi", at=utc_now()),
            MessageEntry(id=str(uuid4()), role="assistant", content="Let me look.", at=utc_now()),
            ToolEntry(id=str(uuid4()), call_id="c1", name="echo", arguments={"text": "x"}, output="echo:x", at=utc_now()),
            MessageEntry(id=str(uuid4()), role="assistant", content="Answer.", at=utc_now()),
        ])
        messages = build_context(chat, instructions="sys", directory=chats.attachment_dir(chat.id))
        self.assertEqual([(item.role, len(item.tool_calls)) for item in messages], [("system", 0), ("user", 0), ("assistant", 1), ("tool", 0), ("assistant", 0)])
        self.assertEqual((messages[2].parts[0].text, messages[2].tool_calls[0].arguments), ("Let me look.", {"text": "x"}))
        self.assertEqual((messages[3].tool_call_id, messages[3].tool_name, messages[3].parts[0].text), ("c1", "echo", "echo:x"))

    def test_stop_keeps_the_partial_answer(self) -> None:
        """Stop on request, close the model stream and store what was generated."""
        chat = chats.create_chat()
        chat = chats.append_entries(chat.id, [MessageEntry(id=str(uuid4()), role="user", content="hi", at=utc_now())])

        def streams(*args, **kwargs):
            """Yield one piece of text, then receive a stop request."""
            yield StreamEvent(TEXT, text="Partial answer. ")
            runtime_reply.request_stop(chat.id)
            yield StreamEvent(TEXT, text="This must not be stored.")

        with patch.object(runtime_reply, "stream_complete", side_effect=streams):
            events = list(runtime_reply.reply_events(chat))
        self.assertEqual([event["type"] for event in events], ["delta", "stopped"])
        final = events[-1]["chat"].entries[-1]
        self.assertEqual((final.role, final.content, final.stopped), ("assistant", "Partial answer. ", True))

        empty = chats.create_chat()
        empty = chats.append_entries(empty.id, [MessageEntry(id=str(uuid4()), role="user", content="hi", at=utc_now())])

        def stop_first(*args, **kwargs):
            """Request the stop before any text is produced."""
            runtime_reply.request_stop(empty.id)
            yield StreamEvent(TEXT, text="Never stored.")

        with patch.object(runtime_reply, "stream_complete", side_effect=stop_first):
            events = list(runtime_reply.reply_events(empty))
        self.assertEqual(events[-1]["type"], "stopped")
        self.assertEqual([entry.role for entry in events[-1]["chat"].entries], ["user"])
        self.assertFalse(runtime_reply.request_stop(empty.id))

    def test_reply_survives_a_deleted_chat_during_titling(self) -> None:
        """Still finish the stream when the chat disappears while its title is generated."""
        chat, _ = self.chat_with_attachments()
        with patch.object(runtime_reply, "stream_complete", side_effect=fake_stream), \
             patch.object(chats, "rename_chat", side_effect=FileNotFoundError("gone")):
            events = list(runtime_reply.reply_events(chat))
        self.assertEqual([event["type"] for event in events][-1], "done")
        self.assertEqual(events[-1]["chat"].entries[-1].role, "assistant")

    def test_effort_reaches_the_model_only_when_supported(self) -> None:
        """Pass the reasoning level to every round, unless the model is known not to reason."""
        chat, _ = self.chat_with_attachments()
        seen = []

        def streams(*args, **kwargs):
            """Record the reasoning level of each model call and answer."""
            seen.append(kwargs.get("effort"))
            yield StreamEvent(TEXT, text="A reply.")

        with patch.object(runtime_reply, "stream_complete", side_effect=streams):
            list(runtime_reply.reply_events(chat, effort="low"))
            self.assertEqual(seen, ["low"])
            plain_model = WorkspaceConfig.model_validate({"initialized": True, "defaultModel": "custom-openai/chat-model", "providers": [
                {"id": "custom-openai", "name": "OpenAI", "host": "https://example.org", "enabled": True,
                 "models": [{"id": "chat-model", "capabilities": {"reasoning": False}}]},
            ]})
            with patch.object(resolver, "load_config", return_value=plain_model):
                seen.clear()
                list(runtime_reply.reply_events(chat, effort="low"))
        self.assertEqual(seen, [None])

    def test_output_allowance_and_truncation(self) -> None:
        """Give reasoning models a larger allowance, fall back when a provider refuses it and explain a cut-off."""
        chat, _ = self.chat_with_attachments()
        asked: list = []

        def refused_then_answered(*args, **kwargs):
            """Refuse the first allowance as a provider with a lower model limit would, then answer."""
            asked.append(kwargs.get("max_tokens"))
            if len(asked) == 1:
                request = httpx.Request("POST", "https://example.org/chat/completions")
                response = httpx.Response(400, request=request, text='{"error": {"message": "max_tokens must be no more than 4096"}}')
                raise httpx.HTTPStatusError("Bad Request", request=request, response=response)
            yield StreamEvent(TEXT, text="A reply.")

        with patch.object(runtime_reply, "stream_complete", side_effect=refused_then_answered):
            events = list(runtime_reply.reply_events(chat))
        self.assertEqual([event["type"] for event in events][-1], "done")
        self.assertEqual(asked, [runtime_reply.REASONING_OUTPUT_TOKENS, runtime_reply.OUTPUT_TOKENS])

        # A model known not to reason keeps the base allowance.
        plain_model = WorkspaceConfig.model_validate({"initialized": True, "defaultModel": "custom-openai/chat-model", "providers": [
            {"id": "custom-openai", "name": "OpenAI", "host": "https://example.org", "enabled": True,
             "models": [{"id": "chat-model", "capabilities": {"reasoning": False}}]},
        ]})
        with patch.object(resolver, "load_config", return_value=plain_model), \
             patch.object(runtime_reply, "stream_complete", side_effect=fake_stream) as stream:
            list(runtime_reply.reply_events(chat))
        self.assertEqual(stream.call_args.kwargs["max_tokens"], runtime_reply.OUTPUT_TOKENS)

        # Reasoning that used the whole allowance is reported as such.
        def thinking_only(*args, **kwargs):
            """Think until the allowance is spent and write nothing."""
            yield StreamEvent(THOUGHT, text="Let me think")
            yield StreamEvent(FINISH, reason="length")

        with patch.object(runtime_reply, "stream_complete", side_effect=thinking_only):
            events = list(runtime_reply.reply_events(chat))
        self.assertEqual(events[-1]["type"], "error")
        self.assertIn(f"{runtime_reply.REASONING_OUTPUT_TOKENS} output tokens on reasoning", events[-1]["message"])

    def test_reply_failure_keeps_the_user_message(self) -> None:
        """Report a failed model request without touching the stored message."""
        chat, _ = self.chat_with_attachments()
        with patch.object(runtime_reply, "stream_complete", side_effect=httpx.ConnectTimeout("slow")):
            updated, error = runtime_reply.reply(chat)
        self.assertEqual(error, "The model request timed out.")
        self.assertEqual([item.role for item in updated.entries], ["user"])
        self.assertEqual(updated.title, "")
        with patch.object(runtime_reply, "stream_complete", return_value=iter([StreamEvent(USAGE, usage=Usage())])):
            events = list(runtime_reply.reply_events(chat))
        self.assertEqual([event["type"] for event in events], ["error"])
        self.assertEqual(events[0]["message"], "The model returned no text.")

    def test_reply_refuses_images_for_models_without_vision(self) -> None:
        """Explain when the chosen model is known not to support images."""
        chat, _ = self.chat_with_attachments()
        with patch.object(resolver, "load_config", return_value=WorkspaceConfig.model_validate({
            "initialized": True, "defaultModel": "custom-openai/no-vision", "providers": self.settings.providers,
        })):
            updated, error = runtime_reply.reply(chat)
        self.assertIn("cannot view images", error)
        self.assertEqual([item.role for item in updated.entries], ["user"])


class ToolProtocolTests(unittest.TestCase):
    """Tool definitions, calls and results in requests, responses and streams."""

    SPEC = ToolSpec(name="web_search", description="Search the web",
                    parameters={"type": "object", "title": "Args", "properties": {"query": {"type": "string", "title": "Query"}},
                                "required": ["query"], "additionalProperties": False})
    MESSAGES = [
        Message("user", [TextPart("Find papers")]),
        Message("assistant", [], (ToolCall("c1", "web_search", {"query": "papers"}),)),
        Message("tool", [TextPart("3 results")], tool_call_id="c1", tool_name="web_search"),
    ]
    RESPONSES = {
        "openai": {"choices": [{"message": {"content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "web_search", "arguments": "{\"query\": \"x\"}"}}]}}]},
        "anthropic": {"content": [{"type": "text", "text": "Let me search."}, {"type": "tool_use", "id": "c1", "name": "web_search", "input": {"query": "x"}}]},
        "gemini": {"candidates": [{"content": {"parts": [{"text": "Let me search."}, {"functionCall": {"name": "web_search", "args": {"query": "x"}}}]}}]},
    }
    STREAMS = {
        "openai": [
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "web_search", "arguments": ""}}]}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "{\"query\":"}}]}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": " \"x\"}"}}]}}]},
        ],
        "anthropic": [
            {"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "id": "c1", "name": "web_search", "input": {}}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": "{\"query\": \"x\"}"}},
        ],
        "gemini": [{"candidates": [{"content": {"parts": [{"functionCall": {"name": "web_search", "args": {"query": "x"}}}]}}]}],
    }

    def test_definitions_and_history(self) -> None:
        """Send tool definitions and replay stored calls and results in each protocol's shape."""
        for name, protocol in PROTOCOLS.items():
            request = protocol.chat(protocol.base("https://example.org"), protocol.headers("k"), MODEL_NAMES[name], self.MESSAGES, None, None, tools=[self.SPEC])
            payload = json.loads(request.content)
            if name == "openai":
                self.assertEqual((payload["tools"][0]["function"]["name"], payload["tool_choice"]), ("web_search", "auto"))
                self.assertEqual(payload["messages"][1]["tool_calls"][0]["function"]["arguments"], '{"query": "papers"}')
                self.assertEqual(payload["messages"][1]["content"], None)
                self.assertEqual(payload["messages"][2], {"role": "tool", "tool_call_id": "c1", "content": "3 results"})
            elif name == "anthropic":
                self.assertEqual(payload["tools"][0]["input_schema"]["type"], "object")
                self.assertEqual(payload["messages"][1]["content"], [{"type": "tool_use", "id": "c1", "name": "web_search", "input": {"query": "papers"}}])
                self.assertEqual(payload["messages"][2]["content"][0], {"type": "tool_result", "tool_use_id": "c1", "content": "3 results"})
            else:
                declaration = payload["tools"][0]["functionDeclarations"][0]
                self.assertEqual((declaration["name"], "title" in declaration["parameters"]), ("web_search", False))
                self.assertEqual(payload["contents"][1]["parts"][0]["functionCall"], {"name": "web_search", "args": {"query": "papers"}, "id": "c1"})
                self.assertEqual(payload["contents"][2]["parts"][0]["functionResponse"]["name"], "web_search")
                self.assertEqual(payload["contents"][2]["role"], "user")

    def test_reasoning_levels(self) -> None:
        """Translate the reasoning level into each protocol's fields and keep DeepSeek history valid."""
        for name, protocol in PROTOCOLS.items():
            base = protocol.base("https://example.org")
            headers = protocol.headers("key")
            plain = json.loads(protocol.chat(base, headers, "m", conversation(), 1000, None).content)
            low = json.loads(protocol.chat(base, headers, "m", conversation(), 1000, None, effort="low").content)
            high = json.loads(protocol.chat(base, headers, "m", conversation(), 1000, None, effort="high").content)
            if name == "openai":
                self.assertNotIn("reasoning_effort", plain)
                self.assertEqual((low["reasoning_effort"], high["reasoning_effort"]), ("low", "high"))
                deepseek_low = json.loads(protocol.chat(base, headers, "m", conversation(), 1000, None, effort="low", style="deepseek").content)
                deepseek_high = json.loads(protocol.chat(base, headers, "m", conversation(), 1000, None, effort="high", style="deepseek").content)
                self.assertEqual(deepseek_low["thinking"], {"type": "disabled"})
                self.assertNotIn("thinking", deepseek_high)
                self.assertNotIn("reasoning_effort", protocol.chat(base, headers, "m", conversation(), 1000, None, effort="low", style="none").content.decode())
            elif name == "anthropic":
                self.assertNotIn("thinking", plain)
                self.assertNotIn("thinking", low)
                self.assertEqual(high["thinking"], {"type": "enabled", "budget_tokens": 500})
            else:
                self.assertNotIn("thinkingConfig", plain["generationConfig"])
                self.assertEqual(low["generationConfig"]["thinkingConfig"], {"thinkingBudget": 0})
                self.assertNotIn("thinkingConfig", high["generationConfig"])
        replay = json.loads(PROTOCOLS["openai"].chat("https://example.org", {}, "m", self.MESSAGES, None, None, style="deepseek").content)["messages"]
        self.assertEqual(replay[1]["reasoning_content"], "")
        self.assertNotIn("reasoning_content", replay[2])
        self.assertNotIn("reasoning_content", json.loads(PROTOCOLS["openai"].chat("https://example.org", {}, "m", self.MESSAGES, None, None).content)["messages"][1])

    def test_calls_in_responses(self) -> None:
        """Read tool calls and any text from a complete response."""
        for name, protocol in PROTOCOLS.items():
            calls = protocol.chat_calls(self.RESPONSES[name])
            self.assertEqual([(call.name, call.arguments) for call in calls], [("web_search", {"query": "x"})])
            self.assertEqual(calls[0].call_id, "" if name == "gemini" else "c1")
            self.assertEqual(protocol.chat_text(self.RESPONSES[name]), "" if name == "openai" else "Let me search.")

    def test_reasoning_in_streams(self) -> None:
        """Separate reasoning text from answer text in each protocol's stream."""
        streams = {
            "openai": [{"choices": [{"delta": {"reasoning_content": "Let me "}}]},
                       {"choices": [{"delta": {"reasoning_content": "check."}}]},
                       {"choices": [{"delta": {"content": "Answer."}}]}],
            "anthropic": [{"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "Let me check."}},
                          {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Answer."}}],
            "gemini": [{"candidates": [{"content": {"parts": [{"text": "Let me check.", "thought": True}]}}]},
                       {"candidates": [{"content": {"parts": [{"text": "Answer."}]}}]}],
        }
        for name, protocol in PROTOCOLS.items():
            provider = ProviderConfig(id="custom-" + name, name=name, host="https://example.org", protocol=name)
            transport = httpx.MockTransport(lambda r: httpx.Response(200, content=sse(streams[name])))
            with patch("public.llm.client.httpx.HTTPTransport", return_value=transport):
                state = StreamState()
                for event in stream_complete(provider, "key", MODEL_NAMES[name], conversation()):
                    state.feed(event)
            self.assertEqual((state.thought, state.text), ("Let me check.", "Answer."))

    def test_stop_reasons_in_streams(self) -> None:
        """Read why the model stopped from each protocol's stream."""
        cut = {
            "openai": {"choices": [{"delta": {}, "finish_reason": "length"}]},
            "anthropic": {"type": "message_delta", "delta": {"stop_reason": "max_tokens"}, "usage": {"output_tokens": 9}},
            "gemini": {"candidates": [{"content": {"parts": [{"text": "Part"}]}, "finishReason": "MAX_TOKENS"}]},
        }
        complete = {
            "openai": {"choices": [{"delta": {"content": "Done"}, "finish_reason": "stop"}]},
            "anthropic": {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 4}},
            "gemini": {"candidates": [{"content": {"parts": [{"text": "Done"}]}, "finishReason": "STOP"}]},
        }
        for name, protocol in PROTOCOLS.items():
            for event, expected in ((cut[name], True), (complete[name], False)):
                transport = httpx.MockTransport(lambda r: httpx.Response(200, content=sse([event])))
                with patch("public.llm.client.httpx.HTTPTransport", return_value=transport):
                    state = StreamState()
                    for piece in stream_complete(ProviderConfig(id="custom-" + name, name=name, host="https://example.org", protocol=name),
                                                 "key", MODEL_NAMES[name], conversation()):
                        state.feed(piece)
                self.assertEqual(truncated(state.stop), expected, (name, state.stop))

    def test_calls_in_streams(self) -> None:
        """Assemble tool calls from the fragments of a streamed response."""
        for name, protocol in PROTOCOLS.items():
            provider = ProviderConfig(id="custom-" + name, name=name, host="https://example.org", protocol=name)
            transport = httpx.MockTransport(lambda r: httpx.Response(200, content=sse(self.STREAMS[name])))
            with patch("public.llm.client.httpx.HTTPTransport", return_value=transport):
                state = StreamState()
                for event in stream_complete(provider, "key", MODEL_NAMES[name], conversation(), tools=[self.SPEC]):
                    state.feed(event)
            self.assertEqual([(call.name, call.arguments) for call in state.tool_calls], [("web_search", {"query": "x"})])
            self.assertEqual(state.text, "")


class RegistryTests(unittest.TestCase):
    """Argument validation and failure reporting of the tool registry."""

    class Args(BaseModel):
        query: str

    def test_outcomes(self) -> None:
        """Run valid calls and turn every kind of problem into an error record."""
        def run(args, context):
            """Echo the query and name a source.

            Args:
                args: Validated arguments.
                context: Unused call context.
            """
            return ToolResult(output=f"found {args.query}", sources=(("https://example.org", "Example"),))

        def broken(args, context):
            """Fail on purpose.

            Args:
                args: Unused validated arguments.
                context: Unused call context.
            """
            raise RuntimeError("boom")

        registry = Registry((Tool("web_search", "Search the web", self.Args, run), Tool("broken", "Fails", self.Args, broken)))
        self.assertEqual(registry.specs()[0].parameters["required"], ["query"])
        context = ToolContext(chat_id="chat")
        ok = registry.execute(ToolCall("c1", "web_search", {"query": "x"}), context)
        self.assertEqual((ok.entry.status, ok.output, ok.entry.sources[0].url), ("ok", "found x", "https://example.org"))
        invalid = registry.execute(ToolCall("c2", "web_search", {}), context)
        self.assertEqual((invalid.entry.status, invalid.entry.call_id), ("error", "c2"))
        self.assertIn("Invalid arguments", invalid.output)
        unknown = registry.execute(ToolCall("c3", "nope", {"query": "x"}), context)
        self.assertIn("Unknown tool", unknown.output)
        self.assertEqual(registry.execute(ToolCall("c4", "broken", {"query": "x"}), context).entry.status, "error")
        self.assertEqual(registry.execute(ToolCall("c5", "搜索", {}), context).entry.name, "invalid_tool")
        self.assertEqual(registry.execute(ToolCall("", "web_search", {"query": "x"}), context).entry.call_id, "call")


if __name__ == "__main__":
    unittest.main()
