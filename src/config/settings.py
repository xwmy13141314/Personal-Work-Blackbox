"""配置加载与管理"""

from __future__ import annotations

import logging
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from .defaults import DEFAULTS

logger = logging.getLogger(__name__)


def _deep_merge(base: dict, override: dict) -> dict:
    """深度合并两个字典，override 覆盖 base"""
    result = deepcopy(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


class Settings:
    """全局配置管理器（单例模式）"""

    _instance: Settings | None = None

    def __init__(self, config_path: str | Path | None = None):
        self._config_path = Path(config_path) if config_path else None
        # 推导应用根目录：配置文件所在目录的上级（config/config.yaml → app_root/）
        if self._config_path:
            self._app_root = self._config_path.parent.parent.resolve()
        else:
            self._app_root = Path.cwd()
        self._data: dict[str, Any] = deepcopy(DEFAULTS)
        self._load()

    @classmethod
    def get_instance(cls, config_path: str | Path | None = None) -> Settings:
        if cls._instance is None:
            cls._instance = cls(config_path)
        return cls._instance

    @classmethod
    def reset(cls):
        cls._instance = None

    def _load(self):
        """加载配置文件，与默认配置合并

        安全特性：API Key 支持环境变量覆盖
        环境变量命名规则：{PROVIDER}_API_KEY（如 GLM_API_KEY、DEEPSEEK_API_KEY）
        环境变量优先于配置文件，避免密钥明文落盘。
        """
        if self._config_path and self._config_path.exists():
            with open(self._config_path, "r", encoding="utf-8") as f:
                user_config = yaml.safe_load(f) or {}
            self._data = _deep_merge(DEFAULTS, user_config)

        # 独立密钥文件覆盖（config/.secrets.yaml，gitignored）
        # 真实 key 存于此文件而非 config.yaml，避免明文落盘于可公开配置
        if self._config_path:
            secrets_path = self._config_path.parent / ".secrets.yaml"
            if secrets_path.exists():
                try:
                    with open(secrets_path, "r", encoding="utf-8") as f:
                        secrets = yaml.safe_load(f) or {}
                    for prov, prov_cfg in secrets.items():
                        if isinstance(prov_cfg, dict) and prov_cfg.get("api_key"):
                            self._data.setdefault("ai", {}).setdefault(prov, {})["api_key"] = prov_cfg["api_key"]
                except Exception:
                    logger.warning("加载 .secrets.yaml 失败，已跳过", exc_info=True)

        # 环境变量覆盖 API Key（避免密钥明文存储在 config.yaml）
        ai_config = self._data.get("ai", {})
        for provider_name, prov_cfg in ai_config.items():
            if not isinstance(prov_cfg, dict):
                continue
            env_key = f"{provider_name.upper()}_API_KEY"
            env_value = os.environ.get(env_key)
            if env_value:
                prov_cfg["api_key"] = env_value
                logger.info("从环境变量 %s 加载 API Key", env_key)

    def reload(self):
        """重新加载配置文件"""
        self._load()

    # ==================== 便捷访问方法 ====================

    @property
    def collection(self) -> dict:
        return self._data["collection"]

    @property
    def privacy(self) -> dict:
        return self._data["privacy"]

    @property
    def storage(self) -> dict:
        return self._data["storage"]

    @property
    def ai(self) -> dict:
        return self._data["ai"]

    @property
    def performance(self) -> dict:
        return self._data["performance"]

    @property
    def notification(self) -> dict:
        return self._data["notification"]

    @property
    def ui(self) -> dict:
        """界面模式配置（mode: auto | embedded | browser）"""
        return self._data.get("ui", {})

    @property
    def config(self) -> dict:
        """完整配置字典（供扩展模块读取自定义配置段）"""
        return self._data

    @property
    def config_path(self) -> Path | None:
        """配置文件路径（供分类器检测热重载）"""
        return self._config_path

    def get(self, dot_path: str, default: Any = None) -> Any:
        """通过点号路径获取配置值，如 'collection.window_poll_interval'"""
        keys = dot_path.split(".")
        value = self._data
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        return value

    def _resolve_path(self, raw_path: str) -> Path:
        """将配置中的路径解析为绝对路径（相对路径基于应用根目录）"""
        p = Path(raw_path)
        if p.is_absolute():
            return p
        return (self._app_root / p).resolve()

    @property
    def db_path(self) -> Path:
        return self._resolve_path(self.storage["db_path"])

    @property
    def db_encryption_key(self) -> str | None:
        """从环境变量获取数据库加密密钥"""
        if not self.storage.get("encryption_enabled"):
            return None
        env_var = self.storage.get("encryption_key_env", "WORKTRACE_DB_KEY")
        key = os.environ.get(env_var)
        if not key:
            logger.warning("数据库加密已启用但密钥未配置（环境变量 %s）", env_var)
        return key

    @property
    def markdown_dir(self) -> Path:
        return self._resolve_path(self.storage["markdown_export_dir"])

    def ensure_dirs(self):
        """确保所有必要目录存在"""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.markdown_dir.mkdir(parents=True, exist_ok=True)
