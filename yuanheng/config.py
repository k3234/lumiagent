"""ModelConfig 模型配置管理（yuanheng 包模块之一）

职责：从 models.json 加载模型列表、切换模型、添加模型
来源：2026-09-27 从 agent_core.py 拆分独立
"""
import json  # 导入JSON模块，用于构造和解析JSON数据
import os    # 导入OS模块，用于检查文件是否存在

__version__ = "1.2.6"  # 2026-12-17：YUANHENG_LOCAL_ONLY=1 时剔除云端模型，供本地对照测试


class ModelConfig:
    """模型配置管理类（V1.3 新增）
    - 从 models.json 加载模型列表
    - 管理默认模型和模型切换
    """

    # 允许的模型类型：本地或云端；不写 type 的条目会被模型池当成云端（更严）
    ALLOWED_TYPES = ("local", "cloud")

    @classmethod
    def validate_model(cls, model):
        """校验单条模型配置；返回错误说明，None 表示通过

        只做落盘前的最低校验（名字、类型、地址），不校验可达性与密钥。
        """
        name = (model or {}).get("name")
        if not name:
            return "缺少 name"
        if model.get("type") not in cls.ALLOWED_TYPES:
            return f"模型 '{name}' 的 type 必须是 local 或 cloud"
        url = model.get("api_url")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            return f"模型 '{name}' 的 api_url 必须是 http(s) 地址"
        options = model.get("options")
        if options is not None and not isinstance(options, dict):
            return f"模型 '{name}' 的 options 必须是对象（如 num_ctx / num_thread）"
        keep_alive = model.get("keep_alive")
        if keep_alive is not None and not isinstance(keep_alive, (int, str)):
            return f"模型 '{name}' 的 keep_alive 必须是整数秒或 -1/\"30m\" 这类字符串"
        style = model.get("api_style")
        if style is not None and style not in ("ollama", "openai"):
            return f"模型 '{name}' 的 api_style 必须是 ollama 或 openai"
        timeout = model.get("timeout")
        if timeout is not None and (not isinstance(timeout, (int, float)) or timeout <= 0):
            return f"模型 '{name}' 的 timeout 必须是正数秒（如 30 或 8.5）"
        return None

    def __init__(self, config_path="models.json"):
        """初始化：加载配置文件"""
        self.config_path = config_path
        self.models = []          # 模型列表
        self.default_model = None  # 默认模型名
        self.current_model = None  # 当前使用的模型名
        self.load_config()

    def load_config(self):
        """从 JSON 文件加载模型配置"""
        # 异常处理：配置文件缺失
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"配置文件 {self.config_path} 不存在，请创建后重试")

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
        except json.JSONDecodeError:
            raise ValueError(f"配置文件 {self.config_path} 格式错误，请检查 JSON 语法")

        # 异常处理：配置缺少必要字段
        if "models" not in config:
            raise KeyError("配置文件缺少 'models' 字段")

        self.models = config["models"]
        if os.environ.get("YUANHENG_LOCAL_ONLY") == "1":
            # 本地对照测试：云端条目整体摘除，路由与故障回退都无法花云端的钱
            self.models = [m for m in self.models if m.get("type") == "local"]
            if not self.models:
                raise ValueError("YUANHENG_LOCAL_ONLY=1 但配置里没有本地模型")
        self.default_model = config.get("default_model", self.models[0].get("name") if self.models else None)
        names = {m["name"] for m in self.models}
        if self.default_model not in names:
            self.default_model = self.models[0]["name"]
        self.current_model = self.default_model

    def get_model_info(self, model_name):
        """根据模型名获取模型信息"""
        # 大小写不敏感匹配：统一转小写后比较
        for m in self.models:
            if m["name"].lower() == model_name.lower():
                return m
        return None

    def switch_model(self, model_name):
        """切换到指定模型，返回成功状态和提示消息"""
        model_info = self.get_model_info(model_name)
        if model_info is None:
            return False, f"模型 '{model_name}' 不存在"
        self.current_model = model_name.lower()
        self.current_api_url = model_info["api_url"]
        return True, f"已切换到模型：{model_name}（{model_info.get('description', '无描述')}）"

    def resolve_api_key(self, model):
        """A3 新增：解析模型的 API key（LBYL：拿不到返回 None，由调用方给友好提示）
        优先级：
          1. 明文字段 api_key —— /add 命令的旧格式，向后兼容
          2. 环境变量 api_key_env 指向的名字 —— 新格式，key 不写进配置文件
        :param model: 模型字典（models.json 里的一条）
        :return: key 字符串或 None
        """
        # 1) 旧字段：明文 key 存在即用
        if model.get("api_key"):
            return model["api_key"]
        # 2) 新字段：从环境变量读（未设置时 os.environ.get 返回 None）
        env_name = model.get("api_key_env")
        if env_name:
            return os.environ.get(env_name)
        return None

    def add_model(self, new_model):
        """添加新模型并保存到配置文件（V2 任务3）
        :param new_model: 新模型的字典，至少含 name/api_url/type/description
        :return: (是否成功, 提示消息)
        """
        # 落盘前先校验：坏条目进池只会在调用时炸，问题会藏得很深
        problem = self.validate_model(new_model)
        if problem:
            return False, f"添加失败：{problem}"

        # 防重复：同名模型（忽略大小写）不允许重复添加
        if self.get_model_info(new_model["name"]) is not None:
            return False, f"模型 '{new_model['name']}' 已存在，无需重复添加"

        # 三步流程：r 读取 → append → w 写回完整配置（原模型保留在 config 里）
        with open(self.config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        config["models"].append(new_model)
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

        # 内存同步：/models 和路由读的是 self.models，必须同步追加
        self.models.append(new_model)
        return True, f"模型 {new_model['name']} 已添加并保存"

    def update_model(self, name, updates):
        """按名字合并更新一个模型条目（/device apply 用），校验后落盘并同步内存

        Returns:
            (是否成功, 提示消息)
        """
        info = self.get_model_info(name)
        if info is None:
            return False, f"模型 '{name}' 不存在"
        merged = dict(info)
        merged.update(updates or {})
        problem = self.validate_model(merged)
        if problem:
            return False, f"更新失败：{problem}"
        with open(self.config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        for index, model in enumerate(config.get("models", [])):
            if model.get("name", "").lower() == name.lower():
                config["models"][index] = merged
                break
        else:
            return False, f"模型 '{name}' 不在配置文件中"
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        for index, model in enumerate(self.models):
            if model.get("name", "").lower() == name.lower():
                self.models[index] = merged
                break
        return True, f"模型 {name} 的调优参数已保存"

    def add_models(self, new_models):
        """批量导入模型（/import 用）：一次读写，同名或格式不合法的跳过

        Returns:
            (added, skipped): 新增的模型名列表 / 被跳过的模型名列表
        """
        with open(self.config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        existing = {m["name"].lower() for m in config["models"]}
        added, skipped = [], []
        for model in new_models:
            name = model.get("name", "")
            if not name or name.lower() in existing:
                skipped.append(name)
                continue
            if self.validate_model(model):
                skipped.append(name)
                continue
            config["models"].append(model)
            existing.add(name.lower())
            added.append(name)
        if added:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            # 内存同步：/models 与路由读的是 self.models
            self.models.extend(m for m in new_models if m.get("name") in added)
        return added, skipped
