# 文件名：daily_news_summarizer.py
"""
========================================================================
【项目名称】：AI 驱动的每日结构化新闻摘要生成系统
【开发者】：彭修文 (Sun Yat-Sen University / Geophysics Major)
【联系方式】：2663546035@qq.com
【核心目标】：实现新闻的智能聚合、AI摘要提炼，并输出为移动端友好的长图格式。
【核心技术栈】：Ollama (本地AI模型), feedparser (内容聚合), WeasyPrint/PyMuPDF (长图渲染)。
========================================================================
"""

import requests
from datetime import datetime
import os
import sys 
import platform
import random 
import feedparser 
from openai import OpenAI
from PIL import Image, ImageDraw, ImageFont 
import io 
import urllib3
import fitz # PyMuPDF: 用于 PDF 到 PNG 长图的转换
from urllib.parse import urlparse
import html.parser # 用于清理 RSS 内容中的 HTML 标签

# 检查 WeasyPrint 渲染引擎依赖
try:
    from weasyprint import HTML, CSS
    WEASYPRINT_AVAILABLE = True
except ImportError:
    print("❌ 警告：WeasyPrint 未安装或依赖缺失。请执行 'pip install WeasyPrint'。")
    WEASYPRINT_AVAILABLE = False
    
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ==========================================
# 📦 模块一：全局配置中心 (CONFIG)
# ------------------------------------------
class Config:
    """系统级配置参数，集中管理 AI、数据源和渲染路径。"""
    
    # --- AI 服务配置 (本地 Ollama 兼容) ---
    API_KEY = "ollama" 
    BASE_URL = "http://localhost:11434/v1" 
    TEXT_MODEL = "qwen:0.5b" # 选用高效且资源占用低的模型

    # --- 数据源配置 (自定义著名公众号文章的 RSS 替代源) ---
    RSS_FEEDS = [
        "http://www.people.com.cn/rss/finance.xml", # 财经
        "http://www.people.com.cn/rss/edu.xml",     # 教育
        "http://www.people.com.cn/rss/env.xml"      # 环保/环境
    ]

    # --- 渲染配置：字体与输出路径 ---
    WEASYPRINT_FONT_PATH = r'C:\WINDOWS\Fonts\simhei.ttf' 
    
    FONT_PRIORITY_LIST = [
        "simhei.ttf", "msyh.ttc", "simsun.tc", 
        "/System/Library/Fonts/STHeiti Light.tc", 
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
    ]
    
    FONT_PATH = "" 
    OUTPUT_DIR = "news_output"

# ==========================================
# 🔧 模块二：HTML 清理工具 (UTILITIES)
# ------------------------------------------
class HTMLStripper(html.parser.HTMLParser):
    """
    基于标准库的 HTML 清理器。
    职责：从 RSS 摘要中剥离所有 HTML 标签，如图片 (<img>)、链接 (<a>) 等，
          确保内容流入 AI 模块和渲染模块前是纯净文本，解决图片爬取问题。
    """
    def __init__(self):
        super().__init__()
        self.reset()
        self.strict = False
        self.convert_charrefs= True
        self.text = io.StringIO()
    def handle_data(self, data):
        self.text.write(data)
    def handle_starttag(self, tag, attrs):
        # 忽略所有标签，只保留文本
        pass
    def handle_endtag(self, tag):
        # 如果是段落或换行结束，增加一个空格，防止文本粘连
        if tag in ('p', 'br', 'div'):
            self.text.write(' ')
    def get_data(self):
        return self.text.getvalue().strip()

def strip_html(html_content):
    """调用 HTMLStripper 对原始内容进行清理，返回纯文本。"""
    if not html_content: return ""
    try:
        stripper = HTMLStripper()
        stripper.feed(html_content)
        # 清除多余空白符，保证文本整洁
        return ' '.join(stripper.get_data().split())
    except Exception:
        return html_content # 清理失败，返回原始内容

# ==========================================
# 🧠 模块三：AI 摘要与内容处理 (AIClient)
# ------------------------------------------

