"""D3 Economy cascade: Vobiz bidirectional Stream → our media plane.

Phase 1 = Stream skeleton (answer XML + WS + greeting/echo playAudio).
Phase 2 = VAD → ASR → LLM → TTS on the same WebSocket (OpenAI APIs).
Premium SIP path is unchanged.
"""

from app.voice.cascade.session import CascadeSession
from app.voice.cascade.xml import build_stream_answer_xml, http_to_ws_url

__all__ = [
    "CascadeSession",
    "build_stream_answer_xml",
    "http_to_ws_url",
]
