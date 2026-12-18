"""VocabStore 词库存储（yuanheng 包模块之一）

职责：加载 vocab.json 词库文件 + 筛选复习到期词（例句猜中文-纠正-回顾机制的数据层）
设计：B 方案最小加载器——只做"读文件 + 筛到期"两件事，不接 CLI；格式稳定一周后再扩
安全：safety net 三条——文件缺失不炸、坏 JSON 不炸、字段缺失给默认值
"""

import json      # 解析 vocab.json
import os        # 检查文件是否存在


class VocabStore:
    """词库存储：例句猜中文机制的数据层（用户拍板 B 方案，2026-11-08）"""

    def __init__(self, path="vocab.json"):
        # 词条列表，每条格式：
        # {"phrase": 英文短语, "zh": 中文答案, "example": 英文例句,
        #  "last_used": 上次使用的轮次号, "count": 累计出现次数}
        self.words = []
        self.load(path)

    def load(self, path):
        """容错加载（safety net）：文件缺失/JSON 坏 → 空词库，主程序照常跑

        Args:
            path: vocab.json 路径（根目录，与 models.json 同级）
        """
        if not os.path.exists(path):
            # 文件不存在不算错误：用户可能删了数据文件，降级为空词库
            self.words = []
            return
        try:
            # 读文件并解析 JSON（encoding="utf-8" 别省：词条里有中文）
            with open(path, "r", encoding="utf-8") as f:
                self.words = json.load(f)
        except json.JSONDecodeError:
            # 坏 JSON 不炸：降级为空词库，提示一行让用户知道数据没读进来
            self.words = []
            print(f"词库文件 {path} 格式损坏，已按空词库运行")

    def due_words(self, now_round, cooldown=5):
        """筛选到期该复习的词（冷却区机制：cooldown 轮没用过就到期）

        Args:
            now_round: 当前轮次号（每对话一轮 +1）
            cooldown: 冷却期长度（默认 5 轮没用 → 到期）
        Returns:
            list: 到期词列表
        """
        # 一行筛选：距上次使用 >= cooldown 轮的词就是到期词
        return [w for w in self.words if now_round - w["last_used"] >= cooldown]