class AIClient:
    """封装 Ollama 接口，负责新闻摘要的生成和质量控制。"""
    def __init__(self):
        self.client = None
        self.has_ai = False
        # ... (Ollama 连接初始化逻辑) ...
        if Config.API_KEY and Config.BASE_URL:
            try:
                self.client = OpenAI(api_key=Config.API_KEY, base_url=Config.BASE_URL, timeout=5)
                self.client.models.list() 
                self.has_ai = True
                print("✅ AI 客户端初始化成功 (Ollama 兼容模式)。")
            except Exception:
                self.has_ai = False
                
        if not self.has_ai:
            print("🚨 警告：Ollama AI 未启用或连接失败。将使用本地规则进行摘要。")

    def _summarize_by_local_content(self, article, max_length, is_fallback=False):
        """
        【健壮性回退】本地内容处理：
        职责：当 AI 调用失败或内容极短时，提供基于原文的摘要。
        策略：对极短（<80字）的原文内容提供固定的占位提示，避免出现不完整的数字片段。
        """
        content = article.get('content', article['title']).strip()
        
        # 极短内容健壮性处理
        if is_fallback and len(content) < 80:
             content_preview = content[:30] + '...' if len(content) > 30 else content
             return f"【内容缺失/过短】该新闻原文信息量不足，无法生成完整摘要。简要信息：{content_preview} （建议点击原文查看。）"

        # 原始内容截断回退逻辑
        if len(content) > max_length:
            summary = content[:max_length]
            last_punc = max(summary.rfind('。'), summary.rfind('！'), summary.rfind('？'), summary.rfind('...'))
            if last_punc > max_length // 2:
                 final_summary = summary[:last_punc+1]
            else:
                 final_summary = summary
                 
            final_summary = final_summary.strip()
        else:
            final_summary = content.strip()
            
        return final_summary + "。" if final_summary and not final_summary.endswith(('。', '！', '？')) else final_summary

    def summarize(self, article, is_headline=False):
        """主摘要生成函数：调用 AI 模型，包含严格的提示词控制和质量检查。"""
        max_len = 300 if is_headline else 200 
        content_to_summarize = article.get('content') or article.get('title') 
        
        if self.has_ai:
            try:
                print(f"🤖 正在调用 AI (本地 Ollama) 提炼/润色：{article['title'][:15]}...")
                
                SYSTEM_PROMPT = (
                    "你是一位高效、专业的中文新闻编辑，你的唯一任务是输出简洁、有深度、且**内容完整、立意高远**的摘要。禁止输出任何引导词、解释或寒暄。**输出必须是一个完整的句段。**"
                )
                
                # 提示词要求 AI 对短内容进行适度、专业的润色和扩展，以达到内容丰满的目的
                prompt = f"""
                你是新闻编辑，你的任务是为长图新闻生成简洁、有深度、且**内容完整、立意高远**的摘要。
                请严格遵循以下规则：
                1. **内容核心：** 你的总结内容必须**基于提供的新闻内容（参考）**进行提炼和润色。
                2. **丰满原则：** 如果原文内容过短，你可以在**不引入任何外部事实**的前提下，对原文提及的**核心主题、背景、或专业意义**进行**适度的、专业的、中立的**润色和扩展，以达到**内容丰满**、排版美观的目的。
                3. **长度控制：** 总结内容长度保持在 {max_len} 个汉字以内。
                4. **输出限制：** **最终输出中只包含总结/提炼后的内容，绝不能包含任何解释或引导句。**
                
                新闻标题：{article['title']}
                新闻内容（参考）：{content_to_summarize[:1200]}
                """
                
                response = self.client.chat.completions.create(
                    model=Config.TEXT_MODEL, 
                    # ... (模型调用参数) ...
                )
                
                summary_text = response.choices[0].message.content.strip()
                
                # AI 输出质量检查 (排除 AI 寒暄或回复引导语)
                bad_start_words = ["你好", "您好", "摘要如下", "根据您提供", "我可以为", "作为一位", "当然", "好的", "基于以上"]
                is_bad_content = any(summary_text.startswith(word) for word in bad_start_words)
                
                if is_bad_content or len(summary_text) < max_len * 0.6: 
                    print(f"⚠️ AI 摘要输出不合格或长度不足，启用原始内容回退机制。")
                    return self._summarize_by_local_content(article, max_len, is_fallback=True)

                final_summary = summary_text[:max_len]
                return final_summary.rstrip('，。！？') + '...' if len(summary_text) > max_len else final_summary
                
            except Exception as e:
                print(f"⚠️ AI 摘要调用失败 (Ollama 错误: {str(e)[:50]}...)，使用原始内容回退。")
                self.has_ai = False 
                return self._summarize_by_local_content(article, max_len, is_fallback=True)
                
        return self._summarize_by_local_content(article, max_len)

