"""Vision Agent — permission-gated screenshot, OCR, and image analysis."""
from __future__ import annotations

from ai.agents.base import AgentRequest, AgentResponse, BaseAgent
from ai.galaxy.activity_events import ActivityStage


class VisionAgent(BaseAgent):
    agent_name = "vision"
    agent_node_id = "agent:vision"

    def __init__(self, screenshot_capture=None, ocr_engine=None, **kwargs):
        super().__init__(**kwargs)
        self.screenshot_capture = screenshot_capture
        self.ocr_engine = ocr_engine

    def _run(self, request: AgentRequest) -> AgentResponse:
        if not request.context.get("vision_permitted", False):
            self._emit(request.task_id, ActivityStage.WAITING_APPROVAL, "Vision permission required before screen/camera capture")
            return AgentResponse(
                agent_name=self.agent_name,
                success=False,
                summary="Explicit vision permission required before capturing or uploading screen/camera images.",
                requires_approval=True,
            )

        image_bytes = request.context.get("image_bytes")
        image_mime = request.context.get("image_mime", "image/png")

        if image_bytes is None and self.screenshot_capture is not None:
            captured = self.screenshot_capture.capture_to_bytes()
            if captured:
                image_bytes, image_mime = captured

        if image_bytes is None:
            return AgentResponse(agent_name=self.agent_name, success=False, summary="No image or screen capture available.")

        if request.context.get("ocr_only") and self.ocr_engine is not None:
            ocr_res = self.ocr_engine.extract_text_from_bytes(image_bytes)
            return AgentResponse(
                agent_name=self.agent_name,
                success=ocr_res.get("available", False),
                summary=ocr_res.get("text") or ocr_res.get("error", "OCR unavailable"),
                data=ocr_res,
            )

        if self.provider_manager is not None:
            from ai.provider_manager import TaskType
            resp = self.provider_manager.send_message(
                request.goal,
                task=TaskType.VISION,
                image_data=image_bytes,
                image_mime=image_mime,
            )
            return AgentResponse(
                agent_name=self.agent_name,
                success=not resp.is_error,
                summary=resp.content if not resp.is_error else str(resp.error),
                model_used=resp.model,
                provider_used=getattr(resp, "provider", None) or getattr(self.provider_manager, "current_provider_name", None),
            )

        return AgentResponse(agent_name=self.agent_name, success=True, summary="Vision image captured (no vision LLM attached).")
