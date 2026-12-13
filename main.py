
import os
import re
import json
import time
import html
import random
import threading

from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from openai import OpenAI


# =====================================================
# 1. GLM 配置
# =====================================================

API_KEY = "27306670cf644f4186a5b6a37beda1c2.1tWT0Ml8vBPZoszb"

BASE_URL = "https://open.bigmodel.cn/api/paas/v4/"

MODEL = "GLM-4-Flash-250414"

if not API_KEY:
    raise RuntimeError(
        "没有读取到 GLM_API_KEY，请先设置环境变量。"
    )

client = OpenAI(
    api_key=API_KEY,
    base_url=BASE_URL,
    timeout=180,
    max_retries=2
)


# =====================================================
# 2. 文件配置
# =====================================================

BASE_DIR = Path(__file__).resolve().parent

KEYWORD_FILE = BASE_DIR / "trvaq_keyword.txt"

IMAGE_FILE = BASE_DIR / "img.txt"

HISTORY_FILE = BASE_DIR / "trvaq_history.json"

ARTICLE_DIR = BASE_DIR / "trvaq_articles"

ARTICLE_DIR.mkdir(exist_ok=True)


# =====================================================
# 3. 生成参数
# =====================================================

THREAD_COUNT = 10

WAIT_MIN = 5
WAIT_MAX = 10

MIN_PARAGRAPHS = 3
MAX_PARAGRAPHS = 5

MIN_CONTENT_LENGTH = 800
MAX_CONTENT_LENGTH = 1500

MIN_H2 = 3
MAX_H2 = 5

# 0 表示处理全部关键词
MAX_ARTICLES = 0


# =====================================================
# 4. 文章栏目
# =====================================================

CATEGORY_LIBRARY = [
    "人工智能基础",
    "AI技术与大模型",
    "AI工具与应用",
    "AI智能体与自动化",
    "AI内容创作",
    "AI行业应用",
    "AI商业化与发展",
]

# =====================================================
# 5. TAG 标签库
# =====================================================

tag_library = [
    "人工智能",
    "AI技术",
    "AI教程",
    "AI应用",
    "AI工具",
    "AI资讯",
    "AI行业动态",
    "AI发展趋势",
    "AI技术创新",
    "人工智能入门",
    "机器学习",
    "深度学习",
    "神经网络",
    "自然语言处理",
    "计算机视觉",
    "大语言模型",
    "AI大模型",
    "国产大模型",
    "开源大模型",
    "多模态AI",
    "生成式AI",
    "AI智能体",
    "AI Agent",
    "智能体开发",
    "AI自动化",
    "AI工作流",
    "AI办公",
    "AI写作",
    "AI绘画",
    "AI图片生成",
    "AI视频生成",
    "AI音乐生成",
    "AI配音",
    "AI数字人",
    "AI语音识别",
    "AI语音合成",
    "AI翻译",
    "AI搜索",
    "AI编程",
    "AI代码生成",
    "AI软件开发",
    "AI数据分析",
    "AI知识库",
    "RAG技术",
    "提示词工程",
    "Prompt技巧",
    "AI模型训练",
    "模型微调",
    "本地部署AI",
    "AI算力",
    "AI芯片",
    "GPU计算",
    "AI服务器",
    "AI云计算",
    "AI安全",
    "AI隐私保护",
    "AI伦理",
    "AI教育",
    "AI医疗",
    "AI金融",
    "AI制造",
    "AI电商",
    "AI营销",
    "AI客服",
    "AI机器人",
    "人形机器人",
    "智能驾驶",
    "AI智能硬件",
    "AI创业",
    "AI商业应用",
    "AI变现",
    "AI生产力",
    "AI效率工具",
    "AI产品评测",
    "AI软件推荐",
    "AI开源项目",
    "AI开发教程",
    "AI实战案例",
    "AI技术研究",
    "国产AI",
    "海外AI",
    "ChatGPT",
    "DeepSeek",
    "Claude",
    "Gemini",
    "通义千问",
    "豆包AI",
    "文心一言",
    "Kimi",
    "智谱AI",
    "OpenAI",
]

# =====================================================
# 6. 其他配置
# =====================================================


STOP_EVENT = threading.Event()

