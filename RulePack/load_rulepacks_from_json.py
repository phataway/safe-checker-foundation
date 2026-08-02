# -*- coding: utf-8 -*-
"""
从JSON文件载入rulepack数据到SQLite数据库
用于模拟rulepack的载入过程，当rulepack还没有存到数据库时使用
"""

import json
import logging
import os

from RulePack.rulepack_manager import get_rulepack_manager
from orm.rulepack import RulePack

logger = logging.getLogger(__name__)

def load_rulepacks_from_json(json_file_path):
    """
    从JSON文件载入rulepack数据到SQLite数据库
    
    Args:
        json_file_path: JSON文件路径
    
    Returns:
        int: 成功载入的rulepack数量
    """
    try:
        # 检查JSON文件是否存在
        if not os.path.exists(json_file_path):
            logger.error(f"JSON文件不存在: {json_file_path}")
            return 0
        
        # 读取JSON文件
        with open(json_file_path, 'r', encoding='utf-8') as f:
            rulepacks_data = json.load(f)
        
        logger.info(f"成功读取JSON文件，包含 {len(rulepacks_data)} 个rulepack")
        
        # 获取RulePack管理器
        manager = get_rulepack_manager()
        
        # 创建rulepack表
        if not manager.create_rulepack_table():
            logger.error("创建rulepack表失败")
            return 0
        
        # 载入rulepack数据
        success_count = 0
        for i, rulepack_data in enumerate(rulepacks_data):
            try:
                # 创建RulePack对象
                rulepack = RulePack.from_dict(rulepack_data)
                
                # 验证RulePack对象
                if not rulepack.validate():
                    logger.warning(f"跳过无效的RulePack对象: {rulepack_data.get('rulepack_id')}")
                    continue
                
                # 插入到数据库
                if manager.insert_rulepack(rulepack):
                    success_count += 1
                    logger.info(f"成功载入rulepack {i+1}/{len(rulepacks_data)}: {rulepack.rulepack_id}")
                else:
                    logger.warning(f"载入rulepack失败: {rulepack.rulepack_id}")
            except Exception as e:
                logger.error(f"处理rulepack数据时出错: {str(e)}")
                continue
        
        logger.info(f"rulepack载入完成，成功载入 {success_count}/{len(rulepacks_data)} 个rulepack")
        return success_count
    except json.JSONDecodeError as e:
        logger.error(f"解析JSON文件时出错: {str(e)}")
        return 0
    except Exception as e:
        logger.error(f"载入rulepack时出错: {str(e)}")
        return 0

def get_default_json_file():
    """
    获取默认的rulepack JSON文件路径
    
    Returns:
        str: 默认JSON文件路径
    """
    return os.path.join(
        os.path.dirname(__file__),
        "jgj59_kengjigongcheng_rulepack_triggers_dump.json"
    )

def main():
    """
    主函数
    """
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # 获取默认JSON文件路径
    json_file = get_default_json_file()
    logger.info(f"使用默认JSON文件: {json_file}")
    
    # 载入rulepack数据
    success_count = load_rulepacks_from_json(json_file)
    
    # 验证载入结果
    if success_count > 0:
        logger.info(f"RulePack载入成功！共载入 {success_count} 个规则包")
        
        # 测试获取所有rulepack
        manager = get_rulepack_manager()
        all_rulepacks = manager.get_all_rulepacks()
        logger.info(f"数据库中共有 {len(all_rulepacks)} 个rulepack")
        
        # 打印前几个rulepack的信息
        for i, rulepack in enumerate(all_rulepacks[:5]):
            logger.info(f"RulePack {i+1}: {rulepack.rulepack_id} - {rulepack.spec_clause}")
    else:
        logger.error("RulePack载入失败")

if __name__ == "__main__":
    main()
