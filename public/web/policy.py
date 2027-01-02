"""Decide, without calling a model, whether a reply may use the web."""

import re

REQUIRED = "required"
ALLOWED = "allowed"
OFF = "off"

# The user asks for the web in so many words, or pastes a link.
ASK = re.compile(
    r"联网|上网|搜一?下|查一?查|搜索|网上|在线|搜索引擎|search|look up|look it up|google|browse|internet|online|from the web", re.IGNORECASE,
)
# The answer changes over time, so the model may consult the web.
FRESH = re.compile(
    r"最新|最近|当前|今天|今日|现在|目前|如今|近日|近期|今年|去年|新闻|价格|报价|行情|汇率|股价|天气|发布|上新|版本|更新|"
    r"latest|recent|current|today|right now|news|price|version|release|20(?:2[4-9]|3\d)",
    re.IGNORECASE,
)
LINK = re.compile(r"https?://|www\.", re.IGNORECASE)


def allow_web(
    question: str,
    *,
    has_attachments: bool = False,
    recent_web: bool = False,
) -> str:
    """Classify one message for web use.

    Args:
        question (str): The user's message.
        has_attachments (bool): Whether the message carries files.
        recent_web (bool): Whether an earlier message of the chat used the web.

    Returns:
        str: "required" when the user asked for the web, "allowed" when the
        question may need current information, "off" otherwise.
    """
    text = question.strip()
    if ASK.search(text) or LINK.search(text):
        return REQUIRED
    if FRESH.search(text) and not has_attachments:
        return ALLOWED
    if recent_web and not has_attachments:
        return ALLOWED
    return OFF


WEB_INSTRUCTIONS = {
    REQUIRED: "The user wants information from the web: use the web_search tool.",
    ALLOWED: "Web search is available for facts that change over time, and for nothing else; earlier results in this conversation may be reused.",
    OFF: "Answer without web search.",
}
