# -*- coding: utf-8 -*-
"""
Query ORM类
用于在数据库中存储和管理查询数据，包含图像/视频帧、摄像头信息、时间戳、工区信息、作业类型等
"""
import json
from typing import Dict, List, Optional, Union
from datetime import datetime


# 摄像头信息、工区信息等输入信息先默认以文本进行传入。


class Query:
    """
    查询类，对应数据库中的query表
    用于结构化和存储输入数据
    """

    def __init__(
        self,
        query_id: str,
        image_frames: Optional[List[str]] = None,  # 图像/视频帧路径或编码列表
        video_frame: Optional[str] = None,  # 视频帧路径或编码
        camera_info: Optional[Dict] = None,  # 摄像头信息
        timestamp: Optional[Union[str, datetime]] = None,  # 时间戳
        work_area_info: Optional[Dict] = None,  # 工区信息
        work_type: Optional[str] = None,  # 作业类型
        additional_info: Optional[Dict] = None,
    ):  # 额外信息
        """
        初始化查询对象

        Args:
            query_id: 查询ID
            image_frames: 图像帧路径或编码列表，支持多个图像
            video_frame: 视频帧路径或编码
            camera_info: 摄像头信息，包含摄像头ID、位置、类型等
            timestamp: 时间戳，可以是字符串或datetime对象
            work_area_info: 工区信息，包含工区ID、名称、位置等
            work_type: 作业类型
            additional_info: 额外信息
        """
        self.query_id = query_id
        self.image_frames = image_frames or []
        self.video_frame = video_frame
        self.camera_info = camera_info or {}
        self.timestamp = timestamp if timestamp else datetime.now()
        self.work_area_info = work_area_info or {}
        self.work_type = work_type
        self.additional_info = additional_info or {}

    def to_json(self) -> str:
        """
        将Query对象转换为JSON字符串

        Returns:
            str: JSON格式的字符串
        """
        # 处理时间戳
        timestamp_str = self.timestamp
        if isinstance(self.timestamp, datetime):
            timestamp_str = self.timestamp.isoformat()

        return json.dumps(
            {
                "query_id": self.query_id,
                "image_frames": self.image_frames,
                "video_frame": self.video_frame,
                "camera_info": self.camera_info,
                "timestamp": timestamp_str,
                "work_area_info": self.work_area_info,
                "work_type": self.work_type,
                "additional_info": self.additional_info,
            },
            ensure_ascii=False,
            indent=2,
        )

    @classmethod
    def from_json(cls, json_str: str) -> "Query":
        """
        从JSON字符串创建Query对象

        Args:
            json_str: JSON格式的字符串

        Returns:
            Query: Query对象
        """
        data = json.loads(json_str)
        return cls(
            query_id=data.get("query_id"),
            image_frames=data.get("image_frames"),
            video_frame=data.get("video_frame"),
            camera_info=data.get("camera_info"),
            timestamp=data.get("timestamp"),
            work_area_info=data.get("work_area_info"),
            work_type=data.get("work_type"),
            additional_info=data.get("additional_info"),
        )

    def to_dict(self) -> Dict:
        """
        将Query对象转换为字典

        Returns:
            Dict: 包含所有字段的字典
        """
        # 处理时间戳
        timestamp_str = self.timestamp
        if isinstance(self.timestamp, datetime):
            timestamp_str = self.timestamp.isoformat()

        return {
            "query_id": self.query_id,
            "image_frames": self.image_frames,
            "video_frame": self.video_frame,
            "camera_info": self.camera_info,
            "timestamp": timestamp_str,
            "work_area_info": self.work_area_info,
            "work_type": self.work_type,
            "additional_info": self.additional_info,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "Query":
        """
        从字典创建Query对象

        Args:
            data: 包含所有字段的字典

        Returns:
            Query: Query对象
        """
        return cls(
            query_id=data.get("query_id"),
            image_frames=data.get("image_frames"),
            video_frame=data.get("video_frame"),
            camera_info=data.get("camera_info"),
            timestamp=data.get("timestamp"),
            work_area_info=data.get("work_area_info"),
            work_type=data.get("work_type"),
            additional_info=data.get("additional_info"),
        )

    def validate(self) -> bool:
        """
        验证Query对象的有效性

        Returns:
            bool: 是否有效
        """
        # 检查必填字段
        if not self.query_id:
            return False

        # 检查至少有一个图像或视频帧
        if not self.image_frames and not self.video_frame:
            return False

        # 检查时间戳
        if not self.timestamp:
            return False

        return True

    def __str__(self) -> str:
        """
        字符串表示

        Returns:
            str: 查询对象的字符串表示
        """
        return f"Query(ID: {self.query_id}, Type: {self.work_type}, Timestamp: {self.timestamp})"

    def __repr__(self) -> str:
        """
        官方字符串表示

        Returns:
            str: 查询对象的官方字符串表示
        """
        return f"Query(query_id='{self.query_id}', work_type='{self.work_type}')"


# 示例用法
if __name__ == "__main__":
    # 示例数据 - 包含多个图像
    sample_data = {
        "query_id": "QUERY-20260129-001",
        "image_frames": [
            "path/to/image1.jpg",
            "path/to/image2.jpg",
            "path/to/image3.jpg",
        ],
        "video_frame": "path/to/video.mp4",
        "camera_info": {
            "camera_id": "CAM-001",
            "location": "北区施工现场",
            "type": "固定摄像头",
            "angle": "45度",
        },
        "timestamp": "2026-01-29T10:30:00",
        "work_area_info": {
            "work_area_id": "AREA-001",
            "name": "北区施工现场",
            "location": "北京市朝阳区",
            "project_id": "PROJ-001",
        },
        "work_type": "电气安装",
        "additional_info": {
            "weather": "晴朗",
            "temperature": "25度",
            "operator": "张三",
        },
    }

    # 创建Query对象
    query = Query.from_dict(sample_data)
    print("Query对象创建成功:")
    print(query)
    print(f"图像数量: {len(query.image_frames)}")
    print(f"图像列表: {query.image_frames}")

    # 验证对象
    print(f"\n对象验证结果: {query.validate()}")

    # 转换为JSON
    json_str = query.to_json()
    print("\n转换为JSON:")
    print(json_str)

    # 从JSON创建对象
    new_query = Query.from_json(json_str)
    print("\n从JSON创建的对象:")
    print(new_query)
    print(f"图像数量: {len(new_query.image_frames)}")