# ==========================================
# 🌍 模块四：数据抓取与预处理 (NewsSource)
# ------------------------------------------
class NewsSource:
    """负责从配置的 RSS 源抓取、清理、并结构化新闻数据。"""
    def __init__(self):
        self.seen_titles = set()
        
    def _get_domain_from_url(self, url):
        """从 URL 中提取域名，作为精确的新闻来源名。"""
        try:
            domain = urlparse(url).netloc
            if domain.startswith('www.'):
                domain = domain[4:]
            return domain
        except Exception:
            return "RSS源"

    def _fetch_data_from_rss(self):
        """执行 RSS 聚合抓取，并应用 HTML 清理。"""
        print(f"🌍 正在尝试聚合 {len(Config.RSS_FEEDS)} 个 RSS 新闻源...")
        all_entries = []
        if not Config.RSS_FEEDS: raise RuntimeError("致命错误：Config.RSS_FEEDS 列表为空。")

        for url in Config.RSS_FEEDS:
            try:
                feed = feedparser.parse(url, request_headers={'user-agent': 'OllamaNewsBot'})
                if feed.bozo and feed.status != 200: continue
                
                source_name = feed.feed.get('title', '').strip()
                # 如果 RSS 标题模糊 (如“频道”)，使用域名代替
                if not source_name or len(source_name) < 4 or source_name.endswith(('频道', '新闻')):
                    source_name = self._get_domain_from_url(url)
                
                for entry in feed.entries:
                    title = entry.get('title', '').strip()
                    # 核心清理：获取原始内容并剥离所有 HTML/图片标签
                    raw_content = entry.get('summary', entry.get('description', '')).strip() or title
                    content = strip_html(raw_content) 

                    if title and content and len(title) > 10:
                        all_entries.append({
                            'title': title,
                            'content': content, # 确保传入的是纯文本
                            'source': source_name,
                            'importance': random.randint(5, 10) 
                        })

            except Exception as e:
                print(f"⚠️ 警告：读取 RSS 源 {url} 发生错误：{e.__class__.__name__}。跳过此源。")
                continue
        
        return all_entries

    def get_news(self):
        """获取新闻列表并进行去重和初步分类。"""
        api_results = self._fetch_data_from_rss() 
        # ... (去重和分类逻辑) ...
        articles = []
        for result in api_results:
            title = result.get('title', '').strip()
            content = result.get('content', '').strip() or title
            source_name = result.get('source', 'RSS源')
            
            if title and 18 < len(title) < 80 and content:
                final_importance = max(1, min(10, result.get('importance', 5)))
                
                articles.append({
                    'title': title,
                    'content': content, 
                    'source': source_name,
                    'category': self._classify_news(title),
                    'importance': final_importance
                })
                self.seen_titles.add(title)

        unique_articles = []
        seen_titles_final = set()
        for article in articles:
            title = article['title'].strip()
            if title not in seen_titles_final:
                seen_titles_final.add(title)
                unique_articles.append(article)
        
        print(f"📊 成功从 RSS 聚合了 {len(unique_articles)} 条新闻。")
        return unique_articles

    def _classify_news(self, title):
        """根据关键词对新闻进行分类。"""
        title_lower = title.lower()
        if any(word in title_lower for word in ['政策', '外交', '政府', '时政', '能源局', '教育部']): return '时政新闻'
        elif any(word in title_lower for word in ['经济', '金融', '股市', '银行', '投资', '财经', '市场', '公积金']): return '财经新闻'
        elif any(word in title_lower for word in ['科技', 'ai', '人工智能', '芯片', '卫星', '量子', '超导']): return '科技新闻'
        else: return '综合新闻'
    
