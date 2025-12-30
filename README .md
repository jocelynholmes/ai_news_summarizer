# 📰 AI 驱动的每日结构化新闻摘要生成系统

**【项目简介】**

本项目是一个基于 Python 和本地大型语言模型（LLM，通过 Ollama）构建的自动化新闻摘要系统。它能够从预设的 RSS 订阅源中聚合新闻内容，利用 AI 技术对内容进行深度提炼、润色和摘要，最终将每日精选新闻以**移动端友好的长图（PNG）**形式输出，实现从数据抓取到成品发布的端到端自动化。

---

## 🚀 核心功能与技术亮点

* **本地 AI 驱动摘要：** 利用 **Ollama** 集成本地 LLM（如 Qwen:0.5b）进行高效摘要生成，实现数据隐私和高速处理。
* **内容健壮性优化：** 创新性地引入 **HTML Stripper** 在 RSS 抓取阶段强制清理图片和 HTML 标签，确保纯文本内容流入 AI 模型。
* **智能回退机制：** 当 AI 服务连接失败或原文内容过短时，启动本地内容截断或**固定占位符**回退，保证输出格式的完整性。
* **结构化渲染：** 使用 **WeasyPrint** (HTML -> PDF) 和 **PyMuPDF** (PDF -> PNG) 技术栈，将结构化 HTML 内容转换为高质量、多页拼接的**长图**，适用于社交媒体分享。
* **智能筛选与去重：** 采用基于标题词频相似度（Jaccard 相似度）的去重算法，确保每日精选新闻的多样性。

## ⚙️ 技术栈

| 模块 | 技术 / 库 | 职责 |
| :--- | :--- | :--- |
| **AI 接口** | `Ollama` / `OpenAI` Python Client | 负责连接本地 LLM，提炼摘要和润色。 |
| **数据聚合** | `feedparser`, `requests` | 抓取、解析 RSS 订阅源。 |
| **内容预处理** | `html.parser` | 强制清除 RSS 内容中的 HTML 标签。 |
| **渲染引擎** | `WeasyPrint` (依赖 Gtk3) | 将 HTML/CSS 页面结构渲染为 PDF。 |
| **图片转换** | `PyMuPDF` (`fitz`), `PIL` | 将多页 PDF 拼接并转换为最终的 PNG 长图。 |

## 🛠️ 安装与部署

### 1. 环境准备

1.  **安装 Python 依赖：**
    ```bash
    pip install requests feedparser openai Pillow PyMuPDF
    # WeasyPrint 需要额外的系统依赖 (Gtk3), 推荐在 Linux/macOS 上部署，
    # Windows 用户可能需要额外安装 GTK+ 运行时环境。
    pip install WeasyPrint 
    ```

2.  **设置本地 LLM 服务：**
    * 安装并启动 [Ollama](https://ollama.com/) 服务。
    * 拉取并运行配置中指定的模型（例如 `qwen:0.5b`）：
        ```bash
        ollama pull qwen:0.5b
        ```
    * 确保 Ollama 运行在 `http://localhost:11434`。

### 2. 配置修改

打开 `daily_news_summarizer.py` 文件，修改 `Config` 类中的以下配置：

1.  **`Config.RSS_FEEDS`：** 替换为您希望聚合的 RSS 源列表。
2.  **`Config.TEXT_MODEL`：** 如果您使用了不同的 Ollama 模型，请更改此名称。
3.  **字体路径：** 如果您遇到中文乱码，请手动设置 `Config.WEASYPRINT_FONT_PATH` 为您系统中的中文字体路径。

## 💡 使用方法

```bash
python daily_news_summarizer.py