# -*- coding: utf-8 -*-
import os
import logging
import base64
import mimetypes
from openai import OpenAI
from config import settings

logger = logging.getLogger(__name__)


class VLMClient:
    """
    视觉语言模型客户端，封装对各种视觉语言模型的调用
    """

    def __init__(self, api_key=None, base_url=None, model_name="qwen3-vl-plus"):
        """
        初始化视觉语言模型客户端
        Args:
            api_key: API密钥
            base_url: API基础URL
            model_name: 模型名称 (建议使用 qwen3-vl-plus)
        """
        self.api_key = api_key or settings.DASHSCOPE_API_KEY
        self.base_url = (
            base_url
            or os.getenv("DASHSCOPE_BASE_URL")
            or "https://dashscope.aliyuncs.com/compatible-mode/v1"
        )
        self.model_name = (
            model_name or os.getenv("DASHSCOPE_VLM_MODEL") or "qwen3-vl-plus"
        )

        if not self.api_key:
            logger.warning("未检测到 DASHSCOPE_API_KEY，VLM 功能可能不可用。")

        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def _encode_local_image(self, image_path: str) -> str:
        """
        [新增] 读取本地图片并转换为 Base64 Data URI
        """
        try:
            # 如果路径不存在或不是本地文件，直接返回原字符串
            if not os.path.exists(image_path):
                return image_path

            # 猜测 MIME 类型
            mime_type, _ = mimetypes.guess_type(image_path)
            if not mime_type:
                mime_type = "image/jpeg"

            # 读取并编码
            logger.info(f"正在将本地图片转换为 Base64: {image_path}")
            with open(image_path, "rb") as image_file:
                base64_image = base64.b64encode(image_file.read()).decode("utf-8")

            return f"data:{mime_type};base64,{base64_image}"
        except Exception as e:
            logger.error(f"本地图片转 Base64 失败: {e}")
            return image_path

    def _process_messages(self, messages: list) -> list:
        """
        [新增] 遍历消息列表，将所有本地文件路径的 image_url 转换为 Base64
        """
        new_messages = []
        for msg in messages:
            new_msg = msg.copy()
            content = new_msg.get("content")

            if isinstance(content, list):
                new_content = []
                for item in content:
                    new_item = item.copy()
                    if new_item.get("type") == "image_url":
                        img_url_obj = new_item.get("image_url", {})
                        raw_url = img_url_obj.get("url", "")

                        # === 关键修正：检查是否为本地路径并转换 ===
                        if (
                            raw_url
                            and not raw_url.startswith("http")
                            and not raw_url.startswith("data:")
                        ):
                            # 尝试作为本地文件处理
                            encoded_url = self._encode_local_image(raw_url)
                            new_item["image_url"]["url"] = encoded_url

                    new_content.append(new_item)
                new_msg["content"] = new_content

            new_messages.append(new_msg)
        return new_messages

    def call_model(
        self, prompt, image_url=None, image_data=None, temperature=0.1, max_tokens=4000
    ):
        """
        简易调用接口
        """
        try:
            content = []

            # 处理图像
            final_url = None
            if image_url:
                final_url = self._encode_local_image(image_url)
            elif image_data:
                if not image_data.startswith("data:"):
                    final_url = f"data:image/jpeg;base64,{image_data}"
                else:
                    final_url = image_data

            if final_url:
                content.append({"type": "image_url", "image_url": {"url": final_url}})

            # 添加文本
            content.append({"type": "text", "text": prompt})

            messages = [{"role": "user", "content": content}]

            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )

            return response.choices[0].message.content

        except Exception as e:
            error_message = f"调用视觉语言模型时出错: {str(e)}"
            logger.error(error_message)
            return error_message

    def create_chat_completion(
        self, messages, temperature=0.1, max_tokens=4000, tools=None, tool_choice=None
    ):
        """
        高级调用接口（支持多轮对话、工具调用）
        """
        try:
            # === 关键步骤：必须在这里调用 _process_messages ===
            # === 如果这行代码缺失，本地图片上传就会报 400 错误 ===
            processed_messages = self._process_messages(messages)

            request_params = {
                "model": self.model_name,
                "messages": processed_messages,  # 使用处理后的消息
                "temperature": temperature,
                "max_tokens": max_tokens,
            }

            if tools:
                request_params["tools"] = tools
                if tool_choice:
                    request_params["tool_choice"] = tool_choice

            response = self.client.chat.completions.create(**request_params)

            choice = response.choices[0]
            ai_response = choice.message.content or ""
            tool_calls = getattr(choice.message, "tool_calls", []) or []
            finish_reason = choice.finish_reason

            return {
                "content": ai_response,
                "tool_calls": tool_calls,
                "finish_reason": finish_reason,
            }

        except Exception as e:
            error_message = f"创建聊天完成时出错: {str(e)}"
            logger.error(error_message)
            return {
                "content": error_message,
                "tool_calls": [],
                "finish_reason": "error",
            }


def get_vlm_client(api_key=None, base_url=None, model_name="qwen-vl-max"):
    return VLMClient(api_key, base_url, model_name)