# ==========================================
# 📊 模块五：新闻筛选与聚合 (NewsProcessor)
# ------------------------------------------
class NewsProcessor:
    """负责根据重要性、相似度和类别，智能选择最终的头条和要闻（不超过3条）。"""
    def __init__(self, ai_client): self.ai_client = ai_client
    
    def _calculate_similarity(self, title1, title2):
        """计算标题相似度，用于去重和确保新闻多样性。"""
        def _get_word_set(title):
            title = "".join(c for c in title if '\u4e00' <= c <= '\u9fa5')
            stopwords = {'的', '了', '是', '在', '我', '和', '等', '将', '或', '称', '已'}
            return set(word for word in title if len(word) > 1 and word not in stopwords)
        set1 = _get_word_set(title1); set2 = _get_word_set(title2)
        if not set1 or not set2: return 0.0
        intersection = len(set1.intersection(set2)); union = len(set1.union(set2))
        return intersection / union if union else 0.0

    def select_news(self, articles):
        """执行智能筛选逻辑，选出头条和要闻，并调用 AI 生成摘要。"""
        if len(articles) < 1: raise RuntimeError("智能筛选器：爬取的新闻列表为空，无法生成摘要。")
        
        # 1. 排序：按重要性降序排列
        articles.sort(key=lambda x: x.get('importance', 5), reverse=True)
        
        # 2. 选取头条和要闻
        headline = articles[0]
        other_news = []
        selected_titles = {headline['title']}
        selected_categories = {headline.get('category', '')}
        SIMILARITY_THRESHOLD = 0.3 
        
        for article in articles[1:]:
            title = article['title']; category = article.get('category', ''); is_redundant = False
            
            # 相似度去重检查
            for selected_title in selected_titles:
                if self._calculate_similarity(title, selected_title) > SIMILARITY_THRESHOLD: is_redundant = True; break
            if is_redundant: continue
            
            # 类别多样性或数量检查 (保证至少包含2条其他新闻，尽量覆盖不同类别)
            if category not in selected_categories or len(other_news) < 2:
                other_news.append(article); selected_categories.add(category); selected_titles.add(title)
            
            # 数量限制：不超过3条其他新闻
            if len(other_news) >= 3: break
        
        # 3. 生成摘要
        headline['summary'] = self.ai_client.summarize(headline, is_headline=True)
        for news in other_news: news['summary'] = self.ai_client.summarize(news)
        
        print(f"✅ 选定头条: {headline['title'][:40]}...")
        return {'headline': headline, 'other_news': other_news[:3]}

