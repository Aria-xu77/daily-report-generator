# 半自动日报生成器

一个基于 Python 的文章总结工具，支持云端（DeepSeek API）和本地（Ollama）两种模式。

## 一、功能介绍
- 弹窗交互：选择目的（快速了解/提取干货等）→ 选择 Prompt → 选择清洗模式 → 选择文章。
- 智能清洗：支持标准清洗（保留格式）与深度清洗（去除 Markdown 符号，适合公众号）。
- 自动管理：记忆上次选择的目的；处理完文章自动重命名（标记“第X次处理”）；自动生成带时间戳的 Markdown 结果。
- 双模式：云端版（DeepSeek API，有费用预估）与本地版（Ollama，免费无费用预估）。
- 隐私保护：本地文章（input）与结果（output）不上传，API Key 独立存放。

## 二、首次使用准备（必看）
1. 基础环境：需安装 Python 3（建议 3.8+），安装时勾选 `Add Python to PATH`。
2. 安装第三方依赖（重要）：Python 自带 `os`/`re`/`tkinter` 等，但以下包需手动安装，请在命令行执行：
   `pip install requests python-dotenv`
   （注：`tkinter` 一般随 Python 自带，若报错缺失，Windows 需重装 Python 勾选 tcl/tk，Mac 需 `brew install python-tk`）
3. 本地版额外准备（仅用云端版可跳过）：安装 Ollama，拉取模型：
   `ollama pull deepseek-r1:7b`
   确保 Ollama 服务运行（默认 http://localhost:11434）。
4. 项目文件夹结构：请手动建立如下结构：
   项目目录/
   ├── cloud_version.py      # 云端版代码
   ├── local_version.py      # 本地版代码
   ├── .env                  # 放真实 Key
   ├── .env.example          # 示例文件）
   ├── prompts/              # Prompt 模板文件夹
   │   ├── 一句话总结.txt
   │   ├── 核心要点.txt
   │   └── ...（按你需求建）
   ├── input/                # 放待处理文章
   └── output/               # 生成结果
5. 配置文件：
   - `.env` 文件内容（仅云端版需要）：
     DP_API_KEY=你的真实deepseek_key
   - `.env.example` 文件内容（上传用）：
     DP_API_KEY=your_api_key_here

## 三、使用说明
### 云端版（推荐）
1. 确保 `.env` 已填真实 Key，`input/` 放入 `.txt` 文章，`prompts/` 放入模板。
2. 运行：`python cloud_version.py`
3. 弹窗操作顺序：选目的 → 选 Prompt → 选清洗模式 → 选文章 → 预估费用 → 生成。
4. 结果在 `output/`，原文在 `input/` 被重命名。

### 本地版（Ollama）
1. 确保 Ollama 运行且模型已拉取，`input/` 与 `prompts/` 同上。
2. 运行：`python local_version.py`
3. 操作与云端版一致，无费用预估（本地不花钱），直接生成。

## 四、上传 GitHub 说明（作者参考）
- 上传：`cloud_version.py`、`local_version.py`、`README.md`、`.env.example`、`prompts/`。
- 不上传：`.env`、`input/`、`output/`、`.last_purpose.txt`（自动生成）。
- 建议 GitHub 建仓库后，按上述结构上传，用户下载后只需 `pip install` + 建文件夹即可用。

## 五、常见问题
- 弹窗乱码/英文：代码已设 `utf-8` 与中文，若系统缺字体可忽略，功能正常。
- 请求失败：云端版检查 Key 与网络；本地版检查 Ollama 是否启动。
- 缩进错误：代码复制时请用电脑浏览器直接复制，避免微信截断，确保缩进完整。