HISTORY_LOCK = threading.Lock()

KEYWORD_LOCK = threading.Lock()

FILE_LOCK = threading.Lock()

RESERVED_TITLES = set()

KEYWORD_QUEUE = []

SUCCESS_COUNT = 0
FAIL_COUNT = 0

COUNT_LOCK = threading.Lock()


# =====================================================
# 7. JSON 解析
# =====================================================

def extract_json(text):

    if not text:
        raise ValueError("模型没有返回内容")

    text = text.strip()

    text = re.sub(
        r"^```(?:json)?\s*",
        "",
        text,
        flags=re.I
    )

    text = re.sub(
        r"\s*```$",
        "",
        text
    )

    try:
        return json.loads(text)

    except Exception:
        pass

    start = text.find("{")
    end = text.rfind("}")

    if start != -1 and end > start:

        return json.loads(
            text[start:end + 1]
        )

    raise ValueError("无法解析模型返回的 JSON")


# =====================================================
# 8. 读取关键词
# =====================================================

def load_keywords():

    if not KEYWORD_FILE.exists():

        raise FileNotFoundError(
            f"没有找到关键词文件：{KEYWORD_FILE}"
        )

    with open(
        KEYWORD_FILE,
        "r",
        encoding="utf-8-sig"
    ) as f:

        keywords = [
            line.strip()
            for line in f
            if line.strip()
        ]

    keywords = list(dict.fromkeys(keywords))

    random.shuffle(keywords)

    if MAX_ARTICLES > 0:

        keywords = keywords[:MAX_ARTICLES]

    print(f"读取关键词数量：{len(keywords)}")

    return keywords


# =====================================================
# 9. 读取历史标题
# =====================================================

def load_history():

    if not HISTORY_FILE.exists():
        return []

    try:

        with open(
            HISTORY_FILE,
            "r",
            encoding="utf-8"
        ) as f:

            data = json.load(f)

        if isinstance(data, list):
            return data

        return []

    except Exception as e:

        print(f"历史记录读取失败：{e}")

        return []


# =====================================================
# 10. 保存历史标题
# =====================================================

def save_history(title):

    with HISTORY_LOCK:

        history = load_history()

        if title not in history:

            history.append(title)

        temp_file = HISTORY_FILE.with_suffix(".tmp")

        with open(
            temp_file,
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                history,
                f,
                ensure_ascii=False,
                indent=2
            )

        os.replace(
            temp_file,
            HISTORY_FILE
        )


# =====================================================
# 11. 标题去重
# =====================================================

def reserve_title(title):

    with HISTORY_LOCK:

        history = load_history()

        if title in history:
            return False

        if title in RESERVED_TITLES:
            return False

        RESERVED_TITLES.add(title)

        return True


# =====================================================
# 12. 获取下一个关键词
# =====================================================

def get_next_keyword():

    with KEYWORD_LOCK:

        if not KEYWORD_QUEUE:
            return None

        return KEYWORD_QUEUE.pop(0)


# =====================================================
# 13. 调用 GLM
# =====================================================

