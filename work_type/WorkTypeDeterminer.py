import json
import logging
from typing import Any, Dict, List

from orm.query import Query
from prompt.work_type_router_prompt_template import work_type_router_prompt_template
from vlm.vlm_client import get_vlm_client

logger = logging.getLogger(__name__)


class WorkTypeDeterminer:
    def __init__(self):
        self.vlm_client = get_vlm_client()
        self.work_types = [
            "TEMPORARY_ELECTRICITY",
            "WORK_AT_HEIGHT",
            "FOUNDATION_PIT",
        ]
        self.prompt = work_type_router_prompt_template.replace(
            "{work_types_json}", json.dumps(self.work_types, ensure_ascii=False)
        )

    def determine(self, query: Query) -> List[Dict[str, Any]]:
        image_frames = query.image_frames or []
        candidates: List[Dict[str, Any]] = []

        for image_path in image_frames:
            try:
                response = self.vlm_client.call_model(
                    prompt=self.prompt,
                    image_url=image_path,
                    temperature=0.0,
                )
                json_response = self._extract_json(response)
                work_type = json_response.get("work_type")
                confidence = float(json_response.get("confidence", 0.0) or 0.0)
                if work_type not in self.work_types:
                    logger.warning("非法 work_type: %s", work_type)
                    continue
                candidates.append({"work_type": work_type, "confidence": confidence})
            except Exception as exc:
                logger.error("识别 work_type 时出错: %s", exc)

        return candidates

    def _extract_json(self, content: str) -> Dict[str, Any]:
        try:
            json_start = content.find("{")
            json_end = content.rfind("}") + 1
            if json_start == -1 or json_end == 0:
                return {}
            return json.loads(content[json_start:json_end])
        except Exception as exc:
            logger.error("解析 work_type JSON 时出错: %s", exc)
            return {}


def get_work_type_determiner() -> WorkTypeDeterminer:
    return WorkTypeDeterminer()
