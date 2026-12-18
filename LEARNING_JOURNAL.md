# LumiFlow 技术学习笔记

> 本文件记录 LumiFlow 项目开发过程中的技术学习、踩坑记录和个人理解。
> 与 `DESIGN.md`（项目设计文档）分开，专注个人学习复盘。
> 完整项目规范见 [rules/project-rules.md](./rules/project-rules.md)
> 学习规则详见 [rules/learning-rules.md](./rules/learning-rules.md)

***

## 目录

- [Python 基础语法复述](#python-基础语法复述)
- [V1 开发踩坑记录](#v1-开发踩坑记录)
- [技术概念个人理解](#技术概念个人理解)
- [反Vibe四步法心得](#反vibe四步法心得)
- [V2 完整知识点汇总](#v2-完整知识点汇总2026-08-25)
- [32. 文件读写实战与错误家族](#32-文件读写实战与错误家族2026-08-25)
- [33. V2 任务B+C 实战：/add 命令与 /models 增强](#33-v2-任务bc-实战add-命令与-models-增强2026-09-19)
- [34. V2 任务D 核心技能：LLM 结构化输出三件套](#34-v2-任务d-核心技能llm-结构化输出三件套2026-09-26)
- [35. V2 任务D 实战收官：Task Planner 从技能到产品](#35-v2-任务d-实战收官task-planner-从技能到产品2026-10-04)
- [36. V2 任务5.1 实战：复杂任务自动触发拆解](#36-v2-任务51-实战复杂任务自动触发拆解2026-10-14)
- [规则更新记录](#规则更新记录)

***

## Python 基础语法复述

### 1. 模块导入（import）

```python
import time       # 导入标准库，提供 sleep() 等时间函数
import json       # 导入标准库，提供 JSON 编解码
import requests   # 导入第三方库，用于 HTTP 请求（需 pip install）
```

**语法要点**：

- `import` 是 Python 的导入关键字
- 标准库（time、json）不需要安装，第三方库（requests）需要 `pip install`
- 导入后可以用 `模块名.函数名()` 调用

***

### 2. 类定义（class）

```python
class LumiFlow:
    """类名首字母大写是惯例"""
    
    def __init__(self):
        """__init__ 是特殊方法，创建对象时自动调用"""
        self.url = "http://192.168.x.x:11434/api/generate"
        self.model = "deepseek-r1:1.5b"  # V1 示例；实际已换 qwen2.5:0.5b-q4_K_M
```

**语法要点**： 

<br />

- `class` 是定义类的关键字
- `__init__ `是构造函数，创建对象时自动执行
- `self` 是实例对象自身的引用，所有实例方法的第一个参数都是 `self`
- `self.xxx` 是实例属性，可以在类的任何方法中访问

***

### 3. 函数定义（def）

```python
def process(self, user_input):
    """def 是定义函数的关键字"""
    payload = {
        "model": self.model,
        "prompt": user_input,
        "stream": False
    }
    return answer, response_length  # 返回多个值，实际是元组
```

**语法要点**：

- `def` 是定义函数的关键字
- 函数可以有多个参数，用逗号分隔
- `return` 可以返回多个值，Python 会自动打包成元组（tuple）

***

### 4. 字典（dict）

```python
payload = {
    "model": self.model,    # 键值对用冒号分隔
    "prompt": user_input,
    "stream": False         # False 是布尔值，首字母大写
}
```

**语法要点**：

- 大括号 `{}` 创建字典
- 键值对用冒号 `:` 分隔，多个键值对用逗号 `,` 分隔
- 键通常是字符串，值可以是任何类型
- 用 `data.get("key", "默认值")` 安全获取键值，键不存在时返回默认值

***

### 5. 异常处理（try/except）

```python
try:
    response = requests.post(self.url, json=payload, timeout=60)
    data = response.json()
except requests.exceptions.ConnectionError:
    return "错误：无法连接到Ollama", 0
except json.JSONDecodeError:
    return "错误：收到无效的响应数据", 0
except Exception:
    return "错误：请求处理时发生未知问题", 0
```

**语法要点**：

- `try/except` 是异常处理机制
- `try` 块中放可能出错的代码
- `except 异常类型:` 捕获特定异常
- `Exception` 是所有异常的基类，捕获所有未预料的异常
- 防止程序因未处理异常而崩溃

***

### 6. 条件判断（if/elif/else）

```python
if response_length < 50:
    sleep_time = 10
elif response_length < 200:
    sleep_time = 20
else:
    sleep_time = 30
```

**语法要点**：

- `if` 是条件判断关键字
- `elif` 是"否则如果"（else if 的缩写）
- `else` 是"否则"
- 条件后面用冒号 `:`，代码块用缩进（4个空格）

***

### 7. 循环（while）

```python
while True:
    user_input = input("\n 请输入问题: ").strip()
    
    if user_input.lower() in ("exit", "quit", "退出"):
        break  # 跳出循环
```

**语法要点**：

- `while True` 是无限循环，条件永远为 True
- `break` 跳出当前循环
- `continue` 跳过本次循环剩余代码，进入下一次循环
- `in` 是成员运算符，判断是否在元组/列表中

***

### 8. f-string 格式化

```python
print(f"\n {reason}，休眠{sleep_time}秒...")
```

**语法要点**：

- `f"..."` 是 f-string（格式化字符串）
- `{}` 内可以放变量或表达式
- 运行时会自动替换为变量的值

***

### 9. 元组解包

```python
answer, length = agent.process(user_input)
```

**语法要点**：

- 函数返回多个值时，实际返回的是元组（tuple）
- 可以用 `变量1, 变量2 = 函数()` 解包
- 元组是不可变的列表

***

### 10. 字符串方法

```python
user_input.strip()      # 去除首尾空白字符
user_input.lower()      # 转为小写
answer.split()          # 按空格分割成列表
len(answer.split())     # 计算词数
```

**语法要点**：

- 字符串方法用 `.` 调用
- `split()` 默认按空格分割
- `len()` 返回列表长度（元素个数）

***

### 11. unload_model（）

**语法要点**：

```python
def unload_model(self):
        """卸载模型：释放内存，让老旧设备喘息"""
        try:
            # 调用Ollama API卸载当前模型
            delete_url = f"{self.base_url}/api/delete"
            requests.delete(delete_url, json={"name": self.model}, timeout=5)
        except Exception:
            # 卸载失败不影响主流程（可能是模型已自动卸载）
            pass
```

**语法要点**：

- `try` 是执行处理：尝试执行可能出错的代码
- `except Exception` 捕获所有异常：这里指**任何**未预料的错误（比如模型已自动卸载、网络中断等）
- `requests.delete()` 发送 HTTP DELETE 请求：作用是把模型从内存中卸载（和 POST 提交数据不同，DELETE 是请求删除/释放资源）
- `pass`：卸载失败时不影响主流程（参考 Section 12）

### 12. pass

```python
pass    
```

**语法要点**：

- `pass` 是空语句，用于占位，不执行任何操作
- 'pass'之后接下来的代码会继续执行，不会有任何的跳步（与return的关键区别）

### 13. return

```python
return answer, response_length  # 返回一（多）个值
```

**语法要点**：

- `return` 用于从函数返回值
- 可以返回多个值，用逗号分隔
- 函数执行到 `return` 语句时，会立即结束，返回值，后续的代码不会执行。（与pass的关键区别）

### 14. f-string URL拼接

```python
f"{base_url}/api/delete"  # 把 base_url 和固定路径 /api/delete 拼成完整URL
```

**语法要点**：

- `f"..."` 是 f-string（格式化字符串）
- `{}` 内可以放变量或表达式
- 运行时会自动替换为变量的字符串表示
```

***

### 15. 列表 vs 元组（可变性）

```python
warnings = []         # 列表（list）：用 [] 创建，可以随时添加/删除/修改
# t = ()              # 元组（tuple）：用 () 创建，创建后不能改变
warnings.append("...")  # 列表可以 append 追加，元组不行
```

**语法要点**：

| 符号 | 名字 | 可变？ | 典型用途 |
|:---|:---|:---|:---|
| `[]` | 列表 list | ✅ 可变 | 需要动态增删的集合 |
| `()` | 元组 tuple | ❌ 不可变 | 固定不变的数据 |

- 元组一旦创建就不能改，所以 `append()` 会报错（`AttributeError`）
- V1.2 的 `warnings` 要用 `[]`，正是因为后面要不断 `append()` 往里面加警告

***

### 16. append() 方法

```python
warnings.append("回答为空或过短")  # 往列表末尾追加一个元素
```

**语法要点**：

- `append()` 是列表的方法，给列表末尾加一个元素
- 用 `.` 调用（和其他字符串方法一样）
- 只有可变容器（列表）才有 `append`，元组没有

***

### 17. in 字符串成员判断 + and/or

```python
if "print " in response and "print (" not in response:
    # 判断：回答里包含 "print " 且不包含 "print ("
    warnings.append("检测到Python2残留语法（print缺少括号）")
```

**语法要点**：

- `in` 用于字符串时：判断**子串**在不在字符串里
- `and`：逻辑与，**两个条件都成立**才执行
- `or`：逻辑或，**至少一个成立**就执行
- 本例：回答里出现 `print ` 但没出现 `print (`，说明是 Python2 的 `print hello` 写法 → 缺少括号

***

### 18. 类型注解（type hint）

```python
def self_check(self, response: str) -> str:
    # 参数 response 应为 str（字符串）
    # -> str 表示返回值也是 str（字符串）
```

**语法要点**：

- `参数名: 类型` 表示参数应该是什么类型
- `-> 类型` 表示返回值应该是什么类型
- 类型注解**只是提示**，Python 不会强制检查，不影响运行
- 好处：让读代码的人一眼看懂参数/返回值应该是什么

***

### 19. if warnings 列表真值判断

```python
if warnings:   # 列表非空时执行（真值判断）
    ...
```

**语法要点**：

- 空列表 `[]` 在布尔判断中等于 `False`
- 非空列表 `["a", "b"]` 等于 `True`
- 所以 `if warnings:` 等价于"只要列表里至少有一个警告，就执行"
- 不用写 `if len(warnings) > 0:`，Python 的写法更简洁

***

### 20. enumerate 带序号遍历

```python
for i, w in enumerate(warnings, 1):
    warning_text += f"  {i}. {w}\n"
```

**语法要点**：

- `enumerate(列表, 起始数字)` 同时取出**序号**和**元素**
- 第二个参数 `1` 表示序号从 1 开始（默认从 0 开始，人类数数从1开始）
- 这里 `i` 是序号（1, 2, 3...），`w` 是警告内容
- 效果：输出 `1. 警告A`、`2. 警告B` 这样的带编号列表

***

### 21. += 字符串累加拼接

```python
warning_text += f"  {i}. {w}\n"   # 等价于 warning_text = warning_text + 新内容
```

**语法要点**：

- `+=` 是"累加赋值"运算符，等价于 `warning_text = warning_text + 新内容`
- 每次循环把新的一段文本**接到末尾**，而不是覆盖
- 就像排队：每次往队伍末尾接上一个人
- 空字符串 `""` 开始，循环3次就拼出3行

**实际输出效果**：
```
⚠️ 自检提示：检测到以下可能问题：
  1. 回答为空或过短，模型可能未正确响应
  2. 检测到Python2残留语法（print缺少括号）
```

***

### 22. JSON 文件读写（V1.3 新增）

```python
import json
import os

# 检查文件是否存在
if not os.path.exists("models.json"):
    raise FileNotFoundError("配置文件不存在")

# 读取 JSON 文件
with open("models.json", "r", encoding="utf-8") as f:
    config = json.load(f)  # 把 JSON 文件解析成 Python 字典

# 写入 JSON 文件
with open("models.json", "w", encoding="utf-8") as f:
    json.dump(config, f, ensure_ascii=False, indent=2)
```

**语法要点**：

- `os.path.exists(路径)`：检查文件/目录是否存在，返回 `True`/`False`
- `with open(...) as f:`：安全打开文件，自动关闭，避免忘记 `f.close()`
- `json.load(f)`：从**文件对象**加载 JSON，返回 Python 字典
- `json.dump(数据, f)`：把 Python 字典写入 JSON 文件
- `encoding="utf-8"`：指定编码，支持中文
- `ensure_ascii=False`：允许中文直接写入（不转成 `\uXXXX`）
- `indent=2`：格式化缩进，方便阅读

***

### 23. rsplit 从右侧分割（V1.3 新增）

```python
api_url = "http://192.168.x.x:11434/api/generate"
base_url = api_url.rsplit("/api/", 1)[0]
# 结果：base_url = "http://192.168.x.x:11434"
```

**语法要点**：

- `rsplit(分隔符, 分割次数)`：从**右侧**开始分割，第 2 个参数是"最多切几刀"
- `1` 的含义：最多从右侧切 **1 刀**，防止 URL 中有多个 `/api/` 时切多
- 返回列表，`[0]` 取左边第一段就是 `base_url`
- 对比：`split("/api/")` 不写次数会切所有匹配位置；`rsplit("/api/", 1)` 只切最右边那个
- 本例用途：从 `http://.../api/generate` 提取 `http://...`（base_url）

***

### 24. startswith 判断前缀（V1.3 新增）

```python
user_input = "/switch deepseek-r1:1.5b"
if user_input.lower().startswith("/switch "):
    model_name = user_input[8:].strip()  # 切掉 "/switch " 前缀
```

**语法要点**：

- `str.startswith(前缀)`：判断字符串是否以指定前缀开头，返回 `True`/`False`
- `.lower()` 先转小写，实现不区分大小写（用户输入 `/Switch` 也能识别）
- `user_input[8:]` 是切片，从第 8 个字符开始取到末尾（切掉 "/switch " 这 8 个字符）
- `.strip()` 去掉首尾空格，得到干净的模型名

**`in` vs `startswith` vs `==` 对比**：

| 运算符 | 判断位置 | V1.2/V1.3 用法 |
|:---|:---|:---|
| `in` | 字符串**任意位置** | V1.2：`"print " in response`（检查内容） |
| `startswith` | 字符串**开头** | V1.3：`startswith("/switch ")`（命令识别） |
| `==` | **完全相等** | V1.3：`== "/help"`（精确匹配命令） |

**为什么命令用 `startswith` 而不用 `in`**：
- `in` 会在字符串中间也匹配到，导致误判（如用户问"我在文档里看到了 /switch 命令"会被误判为执行命令）
- `startswith` 只在开头匹配，确保只有真正的命令才会触发

***

### 25. 切片 [8:]（V1.3 新增）

```python
text = "Hello, World!"
print(text[0:5])   # "Hello"（取索引 0-4，不包括 5）
print(text[7:])    # "World!"（从索引 7 取到末尾）
print(text[:5])    # "Hello"（从头取到索引 4）
```

**语法要点**：

- `字符串[开始:结束]`：切片操作，取子串
- `结束` 是**不包括**的（左闭右开）
- `字符串[8:]` 表示"从索引 8 到末尾"
- 空格也算字符：`"/switch "` 长度是 8（7 个字母 + 1 个空格）

***

### 26. 类组合（V1.3 新增）

```python
class ModelConfig:
    def __init__(self):
        self.models = []  # 模型列表

class LumiAgent:
    def __init__(self):
        self.config = ModelConfig()  # 把 ModelConfig 作为属性
        self.model = self.config.current_model
```

**语法要点**：

- 一个类可以**拥有另一个类的实例作为属性**（类组合）
- `LumiAgent` 通过 `self.config = ModelConfig()` 持有配置管理器
- 访问时用 `self.config.models`、`self.config.current_model`
- 好处：职责分离（配置管理 vs 模型调用），代码更清晰

***

### 27. 元组返回状态+消息（V1.3 新增）

```python
def switch_model(self, model_name):
    if model_info is None:
        return False, f"模型 '{model_name}' 不存在"  # 失败：False + 原因
    return True, f"已切换到模型：{model_name}"        # 成功：True + 消息

# 调用时解包
success, msg = agent.switch_model("test")
```

**语法要点**：

- 函数返回 `(True, "消息")` 或 `(False, "原因")` —— 用**元组**同时返回状态和描述
- 调用时解包：`success, msg = 函数()`
- 好处：调用者一眼知道操作成功/失败，以及对应的消息
- 比单独返回 True/False 更实用（附带原因说明）

***

### 28. 竞品参考：DeepSeek Harness（V2 规划启发）

> 来源：https://www.doubao.com/thread/xKYDgsVBPIQRKfgpy
> 2026 年 8 月学习，作为 V2 架构设计的参考

**核心公式**：`Model（模型）+ Harness（框架）= Agent（智能体）`

- 模型是**大脑**，只负责思考
- Harness 是**神经系统+手脚**，负责调度工具、管理上下文、执行任务
- **框架价值 > 模型价值**，因为模型随时可以换，框架才是核心资产

**关键设计（可直接借鉴）**：

| 特性 | Harness 做法 | LumiFlow 对应设计 |
|:---|:---|:---|
| 插件化架构 | 所有能力模块可替换，不改源码 | V2 Hermes + 思考记录本 = 插件化 |
| 会话日志 | 全链路可追溯，支持回放 | 思考记录本 = 可追溯证据链 |
| 断点续跑 | 任务中断后能恢复 | V2 会话 ID + 状态持久化 |
| 极简模式 | 仅保留文件+终端，用于跑分 | V2 提供"跑分模式"对比模型 |
| 上下文缓存 | 原生优化，降低 98% API 成本 | 思考记录本复用上下文 = 变相缓存 |
| 权限隔离 | 沙箱控制文件/命令权限 | V2 任务8：权限管控 |

**对我们最大的启发**：

1. "思考记录本"不只是记忆，更是**会话日志/证据链**——演示的核心素材
2. 支持"极简模式"可以做**模型跑分**，数据直接写入实验记录
3. 插件化架构 = 模型可换、工具可换、UI 可换，框架本身是产品

***

### 29. V1.3 评测修复（R1/R2/R3，2026-08-04）

**R1：switch_model 返回元组被直接 print**

```python
# 修复前：用户看到 Python 元组字符串
msg = agent.switch_model(model_name)
print(f"🔄 {msg}")  # → 🔄 (False, "模型不存在")  ← 糟糕

# 修复后：解包，成功/失败分别处理
success, msg = agent.switch_model(model_name)
if success:
    agent.update_api_url()  # ← 切换成功后更新 URL
print(f"\n{msg}")  # → 已切换到模型：xxx  ← 干净
```

**关键教训**：`return (bool, msg)` 元组是内部状态传递，调用处必须**解包**，不能直接 print。成功时还需要执行副作用（更新 URL），失败时不需要。

**R2：fallback 硬编码旧地址（静默回退）**

```python
# 修复前：模型不存在时静默连旧地址，用户完全不知道
else:
    self.base_url = "http://192.168.x.x:11434"  # ← 隐蔽的陷阱

# 修复后：直接报错，让用户知道配置有问题
else:
    raise ValueError(f"模型 '{self.model}' 不在配置中，请检查 models.json 或执行 /models")
```

**关键教训**：**不要静默回退到错误状态**。报错要明确、可操作，让用户知道"出错了 + 怎么修"，而不是假装没事继续跑。

**R3：模型名大小写敏感**

```python
# 修复前：/switch QWEN2.5 找不到 qwen2.5
if m["name"] == model_name:  # 区分大小写

# 修复后：统一转小写匹配+存储
if m["name"].lower() == model_name.lower():  # 不敏感
self.current_model = model_name.lower()        # 统一存小写
```

**关键教训**：用户输入不可控，**外部输入一律做规范化处理**（统一转小写），再存入内部状态。打印时保留原始输入，给用户友好的展示。

**关键教训**：`.lower()` 是"规范化"的典型手段，类似操作还有 `.strip()`（去空格）、`int()`（转数字）。凡是用户输入，进系统前先洗一遍。

***

### 30. V1.3 完整知识点汇总（2026-08-18 补全）

> 对照代码系统梳理，补全之前遗漏的知识点

#### 30.1 ModelConfig 类设计（职责分离）

```python
class ModelConfig:
    """配置管理器：只负责加载/切换模型，不执行调用"""
    def __init__(self, config_path="models.json"):
        self.config_path = config_path
        self.models = []
        self.default_model = None
        self.current_model = None
        self.load_config()
```

**设计原则**：一个类只做一件事。`ModelConfig` 管配置，`LumiAgent` 管调用。

#### 30.2 LBYL vs EAFP 混合策略

```python
# LBYL：先检查文件是否存在
if not os.path.exists(self.config_path):
    raise FileNotFoundError("配置文件不存在")

# EAFP：先尝试操作，再捕获异常
try:
    with open(self.config_path, "r", encoding="utf-8") as f:
        config = json.load(f)
except json.JSONDecodeError:
    raise ValueError("JSON格式错误")
```

**核心区别**：
- LBYL：先查后做，适合"不确定是否存在"的场景
- EAFP：做了再说，适合"做了才知道对不对"的场景
- V1.3 的做法：两者混合，先 LBYL 检查文件，再 EAFP 解析 JSON

#### 30.3 `.get(key, default)` 安全取值

```python
# 不安全：没有字段会崩溃
name = config["default_model"]  # KeyError!

# 安全：没有字段返回默认值
name = config.get("default_model", "qwen2.5")  # 返回 "qwen2.5"
```

**实际应用**：
```python
# models.json 可能没有 default_model 字段
self.default_model = config.get("default_model", self.models[0]["name"] if self.models else None)
```

**关键发现（2026-08-18 引导式学习）**：
- 默认值必须能让后续操作不报错
- `model.get("description", "").lower()` — 默认 `""`，因为后面要调用 `.lower()`，`None.lower()` 会报错
- `model.get("type", "unknown")` — 默认 `"unknown"`，因为要显示给用户
- `intent_keywords.get(intent, [])` — 默认 `[]`，因为后面要 `for` 遍历
- **规律**：默认值要兼容后续操作，不能随便用 `None`

#### 30.4 多异常合并捕获

```python
# 写法1：分开写（啰嗦）
except ValueError as e:
    print(f"配置错误：{e}")
except KeyError as e:
    print(f"配置错误：{e}")

# 写法2：合并写（简洁）
except (ValueError, KeyError) as e:
    print(f"配置错误：{e}")
```

**V1.3 实际用法**（main函数）：
```python
try:
    agent = LumiAgent()
except FileNotFoundError as e:
    print(f"\n❌ 错误：{e}")
    return
except (ValueError, KeyError) as e:
    print(f"\n❌ 配置错误：{e}")
    return
```

**注意顺序**：`FileNotFoundError` 单独捕获（更具体），`ValueError/KeyError` 合并捕获（更宽泛）。

**关键发现（2026-08-18 引导式学习）**：
- `FileNotFoundError`、`ValueError`、`KeyError` 三者无继承关系，顺序任意
- 但有继承关系时必须**先具体后宽泛**：
  ```python
  # 错误写法：PermissionError 永远不会执行
  except OSError as e:        # 先写宽泛的
      print('OSError:', e)
  except PermissionError as e:  # 永远不会到这里

  # 正确写法：先具体后宽泛
  except PermissionError as e:  # 先写具体的
      print('PermissionError:', e)
  except OSError as e:        # 后写宽泛的
      print('OSError:', e)
  ```
- V1.3 把 `FileNotFoundError` 放在前面是良好的编程习惯，即使顺序不影响结果

#### 30.5 类组合

```python
class LumiAgent:
    def __init__(self):
        self.config = ModelConfig("models.json")  # 持有配置管理器
        self.router = HermesRouter(self.config)    # 持有路由引擎
```

**好处**：职责分离，每个类只负责自己的事情，相互独立可替换。

#### 30.6 enumerate() 带索引遍历

```python
# /models 命令：
for i, m in enumerate(agent.config.models, 1):
    current = " ← 当前" if m["name"] == agent.model else ""
    print(f"  {i}. {m['name']} [{m.get('type', 'unknown')}] - {m.get('description', '无描述')}{current}")
```

`enumerate(iterable, start=1)` 从 1 开始编号，方便显示给用户。

#### 30.7 str.strip() 去除首尾空格

```python
user_input = input("\n📝 请输入问题: ").strip()
```

防止用户不小心输入空格导致命令失效。

#### 30.8 bool() 空字符串为 False

```python
# 三元表达式判断本地/云端模型
"type": "cloud" if api_key else "local"
```

| 值 | bool() 结果 |
|:---|:---|
| `""`（空字符串） | `False` |
| `"sk-xxx"`（有内容） | `True` |
| `None` | `False` |

---

## V2 完整知识点汇总（2026-08-25）

> 从零开始，9层递进学习，覆盖 V2 全部核心知识

### 31.1 第1层：Python 最基础概念

**变量** = 存数据的盒子，`=` 是赋值（不是相等）
**类型** = 盒子里东西的种类：`str`（文字）、`int`（整数）、`bool`（True/False）、`list`（列表）、`dict`（字典）
**函数** = 功能包，`def` 定义，`return` 交出结果
**类** = 模板，`__init__` 初始化，`self` 代表对象自己
**属性** = 对象自己持有的数据，`self.name = name` 保存参数

### 31.2 第2层：字符串操作

| 方法 | 作用 | 示例 |
|------|------|------|
| `s[0]` | 取第1个字符（索引从0开始） | `"hi"[0]` → `"h"` |
| `s[8:]` | 从索引8截取到最后 | `"/switch qwen"[8:]` → `"qwen"` |
| `s.split(" ", 1)` | 切成列表，最多切1刀 | `"/add model".split(" ", 1)` → `["/add", "model"]` |
| `s.strip()` | 去首尾空格 | `" hi ".strip()` → `"hi"` |
| `s.startswith("x")` | 判断是否以x开头 | `"abc".startswith("a")` → `True` |
| `s.lower()` | 全转小写 | `"Hi".lower()` → `"hi"` |

**⚠️ 发现 bug**：API Key 处理代码 `parts[0]` 应为 `parts[1]`，`split("Bearer ")` 后密钥在索引1。

### 31.3 第3层：JSON 读写

```python
import json

# 写入：Python字典 → 文件
with open("data.json", "w", encoding="utf-8") as f:
    json.dump(config, f, ensure_ascii=False, indent=2)
    # ensure_ascii=False  → 中文不转义
    # indent=2            → 格式化缩进

# 读取：文件 → Python字典
with open("data.json", "r", encoding="utf-8") as f:
    config = json.load(f)

# 四种方法对比
# json.dump(obj, f)      → Python对象写入文件
# json.dumps(obj)        → Python对象转字符串（调试用）
# json.load(f)           → 从文件读取并解析
# json.loads(text)       → 从字符串解析
```

**`with open`**：自动关闭文件，即使报错也会安全关闭。

### 31.4 第4层：交互式循环

```python
while True:                    # 无限循环
    cmd = input(">>> ").strip()
    if cmd == "/exit":
        break                  # 跳出循环
    if cmd == "/help":
        print("帮助信息")
        continue               # 跳过本次，进入下一次循环
```

**`input()` 永远返回字符串**，要转数字必须 `int(input())`。

### 31.5 第5层：类与组合

```python
class LumiAgent:
    def __init__(self):
        self.config = ModelConfig("models.json")  # 组合：拥有 ModelConfig
        self.router = HermesRouter(self.config)   # 组合：拥有 HermesRouter
```

**组合 vs 继承**：
- 组合 = A 拥有 B 的实例，A 调用 B 的方法（职责清晰，推荐）
- 继承 = A 变成 B，拥有 B 的所有能力（耦合强，不推荐）

### 31.6 第6层：异常处理

```python
# LBYL：先查后做
if not os.path.exists("models.json"):
    raise FileNotFoundError("文件不存在")

# EAFP：直接做，出错再处理
try:
    with open("models.json", "r") as f:
        config = json.load(f)
except json.JSONDecodeError:
    raise ValueError("JSON格式错误")

# 多异常合并捕获
except (ValueError, KeyError) as e:
    print(f"配置错误：{e}")

# ⚠️ 继承关系时必须先具体后宽泛
except PermissionError:   # 子类在前
    ...
except OSError:           # 父类在后
    ...
```

### 31.7 第7层：正则表达式

```python
import re

# 编译一次，重复使用（高效）
pattern = re.compile(r"(帮我写|帮我实现|写一个)", re.IGNORECASE)
# re.IGNORECASE → 忽略大小写

# findall：找出所有匹配
matches = pattern.findall("帮我写一个Python爬虫")  # ['帮我写', '写一个', '爬虫']

# search：找第一个匹配
match = pattern.search(text)
if match:
    print(match.group())  # 返回匹配到的字符串
```

Hermes 用正则匹配用户意图（代码生成/知识问答/闲聊/架构设计），命中次数最多的意图获胜。

### 31.8 第8层：LLM 结构化输出

```python
import re, json

def parse_llm_json(text: str) -> dict:
    # 第一层：直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    # 第二层：提取 ```json ... ``` 代码块
    match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
    # re.DOTALL → 让 . 匹配换行，处理跨行 JSON
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    
    # 第三层：报错
    raise ValueError(f"无法提取JSON: {text[:500]}")
```

**三层解析策略**：直接解析 → 提取代码块 → 报错（错误信息含原文，便于调试）

### 31.9 第9层：对话历史与上下文保持

```python
class LumiAgent:
    def __init__(self):
        self.history = []           # 对话历史，全局共享
        self.current_model = "qwen"
    
    def switch_model(self, name):
        self.current_model = name   # 只换模型，history 不动
        # → 上下文保持！
    
    def chat(self, user_input):
        self.history.append({"role": "user", "content": user_input})
        # 调用LLM时传入完整history
        response = self.llm.generate(messages=self.history)
        self.history.append({"role": "assistant", "content": response})
        return response
```

**负索引切片**：`history[-4:]` = 取最后4条
**解包**：`[*recent]` 或 `print(*[1,2,3])` → 把列表展开成独立元素
**历史压缩**：保留最近N条 + 用LLM把旧对话压缩成摘要

### 坑1：requests 库未安装

**现象**：运行 `python agent_core.py` 报错 `ModuleNotFoundError: No module named 'requests'`

**原因**：requests 是第三方库，需要手动安装

**解决**：

```bash
pip install requests
```

***

### 坑2：Ollama 服务未启动

**现象**：程序提示"错误：无法连接到Ollama，请确认服务已启动"

**原因**：Ollama 的 HTTP API 服务没有运行

**解决**：

```bash
ollama serve
```

***

### 坑3：模型未下载

**现象**：API 返回错误，提示模型不存在

**原因**：本地没有拉取指定的模型

**解决**：

```bash
ollama pull qwen2.5:0.5b-q4_K_M  # 实际使用（V1测试期用 deepseek-r1:1.5b）
```

***

### 坑4：固定休眠时间不合理

**现象**：无论回答长短都等待30秒，短回答时浪费时间

**原因**：V1 版本 `rest()` 方法固定 `time.sleep(30)`

**解决**：V1.1 改为动态休眠，根据回答词数调整（10s/20s/30s）

***

### 坑5：process() 返回值改动

**现象**：V1.1 修改 `process()` 返回值为元组后，`main()` 中调用报错

**原因**：原来 `answer = agent.process(user_input)` 接收单个值，现在返回两个值

**解决**：改为元组解包 `answer, length = agent.process(user_input)`

***

### 坑6：requests.generate 不存在（V1.2 评测发现）

**现象**：`unload_model()` 里写了 `requests.generate(...)`，运行不报错但模型没被卸载

**原因**：
- `requests` 库**没有** `generate` 方法（那是 Ollama 的 API 路径，不是 requests 的方法）
- 错误被 `except Exception: pass` **静默吞掉**，所以不报错、但也没干活

**解决**：改用正确的 Ollama 卸载方式——向 `/api/generate` 发 POST，带 `keep_alive: 0`：

```python
unload_payload = {"model": self.model, "keep_alive": 0}
requests.post(self.api_url, json=unload_payload, timeout=5)
```

**关键教训**：
- `keep_alive: 0` 是"从内存卸载但保留模型文件"，下次用不用重新下载
- 之前误用 `/api/delete` 会**永久删除模型文件**，要避免
- `except: pass` 会掩盖 bug，**静默失败是最难发现的错误**

**深入理解（苏格拉底学习复盘）**：

1. **requests 是"邮局"，不是"菜单"**
   `requests` 是通用 HTTP 传输库，只有 `get/post/put/delete/patch` 这几个"动作"方法。它不知道也不关心具体业务（生成、支付等）。`generate` 是 **Ollama 自己的 URL 路径**（`/api/generate`），不是 requests 的方法。所以 `requests.generate()` 不存在，会报 `AttributeError`。

2. **为什么静默失败不报错**
   代码包了 `try/except Exception: pass`，把错误接住后什么都不做。程序没崩，看着正常，但卸载实际没执行——最隐蔽的错误。

3. **keep_alive 是什么**
   Ollama 调用完模型后，默认让模型在内存驻留约 5 分钟，方便连续提问。`keep_alive: 0` 表示"回答完立刻卸载，一秒不留"。

4. **keep_alive: 0 vs delete 的关键区别**
   - `keep_alive: 0` = 从**内存**卸载，文件留在**硬盘**，下次直接加载（收进抽屉）
   - `/api/delete` = 从**硬盘**删除文件，下次要重新下载（扔掉书）

5. **设计意图（理解核心）**
   老旧设备内存有限，模型常驻会持续占用内存。回答完立刻卸载（`keep_alive: 0`），让内存只在答题期间被占用，其余释放——最大化减少内存占用，配合"休息机制"（`rest()` 调用 `unload_model()`）。

***

## 32. 文件读写实战与错误家族（2026-08-25）

> 实战载体：`tests/learn_test/learbing_01`（JSON 读取→修改→写回 完整练习，已跑通）
> 教学方式：引导式提问 + 真实运行验证 + 灾难实验演示

### 32.1 文件模式 'r' / 'w' / 'a' 的真实行为（实验验证）

| 模式 | 行为 | 实验证据 |
|:---|:---|:---|
| `'r'` | 只读，文件必须存在 | 正常读取 models.json |
| `'w'` | **open() 执行瞬间清空文件**，且只能写不能读 | 实验后文件变 **0 字节**，报 `io.UnsupportedOperation: not readable` |
| `'a'` | 保留原文，末尾追加 | `a模式追加的新内容` 接在原两行后面 |

**关键认知修正**：
- 我原以为 `'w'` 是"覆盖掉所有内容，写进新的"→ 真相是**清空后死在半路**：open 瞬间清空 → json.load 读取失败崩溃 → 文件两头空（旧的没了，新的也没写进去）
- "读→改→写回"流程中，第1步**必须**用 `'r'`，第3步写回时才用 `'w'`（因为写回的是完整配置，不是追加）

**通用规则 vs 特定场景（重要区分）**：
- `'w'` 的两个行为是 **Python 语言层面的通用规则**，对任何文件、任何代码都一样：open 瞬间清空 + 打开后只能写不能读
- "死在半路"的完整灾难链条是**特定场景**——因为那段代码先 `'w'` 打开又试图读取。换个代码，后果不同但根源相同：

```python
# 场景A：只写不读 → 不报错，但原内容已经静默消失
with open('models.json', 'w', encoding='utf-8') as f:
    f.write('hello')          # 文件只剩 'hello'

# 场景B：'w'打开后又读 → 崩溃（实验演示的）
with open('models.json', 'w', encoding='utf-8') as f:
    config = json.load(f)     # not readable，崩溃
```

**决策口诀**：`'w'` 是"先销毁再工作"的模式，用它之前必须问自己——**原数据还需要吗？**
- 需要 → 走"读→改→写回"（第1步 `'r'`，第3步才 `'w'`）
- 不需要（写日志、导出报告）→ 才直接 `'w'`

**对项目的意义**：`agent_core.py` 的 `ModelConfig.load_config()` 用 `'r'` 读 models.json；以后 `/add` 命令也是"读→改→写回"。哪天手滑把第1步写成 `'w'` → 全部模型配置瞬间清零且崩溃，什么都救不回来。

```python
# 完整三步（learbing_01 最终版，已验证跑通）
import json

# 第1步：读取现有配置（'r'）
with open('models.json', 'r', encoding='utf-8') as f:
    config = json.load(f)

# 第2步：追加新模型
new_model = {"name": "deepseek", "type": "cloud"}
config["models"].append(new_model)

# 第3步：写回完整配置（'w'，但内容包含原有+新增）
with open('models.json', 'w', encoding='utf-8') as f:
    json.dump(config, f, ensure_ascii=False, indent=2)
```

### 32.2 with open(...) as f 详解

```python
# 不用 with（危险）：中途报错，f.close() 永远不执行 → 资源泄漏
f = open('models.json', 'r', encoding='utf-8')
config = json.load(f)
f.close()

# 用 with（正确）：无论是否报错，缩进结束自动关闭（上下文管理器）
with open('models.json', 'r', encoding='utf-8') as f:
    config = json.load(f)
```

### 32.3 encoding='utf-8' 与 BOM 事故（真实踩坑）

- 计算机只存字节（数字），字符编码 = "字符 ↔ 数字"对照表；UTF-8 通用（支持中文），Windows 老工具默认 GBK
- **事故还原**：我用 PowerShell `Set-Content -Encoding utf8` 创建测试 JSON → Windows PowerShell 5.1 在文件开头偷加 3 个隐形字节（BOM）→ `json.load` 报 `JSONDecodeError: Unexpected UTF-8 BOM (decode using utf-8-sig)`
- **教训**：创建 JSON 测试文件用 `json.dump` 而不是 PowerShell；报错信息里往往直接写着解决方案（`utf-8-sig` 是能容忍 BOM 的读法）

### 32.4 列表添加元素三方法

```python
a = [1, 2]

a.append([3, 4])   # [1, 2, [3, 4]]  ← 陷阱：整个列表被塞成"一个"元素（嵌套）
a.extend([3, 4])   # [1, 2, 3, 4]    ← 拆开倒进去
a += [3, 4]        # [1, 2, 3, 4]    ← 等价 extend
c = a + [3, 4]     # 生成新列表，a 不变
```

记忆口诀：**append 整个塞进去（1个元素），extend 拆开倒进去（多个元素）**。
添加单个字典用 `append(new_model)`，字典要先包 `[]` 才能合并。

### 32.5 错误家族图谱（今天集齐三种）

| 错误类型 | 原因 | 我的经历 |
|:---|:---|:---|
| `SyntaxError` | 代码本身读不懂，Python 拒绝运行 | 中文引号 `‘'`（U+2018）、中文逗号、`open with` 顺序反、`as 'f'` 多余引号 |
| `NameError` | 用的变量还没创建（Python 从上往下执行） | 第4行用了第10行才创建的 `config` |
| `io.UnsupportedOperation` | 对文件做了模式不允许的操作 | `'w'` 模式下执行读取 |

**读报错技巧**：最后一行 = 错误类型+原因；`File "...", line N` = 出事的位置。

**重要认知**：任何一行有 SyntaxError，整个文件都无法运行（即使其他行全对）。

### 32.6 IDE 缓冲区 vs 磁盘（Ctrl+S 机制）

- IDE 编辑区显示的 = 内存缓冲区；Python 运行读的 = 磁盘文件
- 改完代码**必须 Ctrl+S**，否则运行的还是旧版本（我因此困惑过一次：Read 工具和 Python 看到的文件内容不一样）

### 32.7 问题三连学习法（学专业术语的通用方法）

| 问题 | 以 encoding 为例 |
|:---|:---|
| ① 它解决什么问题？ | 计算机只存数字，需要对照表还原文字 |
| ② 不用它会发生什么？ | 中文乱码、BOM 事故 |
| ③ 什么时候必须用？ | 读写含中文的文件时固定带上 |

原则：**用到才学**（遇到哪个学哪个）、**报错是老师**、**问 AI 要带具体场景**。

### 32.8 我的踩坑清单（learbing_01 全过程）

1. 第3行 `open with(...)` 顺序写反 → `with open(...)`
2. 中文标点（`，` `‘'`）→ 英文标点
3. `as 'f'` 变量名加引号 → `as f`
4. 第4行把 `json.load`（读文件）当成"添加模型"用 → 应该先 `json.load(f)` 读出 config，再 `config["models"].append(new_model)`
5. 草稿代码（第3-4行）和正确代码（第8-18行）重复共存 → 删掉草稿，保持文件干净
6. 忘记 Ctrl+S，以为改好了其实磁盘还是旧的

### 32.9 文件对象 f 的作用与 json 四件套

**f = 文件对象（"吸管"）**：`open()` 打开文件后返回文件对象，`as f` 给它起名。后续所有读写都通过这个通道进行：

```python
with open('models.json', 'r', encoding='utf-8') as f:
    config = json.load(f)
```

比喻：`open(...)` = 把吸管插进饮料杯；`f` = 那根吸管；`json.load(f)` = 从吸管里吸（数据从文件进内存）；`json.dump(config, f)` = 往吸管里灌（数据从内存进文件）；`with` 块结束 = 拔吸管（自动关闭）。

**f 自己的方法**：`f.read()`（全部读出）/ `f.readline()`（读一行）/ `f.readlines()`（按行拆列表）/ `f.write(s)`（写入）/ `f.close()`（with 自动做）。

**json 四件套**：

| 方法 | 方向 | 操作对象 | 记忆 |
|:---|:---|:---|:---|
| `json.dump(obj, f)` | Python → 文件 | 文件对象 | 存盘 |
| `json.load(f)` | 文件 → Python | 文件对象 | 读盘 |
| `json.dumps(obj)` | Python → 字符串 | 字符串 | 转文字（s = string） |
| `json.loads(s)` | 字符串 → Python | 字符串 | 解析文字（s = string） |

**判断标准（我的易错点修正）**：不是"内容明不明确"，而是**数据现在在哪儿**——在磁盘文件里用 `load`，已经是内存里一段文字（如 LLM 回答）用 `loads`。`json.load` 和"控制模型""随机内容"没有任何关系。

**调试神器组合**：

```python
print(json.dumps(config, ensure_ascii=False, indent=2))
# 直接 print(字典) 会挤成一行；dumps + ensure_ascii + indent 才分层可读、中文正常
```

**项目对应**：`ModelConfig.load_config()` 用 `load`（读磁盘）；Hermes/Task Planner 解析 LLM 回答用 `loads`（网络传回的是字符串）。

***

## 33. V2 任务B+C 实战：/add 命令与 /models 增强（2026-09-19）

> 实战载体：`agent_core.py`（ModelConfig.add_model + main() /add、/models 命令块）
> 教学方式：设计题引导 → 用户手写 → 逐行检查 → 管道输入自动验证

### 33.1 /add 命令的完整实现（任务B，已验证）

**核心三步流程**（add_model 方法，L245-263）：和 learbing_01 练习的三步一模一样——

```python
# 防重复（LBYL：先检查再动手）
if self.get_model_info(new_model["name"]) is not None:
    return False, f"❌ 模型已存在，无需重复添加"

with open(self.config_path, "r", encoding="utf-8") as f:   # 第1步 r 读
    config = json.load(f)
config["models"].append(new_model)                          # 第2步 改
with open(self.config_path, "w", encoding="utf-8") as f:    # 第3步 w 写回完整配置
    json.dump(config, f, ensure_ascii=False, indent=2)

self.models.append(new_model)   # 内存同步！/models 和路由读的是内存里的 self.models
```

**三个设计亮点（我自己答对的设计题）**：
1. **云端/本地类型不问用户**——`type_ = "cloud" if api_url.startswith("https://") else "local"`（三元表达式：能从已有信息推断的就别麻烦用户再输入）
2. **Bearer 前缀清理**——`raw_key[7:].strip() if raw_key.startswith("Bearer ") else raw_key`（切片 [7:] 去掉 "Bearer " 7个字符，兼容两种输入格式）
3. **内存同步陷阱**——`self.models.append(new_model)` 少了这行，文件里有新模型但 /models 和路由看不到（配置对象是共享的，is 可验证）

### 33.2 /models 增强（任务C，已验证）

**改造内容**：🏠/☁️ 类型图标 + API 地址行 + ← 当前 标记。

```python
for i, m in enumerate(agent.config.models, 1):
    icon = m.get('type','unknown')
    if icon == 'cloud':          # if/else 版（功能等价三元表达式）
        icon = '☁️'
    else:
        icon = '🏠'
    current = " ← 当前" if m["name"] == agent.model else ""
    print(f"  {i}. {m['name']} [{icon}] - {m.get('description', '无描述')}{current}")
    p = m.get("api_url", "未配置")
    print(f"    地址：{p}")
```

**两种写法的取舍**：if/else 版和三元表达式版功能完全一样。if/else 更适合以后每个分支要做多件事时扩展；三元表达式适合简单二选一赋值。

### 33.3 任务C 踩坑清单（检查出来的三个问题）

1. **`.get()` 取了值没人接收 = 白取**：写了 `m.get("api_url", "未配置")` 单独一行，返回值直接丢掉，什么都不打印。**返回值要么赋给变量，要么放进 print，否则这行代码等于没写**
2. **缩进多一个空格 = IndentationError**：`p = ...` 行首 17 个空格，下一行 print 16 个。Python 靠缩进判断代码块层级，同一块内必须完全对齐
3. **f-string 重复打印**：第二行把 `{i}. {m['name']} [{icon}]` 又抄了一遍。目标效果第二行只需要 `地址：{p}`，不要照抄第一行的结构

### 33.4 安全设计：api_key 绝不打印（TODO-3 思考题，答对）

- models.json 里云端模型的 `api_key` 字段**永远不能**出现在 /models 输出、日志、截图里
- 泄露后果：别人拿 key 冒充你调用云端模型，**花你的钱**
- 关联规则：上传 GitHub 前必须严格检查清除所有密钥/凭证（我的 GitHub 隐私规则）
- 任务B的 Bearer 清理也是同一类安全思维：处理密钥的每一步都要小心

### 33.5 验证方法：管道输入模拟交互

```powershell
"/models`nexit" | python agent_core.py
```

`n 是 PowerShell 换行符，模拟用户先输 /models 再输 exit。不触发模型调用，秒级完成——测命令行功能不用真去问模型。

***

## 34. V2 任务D 核心技能：LLM 结构化输出三件套（2026-09-26）

> 实战载体：`tests/learn_test/learbing_02.py`（提示词构造 + 解析被污染的模型回答，已跑通）
> 参考代码：`task_planner_v2_full.py` L255-321（提示词三招 + 三层防御的真实工程实现）

### 34.1 为什么需要结构化输出

- 模型自由文本的结构**不可预测**——程序只会按固定规则切字符串，没有确定性就没法解析
- 解决方案：约定 **JSON 格式**，`json.loads` 一步把文本转成 Python 字典/列表
- 项目路线：先 JSON（任务D），后 Markdown 解析（任务F / Framework Core）

### 34.2 f-string 大括号转义（escape）

**判断口诀**：这个大括号是想**装变量**的，还是想**原样打印**的？装变量的保持单层，打印字符的翻倍。

```python
task = "写一个猜数字游戏"
prompt = f"""请把任务 "{task}" 拆解成步骤:
{{
  "task": "{task}",
  "steps": [{{"step_id":1, "description": "第一步做什么"}}]
}}
"""
# "{task}" 单层 → 占位符，替换成变量值
# {{ }} 双层 → 转义，输出字面 { }
# [ ] 方括号 → f-string 只对 { } 有特殊待遇，方括号是"路人"，永远照写
```

**报错机制**：f-string 里单个 `{` 内、第一个 `:` 之前被当作**表达式**、之后被当作**格式说明符** → `ValueError: Invalid format specifier '...' for object of type 'str'`。f-string 在赋值时就求值，不需要 print 也会触发。

**与普通字符串的关键区别**：普通字符串（`"""..."""` 不带 f）没有转义机制，`{{` 就是两个字符。所以 fake_response 材料**必须不带 f**、大括号保持单层。

### 34.3 提示词工程三招

1. **格式声明**——"按以下JSON格式输出（不要输出其他内容）"
2. **模板示范**——把 JSON 骨架直接印进提示词（给模型看的样例，这正是 `{{` 转义的用途）
3. **字段说明**——结尾重申"必须是合法JSON，不要markdown包装"

### 34.4 解析三件套（第2题核心）

```python
# 模型回答被废话污染：JSON 前有"好的！..."，后有"如果还有问题..."
json_str = re.search(r'\{[\s\S]*\}', fake_response).group()  # ① 正则刮取
data = json.loads(json_str)                                   # ② 解析成字典
print(data.get("steps", [{}])[0].get("description", ""))      # ③ .get 兜底
```

| 三件套 | 解决的问题 | 细节 |
|:---|:---|:---|
| ① `re.search` + `.group()` | JSON 被废话污染，先割出来 | `[\s\S]` 匹配**含换行**的任意字符（`.` 不匹配换行）；`.group()` 把匹配对象变回字符串 |
| ② `json.loads` | JSON 文本 → Python 字典 | 数据在内存里是一段文字 → 用 loads（带 s）；在磁盘文件 → 用 load |
| ③ `.get(key, 默认值)` | 模型漏字段不崩 | 缺键返回默认值；方括号 `m["key"]` 缺键直接 KeyError |

**`.get("steps", [{}])` 默认值为什么是 `[{}]` 不是 `[]`**：后面紧跟 `[0]` 取第一个元素——空列表 `[0]` 会 IndexError；`[{}]` 里装着一个空字典，`[0]` 取到 `{}`，再接 `.get("description", "")` 返回空串，**程序活着**。规律（呼应 30.3）：**默认值要兼容后续取值链，让链条不断裂**。

### 34.5 三层防御（本练习的最高层认知）

| 层 | 口诀 | 练习对应 | 真实项目对应 |
|:---|:---|:---|:---|
| 希望 | 模型请你配合，按我给的格式输出 | L27-34 提示词三招 | `_generate_framework` 的 prompt |
| 保证 | 你不配合、输出被污染，我也能割出 JSON | L53 `re.search` | `_parse_llm_json` 的正则 |
| 兜底 | 就算字段缺，我也给默认值活着 | L55 `.get` | 外层 try/except → `_create_default_framework` |

一句话：**提示词是希望，正则是保证，默认值是兜底**。

### 34.6 踩坑清单（learbing_02 全过程）

1. **IDE 自动补全盲选垃圾 import**：写了 `from farquest import models` 等项目里不存在的模块 → 教训：**import 只写你确定存在的模块**
2. **f-string 大括号没转义**：单层 `{` 直接写 → 三次触发 ValueError → 修成 `{{`/`}}`
3. **fake_response 误加 f 前缀**：加了 f 且外层转义内层单层 → 删 f 后之前的 `{{` 又变成字面双大括号 → 恢复单层。根源：**没先判断"这串是给 f-string 处理的还是给模型看的"**
4. **L31 方括号位置错**：`{"step_id":[1], ...}` 把 `[ ]` 包在数字 1 上 → 应为 `[{{...}}]`，方括号包**整个字典**（JSON 数组装对象）
5. **TypeError vs ValueError 辨析**：`1 + "a"` = TypeError（对象类型用错）；`int("abc")`、非法格式说明符 = ValueError（类型对但值非法）

### 34.7 反思环节纠错记录（AI 检验）

| 我的回答 | 纠正后 |
|:---|:---|
| `{{` 是"建立多个子变量的任务" | 说反了：`{{` 是让大括号**退出**占位符身份，变成普通字符 |
| 翻倍印出的 JSON 模板是给"用户"看的 | 是给**模型**看的（提示词三招之"模板示范"） |
| 直接 json.loads 会"格式混乱" | 会**崩**：`json.JSONDecodeError`（ValueError 家族，类型对内容不合法） |
| `[{}]` 默认值 = "保证不因无输出出问题" | 精确化：默认值要跟后面的 `[0]` 取值**兼容**，防止 IndexError |
| 保证层 = L39-47（fake_response） | L39-47 是模拟材料（"敌人"）；保证 = L53 的 `re.search` |

***

## 35. V2 任务D 实战收官：Task Planner 从技能到产品（2026-10-04）

### 35.1 实战主线

把第34章的技能（learbing_02）写进正式项目：`yuanheng/planner.py` 五步渐进实现 TaskPlanner（AI 给骨架，我填肉，AI 每步用临时脚本真实验收）→ 接入 CLI `/plan` 命令 → Ollama 真机实测。

**数字对比**：参考代码 `task_planner_v2_full.py` 320 行核心逻辑，我用 60 行实现。

### 35.2 五步实现与验收

| 步骤 | 方法 | 迁移来源 | 验收方式 |
|:---|:---|:---|:---|
| 1 | parse_llm_json | learbing_02 解析三件套 | 喂废话 JSON 对照输出 |
| 2 | build_prompt | learbing_02 提示词三招 | 对照目标格式逐字符检查 |
| 3 | call_llm | core.py requests.post 誊写 | unittest.mock 替身接线 + Ollama 探测 |
| 4 | create_default_framework | [{}] 链式兼容口诀 | 用 plan() 未来取值方式验证形状 |
| 5 | plan | 三层防御组装 | 三路端到端（正常/连接崩/无JSON） |

### 35.3 本战新增概念

- **职责边界**：parse_llm_json 只交字典（翻译官）、call_llm 只交文本（通讯员）、plan() 是总指挥——单一职责，不越层防御
- **fail fast 早崩原则**：中间层不吞错，让崩往下传给 plan() 的 try/except 兜底；`.get` 默认值是止痛药，会藏根因
- **[{}] 链式兼容口诀**：兜底值的形状要装得下后面的取值链（`[]` 接 `[0]` 崩 IndexError，`[{}]` 每环都有东西可接）
- **变量遮蔽（shadowing）**：函数里只要出现赋值，这个名字在整个函数里都算局部变量——`planner = planner.Planner(agent)` 右边读还没赋值的局部 planner → UnboundLocalError，import 进来的模块名被顶掉

### 35.4 CLI 接入六轮拉锯（教训密度最高的一段）

1. 全局替换 lumi→far 猜类名：**import 不是字符串对齐游戏，必须指向真实存在的包和类**
2. 连续三轮让 agent 干 planner 的活：工人分工没建立——`agent.plan()`、`agent.config.get()`、`agent.get()` 全是借错方法
3. 类名/参数猜错（`Planner(agent)`）：实例化前先看 `__init__` 签名
4. 打印循环三轮没搬进 if：`continue` 之后的代码是死路，数据要在产出的地方消费
5. IDE 撤销覆盖已验收代码 ×3（import 区两次、/plan 分支一次）：**文件外部修改提示要选 Reload**，验收通过的代码是基线
6. 顺手修掉 V1.3 存量 bug：`switch_model` 只 `return msg` 忘了 success → 调用方按两元组解包，字符串被当序列拆 → `too many values to unpack`

### 35.5 项目更名：Lumi → 元衡 YuanHeng

品牌脉络：Lumi（lumiagent-lumiflow）→ farquest（GitHub 重名弃用）→ **元衡 YuanHeng（dokilim 感衡守界生态子 agent）**。命名逻辑：**元** = 呼应研究方案 H1 元控制器/MoCE（先判难度再执行），**衡** = 在成本-质量前沿上权衡选模型。全链重命名：包目录、`YuanHengAgent` 类名、main.py、测试、文档；历史档案（docs/、main_v2_cli.py）有意保留原名。

### 35.6 真机实测（2026-10-04）

- 服务器 IP 变更（DHCP 重新分配，地址见内网配置勿写明文），models.json 同步更新；模型从 0.5b 换成 qwen2.5:7b
- `/plan 写一个贪吃蛇游戏` → 7b 实时拆解 **10 步完整计划**（平台选择→规则→窗口→蛇初始化→食物→碰撞→移动→增长→结束条件→分数）
- 连接超时 → `计划失败` 警告 + 1 步兜底：三层防御在真机上正确接管

### 35.7 反思环节检验（2026-10-05，d10）

五题反思结果（用户自主作答，AI 引导+检验）：

| 题 | 考点 | 结果 | 备注 |
|----|------|------|------|
| 1 | 三层防御口诀+方法配对 | ✗ 功能层✓ / 命名层✗ | "刮""接崩"有体感，五个方法名未巩固；作业：抄写+默写五方法职责 |
| 2 | fail fast（为何中间层不兜底） | ✗ 未掌握 | 已用真机实例补讲：吞错=藏震源，`计划失败：Connection timed out` 就是 fail fast 在报警 |
| 3 | [{}] 兜底形状（[] vs [{}]） | ✓ 掌握 | 补充分辨：`[]` 不崩而是**静默装死**——无声失败比大声崩更危险 |
| 4 | 变量遮蔽 UnboundLocalError | ✓ 掌握 | 两问全对；点透：作用域登记发生在编译期，右边读永远先于左边写 |
| 5 | 开放教训 | ✓ 通过 | 用户选"import 指向不存在的东西"，迁移到"配置文件引用"，对策"先核对再写"——与先想后问同族 |

**用户自选教训（原话记录）**：import 的指向不存在的变量；配置文件时引用；检查前置的配置并先记录对照再写。

### 35.8 遗留事项

- `/switch` 命令修复后首次可用，待实测
- models.json 含内网 IP，上传 GitHub 前必须脱敏或 .gitignore（隐私规则）
- GitHub 仓库名待从 lumiagent 更新为 yuanheng（cli.py help 里的链接同步改）
- 任务5 的 5.1（触发判断）/5.3（用户确认）/5.4（进度汇报）待做

***

## 36. V2 任务5.1 实战：复杂任务自动触发拆解（2026-10-14）

### 36.1 实战主线

给 Task Planner 装上"自动触发"：不用每次手敲 /plan，Hermes 判定为"复杂"时主动问一句，用户点头才拆。

**双通道设计（定版）**：

| 通道 | 入口 | 流程 |
|:---|:---|:---|
| 手动 | /plan 命令 | 输入任务描述 → planner.plan() |
| 自动 | 普通提问 | Hermes 判复杂度 → "复杂"则问 🔍 …(y/n) → y 才 planner.plan(原问题) |

设计要点：两通道汇到同一个 `planner.plan()`；自动触发必须加 y/n 确认——**拆解建议归 Hermes，执行权归用户**（对应研究方案 H6 守门）。

### 36.2 八轮填肉拉锯（单题轮数新高）

| 轮 | 提交的写法 | 问题 |
|:---|:---|:---|
| 1 | `user_input = input(...)` | 遮蔽原问题 + 漏 plan 调用 |
| 2 | 补了 plan 调用 | 仍遮蔽 → `planner.plan("y")` 拆错任务 |
| 3 | 改用 confirm | 条件行写成 `confirm["complexity"]`（未出生先用）+ 误加冗余 import |
| 4 | `confirm["confirm"]` | 把 confirm 造成字典 → 变量出生线教学 |
| 5 | 条件行修对 | 后两行仍字典式 |
| 6 | `routing_result["confirm"]` | 能跑（字典运行时加键合法）但污染契约 |
| 7 | 补 `.strip().lower()` | ✓，契约污染仍在 |
| 8 | 回弹成 `confirm["confirm"]` | 意图对了（不再塞 routing_result）但连容器都不需要 → NameError |
| 9 | **终版** `confirm = input(...).strip().lower()` | 普通变量直装字符串（对照 /add 分支 `name = input(...)` 同款形状） |

### 36.3 本战新增概念

- **变量出生线**：变量在哪一行赋值，哪一行出生。两族错误：
  - **未出生先用** → `NameError`，明枪当场崩
  - **出生后重赋值** → 遮蔽（shadowing），暗箭不崩但错（第 2 轮：拆解器收到 "y" 还认真拆了）
- **暗箭更危险的因果链**（用户反思原话："输出端检查不到输入端的逻辑错误，导致错误被静默传递"）：错在输入端 → self_check 守输出端 → 看不见 → 静默失败（silent failure），且产物"看起来很专业"（给 "y" 拆出九步计划）→ **输入端没有自检层，唯一防线是写代码那一刻的出生线纪律**
- **接口契约（interface contract）与契约污染（contract pollution）**：routing_result 出生后被路由日志打印、last_routing 存档（/route 翻旧账）、未来 council/思考记录本消费。私塞 confirm 键：按名取值的读者伤不到，遍历/序列化/形状校验会刺伤；最毒是**时有时无**（只有复杂问题才有 confirm 键）→ **契约的价值 = 形状（shape）稳定，能跑只是底线**

### 36.4 真机三管道实测（Ollama qwen2.5:7b）

| 管道 | 输入序列 | 实测结果 |
|:---|:---|:---|
| ① 复杂 + y | 设计一个完整的爬虫系统 → y | ✓ 问确认 → 拆出 9 步，拆的是**原问题**（证明 plan(user_input) 没传错人） |
| ② 复杂 + n | 同问题 → n | ✓ 拒绝后原问题直达模型正常问答，休眠机制正常 |
| ③ 简单直通 | 你好 | ✓ 没问 y/n，直接回答 |

### 36.5 收尾清单

- 脚手架拆除：6 行 TODO 注释换一行"为什么"注释（拆解建议归 Hermes，执行权归用户）
- `__version__` 1.0.0 → 1.2.0（顺手修存量不同步：/plan 上线时登记 1.1.0，文件里还是 1.0.0）
- VERSIONS.json 登记 cli 1.2.0（含三管道实测记录）
- 顺手销账：删掉误加的 `from task_planner_v2_full import ConfirmationStatus`（冗余依赖）

### 36.6 反思环节检验（2026-10-14，用户自主作答）

| 题 | 考点 | 结果 | 备注 |
|----|------|------|------|
| 1 | 变量出生线两族错误 | ✓ | "先使用再定义"答对一半（对准第 8 轮），术语"遮蔽"由 AI 补户口；后果链用户自答 |
| 2 | 接口契约 | ✓ | "下游依赖固定字段结构，私塞字段破坏契约"答中核心；AI 补两刀：按名取值伤不到 / 时有时无最毒 |

### 36.7 遗留事项

- git commit（cli 1.2.0）
- GitHub 仓库名改 yuanheng + cli.py /help 里的链接同步（还是 lumiagent）
- gateway_mcp_server.py 内网 IP 脱敏（隐私红线，上传 GitHub 前必须处理）
- 5.3 用户确认完整版（确认后逐步骤执行）/ 5.4 进度汇报
- 巩固作业（第 35 章遗留）：五方法抄默 + fail fast 复述

***

## 37. V2 任务5.3 实战：用户确认完整版（2026-10-16）

### 37.1 实战主线

拆解结果展示后，把执行权再交还用户一次：二次确认 → 现场选休眠模式 → 引擎层 `execute_steps()` 逐步执行。三条设计决策（用户拍板）：

| 决策点 | 拍板 | 理由 |
|:---|:---|:---|
| 执行放哪层 | 引擎层（core.py） | CLI/未来桌面端都能调：展示归界面，执行归引擎 |
| 休眠策略 | 用户现场选 per_step/unified | 老设备用户自己权衡节奏 |
| 输出形态 | 每步立刻打印 | 进度汇报属 5.4，不抢活 |

### 37.2 引擎层 execute_steps（core.py，三轮填肉）

终版三要素：**卫兵前移**（rest_mode 进门先验身，拼错不必白等步骤跑完）／**per_step** 循环体内每步 `rest(length)`／**unified** 循环外 `sum(r["length"] for r in results)` 求和后休一次。
冒烟验收：`object.__new__` 注入假 process/rest → per_step 休 2 次、unified 休 1 次、无效模式 `ValueError` ✓

**for-else 陷阱**：else 与 for 平级会被解析为 for-else（循环没 break 正常跑完就执行 else），卫兵从"进门验身"变成"正常执行完必炸"——**能编译 ≠ 正确**。

### 37.3 CLI 层八轮拉锯

| 轮 | 提交写法 | 问题 |
|:---|:---|:---|
| 1 | rest_mode 一变量装到底 | TODO6 缺失（没二次确认）+ 输入复用遮蔽 |
| 2 | 加执行确认 | else 块缩进不足 → SyntaxError；execute_steps 落在 if 外 |
| 3 | exec_confirm 命名到位 | 顺序反了：execute_steps 跑在 rest_mode 出生前 → UnboundLocalError |
| 4 | 提示词说人话 | execute_steps 窝进 per_step 分支 → 答 n 静默不跑 |
| 5 | 输入改名 rest_answer | 比较还用旧名 rest_mode → 未出生先用又炸 |
| 6 | 双分支各放一次调用 | 功能对了但重复，违"简洁为美" |
| 7 | 拆 TODO 注释 | 去重没做 |
| 8 | 删重复 | 删错位置：只剩 else 里的调用 → 答 y 静默不跑（方向反转） |
| 终版 | 委托 AI 代改 | per_step/else/unified 各归分支 + execute_steps 统一在外点火，COMPILE OK |

**八轮主旋律一句话：转换归分支，执行归确认。**

### 37.4 本战新增概念

- **归属分析（ownership）**：每行代码都有管辖者。判断法：这行"无论选哪个选项都要执行吗？"→ 是则上提到 if/else 外层
- **同步改名**：变量改名必须出生点 + 全部使用点一次改全，漏一处 = 新的"未出生先用"
- **静默失败的方向性**：调用放错分支不报错、不崩，功能凭空消失——本轮两次方向相反的静默失败（答 n 不跑 / 答 y 不跑），都靠人肉走查才抓到

### 37.5 真机双模式实测（2026-10-16，stdin 驱动 + 后台任务）

| 模式 | 拆出步数 | 休眠次数 | 时长验证 |
|:---|:---|:---|:---|
| per_step | 10 | 10 次（每步后） | 每步按自身 length 分档：14→10s、180→20s、67→20s ✓ |
| unified | 8 | 1 次（跑完后） | 全程无休，总和 650 ≥ 200 → 长回答档 30s ✓ |

实测观察：① 个别步骤返回"错误：请求处理时发生未知问题"——process() 的泛化 `except Exception` 吞了真实异常（疑 unload 后重载超时），违反 fail fast 约定，候选修复：打印异常类型+信息；② 两次 input 提示挤同一行（排版瑕疵）。

### 37.6 反思检验（用户自主作答，AI 引导）

| 题 | 用户答案 | 检验 |
|:---|:---|:---|
| per_step 3 步休几次 | 2 | ✗ 植树间隔思维：rest 在循环体内，第 3 步后也休，实为 3 |
| unified 休几次 | 1 | ✓ |
| 时长谁定 | "回答的内容的长度" | 半对：per_step = 那一步自己的 length；unified = **总和**（3×80=240 直接跳 30s 档） |

### 37.7 收尾清单与遗留

- TODO 6/7/8 拆除；core `__version__` 1.3.1→1.4.0、cli 1.2.0→1.3.0；VERSIONS.json 双登记；roadmap 5.3 ✅
- 遗留：泛化 except 改造（打印异常详情）、git commit（5.3 版本）、GitHub 仓库名+链接同步、gateway 脱敏、5.4 进度汇报
- 用户作业：debug_experience 补两条（IDE 自动导入混入 core.py 头部、for-else 事故）；ch35/36 巩固作业

***

## 38. HINNI D1：最简 Transformer 与参数量手算（2026-10-21 23:00 → 10-22 00:xx，跨零点计一个学习日）

### 38.1 产出

`experiments/baseline/tiny_transformer.py`（126 行，`TINY` / `SPEC` 两套配置）。三个关键点：`count_params` 用 `sum(p.numel() for p in model.parameters())`，权重共享的 head 自动只算一次；`SPEC` 统计在 `with torch.device("meta")` 里跑，不占真实内存；`show_shapes()` 一次打全七行队形。

### 38.2 队形追踪（从中文台阶起步）

起点是"一个数 → 一排数字 → 方块 → 一摞"四级台阶，贯穿一条规则：**总数字个数 = 各维数字相乘**。实测七行（`d_model` 已改为 128）：

| 层 | 队形 |
|:---|:---|
| idx（词 id） | (2, 16) |
| tok_emb | (2, 16, 128) |
| + pos_emb | (2, 16, 128) |
| qkv 投影 | (2, 16, 384) |
| 注意力输出 | (2, 16, 128) |
| MLP 输出 | (2, 16, 128) |
| logits | (2, 16, 256) |

**最后一维 256 = 词表大小（vocab），与 d_model 无关** —— 这是本轮最容易混的一点，已单独出题验证（词表改 1000 → logits (2,16,1000)，答对）。

### 38.3 参数量对账（手算 vs 代码）

| 项 | 算法 | 参数量 |
|:---|:---|:---|
| 词表矩阵 | 32,000 × 768 | 24,576,000 |
| 位置矩阵 | 2,048 × 768 | 1,572,864 |
| 12 个 Block | 12 × 7,077,888 | 84,934,656 |
| Block 内归一化 | 12 × 4 × 768 | 36,864 |
| 最终归一化 | 2 × 768 | 1,536 |
| **合计** | — | **111,121,920 ≈ 111.1M** |

与 `count_params(SPEC)` 输出完全一致，D1 验收标准达成。

### 38.4 手动修改实验（反 Vibe 第三步）

亲手把第 18 行 `"d_model": 64` 改成 `128`，先预测再验证：形状逐层翻倍，但 **qkv 与 out 两块的矩阵行列同时翻倍 = 4 倍**，其余 2 倍 → 小配置参数量 83,584 → **232,704**（2.78 倍，不是翻倍）。实测 232,704，预测命中。

### 38.5 手算踩坑记录

| 用户答案 | 正确值 | 病因 |
|:---|:---|:---|
| 16384 | 2048 | 用错 256（vocab）而非 64（d_model） |
| 875,531,920 | 111,121,920 | 位数错位，整体放大 8 倍 |
| 110,500,656 | 109,510,656 | 千位组 934+576=1,510 进位遗漏 |
| 1,611,261 | 1,611,264 | 末位 864+400=1,264 加错 |

**结论：概念没崩，崩在长数字手算。** 对策三条：先估量级（"8500 万 + 2400 万 ≈ 1.1 亿"）、分两步算（16×64=1024，再 ×2）、最后用代码对账。

### 38.6 反思检验（用户自主作答）

| 题 | 用户原话 | 检验 |
|:---|:---|:---|
| 学会了什么 | "模型内部的运算过程。通过经历表格。将数据经过多步检验。最后计算出最终结果。画出模型的文字回答。就完成了模型的完整流程。" | 方向对：输入 → 多步变换 → 最终分数 → 输出。两处待校正（见下） |
| 卡在哪 | "内部参数的计算，卡在模型参数计算过程，手写数据的错误。" | ✓ 定位准确，不是不懂结构 |
| 下次怎么办 | "计算之后再验算，同时之后再交由模型帮我验算。" | ✓ 顺序正确：先自验、模型只兜底 |

两处待校正：①"表格"应为"队形（张量形状）"；②`logits (2,16,256)` 不是文字，是 256 个候选词各自的分数，从分数到文字还差"挑词"一步（argmax / 采样），本轮未做。

AI 补充：验算不必重算一遍，换条路更有效——量级估算、代码对账、反向代入，三条任选。

**封口题（256 个分数怎么变成文字，缺哪一步）**：用户答"idx 中 token 与 ID 训练出对应联系"——抓到了"存在一张 id↔字 对照表"这一半，但把"定死的映射"和"训练学出来的向量"混成一件事。正解三步：① 在 256 个分数里挑一个（argmax 或按概率采样）→ 拿到 id；② 用词表反查 id → 字；③ 16 个字位逐位重复，拼成一句话。其中 token↔id 是分词器**定死**的规则，训练学出来的是 `tok_emb` 每一行的那 128 个数（这个 id 的"含义向量"），不是"65 号是哪个字"。

### 38.7 遗留

- `query / key / value` 待写入 DEV_VOCABULARY.md
- P-02 广播 → D2；M-09 复习 → D2
- 6 张逾期数学卡（M-01/02/03/05/06/07）待补 1 题
- logits → 文字（挑词/采样）留到 D4 训练前后讲

***

## 39. HINNI D2：广播、多头、因果遮罩与"形状 vs 参数量"分离（2026-10-22）

### 39.1 范围

D2 四块：形状追踪（应用）、广播（`pos_emb` 不随 batch 变）、`n_head` 的含义、`is_causal` 因果遮罩；配三次手动改旋钮实验。

### 39.2 M-05 二次讲解（本轮最重要的教学修正）

第一版用"测量角度 / 加权求和"讲投影，用户直接回"还是不明白"。**判定为讲解失败，不是用户问题**：执行 `fail M-05` 回退（间隔 1 天），改用最小数字例子重讲：

| | 第 1 列 | 第 2 列 | 第 3 列 |
|:---|:---|:---|:---|
| 上 | 1 | 0 | 1 |
| 下 | 0 | 1 | 1 |

输入 `[3, 5]` → 3×1+5×0=3、3×0+5×1=5、3×1+5×1=8 → `[3, 5, 8]`。**只讲一个动作：对应相乘，再加起来。**

随即用 `Linear(4→3)` 实跑对账：权重形状 `(3,4)`，"线性层输出"与"逐行点乘"三组数字完全相同。用户自算 `[2,3]` × 三列 → `[8,3,9]` 全对，`pass M-05`（间隔 3 天，10-25）。

**结论：抽象词解释抽象词 = 无效教学。改用具体数字 + 代码对账。**

### 39.3 四次旋钮实验对照表（本轮核心结论）

| 改的旋钮 | 改的是哪一维 | 打印的形状 | 参数量 |
|:---|:---|:---|:---|
| batch `2→3`（第 94 行） | 第 0 维 | 第一维变 3 | **不变** 83,584 |
| `d_model 64→128` | 第 2 维 | 末维翻倍 | 83,584 → 232,704 |
| `n_layer 2→3` | 层数（非维度） | **完全不变** | 83,584 → 116,608（+33,024） |
| `SPEC.seq_len 2048→3072` | 位置表行数 | 小配置形状不变 | 111,121,920 → 111,908,352（+786,432） |

两条规律：

- **形状** = 这一次进来了多少数据，由 batch 和 seq_len 决定
- **参数量** = 模型本身有多大，由 d_model / n_layer / vocab / ffn 决定
- 例外：`seq_len` 不改形状却改参数量，因为位置表按最大长度预建

一层的参数 = qkv 12,288 + out 4,096 + MLP 16,384 + LN 256 = **33,024**；位置表每多一个位置 = 768。

### 39.4 广播与多头

- `pos_emb` 只存 `(16,64)`，加 `(B,16,64)` 时从右往左对齐、缺位补 1 再复制。规则：**每一维要么相等，要么其中一个是 1**
- 存入 `(3,16,64)` 是浪费：所有句子同一位置共用一张表，且 batch 一变就得重建
- `n_head 4→8`：qkv 总宽仍是 192（3×64，由 d_model 定），只是 `head_dim` 从 16 变 **8**，总参数不变

### 39.5 因果遮罩（is_causal）

手算 4×4 注意力权重：`is_causal=True` 时右上三角全为 0；机制是把不该看的格子 `masked_fill` 成 `-∞`，softmax 后自然变 0。

意义：**训练与生成条件一致**。若允许偷看，训练时等于提前拿到答案、loss 好看但没学会；生成时后面的字根本不存在，靠偷看学到的本事全废。

### 39.6 反思检验（用户自主作答）

| 题 | 用户原话 |
|:---|:---|
| 最清楚的一件事 | "模型基本的运算过程，各个值所带入的结构，模型计算时形成的维度。" |
| 最容易混的 | "模型计算中的维度以及其的结构。" |
| 接下来想弄明白 | "完整的流程，模型从一个打分机到预测下一个词之间的训练转化过程、实际的相关技术以及数学逻辑。" |

诊断：形状/维度已成主锚点（D1 建立），薄弱点集中在"维度之间的**角色**"而非数值。第三条直接指向 D3 主目标。

### 39.7 遗留

- 第 3 条 → D3 主线：`logits → softmax → 交叉熵 → 反向传播`，先只开 softmax 一档
- 6 张逾期数学卡（M-01/02/03/05/06/07）仍挂账（本轮补回 M-05）
- `query / key / value` 待写入 DEV_VOCABULARY.md
- logits → 文字（挑词/采样）仍在 D4 前完成

***

## 40. HINNI D3：softmax 手算与代码对账（2026-10-23）

### 40.1 范围

D3 只开一档：M-11 softmax。验收口径 = 手算 3 个分数的 softmax，与代码输出误差 < 1e-3。

本轮顺手补回 2 张逾期卡：M-03（对数，答对，间隔推到 10-26）、M-11（新建卡即通过）。

### 40.2 讲法：两个工序 + 给 e 值只留除法

不推公式，只给两个动作：

| 工序 | 做什么 | 为什么 |
|:---|:---|:---|
| ① 取指数（exponential） | 分数 → e 的分数次方 | 负数、0 都不怕；高分被放大 |
| ② 归一化（normalize） | 各自 ÷ 总和 | 和变成 1，成占比 |

演示 `[1,2,3]` 时 e 值直接给出（2.718 / 7.389 / 20.085，和 30.192），用户只剩除法要做。**沿用 M-05 的教训：新动作只留一步，其余数字由 AI 喂。**

### 40.3 首次作答的三处错误（`[2,0,0]`）

| 用户写的 | 正确 | 错在哪 |
|:---|:---|:---|
| 0.892（只给一个数） | 三元组 | 把"三个位置各分多少"算成"前两个一共多少" |
| 只算了 2 个数 | 3 个数 | 漏掉第三位；第二位和第三位分数都是 0，概率必须相同 |
| 1 ÷ 9.389 = 0.105 | 0.1065 | 长除法小数位左移，少补一个 0 占位 |

诊断顺序有效：先让他报工序①的三个中间值与总和（`9.389` 全对），一步定位到错在除法与"答案形状"，没有退回去重讲取指数。

**结论：概念错和算术错要分开定位，否则会把算术失误误判成没听懂。**

### 40.4 二次作答与代码对账

用户答 `0.787 / 0.107 / 0.107`，和 `1.001`。

代码对账（`torch.softmax([2,0,0])`）：

```
代码输出: [0.787, 0.107, 0.107]
和: 1.0
最大误差: 0.000493
```

0.000493 < 1e-3 → `pass M-11`（间隔 3 天，下次 10-26，掌握度 1，因首答有错不升到 2）。

### 40.5 顺带确认

`tiny_transformer.py` 第 93 行 batch 现为 `3`（D2 实验遗留），不影响本日结论；D6 跑基线前需改回 `2` 或写进配置文件，避免"同种子两次结果一致"的对照被 batch 差异污染。

### 40.6 反思检验（用户自主作答）

| 题 | 用户原话 | 检验 |
|:---|:---|:---|
| 学会了什么 | "这是这个词的打分情况，最后再核验所有的。是的，打分是否总和为一？来判断这句打分是否正确" | 抓到一半：**输出是多个数 + 用和=1 自检** 说对了；漏了"原始分数 → 概率"之间的两个工序（取指数、归一化） |
| 卡在哪 | "卡住的是在除法中，多位数除法有误差。核心问题，数学计算能力较为薄弱" | ✓ 定位准确，与 40.3 完全一致，没有把算术失误归成"没听懂" |
| 下次怎么改 | "训练过程中强化人工计算，平时做题强化头脑计算，强化运算学习" | 方向对但不可执行；需落成一条能当场用的规矩（见下） |

AI 校验：第 1 条缺的正是本轮的核心机制，已单出一题补问。补问两段作答：先答出工序①"把分数当指数、算 e 的幂"（表述里误把中间量叫成"分数"，已纠正）；再经一次提示（7.389 > 1 不可能是占比）后答出工序②"分别除以总和"。**两个工序齐了**，但需要 AI 递一次台阶才补齐第二段。

第 3 条建议改成"多位数除法一律用乘法回验（商 × 除数 ≈ 被除数），先估量级再动笔"，从 D4 起每题执行。

### 40.7 遗留

- softmax 的"为什么用 e 而不是直接除"只讲了一句，未做检验 → 留到 D4 讲交叉熵时顺带补
- DEV_VOCABULARY.md 待补：softmax、exponential、normalize
- M-11 掌握度 1，10-26 复习时需完整复述两个工序 + 说清"输出是 n 个数"
- 第 1 条补问未答完前不进 D4

---

## 41. HINNI D4：交叉熵与训练 100 步（2026-10-23）

### 41.1 范围

D4 只开两档：M-12 交叉熵（解释"loss 为什么是负的 log"）+ 训练 100 步让 loss 下降。两条都成立才算过。

会话开头补了 1 张逾期卡 M-06 sigmoid。

### 41.2 M-12 的讲法

只讲一个动作：**loss = −ln(正确答案的概率 p)**。不推公式。

- p 靠近 1 → loss 靠近 0；p 靠近 0 → loss 暴涨
- 用 D3 已算过的 0.787 / 0.107 做锚：loss 0.24 vs 2.24，同一个模型差十倍
- 检验题给三组 p（0.9 / 0.5 / 0.01）与现成的 ln 值，用户只做取负号和排序

### 41.3 作答与判定

| 题 | 用户原话 | 判定 |
|:---|:---|:---|
| 三个 loss | "0.105 0.693 4.605" | ✓ |
| 从好到差排序 | "甲乙丙" | ✓ |
| −ln 的惩罚性格 | "正确率越低扣分越重" | 一半：方向对，漏了"越靠近 0 涨得越快"；补两个落差值（0.5→0.1 涨 1.6；0.1→0.01 涨 2.3）后通过 |

登记 M-12（首复 10-24，二次 10-26，掌握度 1）。

### 41.4 先想后问：数据决定 loss 能不能降

问题：拿什么文字当训练数据？为什么乱码不行？

| 用户答 | 判定 |
|:---|:---|
| "用英语" | ✓ 契合 vocab=256 只能装 ASCII 的约束 |
| "乱码难以通过分词找到规律" | ✓ 理由正确 |
| "使用乱码的数据进行训练" | ✗ 方向含糊，字面意思是反的，已澄清 |
| "后续再转译到中文" | ✗ 范围误解：8.4 万参数训 100 步学不会翻译，已纠正 |

最小反例（词表只有 a/b/c）：乱码下最优 loss = −ln(1/3) = 1.099，到顶；`abcabcabc` 下 a 后面永远是 b → loss → 0。

### 41.5 训练循环与 lr 对照实验

新增 [make_batch / train_steps](file:///e:/学习LLM/air-agent/experiments/baseline/tiny_transformer.py#L96-L120) 约 25 行。循环体三行分工：`zero_grad()` 清梯度 → `loss.backward()` 算梯度 → `opt.step()` 按 lr 改参数。

| step | lr = 3e-3 | lr = 3e-4 |
|---:|---:|---:|
| 0 | 42.946 | 42.946 |
| 10 | 9.168 | 37.322 |
| 20 | 6.098 | 36.772 |
| 90 | 1.721 | 10.379 |

三条结论：

1. step 0 完全相同 → 固定种子生效，P-03 的第一条证据
2. 只改 lr → 控制变量，差异 100% 归因于 lr
3. 用户预测"lr 小降得更快" → 实测反了（慢 6 倍），预测与证据首次分流

### 41.6 首次作答的两处错

| # | 用户表现 | 类型 | 纠正 |
|:---:|:---|:---|:---|
| 1 | M-06 复习题把 e^0 算成 0，答 1 | 规则记错（纯算术） | 分母 1+1=2 → 0.5 |
| 2 | 改了 lr 但没保存，就报"下降得更快" | 走查/操作 | 磁盘仍是 3e-3；编辑器 buffer ≠ 磁盘文件（老坑重犯） |
| 3 | 说 `zero_grad()` 清的是 data | 术语 | 清的是 gradient；data 是输入证据不能动 |

### 41.7 反思检验（用户自主作答）

| 题 | 用户原话 | 检验 |
|:---|:---|:---|
| 哪个数证明训练生效 | "露丝的降低 卡住了，在计算方面" | 未给数。应为 **42.946 → 1.721**；对照组 10.379 |
| 卡在哪 | "在计算方面" | 只覆盖 e^0 一处，漏了"没保存就报结果"这处走查问题 |
| 下次怎么改 | "让他更快之前，先做改代码，做单一变量实验" | ✓ 可执行：先跑出证据，再下结论；只改一个旋钮 |

### 41.8 遗留

- 第 105 行 `lr` 需改回 `3e-3`（登记时磁盘仍为 3e-4）→ 已于 10-24 改回并确认
- 第 111 行 batch 写死 `3`（D2 遗留），D6 前须改回 2 或进配置文件
- DEV_VOCABULARY.md 待补：cross-entropy、gradient、learning rate
- 起点 loss 42.9 ≠ ln(256) = 5.545（初始化 logits 偏大）→ 留到 D6 讲初始化时展开

---

## 42. HINNI D5：SSM 递推与 Mamba 骨架（2026-10-23 → 10-24）

### 42.1 范围

D5 两件事：补 M-13 梯度直觉、学 M-15 递推并写成可运行的循环。另在会话中段审计并补写了 innovation-rules §十三（问题建模）、§十四（锚点分支与合并）。

### 42.2 M-13 补测（两轮）

第一轮用 `新参数 = 旧参数 − lr × gradient`，给起点 4.0、gradient +2.5、lr 0.1。用户答"参数往正方向、数值变小"——把**方向**和**数值增减**混为一件事；第三问（gradient −2.5）又搬了上一题答案（3.75/变小）。

退一级：只练符号，规则收到"括号整体先算完，再加减"。三个 10 秒小题（+0.7 / −0.7 / 起点 5.0）答 0.07 / −0.07 / 5.25，前两问对，第三问算术滑手（应为 5.07）。判定通过，登记 10-27，掌握度 1。

### 42.3 M-15 讲解与手算

公式 `S_t = A × S_{t-1} + B × x_t`，给 A=0.5、B=1、x 恒为 1、S₀=0。用户手算 S₃=1.75、S₄=1.875，并正确说出"停在 2"和"每次减半"。一次通过。

### 42.4 代码三轮

| 轮 | 用户代码 | 问题 | 类型 |
|:---:|:---|:---|:---|
| 1 | `S += A * B ** i * x[i]` | 等号右边没有 S，是**累加**不是递推；`B ** i` 把衰减归错了地方；无 print | 概念 |
| 2 | `S = A * S + B * x[i]` + `print(S)` | 递推对了；print 顶格在循环外，只打印最后一行 | 操作（缩进） |
| 3 | print 缩进进循环 | 输出 1.0 / 1.5 / 1.75 / 1.875 / 1.9375，与手算完全一致 | ✓ |

### 42.5 为什么这 6 行是 Mamba 骨架

- 读第 t 个字：Transformer 随长度涨，SSM 恒定（一次乘加）
- 存储：Transformer 存全部 K/V，SSM 只存一个 S
- 真 Mamba 只加两样：A/B 由输入算出（selective），S 变向量并配 scan 并行算法；`S = A×S + B×x` 的形状不变

### 42.6 反思检验（用户自主作答）

| 题 | 用户原话 | 检验 |
|:---|:---|:---|
| 哪一行是递推 | "6" / "只能记录新内容，不能建立与之前内容的联系" | 行号对；去掉 `A*S` 的后果方向对，精确说法是"每步被当前输入覆盖，历史全丢" |
| 卡了几次 | "3 次：没审查就写、没想好就写、写完没测" | 归类偏了：前两次是设计错（累加 vs 递推），属概念；第三次才是操作 |
| 开分支会怎么改 | "改 A、B，预测 1G 内存跑不了 100M 模型" | ✗ 不合格：预测与本循环无可测关系，且没写失败阈值。它是**约束**不是分支 |

分支的合格写法示例：A 从 0.5 改到 0.9 → 预测 S 不再停在 2，而是停在 10（极限 = B/(1−A)）；失败判据：第 50 步 S 未进入 9.9~10.05 即假设不成立。

### 42.7 遗留

- [ ] batch=3 仍写死在 [tiny_transformer.py](file:///e:/学习LLM/air-agent/experiments/baseline/tiny_transformer.py#L111)，D6 前须回 2 或进配置
- [ ] P-01 ~ P-17 全部未打卡，`learn.py status` 显示 0/36，账面落后于真实进度
- [ ] M-04、M-08 两张卡仍未排期
- [ ] 用户自评"下次先审查 AI 代码、先想清楚再写、写完必测"——D6 验收时核对是否落实

***

## 43. HINNI D6：可复现性与三种子基线（2026-10-24）

### 43.1 范围

D6 验收三件事：同种子能否复现、三种子基线是什么范围、结果怎么落地存档。顺手关闭了 D5 遗留的 `tiny_ssm.py` 输出疑问。

### 43.2 可复现性验收

同种子（seed=0）、同配置（batch 2、lr 3e-3、100 步）跑两次，十个 checkpoint 的 loss 逐位一致，通过。

同时归因了另一个变化：step 0 由 42.946 变为 43.115。真因是 [tiny_transformer.py](file:///e:/学习LLM/air-agent/experiments/baseline/tiny_transformer.py#L111) 第 111 行 batch 3 → 2（用户改的，D6 前置条件），**不是** lr —— step 0 的 loss 在 `opt.step()` 之前就算完了，lr 不可能影响它。

### 43.3 三种子基线

| seed | step 0 | step 99 |
|:---:|---:|---:|
| 0 | 43.115 | 1.933 |
| 1 | 41.605 | 1.140 |
| 2 | 40.825 | 1.964 |

结论：基线报**区间** `1.140 – 1.964（mean 1.679, n=3）`，不报单点，也不只报均值。

### 43.4 记录表

新建 `experiments/baseline/results.csv`，列固定 `model, seed, batch, lr, steps, step0_loss, final_loss, run_at`，已填上述三行。以后每次实验追加一行，表头不改。

### 43.5 反思检验（用户自主作答）

| 题 | 用户原话 | 检验 |
|:---|:---|:---|
| 同种子两次一致说明什么 | "说明训练没有起效果，没有任何的改进" | ✗ 两个维度混成一个。同一次训练内 step 0 → step 99（43.115 → 1.933）证明训练有效；两次训练的第 99 步相同，证明可复现。用户用后者否定了前者，且没核对终端里 loss 一路下降的事实 |
| 基线该写什么 | 首答"三者相加取平均"；重讲后答"区间 1.1 至 1.95，再标明 5.2" | 半对。否定单点、指出均值会掩盖极端值、提出标注离群值——三点对。但**区间上界写错**：真实区间是 [1.10, 5.20]，把 5.20 踢出区间等于把最坏情况藏起来。剔除离群值必须有证据（代码 bug / 测量错误），不能因为"它不集中" |
| "动了105行"属哪类错 | "操作错：没看见该改的位置，改错位置，误保存" | ✗ 应为**归因错**。改动本身是对的（111 行 batch 3 → 2 正是前置条件），没改错位置、没误保存；错在回看原因时用记忆代替读文件，且漏掉"lr 不影响 step 0"这个一秒否决项 |

术语纠正：5.20 这类叫**离群值（outlier）**；"集中值"指均值、中位数这类往中间聚的量。用户后半句自改称"异常量"，方向对。

### 43.6 阶段性判定：现在不在创新阶段

处于 [innovation-rules.md](file:///e:/学习LLM/air-agent/rules/innovation-rules.md) §三 利用轨道（复现 + 工程实现）内，四条判据均未满足：

- §六 反锚定第 1 步（问题建模）：0 条
- §十三 A 段四项：RESEARCH_NOTES 只有模板，无内容
- §十四 分支三问：0 条分支
- §四 硬规则：现有"改优化算法"的表述，写不出"原语 X 从 A 改到 B，因为失效条件 C 下 A 会崩"

另有一条更实际的理由：当前任务（8.4 万参数、256 词表、重复英文短句）本质是"背下来"，换任何优化器都会落到 1.9 附近，**这个任务区分不出优化器好坏**，在此做优化器对比拿到的是噪声。

### 43.7 遗留

- [ ] "区间必须覆盖全部数据点"这条尚未答对，10-27 复习时重考
- [ ] 问题建模 A 段四项未写进 RESEARCH_NOTES
- [ ] 尚无带验证集、能拉开方法差距的任务（现有基线区分度不足）
- [ ] P-01 ~ P-17 仍全部未打卡
- [x] `tiny_ssm.py` 已实跑确认 5 行（1.0 / 1.5 / 1.75 / 1.875 / 1.9375），D5 遗留关闭

***

## 44. HINNI 第二周 W1–W3：验证集、可训练 SSM、配置外置（2026-10-24）

### 44.1 为什么必须换语料

第一周的训练文本是同一段英文短句重复 200 遍。问题不在于 loss 降不下去，恰恰在于**它一定降得下去**：模型把原文背下来就行。验证集也来自同一份重复文本，等于开卷考试考原题，测不出"学会"。

换成模板合成语料：`the {动物} {动词} the {动物}.` 与 `the {动物} {动词} {介词} the {动物}.` 两种结构，词每次从 6 / 6 / 4 个候选里重抽。句句不同（背不住），语法固定（学得到）。共 54,281 字符，按字符位置硬切：train 48,852 / val 5,429，两边没有一个字重叠。

### 44.2 第一轮翻车：参数量差了 3.8 倍

第一版 SSM 的 `d_state=16`，参数量只有 22,048，而 Transformer 是 83,584。跑出来 SSM 的 val 是 2.1 左右，Transformer 0.9 左右——看起来 Transformer 完胜。

但这个对比无效。**领先的那 3.8 倍容量，不是架构**。这就是控制变量的意义：两个模型差了两件事（结构 + 容量），无法归因。

把 `d_state` 从 16 提到 256，参数量 83,968，与 83,584 差 0.28%。重跑。

### 44.3 对齐后：差距消失了

| 模型 | 参数量 | val（3 种子） | 区间 | mean |
|:---|---:|:---|:---|:---:|
| tiny_transformer | 83,584 | 0.889 / 1.014 / 0.968 | 0.889 – 1.014 | 0.957 |
| tiny_ssm | 83,968 | 0.948 / 1.017 / 1.020 | 0.948 – 1.020 | 0.995 |

均值差 0.038，而单是种子波动就有 0.13（1.014 − 0.889）。两个区间大面积重叠。

结论只能写：**在本轮任务与规模上，两者的 val loss 不可区分**。不能写"Transformer 更好"，也不能写"SSM 更好"。

同时，Transformer 的 300 步结果与第一轮（未加 train 监控窗口时）逐位相同：0.889 / 1.014 / 0.968。说明这次改动没有破坏可复现性。

### 44.4 两个统计陷阱

1. **拿随机批次的瞬时 loss 去和 val 均值比，是无效比较。** 训练循环里 `loss.item()` 是 batch=2、32 个位置的瞬时值，方差极大；val 是 339 个窗口、约 5,400 个位置的均值。这就是第一轮输出里"val 比 train 还低"的原因——不是模型神奇，是两把尺子长度不同。修法：训练集也切一段固定窗口当刻度尺（本项目用末尾 6,000 字符、374 个窗口）。
2. **区间重叠时不许宣布胜者。** 判断"谁更好"的门槛是**一方区间完全不与另一方重叠**，而不是均值低一点。

### 44.5 配置外置与版本记录（补 P-03）

- 参数全部搬进 `config.json`：改 lr、步数、种子、语料规模都不用动代码
- 每次运行把 `git rev-parse --short HEAD` 写进记录表（本次为 `4ce0cee`），三个月后能追回是哪份代码
- 记录表 `results.csv` 表头由 8 列升级为 12 列：新增 `data`、`val_loss`、`param_count`、`git_hash`；旧的 3 行补空值保留

### 44.6 反思检验（用户自主作答）

| 题 | 用户原话 | 检验 |
|:---|:---|:---|
| 第一轮为什么不能要 | "没有控制好单一变量，导致影响的参数。差异性较大，不能直接作为使用的结论……需要重新计算" | ✓ 方向全对。精确表述补一句：**没被控制住的那个变量是参数量**（83,584 vs 22,048，3.8 倍），所以 Transformer 的领先来自容量，不是架构 |
| 能否说 Transformer 略好 | "均值更低不能作为单一考虑，需要考虑单数据的对比" | 半对。"看单个数"方向对，但真正的判据是**两个区间有没有重叠**：一方的区间完全在另一方之外才能宣布胜者；重叠时只能说"分不出" |
| 曲线还在下降意味着什么 | "训练没有起到一定效果" | ✗ 方向反了。训练明显有效（val 2.4 → 0.88，降了 2.7 倍），问题是**没跑完**。因此"两者不可区分"只在**300 步预算**内成立；跑更久可能出现一方先饱和、另一方反超 |

**同类错误第二次出现**：D6 把"同种子两次一致"读成"训练没效果"，本次把"曲线还在下降"读成"训练没效果"。两次都是把"某个量没变化 / 还在变化"直接翻译成"没效果"。这个模式要盯：判断效果只看**同一个量自己前后比**，不能用别的量来推。

### 44.7 追加：跑到 1500 步，差距重新出现

| 模型 | 步数 | val（3 种子） | 区间 | mean |
|:---|---:|:---|:---|:---:|
| tiny_transformer | 1500 | 0.455 / 0.449 / 0.433 | 0.433 – 0.455 | 0.446 |
| tiny_ssm | 1500 | 0.595 / 0.585 / 0.625 | 0.585 – 0.625 | 0.602 |

两区间不再重叠：Transformer 上界 0.455 < SSM 下界 0.585。300 步时"不可区分"，1500 步时"可区分"——模型没变，变的是**训练预算**。这直接说明 44.6 第三题的判断是对的：预算不足会造出假结论。

平台期判据：SSM 从 step 1050 起在 0.537 – 0.641 之间来回摆，已经走平；Transformer 的 seed 0 也走平（0.437 / 0.450 / 0.464 / 0.455），但 seed 2 仍在缓慢下降（0.480 → 0.456 → 0.448 → 0.433）。所以 `0.433 – 0.455` 是**上界**，继续训练差距只会更大，不会翻转。

一句话结论：在本任务、8.4 万参数、1500 步预算内，Transformer 的 val loss 低于 SSM。这句话不能外推到更大规模或更难任务。

**反思检验（为什么 300 步与 1500 步结论相反）**：用户答"之前训练没有达到模型的稳定度，还处于训练阶段，不能使用作为实验方案" —— ✓ 核心方向正确。两处精确化：

1. "稳定度"的判据叫**收敛（convergence）**：看连续 checkpoint 的 val 变化幅度是否落到噪声范围内，不能凭感觉说"稳定了"。本项目的口径是**平台期（plateau）**——SSM 到 1050 步走平，Transformer 到 1500 步只有 seed 2 还在缓降。
2. 300 步那轮数据不是废数据，它是**预实验（pilot study）**：可以用来决定"值不值得加大预算"，但不能当正式结论。预实验与正式实验的分界线就是**有没有跑到平台期**。

**追问：预实验凭什么决定加不加预算？** 用户答"训练时没有达到稳定水平，loss 等成绩都可能随时变化，没有合适的参考依据"。

判定：前半对、后半错。

- 对的部分：300 步的**绝对水平**确实不能当依据——种子的离散度（0.13）比两模型的差距（0.03）还大。
- 错的部分：不是"没有依据"，而是依据要从**水平**换成**趋势**。同种子意味着同一批数据、同一顺序，两条曲线可以逐 checkpoint 相减，数据噪声在相减时抵消大半，这叫**配对比较（paired comparison）**。
- 实测配对差距（Transformer val − SSM val，负值 = Transformer 更低）：

| step | seed 0 | seed 1 | seed 2 | 结论 |
|:---:|---:|---:|---:|:---|
| 300 | −0.059 | −0.003 | −0.052 | 3/3 同向，但幅度小于噪声 |
| 600 | −0.153 | −0.038 | −0.085 | 3/3 同向且明显扩大 → **此处就该决定加预算** |
| 900 | −0.128 | −0.101 | −0.050 | 同向，中间有波动 |
| 1200 | −0.191 | −0.126 | −0.101 | 继续扩大 |
| 1500 | −0.140 | −0.136 | −0.192 | 稳定在 0.13–0.19 |

判据：**方向一致（3/3 同号）+ 差距随步数扩大** → 加预算；方向反复或差距不扩大 → 加预算也不会翻转。所以 pilot 阶段不是"没依据"，是"不比高低、比斜率"。

**追问 2：为什么更省内存的模型反而更慢？** 用户答"记账时需要用更多的记录本，把中间过程的 token 明细记下来，所以内存会更多"。

判定：解释对了**内存**，没解释**时间**。

- 内存：Transformer 的账本 = 注意力打分矩阵 + KV cache，随长度一起涨（1024 时 64 MB）；SSM 只有固定大小的 state（0.25 MB），账本不涨。
- 时间：账本厚 ≠ 慢。Transformer 用一次大矩阵乘**并行记完**；SSM 是 1024 次**逐笔手写**（Python 串行循环），每次只算 `[2,64]×[64,256]`。129.68 ms 里几乎全花在 2048 次小算子调度上，不是花在算数上。
- 一句话：**内存看"存多少"，时间看"并行度"。**

**追问 3：为什么同一种扫描，16 长度只慢 1.4 倍，1024 长度慢 5.5 倍？** 用户答"提升了模型本身的宽度，流量增大，同流量的宽度增大，从而导致流量的增大"。

判定：抓到了"宽度"和"流量"两个因素，但表述是循环的，还缺两个量：**轮数**和**每轮几份张量**。

- 搬运量 = 轮数 × 每轮份数 × 单份大小
- 单份 `[B,L,d_state]`：L 翻倍 → 数据翻倍（1 MB → 2 MB）
- 轮数 = log2(L)：512 要 9 轮，1024 要 10 轮，多 11%
- 每轮同时活着 4 份（`s`、`coef`、`s_shift`、`c_shift`）
- 512 时四份约 4 MB，1024 时约 8 MB，超出 CPU 的单核 L2 缓存 → 每轮都得回内存取
- 术语：这种"算得少、搬得多"的状态叫**带宽受限（bandwidth-bound）**；每搬 1 字节能换多少次计算，叫**算术强度（arithmetic intensity）**。扫描在 1024 时每轮只做约 150 万次乘加，却要搬 2 MB，算术强度极低，所以算力闲着、内存跑满。

### 44.8 遗留

- [x] 已跑到接近平台期（1500 步），架构差异可判定
- [ ] 任务仍偏简单：模板只有 2 种，候选词共 16 个，理论上最优 loss 有限；需换成更难的结构
- [ ] `train_loss` 列记的是固定窗口值，与第一周 3 行的瞬时口径不同，跨 `data` 字段不可直接比较
- [ ] 只有 val loss 一个指标，没有下游任务或生成样例

***

## 45. V2 任务4 实战：基于描述的打分调度（2026-10-27）

### 45.1 范围

路由锚点从「意图 → 硬编码关键词表」改为「用户问题 × 模型描述」。用户拍板方案 1（修改做对比验证），三个子任务 4.1 描述匹配 / 4.2 本地优先 / 4.3 云端升级一次完成——4.2/4.3 本就埋在 router 旧规则里，真差距只在匹配锚点。

### 45.2 骨架与填肉（AI 出 TODO，用户填三处）

| 方法 | 核心行 | 说明 |
|:---|:---|:---|
| `_to_bigrams` | `re.sub(r"[^\w\u4e00-\u9fff]", "", text.lower())` → `set(cleaned[i:i+2] ...)` | 清洗后取相邻两字集合：中文无空格，两字一对（bigram）是零依赖的"最小词"近似，拒绝引入 jieba |
| `description_score` | `len(问题集合 & 描述集合)` | 交集越大 → 描述越贴合用户实际用词 |
| `match_model` | `描述分 × 3 + 类型策略分` | local+简单 / cloud+中等复杂各 +2；×3 保证描述命中压过类型偏好（差 1 个 bigram = 差 3 分 > 类型分上限 2） |

另两条隐性设计：Python `sort` 是稳定排序（stable sort），同分保持原顺序 → models.json 排前的 coder-local 平局白捡；`route()` Step 3 改传原始问题。

### 45.3 对比验证（假模型库 A/B，结果确定性）

4 个假模型（coder-local / math-cloud / chat-local / arch-cloud）× 6 用例，`old_pick` 复刻旧逻辑：**旧逻辑 4/6 → 新逻辑 6/6**。两处翻盘是几何/代数题（旧关键词表盲区）。闲聊题先败后救：bigram 认不出"陪我聊聊"→"陪伴"的同义转换，用户自己把 chat-local 描述改成"擅长闲聊陪伴、陪我聊天、日常问答"——**模型的擅长描述本身就是路由配置**，改数据不改代码。

### 45.4 缓冲区二次踩坑（科学调试全流程示范）

新逻辑首跑只中 2/6（全选 coder-local），diag 脚本报 `_to_bigrams` 返回 None，但 Read 显示代码已填好。决定性实验：`inspect.getsource` 打印运行时源码 + PowerShell `Select-String` 裸读磁盘交叉验证 → 磁盘 L115/L123 仍是 `pass`。**编辑器显示的是缓冲区（buffer），Python 执行读的是磁盘，不 Ctrl+S 一切白搭**——同一教训第二次踩（首次 D4，41.6 表第 2 条）。

### 45.5 反思检验（用户自主作答）

| 题 | 用户答 | 判定 |
|:---|:---|:---|
| 打分为何能选中合适模型 | "可以进行交集计算，分析用词的贴合度" | ✓ |
| 交集个数预测 | "四个" | ✗ 实际 **2 个**（{陪我, 我聊}）：多算"聊聊"（问题有、描述无——两个聊字被隔开）与"聊天"（描述有、问题无）。bigram 必须整对完全相同，单字重合不算 |

### 45.6 遗留

- [ ] router.py `candidates[0]` 是平局瞎选点：稳定排序救了 coder-local，但"谁排第一"仍是隐式决策；真实 models.json 扩容后需复跑对比
- [x] 临时脚本（diag_task4_tmp / test_task4_compare_tmp）已删（2026-11-05 核销）
- [x] DEV_VOCABULARY.md 增补：bigram、intersection、stable sort（已入 §三 L93-95，2026-11-05 核销）

---

## 46. V2 任务6 收官 + 任务12 记忆管理包四拼图（2026-11-05 → 11-08）

### 46.1 范围

任务6.2 上下文保持（history 整包携带 + [-12:] 防爆闸）收官带出探索1（防幻觉），根因诊断引出任务12 四拼图：A 条数可调 → B 分诊 → C 衰减 → D 滚动摘要。同弧线清掉 t6c /new 挂账 bug。

### 46.2 探索1：/new 后的幻觉与方案 A（system 提示）

三连测暴露：/new 清空 history 后，模型对"个人偏好"类问题做 best guess（真机编出"7"）——**模型没有记忆概念，只做续写**。方案 A = 空历史时在 /api/chat 消息组插一条 system 提示（"没有记忆，如实说不知道，禁止编造"），有历史时不插省 token。2026-11-07 真机对比通过：R3 改答"没有办法直接告诉您"；反向验证 R2 仍答"8"，证明 system 插入没误伤 6.2。core 1.5.0。

### 46.3 任务12 四拼图（core 1.6.0 → 1.7.0）

| 拼图 | 核心行 | 踩坑/要点 |
|:---|:---|:---|
| A 条数可调 | `self.history[-self.max_messages:]` + /history 命令 | 验收抓出 `self.history = self.max_messages`——**列表被换成数字**，第 2 条消息起 TypeError 被 except 吞成"未知问题"，静默失败家族再添一例；用户自修 |
| B 分诊 | `judge_importance`：含信号词记 2 分否则 1 分（零 token 规则版） | 验收抓出 imp 定义在 append **之后**——NameError 错位被吞，静默失败家族第 3 例；共性：**定义永远在使用之前**。扩词表记为后续优化（2026-11-08 清 TODO） |
| C 衰减 | `score = importance × 0.9^轮龄`，< 0.3 出局 | 手算对账：普通话 0.9¹²≈0.283 → 11 轮出局；2 分话约 19 轮出局 |
| D 滚动摘要 | 淘汰轮压进 `self.summary`（不占防爆闸额度），process() 开头插【此前对话摘要】 | 用户拍板 C/D **一体化执行**（trim_history 一条流水线）；真机：7 轮后防爆闸挤出第 1 轮，凭摘要答出"记住的数字 8" |

同一问题两种对答：12-A 阶段"如实不记得"（没摘要），12-D 阶段答出"8"（有摘要）——**记忆包的完整生命周期 = 裁剪不丢信息，只降分辨率**。

### 46.4 t6c /new 挂账 bug（cli 1.4.1）

挂账 4 天的 `agent_summary = ""` 清的是空气——旧变量名，摘要没清会漏进新对话。教训：**改了属性名就要全局搜旧名**，/new 三连测的"R3 遗忘"当时已含此噪声。

### 46.5 遗留

- [ ] 12-B 信号词扩词表（roadmap 记为后续优化）
- [ ] A3 models.json 扩容后补测多模型切换（任务 6.1）
- [x] 任务6 收官清理（core TODO 清除 + cli 垃圾 import，2026-11-08）

---

## 技术概念个人理解

### 1. 什么是 API？

**API（Application Programming Interface）** 就是应用程序编程接口。

**通俗理解**：

- 就像餐厅的菜单，你（客户端）点菜（发送请求），厨房（服务器）做菜（处理），服务员把菜端给你（返回响应）
- Ollama 的 API 地址 `http://192.168.x.x:11434/api/generate` 就是"菜单"
- 我们用 `requests.post()` 就是"点菜"

***

### 2. 什么是 JSON？

**JSON（JavaScript Object Notation）** 是一种数据交换格式。

**通俗理解**：

- 就像一种通用的"语言"，不同程序之间用 JSON 交流
- Python 字典和 JSON 很像，但不完全一样
- `json=payload` 参数会自动把 Python 字典转成 JSON 字符串

**示例**：

```python
# Python 字典
payload = {"model": "deepseek-r1:1.5b", "prompt": "你好"}

# 对应的 JSON 字符串
'{"model": "deepseek-r1:1.5b", "prompt": "你好"}'
```

***

### 3. 什么是 HTTP POST 请求？

**HTTP POST** 是一种向服务器发送数据的方式。

**通俗理解**：

- GET 是"获取"（比如打开网页）
- POST 是"提交"（比如填表单）
- 我们调用 Ollama API 就是 POST 请求，把问题"提交"给模型

***

### 4. 什么是异常（Exception）？

**异常**是程序运行时发生的错误。

**通俗理解**：

- 就像开车时遇到突发情况（爆胎、没油）
- `try/except` 就是"应急预案"
- 如果没有 `except`，程序会直接崩溃（就像车直接抛锚）
- 有了 `except`，程序可以优雅地处理错误（就像换备胎继续开）

***

### 5. 什么是模型量化？

**量化**是把模型参数从高精度压缩到低精度。

**通俗理解**：

- FP16（半精度）= 高清照片，10MB，细节丰富
- INT8（8位量化）= 压缩到2MB，看起来基本一样
- INT4（4位量化）= 压缩到500KB，略有模糊

**为什么需要量化**：

- 老旧设备内存有限（4GB）
- 量化后模型体积更小，内存占用更少
- 配合 AirLLM 逐层计算，可以在 CPU 上运行大模型

***

### 6. 什么是 AirLLM 逐层计算？（⚠️ 未来计划，V1/V1.1 未实现）

**逐层计算**是每次只加载模型的一层，计算完卸载，再加载下一层。

**通俗理解**：

- 传统 LLM：把所有层一次性放进内存（像把整本书摊在桌上）
- AirLLM：每次只看一页，看完合上，再看下一页（像一页一页读书）

**为什么需要逐层计算**：

- 老旧设备靠 CPU 推理，内存有限
- 逐层计算只需要放1层，内存占用大幅降低
- 代价是速度变慢（频繁加载/卸载）

***

### 7. 什么是休息机制？

**休息机制**是任务完成后卸载模型，释放内存。

**通俗理解**：

- 就像人工作一段时间后需要休息
- 老旧设备连续高负载运行会过热、卡顿
- 休息30秒让设备"喘口气"

**V1.1 改进**：

- 原来固定休息30秒
- 现在根据回答长度动态调整（短回答10秒，长回答30秒）

***

## 反Vibe四步法心得

### 什么是反Vibe四步法？

1. **逐行读懂并写中文注释** — 不跳过任何一行代码
2. **亲手修改至少一处** — 比如把休眠时间从30秒改成10秒
3. **脱离电脑写出伪代码** — 在纸上画出流程图
4. **重新实现** — 不看原代码，自己写一遍

***

### 我的实践心得

**第一步：逐行注释**

- 最开始觉得每行都注释很繁琐
- 但注释完后发现，很多"理所当然"的语法其实不理解
- 比如 `self` 到底是什么？为什么每个方法都要加？

**第二步：亲手修改**

- 我改了休眠时间，从30秒改成10秒
- 改完运行，发现真的变快了
- 这种"我改了代码，程序真的变了"的感觉很有成就感

**第三步：写伪代码**

- 在纸上画流程图，发现逻辑其实很简单
- 输入 → 请求模型 → 返回回答 → 休眠 → 循环
- 但写的时候才发现，异常处理那块容易漏

**第四步：重新实现**

- 不看原代码，自己写一遍
- 发现有些细节记不住（比如 `json=payload` 参数）
- 这说明还没真正理解，需要再回去看

***

### 反Vibe vs Vibe Coding

| 维度     | Vibe Coding   | 反Vibe Coding   |
| :----- | :------------ | :------------- |
| **方式** | AI生成代码，直接复制运行 | AI生成代码，逐行理解后再用 |
| **学习** | 不知道代码为什么能跑    | 知道每一行的作用       |
| **修改** | 不敢改，怕改坏       | 敢改，因为理解        |
| **长期** | 离开AI就不会写      | 离开AI也能写        |

**我的选择**：反Vibe。因为我想真正学会编程，不是只会复制粘贴。

***

## 版本历史

| 版本   | 日期         | 学习内容                       |
| :--- | :--------- | :------------------------- |
| V1   | 2026-06-23 | Python基础、HTTP请求、异常处理、CLI交互 |
| V1.1 | 2026-07-11 | 元组解包、动态逻辑、函数参数传递、unload_model()模型卸载、requests.delete()、pass空语句、f-string URL拼接 |
| V1.2 | 2026-08-04 | 列表vs元组、append()、in字符串匹配、and/or、类型注解、if列表真值、enumerate带序号遍历、+=累加拼接、keep_alive=0卸载、requests没有generate方法 |
| V1.3 | 2026-08-04 | JSON文件读写、os.path.exists、with open、rsplit从右分割(最多切1刀防过度)、startswith判断前缀vs==vsin、切片[8:]、类组合、元组返回状态+消息、异常处理配置错误、LBYL vs EAFP |
| V1.3 修复 | 2026-08-04 | R1:switch_model元组直接print→解包成功/失败分别处理+更新URL；R2:静默回退硬编码旧地址→抛ValueError中文提示；R3:模型名大小写敏感→.lower()匹配+统一存小写 |

***

## 下一步学习计划

- [x] 学习 JSON 文件读写（V1.3 多模型配置已完成）
- [x] 学习字符串子串匹配（`in` 运算符，V1.2 内容自检已用）
- [x] 学习 `rsplit` 从右分割（V1.3 `/api/` URL 处理）
- [x] 学习 `startswith` vs `in` vs `==`（V1.3 命令识别）
- [x] 学习 LBYL vs EAFP 异常处理策略（V1.3 配置文件检查）
- [x] 学习 DeepSeek Harness 参考（V1.3 竞品分析）
- [x] 学习 .get(key, default) 安全取值（V1.3 缺失知识点 A）
- [x] 学习 多异常合并捕获 (ValueError, KeyError)（V1.3 缺失知识点 B）
- [x] 学习 V1.3 完整知识点汇总（ModelConfig设计/LBYL+EAFP混合/.get安全取值/多异常合并/类组合/enumerate/strip/bool空字符串）
- [x] 学习 .get() 默认值选择原则（后续操作兼容性，不能用None）
- [x] 学习 异常捕获顺序规则（有继承关系时先具体后宽泛）
- [x] 学习正则表达式 re（Hermes 智能路由需要更复杂的匹配）
- [x] 学习 Python 类的高级用法（继承、多态）
- [x] 学习 DeepSeek Harness 四层架构（参考分享整理 V3 规划）
- [x] 学习技术降级概念（模块化拆分，每个模块可独立 import）
- [x] 学习轻量级 Agent 项目参考（HiClaw/CoPaw/PicoClaw/nullclaw）
- [x] Harness 深度集成策略（2027 参赛方向）
- [x] Harness 生态学习路径（Skill体系/编排/资源管理/日志/多端）
- [x] Harness 生态推广方案（子Agent入驻/比赛背书/社区参与/教育渗透）
- [x] 学习文件模式 'r'/'w'/'a' 真实行为（实验验证：'w' 打开瞬间清空且不可读，learbing_01 灾难实验）
- [x] 学习 with open(...) as f 上下文管理器（自动关闭，防资源泄漏）
- [x] 学习 encoding='utf-8' 与 BOM 事故（PowerShell 偷加隐形字节 → JSONDecodeError）
- [x] 学习列表 append/extend/+ 三方法（append 嵌套陷阱：append([3,4]) → [1,2,[3,4]]）
- [x] 集齐错误家族三种：SyntaxError / NameError / io.UnsupportedOperation
- [x] JSON 读取→修改→写回 完整实战跑通（tests/learn_test/learbing_01）
- [x] 掌握"问题三连"学习法（解决什么问题/不用会怎样/什么时候必须用）
- [x] 学习文件对象 f 的作用（吸管比喻）与 json 四件套（load/dump/loads/dumps，判断标准=数据在哪儿）
- [x] V2 任务B 实战：/add 命令（三步流程+防重复+Bearer清理+三元表达式推断类型+内存同步陷阱）
- [x] V2 任务C 实战：/models 增强（图标 if/else、地址行、← 当前 标记、api_key 安全意识）
- [x] 学习返回值不能丢弃原则（.get() 取值没人接收 = 白取）与 IndentationError（缩进必须对齐）
- [x] 学习管道输入验证法（"/models`nexit" | python agent_core.py，不触发模型调用）
- [x] V2 任务D 实战：LLM 结构化输出三件套（f-string {{ 转义、提示词三招、正则刮取→loads→.get、三层防御，learbing_02）
- [x] 学习 .get 链式兜底默认值（[{}] 兼容后续 [0]，取值链不断裂）
- [ ] 学习 HTTP API 设计（V3 多端适配，为 Web 界面做准备）
- [ ] 学习 Markdown 解析（为 Framework Core 做准备）
- [ ] 学习 Agent 多模态交互（为 V2 任务拓展做准备）

***

## 已知勘误（2026-08-01 苏格拉底式审查发现）

| 位置 | 原错误 | 已修正 | 性质 |
|:---|:---|:---|:---|
| 第44行 | `deepseek-r1:1.5b` 当作现状 | 加注"V1示例；实际已换 qwen2.5:0.5b-q4_K_M" | 技术信息错误 |
| 第349行 | AirLLM 当作"已用技术" | 标题加"⚠️ 未来计划，V1/V1.1 未实现" | 把未实现写成已实现 |
| 第355行 | "放进显存" | 改为"放进内存" | 用词错误 |
| 第360行 | "没有 GPU，显存有限" | 改为"靠 CPU 推理，内存有限" | 用词+概念错误 |

**审查心得**：笔记的第一读者是自己。把没实现的技术写成已实现，暑假开发时会误导自己。宁可现在花5分钟标注，也不要将来踩自己的坑。

***

## 规则更新记录

### 2026-08-25：项目全规范体系建立

**新增文件**：
- `rules/project-rules.md` — 完整项目全规范（整合所有规则，供 agent/模型直接读取）

**更新文件**：
- `rules/coding-standards.md` — 新增顶部引用说明，指向 project-rules.md
- `rules/learning-rules.md` — 新增顶部引用说明，指向 project-rules.md
- `V2_PLAN.md` — 项目定位更新，新增规范引用
- `V2_ROADMAP.md` — 开发规范更新，新增引用说明
- `LEARNING_JOURNAL.md` — 新增规范引用，更新目录和规则记录

**规范体系结构**：
```
rules/
  project-rules.md  ← 完整规范（主文档，agent/模型直接读取）
  coding-standards.md  ← 编码标准（子集）
  learning-rules.md    ← 学习规则（子集）
```

---

### 2026-10-09：新增英语融入规则 + 对话英语级别锁定

**新增文件**：
- `rules/english-rules.md` — 英语融入日常与开发规则（核心原则 / AI 协作规则 / 对话英语引导阶梯 E0-E6 / 环境清单 / 每日节奏 / 三阶段渐进路径 / 检查点 / AI 约束清单）

**更新文件**：
- `rules/learning-rules.md` — §4.3 新增指向 english-rules.md 的交叉引用，更新日期

**对话英语级别记录**（english-rules.md §2.2）：
- 当前级别：**E1（术语植入）**——中文为主，关键术语首次中英并列，之后直接用英文
- 锁定时间：2026-10-09（用户确认）
- 升级条件：连续 3 轮无障碍完成 → AI 提议升级，用户确认后切换
- 回退条件：连续 2 轮卡住或用户要求 → 回退一级

---

### 2026-10-09：E1 开发过程环境激活

**激活范围**（english-rules.md §3 开发过程规范，自本轮起在所有代码工作中执行）：
- **命名（naming）**：代码层标识符一律英文（变量/函数/文件名），禁拼音禁无意义缩写
- **注释（comments）**：关键逻辑配英文注释；教学性讲解仍用中文（E1 术语植入）
- **提交（commits）**：遵循 Conventional Commits（`feat:` / `fix:` / `docs:` / `chore:` 等前缀，英文描述）
- **术语同步**：对话中植入的英文术语当场记入 `DEV_VOCABULARY.md`（新词红线 ≤3/轮）

**首个实战载体**：L19 上下文鉴权（context authorization）原型
`farquest-project/research/2027-qiu-security-audit/deep_bench/_l19_context_auth.py`
- 植入词：**anchor（锚点）**——从用户指令提取的授权参照物；**session-level（会话级）**——锚点只在当前会话内有效
- 应用：文件头注释、锚点提取函数命名（`extract_anchors`）、匹配函数命名（`authorized_by_anchors`）

---

### 2026-10-26：启动协议固化（四入口 + 默认开启）

**起因**：此前每轮要手工粘贴"术语 + 语言模式"提示词；单词制词表越攒越多、复习不完且日常用不上；数学公式讲解不透彻。

**定案**
- **决策权双表**：方向 / 目标 / 预算 → 用户拍板；事实（代码对不对、数字错没错、判据能不能用）→ 证据裁决；实现细节 → AI。判据正确性不由投票决定（反例：H1 的 `char_acc ≥ 0.25` 被 E0 证伪）
- **语言模式**：短语制（2–4 词）+ 日常短句（≤8 词，带翻译）+ 收尾 English recap 与一个填空；词表三层衰减（活跃 3 轮 / 冷却 5 轮 / 归档 10 轮）；难度阶梯 L1 名词 → L2 动词 → L3 完整句 → L4 英文写结论
- **数学模式**：四件套（变量表 / 一个手算数字 / 一个失效对照 / 一行代码）+ 深度 D1 会用（默认）/ D2 能改 / D3 能推

**入口（读任意一个即生效）**

| 文件 | 适用 |
|:---|:---|
| `AGENTS.md` | 通用标准，自包含全文 |
| `.trae/rules/project_rules.md` | Trae 自动加载（强制转读 AGENTS.md） |
| `CLAUDE.md` | Claude Code（强制转读 AGENTS.md） |
| `rules/project-rules.md §十四` | 权威版本（14.0 生效 / 14.1 决策权 / 14.2 语言 / 14.3 数学 / 14.4 备用提示词 / 14.5 每轮清单 / 14.6 三条铁律） |

**冲突消除**
- `rules/english-rules.md`：E0–E6 管"英文输出比例"，L1–L4 管"短语内容难度"，并行不冲突
- `rules/learning-rules.md §9.1`："数学四步"由 §14.3 四件套取代

**关闭方式**：只有用户明说"关闭语言模式 / 关闭数学模式 / 直接给答案"才关；AI 不得自行关闭，也不得反复询问是否开启。

**本轮踩坑**：填空"这套协议 ____-on"答成 `off`，正确是 `default`——错在没看 `-on` 后缀就把"关闭"当答案。

**下一步**：E1（读出改为 `c_t = Linear(x_t)`），判据 `seq_acc ≥ 0.10`。

---

### 2026-11-07：任务6 收官——上下文保持 + /new + 防幻觉（探索1）

**这章学到的三件事**
1. **上下文保持的机制**（6.2）：/api/chat 用 messages 整包——每次请求都把 self.history（user/assistant 成对）带上；历史里存的是自检前的 answer_raw；`self.history = self.history[-12:]` 防爆闸只留最近 6 轮。先追加后裁剪，顺序反了会把本轮也裁掉。
2. **/new 的灵魂是清历史不是清路由**：`agent.history = []`（曾误写不存在的 clear_routing() → AttributeError）。路由规则跨对话保留——这是任务6"热更换"的设计本意。
3. **防幻觉（探索1）**：模型没有"记忆"概念，只做续写；/new 后问"个人偏好"它会 best guess（真机幻觉答"7"）。修法 = 空历史时在 messages 头部插一条 system 提示（"没有记忆，如实说不知道，禁止编造"），有历史时不插省 token。2026-11-07 真机对比：R3 如实答"没有办法直接告诉您"，反向验证有历史时记忆正常——方案 A 成立，无需自检层比对。

**踩坑**：清理垃圾 import 时把 `import json` 一并删了，但 `except json.JSONDecodeError:` 还在——平时不炸，真异常时求值 except 表达式直接 NameError，把真错误吞掉。教训：删 import 前先全文搜一遍引用。

**下一步**：任务12 记忆管理包 A（条数可调，骨架已钉）→ B 分诊 → C 衰减 → D 压缩；任务13 Web 界面（JavaScript）寒假起步。

### 2026-11-29：本地数学可视化工具链（tools/mathviz.py）

**为什么做**：数学讲解一直靠对话里贴公式，图是临时脚本画的，没有统一标题、没有分步讲稿，下次要用还得重写。现在把「画什么 + 分几步讲」固化成模板。

**方法（四件事）**
1. **图与讲稿成对**：每次调用同时产 `<out>.png` 和 `<out>.md`。png 给人看，md 给下一轮复习和模型读——只出图不出讲稿等于没讲完。
2. **标题写结论，不写参数**：`y = x²−4x+3：开口向上，最小值 -1.00` 比 `二次函数` 有用；读者不看正文也能拿到结论。
3. **每个模板都带失效信息**：二次函数必给判别式与交点个数，勾股必给反向开方校验（`c² ≈ a²+b²`），直方图必给均值线。缺了这些，图只是好看。
4. **公式一律 mathtext**：`$y=x^2-4x+3$`，不要直接写 `²`、`₁`、`−`。

**排查记录（三个真实故障）**
1. `matplotlib` 不在默认 venv → 用清华镜像装，`--quiet` 一次成功。
2. `SimHei` 缺 `U+2212`（真减号）→ 对数轴负指数渲染成 `10^{22}` 乱码；改用 `FuncFormatter` 输出 `$10^{-2}$`。
3. `SimHei` 还缺 `U+00B2`（²）、`U+2081/2082`（₁₂）→ 图里出现空框；全部公式改 mathtext，正文数字改用 `x1/x2`。
   **另**：`axes.formatter.use_mathtext=True` 会让刻度减号走 mathtext 字体，反而报 `Font 'default' does not have a glyph`——正确做法是**关掉它**，只靠 `axes.unicode_minus=False`。

**纪律**：图上每个数字必须由输入算出。曾给 n* 图画过一个"示意参考点"，因为 S4 用的是 Fisher 精确检验、根本不适用该公式，已删除——造数据不能进图。

**产物**：`tools/mathviz.py`（4 个模板：quadratic / linear / pythagoras / histogram），示例输出 `docs/figs/quad.png`、`pyth.png`、`lin.png`、`hist.png`。

### 2026-12-06：TLS 接入中继（信封之外再加一层）

**为什么做**：应用层信封能防"中继看明文"，但防不了"连接被冒充 / 中间人改写元数据"。两者分工不同，不能互相替代。

**三个要点**
1. **证书要校验，且没有开关**：客户端 `verify_mode=CERT_REQUIRED` + `check_hostname=True`。只要留一个"跳过校验"的口子，等于没加密——真实事故几乎都从这里进来。
2. **SAN 要同时写 IP 和 DNS**：内网常用 `127.0.0.1` 或裸 IP 连接，只写 DNS 名会在主机名校验这一步直接失败。
3. **握手失败要成对关闭**：中继收两条连接、各做一次 TLS 握手；任一侧失败就把另一侧也关掉，不留半开连接。

**边界**：自签证书适合内网单点，公网 / 多站点必须换企业 CA 签发；证书有效期靠手工续期，尚未接自动轮换。

**产物**：`control/tlsutil.py`、`control/relay.py`（`ssl_context`）、`control/remote_exec.py`（`tls` 参数）；3 个用例 + 全量 287 通过。

**续（同日）**：网页通道接通——`ask_engine` 读 `CONTROL_TLS_CA`，路径不可用就 `EXECUTOR_UNAVAILABLE`，不静默退明文。新增 2 个用例，全量 289 通过。顺带修了个真问题：中继只接到一条连接就停服时，已接的那条没关闭，对端握手线程会抛 `ConnectionResetError`。

**再续（同日）**：证书到期检查——`certificate_status` 读 `notAfter` 算剩余天数，状态自检把"30 天内到期 / 已过期"写进 `limits`。测试过期场景不能靠 `days=-2` 生成（`notAfter` 早于 `notBefore` 会被拒绝），改用 `mock` 把"现在"拨到 20 天后。全量 291 通过。

**收尾（同日）**：`control.cli tls gen|check` 提供续期与检查入口。续期就是重新生成并覆盖，但旧进程还握旧上下文，必须重启中继与被控端才生效。全量 292 通过。

**应用内续期（2026-12-09）**：`GET /api/tls` 看剩余天数，`POST /api/tls/renew` 直接续期。要点两条：写文件前先过 `GuardPipeline` 并落 `tls_renew_audit` 事件（宪法第 7 条）；响应必须带 `restart_required`，否则用户会以为已生效。全量 296 通过。

### 2026-12-10：多 Agent 长程系统的四层（gdymind 视频笔记）

来源：YouTube「几百个 Agent 长时间协作，系统架构是怎么设计的？」（gdymind，35:21，2026-12-09）。以下按四层摘录，括注为视频引用时间点。

1. **Harness（最小循环）**：本质是无状态模型 + while 循环；生产级在环外加采样、上下文压缩、prompt caching、沙箱权限、subagent，并随模型变强清理旧补丁（03:00–05:54）。
2. **Swarm**：token 约普通聊天 15 倍（06:35），只适合可并行、长周期任务；四种组织方式（subagent-as-tool / 任务板 / Planner-Worker-Judge 分层 / 脚本或 RL 编排）；长程手段：worktree 隔离、参考实现当 oracle 防撞车、断点恢复、非轮询等待（08:11–15:36）。
3. **Memory**：上下文不是越长越好；session 内用压缩（保留最近原文 + 异步预写摘要），**追加优于改写**以保住 prompt cache 命中（21:37）；跨 session 用事实索引 + 重启式循环；跨 run 把脚本与评测工具沉淀成工具库（19:24–26:17）。
4. **外循环 + 验证器**：hillclimbing 必须防 reward hacking——隐藏测试集、独立验证器、参考基线、自动化规则、人工/跨模型审查；"验证器决定上限"（30:05–34:41）。

**对我们的判断**：第 4 层就是我们已经做的（测试 + GuardPipeline + 哈希链），但缺"隐藏测试集"和"参考基线"；第 2 层不适用——个人版设备量撑不起 15 倍 token，维持 3 角色流水线；第 3 层两个 backlog：异步预写摘要、工具沉淀（Tool Registry）。

### 2026-12-13：推理模型的思考预算与「参数不是越多越好」

来自本轮 tuner 实测（4 个 CSV 在 `experiments/model/`）。

1. **思考预算（thinking budget）**：deepseek-r1 的 `<think>` 与答案共用 `num_predict`。128 token 时 5/5 任务全空，512 时才 4/5；同质量（4/5）下 `think=true@512` 成本 0.0868，`think=false@64` 只要 0.0060，差 14 倍。
2. **参数优先级**：对 R1 先调思考开关，再调 `num_predict`；对 qwen 没有思考开关，`num_predict` 是第一参数。同一套调参代码，两个模型的「第一参数」不同。
3. **饱和臂**：qwen 的 128 与 256 通过率、成本、延迟几乎一致（0.0150、1.36/1.37 s），说明输出从没真正到 128 token——再往上加预算只是空转，不是「更稳」。
4. **温度在短任务上不敏感**：64/128 × {0.0,0.4} 三组种子，通过率与延迟差在噪声内；要测温度得上开放式生成长任务。
5. **种子的意义**：温度 0 + 二值判定 → 种子方差为 0，5 种子只是重复，不是独立随机；这种时候该报「重复一致性」，不能报置信区间。

6. **设定点不是拍出来的**：`quality_floor = 最佳质量×(1−δ)`、`budget` = 达标臂成本中位数、`latency_target_s` = 达标臂时延 p95，三者都由实测分布推；放宽顺序「质量下限 → 压力上限 → 预算」，一次只动一项并留轨迹。
7. **p95 在小样本里是最大值**：n≤20 时 `⌈0.95n⌉ = n`，于是「最慢的达标臂」压力恒为 1.0，压力判据必然走满放宽。判据本身的统计口径要先过关，否则轨迹只是形式。
8. **策略要能回退对比**：`local_first` 与 `score_first` 用环境变量切换，才谈得上「改前 vs 改后」；默认值写进状态接口（`routing_policy`），否则跑起来看不出走的是哪条策略。
9. **窗口要用运行态、不是元数据**：本地窗口取 `/api/ps` 的 4096，不取 32768——高估窗口会让「超窗升云」永远不触发。

**对我们的判断**：P-010 B 段已落地（`controller.rs` + `control` 子命令），但压力判据要换成真实设备占用（CPU/内存）才有区分力；在此之前，B 段的结论只到「预算/质量两项有效」。另外 `think` 必须当**模型能力位**（不是全局开关），否则 R1 这类模型的默认参数会把预算全烧在思考上——「模型最好工作的参数」是模型相关的。

---

*最后更新：2026-12-13*