def ask_glm(prompt):

    response = client.chat.completions.create(

        model=MODEL,

        messages=[
            {
                "role": "system",
                "content": (
                    "你是一名专业的中文职场资讯编辑，"
                    "擅长撰写真实、实用、自然的职场文章。"
                    "必须严格按照用户要求输出。"
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],

        temperature=0.85

    )

    result = response.choices[0].message.content

    if not result:
        raise ValueError("GLM 返回内容为空")

    return result.strip()


# =====================================================
# 14. 生成三组标题、关键词和摘要
# =====================================================

def generate_title(keyword):

    prompt = f"""
请围绕以下关键词，生成一篇中文职场资讯文章的 SEO 信息。

核心关键词：{keyword}

请生成 3 组不同的方案。

要求：

1. 标题自然、准确，符合中文搜索用户的搜索习惯。
2. 不要标题党，不要夸张宣传。
3. 每个标题都要围绕核心关键词。
4. 三个标题的切入角度要有所区别。
5. 每组生成一段独立的 SEO 描述。
6. 每组生成 3-6 个 SEO 关键词。
7. 描述要概括文章内容，不要堆砌关键词。
8. 不要虚构新闻事实、数据或人物。
9. 尽量不要用AI两个字,必须要与之相关

只返回 JSON，不要输出其他说明。

格式：

{{
    "candidates": [
        {{
            "title": "标题一",
            "description": "文章摘要一",
            "keywords": ["关键词1", "关键词2", "关键词3"]
        }},
        {{
            "title": "标题二",
            "description": "文章摘要二",
            "keywords": ["关键词1", "关键词2", "关键词3"]
        }},
        {{
            "title": "标题三",
            "description": "文章摘要三",
            "keywords": ["关键词1", "关键词2", "关键词3"]
        }}
    ]
}}
"""

    result = ask_glm(prompt)

    data = extract_json(result)

    candidates = data.get("candidates", [])

    if not candidates:

        raise ValueError("没有生成标题候选方案")

    selected = candidates[0]

    title = str(
        selected.get("title", "")
    ).strip()

    description = str(
        selected.get("description", "")
    ).strip()

    keywords = selected.get("keywords", [])

    if not title:
        raise ValueError("生成的标题为空")

    if not isinstance(keywords, list):
        keywords = []

    keywords = [
        str(x).strip()
        for x in keywords
        if str(x).strip()
    ]

    return {
        "title": title,
        "description": description,
        "keywords": keywords
    }


# =====================================================
# 15. 生成文章正文
# =====================================================

def generate_content(keyword, title):

    prompt = f"""
请以专业职场资讯网站编辑的身份，
围绕下面的主题撰写一篇完整的中文文章。

核心关键词：{keyword}

文章标题：{title}

文章要求：

一、文章内容

1. 正文长度控制在 {MIN_CONTENT_LENGTH}-{MAX_CONTENT_LENGTH} 个中文字符左右。
2. 文章必须围绕标题展开。
3. 提供具体方法、分析、建议或实用知识。
4. 语言自然，符合中文读者的阅读习惯。
5. 不要为了 SEO 生硬重复关键词。
6. 不要写成广告，不要宣传某个网站或产品。
7. 不要虚构具体新闻、调查数据、专家观点或政策文件。
8. 不要写没有依据的具体时间、数字和案例。
9. 避免空洞套话和重复表达。
10. 不要在文章中提及 AI 或写作过程。

二、文章结构

1. 开头使用一段自然的引言。
2. 正文使用 {MIN_H2}-{MAX_H2} 个 H2 小标题。
3. 每个小标题下面写具体内容。
4. 普通正文段落控制在 {MIN_PARAGRAPHS}-{MAX_PARAGRAPHS} 段左右。
5. 结尾写一段总结，给读者提供实际参考。

三、HTML 格式

1. 只返回 HTML 正文片段。
2. 不要返回 DOCTYPE、html、head、body 标签。
3. 小标题使用 <h2>。
4. 普通段落使用 <p>。
5. 不要使用 Markdown 格式。
6. 不要使用代码块。
7. 不要自己添加图片。
8. 不要自己添加网站链接。
9. 不要在正文外面添加说明。

只输出完整 HTML 正文。
"""

    content = ask_glm(prompt)

    content = re.sub(
        r"^```(?:html)?\s*",
        "",
        content,
        flags=re.I
    )

    content = re.sub(
        r"\s*```$",
        "",
        content
    )

    content = content.strip()

    content = re.sub(
        r"<!DOCTYPE[^>]*>",
        "",
        content,
        flags=re.I
    )

    content = re.sub(
        r"</?(?:html|head|body)[^>]*>",
        "",
        content,
        flags=re.I
    )

    return content.strip()


# =====================================================
# 16. 原始 TAG 随机生成逻辑
# =====================================================

def generate_tags():

    count = random.randint(1, 3)

    tags = random.sample(
        tag_library,
        count
    )

    tag_html = '<div class="article-tags">'

    for tag in tags:

        tag_html += (
            "<span>"
            + html.escape(tag)
            + "</span>"
        )

    tag_html += "</div>"

    return tags, tag_html


# =====================================================
# 17. 读取随机图片链接
# =====================================================

def get_random_images(count=2):

    if not IMAGE_FILE.exists():

        print("没有找到 img.txt")

        return []

    try:

        with open(
            IMAGE_FILE,
            "r",
            encoding="utf-8-sig"
        ) as f:

            urls = []

            for line in f:

                url = line.strip()

                if url.startswith(
                    ("http://", "https://")
                ):

                    urls.append(url)

        urls = list(dict.fromkeys(urls))

        if not urls:

            print("img.txt 中没有有效图片链接")

            return []

        random.shuffle(urls)

        return urls[:min(count, len(urls))]

    except Exception as e:

        print(f"读取图片链接失败：{e}")

        return []


# =====================================================
# 18. 随机插入图片
# =====================================================

def insert_image(content, keyword):

    paragraph_matches = list(
        re.finditer(
            r"</p\s*>",
            content,
            flags=re.I
        )
    )

    if not paragraph_matches:

        print("正文没有找到段落标签，不插入图片")

        return content

    # 只考虑第一段和第二段后面
    positions = paragraph_matches[:2]

    # 随机决定插入 1 张还是 2 张
    image_count = random.choice([1, 2])

    image_count = min(
        image_count,
        len(positions)
    )

    selected_positions = random.sample(
        positions,
        image_count
    )

    image_urls = get_random_images(image_count)

    if not image_urls:

        print("没有可用图片，本篇不插入图片")

        return content

    insertions = []

    for match, image_url in zip(
        selected_positions,
        image_urls
    ):

        safe_url = html.escape(
            image_url,
            quote=True
        )

        safe_alt = html.escape(
            keyword,
            quote=True
        )

        image_html = f"""
<figure class="article-image">
    <img
        src="{safe_url}"
        alt="{safe_alt}"
        loading="lazy"
        style="max-width:100%;height:auto;"
    >
</figure>
"""

        insertions.append(
            (match.end(), image_html)
        )

    # 从后往前插入，避免位置发生偏移
    insertions.sort(
        key=lambda x: x[0],
        reverse=True
    )

    for position, image_html in insertions:

        content = (
            content[:position]
            + "\n"
            + image_html
            + content[position:]
        )

    print(
        f"本篇随机插入图片：{len(insertions)} 张"
    )

    return content


# =====================================================
# 19. 随机栏目
# =====================================================

def get_random_category():

    return random.choice(CATEGORY_LIBRARY)


# =====================================================
# 20. 生成六位随机文章 ID
# =====================================================

def generate_slug():

    while True:

        slug = str(
            random.randint(100000, 999999)
        )

        article_path = ARTICLE_DIR / f"{slug}.json"

        if not article_path.exists():

            return slug


# =====================================================
# 21. 保存文章 JSON
# =====================================================

def save_article(article):

    slug = article["slug"]

    file_path = ARTICLE_DIR / f"{slug}.json"

    temp_path = ARTICLE_DIR / f"{slug}.tmp"

    with FILE_LOCK:

        if file_path.exists():

            raise FileExistsError(
                f"文章文件已存在：{file_path}"
            )

        with open(
            temp_path,
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                article,
                f,
                ensure_ascii=False,
                indent=2
            )

        os.replace(
            temp_path,
            file_path
        )

    return file_path


# =====================================================
# 22. 生成单篇文章
# =====================================================

def generate_one(keyword):

    global SUCCESS_COUNT
    global FAIL_COUNT

    title = None
    reserved = False

    try:

        if STOP_EVENT.is_set():
            return

        print("\n" + "=" * 60)

        print(f"开始生成关键词：{keyword}")

        # 第一步：生成标题和 SEO 信息
        seo_data = generate_title(keyword)

        title = seo_data["title"]

        description = seo_data["description"]

        seo_keywords = seo_data["keywords"]

        print(f"文章标题：{title}")

        # 第二步：标题去重
        if not reserve_title(title):

            print(f"标题重复，跳过：{title}")

            with COUNT_LOCK:
                FAIL_COUNT += 1

            return

        reserved = True

        # 第三步：生成正文
        print("正在生成正文...")

        content = generate_content(
            keyword,
            title
        )

        if not content:

            raise ValueError("文章正文为空")

        # 第四步：生成原始随机 TAG
        print("正在生成 TAG 标签...")

        tags, tag_html = generate_tags()

        # TAG 放在正文最前面
        content = (
            tag_html
            + "\n"
            + content
        )

        # 第五步：随机插入图片
        print("正在随机插入图片...")

        content = insert_image(
            content,
            keyword
        )

        # 第六步：随机栏目
        category = get_random_category()

        # 第七步：生成文章 ID
        slug = generate_slug()

        # 第八步：组织文章数据
        article = {

            "title": title,

            "slug": slug,

            "description": description,

            "keywords": seo_keywords,

            "content": content,

            "tags": tags,

            "author": category,

            "source": category,

            "keyword": keyword,

            "status": "pending",

            "created_at": datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            )

        }

        # 第九步：保存文章
        file_path = save_article(article)

        # 第十步：记录标题历史
        save_history(title)

        with COUNT_LOCK:
            SUCCESS_COUNT += 1

        print("\n文章生成成功！")

        print(f"标题：{title}")

        print(f"栏目：{category}")

        print(f"TAG：{tags}")

        print(f"文件：{file_path}")

        print("=" * 60)

    except Exception as e:

        with COUNT_LOCK:
            FAIL_COUNT += 1

        print("\n文章生成失败！")

        print(f"关键词：{keyword}")

        print(f"原因：{e}")

    finally:

        if reserved and title:

            with HISTORY_LOCK:

                RESERVED_TITLES.discard(title)


# =====================================================
# 23. 多线程工作函数
# =====================================================

def worker_loop(worker_id):

    while not STOP_EVENT.is_set():

        keyword = get_next_keyword()

        if keyword is None:
            break

        print(
            f"[线程 {worker_id}] "
            f"领取关键词：{keyword}"
        )

        generate_one(keyword)

        if not STOP_EVENT.is_set():

            wait_time = random.randint(
                WAIT_MIN,
                WAIT_MAX
            )

            print(
                f"[线程 {worker_id}] "
                f"等待 {wait_time} 秒"
            )

            STOP_EVENT.wait(wait_time)


# =====================================================
# 24. 主程序
# =====================================================

def main():

    global KEYWORD_QUEUE

    print("=" * 60)

    print("职场文章自动生成程序")

    print(f"模型：{MODEL}")

    print(f"线程数量：{THREAD_COUNT}")

    print(f"线程等待：{WAIT_MIN}-{WAIT_MAX} 秒")

    print(
        f"正文段落：{MIN_PARAGRAPHS}-"
        f"{MAX_PARAGRAPHS} 段"
    )

    print("TAG：随机抽取 1-3 个")

    print("图片数量：随机 1-2 张")

    print("图片位置：第一段或第二段后面")

    print(f"文章保存目录：{ARTICLE_DIR}")

    print("发布功能：已关闭")

    print("=" * 60)

    keywords = load_keywords()

    if not keywords:

        print("关键词文件为空，程序结束")

        return

    KEYWORD_QUEUE = keywords

    print(f"\n本轮任务数量：{len(KEYWORD_QUEUE)}")

    print("开始多线程生成文章...\n")

    executor = ThreadPoolExecutor(
        max_workers=THREAD_COUNT
    )

    futures = []

    try:

        for worker_id in range(
            1,
            THREAD_COUNT + 1
        ):

            future = executor.submit(
                worker_loop,
                worker_id
            )

            futures.append(future)

        for future in as_completed(futures):

            try:

                future.result()

            except Exception as e:

                print(f"线程运行异常：{e}")

    except KeyboardInterrupt:

        print("\n收到停止命令，正在停止任务...")

        STOP_EVENT.set()

        executor.shutdown(
            wait=True,
            cancel_futures=True
        )

    else:

        executor.shutdown(
            wait=True
        )

    print("\n" + "=" * 60)

    print("本轮文章生成任务结束")

    print(f"成功数量：{SUCCESS_COUNT}")

    print(f"失败数量：{FAIL_COUNT}")

    print(f"文章保存位置：{ARTICLE_DIR}")

    print("=" * 60)


# =====================================================
# 25. 程序入口
# =====================================================

if __name__ == "__main__":

    try:

        main()

    except KeyboardInterrupt:

        STOP_EVENT.set()

        print("\n程序已停止")

    except Exception as e:

        print(f"\n程序运行错误：{e}")