# ==========================================
# 🎨 模块六：渲染布局与输出 (LayoutDesigner & Render)
# ------------------------------------------
class LayoutDesigner:
    """负责生成用于 WeasyPrint 的 HTML 和 CSS，定义长图的视觉布局。"""
    def __init__(self, width=800): 
        self.width = width; self.date_str = datetime.now().strftime("%Y年%m月%d日"); self.ACCENT_COLOR = "#E63946"; self.HEADER_COLOR = "#222222"; self.SUMMARY_COLOR = "#333333"; self.OTHER_TITLE = "#222222"; self.OTHER_SUMMARY = "#555555"; self.SECTION_DIVIDER = "#DDDDDD"; self.DOT_COLOR = "#AAAAAA" 
    
    def _generate_css(self):
        """生成排版 CSS 样式，包括字体引用和布局规则。"""
        # ... (CSS 定义逻辑) ...
        css = f"""@page {{ size: {self.width}px auto; margin: 0; padding: 0; }} @font-face {{ font-family: "SimHei"; src: url("{Config.WEASYPRINT_FONT_PATH}") format("truetype"); }} body {{ width: {self.width}px; margin: 0; padding: 0; font-family: "SimHei", "Microsoft YaHei", sans-serif; background-color: #FFFFFF; line-height: 1.6; }} .container {{ width: 90%; margin: 0 auto; padding: 40px 0; }} .header {{ display: flex; justify-content: space-between; align-items: center; padding-bottom: 20px; border-bottom: 4px solid {self.SECTION_DIVIDER}; margin-bottom: 30px; }} .main-title {{ font-size: 32px; font-weight: bold; color: {self.HEADER_COLOR}; }} .date {{ font-size: 18px; color: {self.DOT_COLOR}; }} .headline-section {{ margin-bottom: 50px; }} .headline-title {{ font-size: 38px; font-weight: bold; color: {self.HEADER_COLOR}; line-height: 1.4; margin-bottom: 15px; text-align: center; }} .headline-summary {{ font-size: 22px; color: {self.SUMMARY_COLOR}; text-indent: 2em; line-height: 1.7; margin-bottom: 25px; }} .source-tag {{ font-size: 14px; color: {self.DOT_COLOR}; text-align: right; display: block; margin-top: -10px; margin-bottom: 5px; }} .section-separator {{ font-size: 16px; color: {self.DOT_COLOR}; text-align: center; margin: 40px 0 20px 0; border-top: 1px dashed {self.SECTION_DIVIDER}; padding-top: 20px; }} .news-item {{ margin-bottom: 40px; padding-bottom: 20px; border-bottom: 1px solid {self.SECTION_DIVIDER}; }} .news-title {{ font-size: 24px; font-weight: bold; color: {self.OTHER_TITLE}; margin-bottom: 5px; padding-left: 25px; position: relative; }} .news-title::before {{ content: '•'; color: {self.ACCENT_COLOR}; font-size: 30px; position: absolute; left: 0; top: -5px; }} .news-summary {{ font-size: 18px; color: {self.OTHER_SUMMARY}; line-height: 1.6; padding-left: 25px; margin-top: 10px; }} .cover-image {{ width: 100%; max-height: 250px; object-fit: cover; border: 4px solid {self.ACCENT_COLOR}; margin-bottom: 40px; }} .footer {{ text-align: center; font-size: 14px; color: {self.DOT_COLOR}; margin-top: 50px; padding-top: 10px; border-top: 1px solid {self.SECTION_DIVIDER}; }}"""
        return css
        
    def _generate_header_html(self): return f"""<div class="header"><div class="main-title">每日 AI 精选新闻速览</div><div class="date">{self.date_str}</div></div>"""
    
    def _generate_headline_html(self, headline, image_path):
        """生成头条的 HTML 结构，包括图片（通过 PIL 生成）。"""
        # ... (图片 Base64 嵌入逻辑) ...
        try:
            with open(image_path, "rb") as image_file:
                import base64
                encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
                image_src = f"data:image/jpeg;base64,{encoded_string}"
        except:
            image_src = "data:image/svg+xml;charset=UTF-8,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%22800%22%20height%3D%22250%22%20viewBox%3D%220%200%20800%20250%22%3E%3Crect%20width%3D%22800%22%20height%3D%22250%22%20fill%3D%22%23f5f5f5%22%2F%3E%3Ctext%20x%3D%2250%25%22%20y%3D%2250%25%22%20dominant-baseline%3D%22middle%22%20text-anchor%3D%22middle%22%20font-family%3D%22SimHei%22%20font-size%3D%2230%22%20fill%3D%22%23666%22%3EAI%E5%B0%81%E9%9D%A2%E5%9B%BE%E5%A4%B1%E8%B4%A5%3C%2Ftext%3E%3C%2Fsvg%3E"
        return f"""<div class="headline-section"><img class="cover-image" src="{image_src}" alt="封面图片"><div class="section-separator">--- 今日头条 ---</div><div class="headline-title">{headline['title']}</div><span class="source-tag">来源：{headline['source']}</span><p class="headline-summary">{headline['summary']}</p></div>"""
        
    def _generate_other_news_html(self, news_list):
        """生成其他焦点要闻的 HTML 结构。"""
        html = '<div class="section-separator">--- 焦点要闻 ---</div>'
        for news in news_list:
            html += f"""<div class="news-item"><div class="news-title">{news['title']}</div><span class="source-tag" style="padding-left: 25px;">来源：{news['source']}</span><p class="news-summary">{news['summary']}</p></div>"""
        return html
        
    def _generate_footer_html(self): 
        """生成包含开发者信息的页脚。"""
        return f"""<div class="footer">Powered by Ollama AI & RSS Aggregation | 彭修文项目演示版</div>"""
        
    def create_digest(self, news_data, temp_image_path):
        """整合所有 HTML 结构和 CSS，生成最终的 HTML 文件内容。"""
        css = self._generate_css(); header_html = self._generate_header_html(); headline_html = self._generate_headline_html(news_data['headline'], temp_image_path); other_news_html = self._generate_other_news_html(news_data['other_news']); footer_html = self._generate_footer_html()
        return f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><title>每日 AI 精选新闻速览</title><style>{css}</style></head><body><div class="container">{header_html}{headline_html}{other_news_html}{footer_html}</div></body></html>"""

def _render_html_to_pdf(html_content, output_pdf_path):
    """渲染子过程 1/2：使用 WeasyPrint 将 HTML 转换为 PDF。"""
    if not WEASYPRINT_AVAILABLE: return False
    try:
        print(f"🎨 正在使用 WeasyPrint 渲染 PDF: {output_pdf_path}")
        HTML(string=html_content).write_pdf(output_pdf_path); print(f"✅ WeasyPrint 渲染 PDF 成功: {output_pdf_path}"); return True
    except Exception as e:
        print(f"❌ WeasyPrint 渲染异常 (请检查 Gtk3/依赖是否完整): {e}"); return False

def _convert_pdf_to_png_pymupdf(pdf_path, output_png_path, zoom_x=3.0, zoom_y=3.0):
    """渲染子过程 2/2：使用 PyMuPDF 将 PDF 转换为高分辨率长图 PNG。"""
    try:
        if 'fitz' not in sys.modules: return False
        print(f"🎨 正在使用 PyMuPDF 转换 {pdf_path} 到 PNG (纯 Python)...")
        # ... (PDF/PNG 转换和多页拼接逻辑) ...
        doc = fitz.open(pdf_path); matrix = fitz.Matrix(zoom_x, zoom_y); pil_images = []
        for page_num in range(doc.page_count):
            page = doc.load_page(page_num); pix = page.get_pixmap(matrix=matrix, alpha=False);
            pil_images.append(Image.open(io.BytesIO(pix.tobytes("ppm"))))
        doc.close()
        if not pil_images: return False
        if len(pil_images) > 1:
            widths, heights = zip(*(i.size for i in pil_images)); total_height = sum(heights); max_width = max(widths)
            long_image = Image.new('RGB', (max_width, total_height)); y_offset = 0
            for img in pil_images:
                long_image.paste(img, ((max_width - img.width) // 2, y_offset)); y_offset += img.height
        else: long_image = pil_images[0]
        long_image.save(output_png_path, "PNG"); print(f"✅ PDF 成功转换为长图 PNG: {output_png_path}"); return True
    except Exception as e:
        print(f"❌ PDF 转换为 PNG 失败 (PyMuPDF 错误): {e}"); return False

# ==========================================
# 🚀 模块七：主程序入口 (MAIN)
# ------------------------------------------
def find_font():
    """查找系统中的中文字体，确保 WeasyPrint 渲染中文不乱码。"""
    for font_path in Config.FONT_PRIORITY_LIST:
        if os.path.exists(font_path): Config.FONT_PATH = font_path; return
        if platform.system() == "Windows":
            win_font_path = os.path.join(os.path.expandvars('%WINDIR%'), "Fonts", font_path)
            if os.path.exists(win_font_path): Config.FONT_PATH = win_font_path; return

def main():
    """主程序流程控制：控制新闻生成、手动干预和最终渲染的顺序。"""
    try:
        find_font()
        
        print("="*60)
        print("📰 AI 驱动的每日新闻摘要生成系统")
        print("="*60)
        
        if not WEASYPRINT_AVAILABLE:
            print("🚨🚨🚨 致命错误：WeasyPrint 未安装。请先执行 'pip install WeasyPrint'。程序终止。")
            sys.exit(1)
            
        print("✅ 纯 Python 渲染模式 (PyMuPDF) 已准备。")
        
        try: requests.get(Config.BASE_URL.replace("/v1", ""), timeout=2, verify=False); print("✅ Ollama 服务连接成功。")
        except requests.exceptions.RequestException: print("💥💥💥 警告：Ollama 服务未运行！💥💥💥 (将使用本地内容回退机制)")
            
        ai_client = AIClient()
        crawler = NewsSource() 
        articles = crawler.get_news()
        
        if len(articles) < 1: raise RuntimeError("新闻聚合失败，无法获取足够的新闻文章。")
            
        processor = NewsProcessor(ai_client)
        news_data = processor.select_news(articles)
        
        print("\n🧐 [待处理新闻列表]")
        print(f"1. [头条] {news_data['headline']['title']}")
        for i, n in enumerate(news_data['other_news']): print(f"{i+2}. {n['title']}")
            
        # 允许手动修正头条（满足项目要求）
        choice = input("\n⌨️  是否确认使用上述新闻？(y/n，选n可手动修正): ").lower().strip()
        
        if choice.startswith('n'): 
            print("\n📝 进入手动模式修正头条...")
            new_title = input("请输入新的头条标题: ")
            if new_title:
                news_data['headline']['title'] = new_title
                news_data['headline']['content'] = new_title 
                news_data['headline']['summary'] = ai_client.summarize(news_data['headline'], is_headline=True)

        print("\n5️⃣ 正在生成封面图...")
        output_dir = Config.OUTPUT_DIR
        os.makedirs(output_dir, exist_ok=True)
        
        # 使用 PIL 生成临时封面图 (AI 配图的简化实现)
        image_gen = Image.new('RGB', (800, 250), "#f5f5f5") 
        d = ImageDraw.Draw(image_gen) 
        
        try: headline_font_for_cover = ImageFont.truetype(Config.FONT_PATH, 24)
        except: headline_font_for_cover = ImageFont.load_default()
             
        d.text((50, 100), news_data['headline']['title'][:20], fill=(0,0,0), font=headline_font_for_cover) 
        
        temp_image_path = os.path.join(output_dir, "temp_cover.jpg")
        image_gen.save(temp_image_path)
        
        designer = LayoutDesigner(width=800)
        html_content = designer.create_digest(news_data, temp_image_path)
        
        timestamp = datetime.now().strftime("%Y%m%d")
        
        # 1. 保存 HTML 文件 
        html_path = f"{output_dir}/news_digest_{timestamp}_final.html"
        with open(html_path, 'w', encoding='utf-8') as f: f.write(html_content)
        print(f"\n📂 HTML 代码已保存至: {html_path}")

        # 2. HTML -> PDF (使用 WeasyPrint)
        pdf_path = f"{output_dir}/news_digest_{timestamp}_final.pdf"
        pdf_render_success = _render_html_to_pdf(html_content, pdf_path)

        long_image_path = f"{output_dir}/news_digest_{timestamp}_final.png"
        image_render_success = False

        # 3. PDF -> PNG (使用 PyMuPDF)
        if pdf_render_success:
            image_render_success = _convert_pdf_to_png_pymupdf(pdf_path, long_image_path)
            if image_render_success:
                 try: os.remove(pdf_path) # 删除 PDF 文件
                 except Exception: print(f"⚠️ 警告：无法删除 PDF 文件 {pdf_path} (权限或其他问题)。")
        else:
             print("❌ PDF 渲染失败，无法进行 PNG 转换。")
        
        # 4. 文件清理优化
        try:
             os.remove(temp_image_path)
        except PermissionError:
             print(f"⚠️ 警告：无法删除临时封面图 {temp_image_path}，可能被系统占用。请手动删除。")
        except Exception:
             print(f"⚠️ 警告：清理临时封面图 {temp_image_path} 时发生未知错误。")
        
        print("\n" + "="*60)
        print("🎉 生成完成！")
        print(f"💻 HTML 源文件 (代码): {html_path}")
        if image_render_success:
            print(f"📷 渲染结果 (图片): {long_image_path}")
        elif pdf_render_success:
            print(f"📄 PDF 结果文件 (未转长图): {pdf_path}")
        else:
            print("❌ 自动渲染完全失败。请检查 WeasyPrint/PyMuPDF 安装和字体配置。")
        print("="*60)

    except RuntimeError as e:
        print("\n" + "="*60)
        print("❌ 程序终止：致命错误！")
        print(f"错误信息：{e}")
        print("\n👉 请检查您的网络连接，或 Config.RSS_FEEDS 列表中的链接是否仍然有效。")
        print("="*60)
        sys.exit(1) 


if __name__ == "__main__":
    main()
