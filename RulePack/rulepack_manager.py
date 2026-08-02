# -*- coding: utf-8 -*-
"""
RulePack管理器
用于管理规则包的数据库操作，支持按照keywords进行匹配检索。

本项目早期版本仅支持 PostgreSQL（psycopg2）。但在本仓库的默认配置中，
`safe_checker.config.settings` 暴露的是 `PG_HOST/PG_PORT/...` 字段，且“数据库文件”
形态更适合用本地 SQLite 落地（便于分发/离线使用）。

因此本管理器支持两种后端：
- sqlite（默认）：本地 .sqlite3 文件
- postgres：沿用原 psycopg2 逻辑（字段名已对齐 Config 的 PG_*）
"""
import logging
import json
import os
import sqlite3
import threading
from typing import List, Dict, Optional, Literal, Any

try:
    import psycopg2  # type: ignore
    from psycopg2.extras import RealDictCursor  # type: ignore
except Exception:  # pragma: no cover
    psycopg2 = None
    RealDictCursor = None

from orm.rulepack import RulePack
from config import settings

logger = logging.getLogger(__name__)


class RulePackManager:
    """
    RulePack管理器，负责数据库操作
    """

    def __init__(
        self,
        backend: Literal["sqlite", "postgres"] = "sqlite",
        sqlite_path: Optional[str] = None,
    ):
        """
        初始化RulePack管理器
        """
        self.backend = backend

        default_sqlite_path = os.path.join(
            os.path.dirname(__file__),
            "rulepack.sqlite3",
        )
        self.sqlite_path = sqlite_path or os.getenv(
            "RULEPACK_SQLITE_PATH", default_sqlite_path
        )

        # PostgreSQL 配置（对齐 safe_checker.config.Config 的 PG_*）
        self.pg_config = {
            "host": getattr(settings, "PG_HOST", "localhost"),
            "port": getattr(settings, "PG_PORT", 5432),
            "database": getattr(settings, "PG_DATABASE", "postgres"),
            "user": getattr(settings, "PG_USER", "postgres"),
            "password": getattr(settings, "PG_PASSWORD", ""),
        }
        self.connection = None
        self.cursor = None
        self._lock = threading.RLock()
        self._runtime_bootstrapped = False

    def connect(self):
        """
        连接到数据库（sqlite 或 postgres）

        Returns:
            bool: 连接是否成功
        """
        if self.backend == "sqlite":
            return self._connect_sqlite()
        return self._connect_postgres()

    def _connect_sqlite(self) -> bool:
        with self._lock:
            try:
                if self.connection:
                    return True

                # FastAPI/LangGraph 会在不同线程访问；连接可跨线程，但实际操作必须由本类的锁串行化。
                self.connection = sqlite3.connect(
                    self.sqlite_path, check_same_thread=False
                )
                self.connection.row_factory = sqlite3.Row

                self.connection.execute("PRAGMA journal_mode=WAL;")
                self._create_rulepack_table_sqlite()
                self._bootstrap_runtime_rulepacks()
                logger.info(f"成功连接到SQLite数据库文件: {self.sqlite_path}")
                return True
            except Exception as e:
                logger.error(f"连接SQLite数据库失败: {str(e)}")
                return False

    def _connect_postgres(self) -> bool:
        if psycopg2 is None or RealDictCursor is None:
            logger.error("psycopg2 不可用，无法使用 postgres 后端")
            return False
        try:
            self.connection = psycopg2.connect(**self.pg_config)
            self.cursor = self.connection.cursor(cursor_factory=RealDictCursor)
            logger.info("成功连接到PostgreSQL数据库")
            return True
        except Exception as e:
            logger.error(f"连接PostgreSQL数据库失败: {str(e)}")
            return False

    def disconnect(self):
        """
        断开数据库连接
        """
        try:
            if self.cursor:
                self.cursor.close()
            if self.connection:
                self.connection.close()
            logger.info("成功断开数据库连接")
        except Exception as e:
            logger.error(f"断开数据库连接失败: {str(e)}")

    def create_rulepack_table(self):
        """
        创建rulepack表

        Returns:
            bool: 创建是否成功
        """
        try:
            if not self.connection:
                if not self.connect():
                    return False

            if self.backend == "sqlite":
                return self._create_rulepack_table_sqlite()
            return self._create_rulepack_table_postgres()
        except Exception as e:
            logger.error(f"创建rulepack表失败: {str(e)}")
            if self.connection:
                self.connection.rollback()
            return False

    def _create_rulepack_table_sqlite(self) -> bool:
        with self._lock:
            cursor = self.connection.cursor()
            try:
                create_sql = """
                CREATE TABLE IF NOT EXISTS rulepack (
                    rulepack_id TEXT PRIMARY KEY,
                    spec_code TEXT NOT NULL,
                    spec_clause TEXT NOT NULL,
                    spec_name TEXT NOT NULL,
                    clause_text TEXT NOT NULL,
                    judge_dimension TEXT NOT NULL,
                    judge_boundary TEXT NOT NULL, -- JSON string
                    keywords TEXT NOT NULL,       -- JSON string (compat)
                    similar_words TEXT NOT NULL,  -- JSON string (compat)
                    triggers TEXT NOT NULL,       -- JSON string (recommended)
                    disposal_suggestion TEXT NOT NULL,
                    created_at TEXT DEFAULT (datetime('now')),
                    updated_at TEXT DEFAULT (datetime('now'))
                );
                """
                cursor.execute(create_sql)
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_rulepack_spec_clause ON rulepack(spec_clause);"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_rulepack_spec_code ON rulepack(spec_code);"
                )
                self.connection.commit()
                logger.info("成功创建SQLite rulepack表")
                return True
            except Exception as e:
                logger.error(f"创建SQLite rulepack表失败: {str(e)}")
                if self.connection:
                    self.connection.rollback()
                return False
            finally:
                cursor.close()

    def _runtime_rulepack_json_paths(self) -> List[str]:
        base_dir = os.path.dirname(__file__)
        return [
            os.path.join(base_dir, "gb50194_peidianxiang_rulepack_triggers_dump.json"),
            os.path.join(base_dir, "generated", "highwork_rulepack_runtime.json"),
        ]

    def _bootstrap_runtime_rulepacks(self):
        if self._runtime_bootstrapped:
            return

        inserted = 0
        for json_path in self._runtime_rulepack_json_paths():
            if not os.path.exists(json_path):
                logger.warning("运行时 RulePack JSON 不存在: %s", json_path)
                continue
            try:
                with open(json_path, "r", encoding="utf-8") as file:
                    payload = json.load(file)
                if not isinstance(payload, list):
                    logger.warning("RulePack JSON 结构非法，跳过: %s", json_path)
                    continue
                for item in payload:
                    rulepack = RulePack.from_dict(item)
                    if not rulepack.validate():
                        logger.warning(
                            "跳过无效 RulePack: %s", item.get("rulepack_id")
                        )
                        continue
                    self._insert_rulepack_sqlite(rulepack)
                    inserted += 1
            except Exception as exc:
                logger.error("加载运行时 RulePack 失败 (%s): %s", json_path, exc)

        self._runtime_bootstrapped = True
        logger.info("运行时 RulePack 同步完成，处理 %s 条记录", inserted)

    def _create_rulepack_table_postgres(self) -> bool:
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS rulepack (
            rulepack_id VARCHAR(50) PRIMARY KEY,
            spec_code VARCHAR(50) NOT NULL,
            spec_clause VARCHAR(50) NOT NULL,
            spec_name VARCHAR(255) NOT NULL,
            clause_text TEXT NOT NULL,
            judge_dimension VARCHAR(255) NOT NULL,
            judge_boundary JSONB NOT NULL,
            keywords TEXT[] NOT NULL DEFAULT '{}',
            similar_words TEXT[] NOT NULL DEFAULT '{}',
            triggers JSONB NOT NULL DEFAULT '[]'::jsonb,
            disposal_suggestion TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- 创建关键词索引
        CREATE INDEX IF NOT EXISTS idx_rulepack_keywords ON rulepack USING gin(keywords);
        
        -- 创建更新时间触发器
        CREATE OR REPLACE FUNCTION update_rulepack_updated_at()
        RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

        CREATE TRIGGER trigger_update_rulepack_updated_at
        BEFORE UPDATE ON rulepack
        FOR EACH ROW
        EXECUTE FUNCTION update_rulepack_updated_at();
        """
        self.cursor.execute(create_table_sql)
        self.connection.commit()
        logger.info("成功创建PostgreSQL rulepack表")
        return True

    def insert_rulepack(self, rulepack: RulePack) -> bool:
        """
        插入规则包

        Args:
            rulepack: RulePack对象

        Returns:
            bool: 插入是否成功
        """
        try:
            if not self.connection:
                if not self.connect():
                    return False

            if not rulepack.validate():
                logger.error("RulePack对象无效")
                return False

            if self.backend == "sqlite":
                return self._insert_rulepack_sqlite(rulepack)
            return self._insert_rulepack_postgres(rulepack)
        except Exception as e:
            logger.error(f"插入规则包失败: {str(e)}")
            if self.connection:
                self.connection.rollback()
            return False

    def _insert_rulepack_sqlite(self, rulepack: RulePack) -> bool:
        with self._lock:
            cursor = self.connection.cursor()
            try:
                insert_sql = """
                INSERT INTO rulepack (
                    rulepack_id, spec_code, spec_clause, spec_name, clause_text,
                    judge_dimension, judge_boundary, keywords, similar_words, triggers, disposal_suggestion,
                    updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now')
                )
                ON CONFLICT(rulepack_id) DO UPDATE SET
                    spec_code=excluded.spec_code,
                    spec_clause=excluded.spec_clause,
                    spec_name=excluded.spec_name,
                    clause_text=excluded.clause_text,
                    judge_dimension=excluded.judge_dimension,
                    judge_boundary=excluded.judge_boundary,
                    keywords=excluded.keywords,
                    similar_words=excluded.similar_words,
                    triggers=excluded.triggers,
                    disposal_suggestion=excluded.disposal_suggestion,
                    updated_at=datetime('now')
                ;
                """
                cursor.execute(
                    insert_sql,
                    (
                        rulepack.rulepack_id,
                        rulepack.spec_code,
                        rulepack.spec_clause,
                        rulepack.spec_name,
                        rulepack.clause_text,
                        rulepack.judge_dimension,
                        json.dumps(rulepack.judge_boundary, ensure_ascii=False),
                        json.dumps(rulepack.keywords, ensure_ascii=False),
                        json.dumps(rulepack.similar_words, ensure_ascii=False),
                        json.dumps(rulepack.triggers, ensure_ascii=False),
                        rulepack.disposal_suggestion,
                    ),
                )
                self.connection.commit()
                logger.info(f"成功插入规则包(sqlite): {rulepack.rulepack_id}")
                return True
            finally:
                cursor.close()

    def _insert_rulepack_postgres(self, rulepack: RulePack) -> bool:
        insert_sql = """
        INSERT INTO rulepack (
            rulepack_id, spec_code, spec_clause, spec_name, clause_text,
            judge_dimension, judge_boundary, keywords, similar_words, triggers, disposal_suggestion
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        ) ON CONFLICT (rulepack_id) DO UPDATE SET
            spec_code = EXCLUDED.spec_code,
            spec_clause = EXCLUDED.spec_clause,
            spec_name = EXCLUDED.spec_name,
            clause_text = EXCLUDED.clause_text,
            judge_dimension = EXCLUDED.judge_dimension,
            judge_boundary = EXCLUDED.judge_boundary,
            keywords = EXCLUDED.keywords,
            similar_words = EXCLUDED.similar_words,
            triggers = EXCLUDED.triggers,
            disposal_suggestion = EXCLUDED.disposal_suggestion
        """
        self.cursor.execute(
            insert_sql,
            (
                rulepack.rulepack_id,
                rulepack.spec_code,
                rulepack.spec_clause,
                rulepack.spec_name,
                rulepack.clause_text,
                rulepack.judge_dimension,
                rulepack.judge_boundary,
                rulepack.keywords,
                rulepack.similar_words,
                rulepack.triggers,
                rulepack.disposal_suggestion,
            ),
        )
        self.connection.commit()
        logger.info(f"成功插入规则包(postgres): {rulepack.rulepack_id}")
        return True

    def get_rulepack_by_id(self, rulepack_id: str) -> Optional[RulePack]:
        """
        根据ID获取规则包

        Args:
            rulepack_id: 规则包ID

        Returns:
            Optional[RulePack]: RulePack对象或None
        """
        try:
            if not self.connection:
                if not self.connect():
                    return None

            if self.backend == "sqlite":
                with self._lock:
                    cursor = self.connection.cursor()
                    try:
                        cursor.execute(
                            "SELECT * FROM rulepack WHERE rulepack_id = ?",
                            (rulepack_id,),
                        )
                        result = cursor.fetchone()
                    finally:
                        cursor.close()
            else:
                self.cursor.execute(
                    "SELECT * FROM rulepack WHERE rulepack_id = %s", (rulepack_id,)
                )
                result = self.cursor.fetchone()

            if not result:
                return None

            return RulePack.from_dict(self._row_to_rulepack_dict(result))
        except Exception as e:
            logger.error(f"获取规则包失败: {str(e)}")
            return None

    def _row_to_rulepack_dict(self, row: Any) -> Dict[str, Any]:
        """
        将 DB 行转换为 RulePack.from_dict 的入参字典（兼容 sqlite3.Row / dict）
        """
        if self.backend == "sqlite":
            return {
                "rulepack_id": row["rulepack_id"],
                "spec_code": row["spec_code"],
                "spec_clause": row["spec_clause"],
                "spec_name": row["spec_name"],
                "clause_text": row["clause_text"],
                "judge_dimension": row["judge_dimension"],
                "judge_boundary": json.loads(row["judge_boundary"]),
                "keywords": json.loads(row["keywords"]),
                "similar_words": json.loads(row["similar_words"]),
                "triggers": (
                    json.loads(row["triggers"]) if "triggers" in row.keys() else []
                ),
                "disposal_suggestion": row["disposal_suggestion"],
            }
        # postgres: RealDictCursor 返回 dict
        return {
            "rulepack_id": row["rulepack_id"],
            "spec_code": row["spec_code"],
            "spec_clause": row["spec_clause"],
            "spec_name": row["spec_name"],
            "clause_text": row["clause_text"],
            "judge_dimension": row["judge_dimension"],
            "judge_boundary": row["judge_boundary"],
            "keywords": row["keywords"],
            "similar_words": row["similar_words"],
            "triggers": row.get("triggers", []),
            "disposal_suggestion": row["disposal_suggestion"],
        }

    def search_by_keywords(self, keywords: List[str]) -> List[RulePack]:
        """
        按照关键词匹配检索规则包

        Args:
            keywords: 关键词列表

        Returns:
            List[RulePack]: 匹配的规则包列表
        """
        try:
            if not self.connection:
                if not self.connect():
                    return []

            if not keywords:
                return []

            if self.backend == "sqlite":
                return self._search_by_keywords_sqlite(keywords)
            return self._search_by_keywords_postgres(keywords)
        except Exception as e:
            logger.error(f"关键词检索失败: {str(e)}")
            return []

    def _search_by_keywords_sqlite(self, keywords: List[str]) -> List[RulePack]:
        # 数据量通常不大（条款级别），sqlite 直接全表扫描 + Python 计分即可
        with self._lock:
            cursor = self.connection.cursor()
            try:
                cursor.execute("SELECT * FROM rulepack")
                rows = cursor.fetchall()
            finally:
                cursor.close()

        query_set = {k.strip() for k in keywords if k and k.strip()}
        scored: List[tuple[int, RulePack]] = []

        for row in rows:
            rp = RulePack.from_dict(self._row_to_rulepack_dict(row))
            score = len(query_set.intersection(set(rp.keywords)))
            if score > 0:
                scored.append((score, rp))

        scored.sort(key=lambda x: x[0], reverse=True)
        results = [rp for _, rp in scored]
        logger.info(f"关键词检索完成(sqlite)，找到 {len(results)} 个规则包")
        return results

    def _search_by_keywords_postgres(self, keywords: List[str]) -> List[RulePack]:
        # 使用PostgreSQL的数组包含操作符进行关键词匹配
        search_sql = """
        SELECT * FROM rulepack 
        WHERE keywords && %s
        ORDER BY 
            (SELECT COUNT(*) FROM unnest(keywords) WHERE unnest = ANY(%s)) DESC
        """
        self.cursor.execute(search_sql, (keywords, keywords))
        rows = self.cursor.fetchall()
        results = [RulePack.from_dict(self._row_to_rulepack_dict(r)) for r in rows]
        logger.info(f"关键词检索完成(postgres)，找到 {len(results)} 个规则包")
        return results

    def search_by_keyword_and_similar(self, keyword: str) -> List[RulePack]:
        """
        按照单个关键词及其相似词匹配检索规则包

        Args:
            keyword: 关键词

        Returns:
            List[RulePack]: 匹配的规则包列表
        """
        try:
            if not self.connection:
                if not self.connect():
                    return []

            if not keyword:
                return []

            # 先检索包含该关键词的规则包
            keyword_rulepacks = self.search_by_keywords([keyword])

            # 再检索包含相似词的规则包
            similar_rulepacks = []
            seen_ids = set(r.rulepack_id for r in keyword_rulepacks)

            for rulepack in keyword_rulepacks:
                for similar_word in rulepack.similar_words:
                    if similar_word not in [keyword] + [
                        r for r in keyword_rulepacks for r in r.keywords
                    ]:
                        similar_results = self.search_by_keywords([similar_word])
                        for result in similar_results:
                            if result.rulepack_id not in seen_ids:
                                seen_ids.add(result.rulepack_id)
                                similar_rulepacks.append(result)

            # 合并结果
            all_rulepacks = keyword_rulepacks + similar_rulepacks
            logger.info(f"关键词及相似词检索完成，找到 {len(all_rulepacks)} 个规则包")
            return all_rulepacks
        except Exception as e:
            logger.error(f"关键词及相似词检索失败: {str(e)}")
            return []

    def get_all_rulepacks(self) -> List[RulePack]:
        """
        获取所有规则包

        Returns:
            List[RulePack]: 所有规则包列表
        """
        try:
            if not self.connection:
                if not self.connect():
                    return []

            if self.backend == "sqlite":
                with self._lock:
                    cursor = self.connection.cursor()
                    try:
                        cursor.execute("SELECT * FROM rulepack ORDER BY rulepack_id")
                        rows = cursor.fetchall()
                    finally:
                        cursor.close()
            else:
                self.cursor.execute("SELECT * FROM rulepack ORDER BY rulepack_id")
                rows = self.cursor.fetchall()
            results = [RulePack.from_dict(self._row_to_rulepack_dict(r)) for r in rows]
            logger.info(f"获取所有规则包完成，共 {len(results)} 个")
            return results
        except Exception as e:
            logger.error(f"获取所有规则包失败: {str(e)}")
            return []

    def search_by_trigger_id(self, trigger_id: str) -> List[RulePack]:
        """
        根据触发器ID检索相关的规则包

        Args:
            trigger_id: 触发器ID，如 "触发器 7"

        Returns:
            List[RulePack]: 匹配的规则包列表
        """
        try:
            if not self.connection:
                if not self.connect():
                    return []

            if not trigger_id:
                logger.warning("触发器ID为空，无法进行检索")
                return []

            if self.backend == "sqlite":
                return self._search_by_trigger_id_sqlite(trigger_id)
            return self._search_by_trigger_id_postgres(trigger_id)
        except Exception as e:
            logger.error(f"根据触发器ID检索失败: {str(e)}")
            return []

    def _search_by_trigger_id_sqlite(self, trigger_id: str) -> List[RulePack]:
        """
        SQLite后端：根据触发器ID检索规则包

        Args:
            trigger_id: 触发器ID

        Returns:
            List[RulePack]: 匹配的规则包列表
        """
        with self._lock:
            cursor = self.connection.cursor()
            try:
                cursor.execute("SELECT * FROM rulepack")
                rows = cursor.fetchall()
            finally:
                cursor.close()

        matching_rulepacks = []

        for row in rows:
            rulepack_dict = self._row_to_rulepack_dict(row)
            triggers = rulepack_dict.get("triggers", [])

            for trigger in triggers:
                if (
                    isinstance(trigger, dict)
                    and trigger.get("trigger_id") == trigger_id
                ):
                    rulepack = RulePack.from_dict(rulepack_dict)
                    matching_rulepacks.append(rulepack)

        return matching_rulepacks

    def _search_by_trigger_id_postgres(self, trigger_id: str) -> List[RulePack]:
        """
        PostgreSQL后端：根据触发器ID检索规则包

        Args:
            trigger_id: 触发器ID

        Returns:
            List[RulePack]: 匹配的规则包列表
        """
        # PostgreSQL中triggers存储为JSONB，使用JSONB操作符进行匹配
        search_sql = """
        SELECT * FROM rulepack 
        WHERE triggers @> $1::jsonb
        """

        # 构建查询参数
        trigger_query = [{"trigger_id": trigger_id}]

        # 使用独立的游标避免递归使用游标的错误
        cursor = self.connection.cursor(cursor_factory=RealDictCursor)
        try:
            cursor.execute(search_sql, (trigger_query,))
            rows = cursor.fetchall()

            results = [RulePack.from_dict(self._row_to_rulepack_dict(r)) for r in rows]
            logger.info(f"PostgreSQL触发器ID检索完成，找到 {len(results)} 个规则包")
            return results
        finally:
            cursor.close()

    def delete_rulepack(self, rulepack_id: str) -> bool:
        """
        删除规则包

        Args:
            rulepack_id: 规则包ID

        Returns:
            bool: 删除是否成功
        """
        try:
            if not self.connection:
                if not self.connect():
                    return False

            if self.backend == "sqlite":
                with self._lock:
                    cursor = self.connection.cursor()
                    try:
                        cursor.execute(
                            "DELETE FROM rulepack WHERE rulepack_id = ?", (rulepack_id,)
                        )
                        deleted_rows = cursor.rowcount
                        if deleted_rows == 0:
                            logger.warning(f"规则包不存在: {rulepack_id}")
                            return False
                        self.connection.commit()
                    except Exception:
                        self.connection.rollback()
                        raise
                    finally:
                        cursor.close()
            else:
                self.cursor.execute(
                    "DELETE FROM rulepack WHERE rulepack_id = %s", (rulepack_id,)
                )
                if self.cursor.rowcount == 0:
                    logger.warning(f"规则包不存在: {rulepack_id}")
                    return False
                self.connection.commit()
            logger.info(f"成功删除规则包: {rulepack_id}")
            return True
        except Exception as e:
            logger.error(f"删除规则包失败: {str(e)}")
            if self.connection:
                self.connection.rollback()
            return False


# 全局RulePackManager实例
_rulepack_manager_instance = None
_rulepack_manager_instance_lock = threading.Lock()


def get_rulepack_manager() -> RulePackManager:
    """
    获取RulePackManager实例

    Returns:
        RulePackManager: RulePackManager实例
    """
    global _rulepack_manager_instance
    if _rulepack_manager_instance is None:
        with _rulepack_manager_instance_lock:
            if _rulepack_manager_instance is None:
                _rulepack_manager_instance = RulePackManager()
    return _rulepack_manager_instance


# 示例用法
if __name__ == "__main__":
    # 创建管理器实例
    manager = RulePackManager(backend="sqlite")

    # 创建表
    manager.create_rulepack_table()

    # 示例数据
    sample_data = {
        "rulepack_id": "RP-001",
        "spec_code": "GB50194-2014",
        "spec_clause": "6.2.3",
        "spec_name": "建设工程施工现场供用电安全规范",
        "clause_text": "施工现场配电箱应设置防雨罩，防止雨水侵入",
        "judge_dimension": "配电箱顶部是否有完整的防雨罩覆盖",
        "judge_boundary": {
            "compliant": "防雨罩完整覆盖配电箱顶部，无破损、无缺失",
            "non_compliant": "防雨罩缺失、破损，或未覆盖顶部",
            "doubtful": "防雨罩被遮挡，无法判断是否完整",
        },
        "keywords": ["配电箱", "防雨罩", "雨水侵入", "露天配电箱"],
        "similar_words": ["防雨棚", "遮雨盖", "防水罩"],
        "disposal_suggestion": "立即为配电箱加装合规防雨罩，检查并修复破损的防雨罩",
    }

    # 创建RulePack对象
    rulepack = RulePack.from_dict(sample_data)

    # 插入数据
    manager.insert_rulepack(rulepack)

    # 测试关键词检索
    print("\n测试关键词检索:")
    results = manager.search_by_keywords(["配电箱"])
    for r in results:
        print(f"- {r}")

    # 测试关键词及相似词检索
    print("\n测试关键词及相似词检索:")
    similar_results = manager.search_by_keyword_and_similar("配电箱")
    for r in similar_results:
        print(f"- {r}")

    # 获取所有规则包
    print("\n获取所有规则包:")
    all_results = manager.get_all_rulepacks()
    for r in all_results:
        print(f"- {r}")

    # 断开连接
    manager.disconnect()
