"""Find the branch of a conversation tree that is shown to the user."""

from public.contracts.workspace import Chat, Entry


def children(
    chat: Chat,
) -> dict[str, list[str]]:
    """Map every entry to the entries that follow it, in the order they were added.

    Args:
        chat (Chat): Stored chat.

    Returns:
        dict[str, list[str]]: Entry ID to the IDs of the entries that name it
            as their parent.
    """
    found: dict[str, list[str]] = {}
    for entry in chat.entries:
        if entry.parent:
            found.setdefault(entry.parent, []).append(entry.id)
    return found


def active_entries(
    chat: Chat,
) -> list[Entry]:
    """List the entries of the branch that ends at the chat's head, oldest first.

    Args:
        chat (Chat): Stored chat.

    Returns:
        list[Entry]: Entries from the first one of the chat to the head.

    Raises:
        ValueError: If a link points to a missing entry or forms a loop.
    """
    by_id = {entry.id: entry for entry in chat.entries}
    path: list[Entry] = []
    seen: set[str] = set()
    current = chat.head
    while current:
        entry = by_id.get(current)
        if entry is None or current in seen:
            raise ValueError("The conversation links are broken")
        seen.add(current)
        path.append(entry)
        current = entry.parent
    path.reverse()
    return path


def branch_leaf(
    chat: Chat,
    entry_id: str,
) -> str:
    """Find the end of the branch that starts at an entry.

    Follows the entries added after it, taking the most recently added one at
    every step, so selecting a version shows everything said on that version.

    Args:
        chat (Chat): Stored chat.
        entry_id (str): Entry to start from.

    Returns:
        str: ID of the last entry on that branch.

    Raises:
        FileNotFoundError: If the entry is not stored in the chat.
    """
    if entry_id not in {entry.id for entry in chat.entries}:
        raise FileNotFoundError(entry_id)
    following = children(chat)
    current = entry_id
    while following.get(current):
        current = following[current][-1]
    return current


def last_question(
    chat: Chat,
) -> Entry | None:
    """Find the last user message on the active branch.

    Args:
        chat (Chat): Stored chat.

    Returns:
        Entry | None: The question, or None when the branch has none.
    """
    return next((entry for entry in reversed(active_entries(chat))
                 if entry.type == "message" and entry.role == "user"), None)
