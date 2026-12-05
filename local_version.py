# -*- coding: utf-8 -*-
# 日报生成器 - 本地版（Ollama deepseek-r1:7b）

import os
import re
import requests
import subprocess
import tkinter as tk
from tkinter import messagebox, Listbox, MULTIPLE, SINGLE
from datetime import datetime


# ================= 路径配置（相对路径） =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_DIR = os.path.join(BASE_DIR, "input")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
PROMPT_DIR = os.path.join(BASE_DIR, "prompts")

# ================= 模型配置 =================
MODEL = "deepseek-r1:7b"
OLLAMA_URL = "http://localhost:11434/api/generate"

# ================= 保护参数 =================
MAX_TOTAL_CALLS = 10

# ================= 目的与 prompt 映射 =================
purposes = {
    "快速了解": "适合长文速读，只要核心信息",
    "提取干货": "适合方法/教程类文章，拿里面的步骤和工具",
    "深度分析": "适合技术/观点类文章，理解价值和局限",
    "行动转化": "适合实用类文章，看完知道怎么落地",
    "观点碰撞": "适合争议性内容，看不同角度的评价"
}

purpose_prompts = {
    "快速了解": ["一句话总结.txt", "核心要点.txt", "关键词提取.txt"],
    "提取干货": ["方法步骤.txt", "工具资源.txt", "数据结论.txt"],
    "深度分析": ["先进性分析.txt", "局限性分析.txt", "技术原理.txt"],
    "行动转化": ["我能怎么用.txt", "下一步行动.txt", "风险评估.txt"],
    "观点碰撞": ["正反辩论.txt", "同类对比.txt"]
}

os.makedirs(OUTPUT_DIR, exist_ok=True)


# ================= 编码自动检测读取 =================
def read_text_file(filepath):
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            with open(filepath, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, LookupError):
            continue
    with open(filepath, "r", encoding="latin-1") as f:
        return f.read()


# ================= 清洗 =================
def clean_article(text, deep=False):
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'&[a-zA-Z]+;', ' ', text)
    text = re.sub(r'&#\d+;', ' ', text)

    if deep:
        text = re.sub(r'^#{1,6}\s*', '', text, flags=re.MULTILINE)
        text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
        text = re.sub(r'\*(.+?)\*', r'\1', text)
        text = re.sub(r'`(.+?)`', r'\1', text)
        text = re.sub(r'^>\s?', '', text, flags=re.MULTILINE)
        text = re.sub(r'^[-*+]\s+', '', text, flags=re.MULTILINE)

    text = re.sub(r'!\[.*?\]\(.*?\)', '', text)
    text = re.sub(r'\[图片\]', '', text)
    text = re.sub(r'\[image\]', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)
    text = re.sub(r'^[-*_]{3,}\s*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = '\n'.join(line.strip() for line in text.splitlines())

    return text.strip()


# ================= 费用预估 =================
def estimate_cost(text):
    est_tokens = int(len(text) * 0.7)
    return est_tokens


# ================= 弹窗选择 =================
def popup_select(title, options, multiple=False, preview_map=None):
    result = []

    def on_ok():
        indices = listbox.curselection()
        if multiple:
            result.extend([options[i] for i in indices])
        else:
            if indices:
                result.append(options[indices[0]])
        win.destroy()

    win = tk.Tk()
    win.title(title)
    win.geometry("520x420")
    tk.Label(win, text=title, font=("Arial", 12)).pack(pady=10)

    listbox = Listbox(win, selectmode=MULTIPLE if multiple else SINGLE,
                      font=("Arial", 10), height=12)
    listbox.pack(fill="both", expand=True, padx=20, pady=5)

    for opt in options:
        label = opt
        if preview_map and opt in preview_map:
            label = f"{opt}\n       预览：{preview_map[opt]}"
        listbox.insert("end", label)

    tk.Button(win, text="确定", command=on_ok, width=10).pack(pady=10)
    win.mainloop()
    return result


# ================= 记忆上次选的目的 =================
def load_last_purpose():
    mem_file = os.path.join(BASE_DIR, ".last_purpose.txt")
    if os.path.exists(mem_file):
        try:
            with open(mem_file, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            pass
    return None

def save_last_purpose(purpose_name):
    try:
        mem_file = os.path.join(BASE_DIR, ".last_purpose.txt")
        with open(mem_file, "w", encoding="utf-8") as f:
            f.write(purpose_name)
    except Exception:
        pass


# ================= 主流程 =================
def main():
    purpose_options = [f"{k} — {v}" for k, v in purposes.items()]

    last = load_last_purpose()
    if last:
        for i, opt in enumerate(purpose_options):
            if opt.startswith(last):
                purpose_options[i] = f"{opt}  ◀ 上次选过"

    selected_purposes = popup_select(
        "选目的：你想对文章干什么？（单选）",
        purpose_options, multiple=False
    )

    if not selected_purposes:
        print("没选目的，退出。")
        return

    purpose_full = selected_purposes[0]
    purpose_name = purpose_full.split(" — ")[0].replace("  ◀ 上次选过", "")
    save_last_purpose(purpose_name)

    available = purpose_prompts.get(purpose_name, [])
    if not available:
        print("没有找到对应的 prompt 文件。")
        return

    preview_map = {}
    for pf in available:
        pf_path = os.path.join(PROMPT_DIR, pf)
        if os.path.exists(pf_path):
            content = read_text_file(pf_path)
            preview_map[pf] = content[:60].replace('\n', ' ')
        else:
            preview_map[pf] = "【文件不存在】"

    selected_prompts = popup_select(
        f"选 Prompt（单选）\n目的：{purpose_name}",
        available, multiple=False, preview_map=preview_map
    )

    if not selected_prompts:
        print("没选 prompt，退出。")
        return
    chosen_prompt = selected_prompts[0]

    def choose_clean():
        win = tk.Tk()
        win.withdraw()
        ans = messagebox.askyesno(
            "清洗模式",
            "选择清洗强度：\n\n"
            "「是」= 深度清洗（去 Markdown 符号，适合公众号复制的文章）\n"
            "「否」= 标准清洗（只去 HTML/空行/图片占位，保留格式）\n\n"
            "推荐：公众号文章选「是」，自己写的文章选「否」"
        )
        win.destroy()
        return ans

    deep_clean = choose_clean()

    all_txts = [f for f in os.listdir(INPUT_DIR)
                if f.endswith(".txt") and os.path.isfile(os.path.join(INPUT_DIR, f))]

    if not all_txts:
        print("input 里没有 txt 文件。")
        return

    selected_articles = popup_select(
        "选文章（可多选）", all_txts, multiple=True
    )

    if not selected_articles:
        print("没选文章，退出。")
        return

    total_tokens = 0
    for txt_file in selected_articles:
        filepath = os.path.join(INPUT_DIR, txt_file)
        raw = read_text_file(filepath)
        cleaned = clean_article(raw, deep=deep_clean)
        total_tokens += estimate_cost(cleaned)

    est = (f"共 {len(selected_articles)} 篇 × 1 个 prompt = {len(selected_articles)} 次请求\n"
           f"预计输入 token 约 {total_tokens} 个\n\n"
           f"本地模型不花钱，但 token 量大时响应会慢。\n\n继续？")

    win = tk.Tk()
    win.withdraw()
    proceed = messagebox.askyesno("费用预估（本地版）", est)
    win.destroy()
    if not proceed:
        print("用户取消。")
        return

    prompt_path = os.path.join(PROMPT_DIR, chosen_prompt)
    if not os.path.exists(prompt_path):
        print(f"prompt 文件不存在：{prompt_path}")
        return
    prompt_template = read_text_file(prompt_path)

    call_count = 0
    pending_renames = []

    for txt_file in selected_articles:
        if call_count >= MAX_TOTAL_CALLS:
            win = tk.Tk()
            win.withdraw()
            messagebox.showwarning(
                "熔断触发",
                f"已达到单次最大请求次数（{MAX_TOTAL_CALLS}）。\n"
                f"还有 {len(selected_articles) - call_count} 篇未处理。\n"
                f"请重新运行脚本继续。"
            )
            win.destroy()
            break

        base_name = os.path.splitext(txt_file)[0]
        pattern = re.compile(r"^(.+?)_第(\d+)次处理$")
        m = pattern.match(base_name)
        if m:
            original_name = m.group(1)
            this_index = int(m.group(2)) + 1
        else:
            original_name = base_name
            this_index = 1

        filepath = os.path.join(INPUT_DIR, txt_file)
        raw = read_text_file(filepath)
        cleaned = clean_article(raw, deep=deep_clean)

        print(f"处理：{txt_file}（第{this_index}次）...")

        prompt = prompt_template + "\n\n---\n\n" + cleaned

        try:
            response = requests.post(
                OLLAMA_URL,
                json={"model": MODEL, "prompt": prompt, "stream": False},
                timeout=300
            )
            response.raise_for_status()
            result = response.json()["response"]
        except Exception as e:
            result = f"[本地模型请求失败] {e}"
            print(f"  请求失败：{e}")

        now = datetime.now()
        output_name = f"日报_{now.strftime('%Y-%m-%d_%H-%M')}_{original_name}.md"
        output_path = os.path.join(OUTPUT_DIR, output_name)

        with open(output_path, "w", encoding="utf-8-sig") as f:
            f.write(f"# 处理时间：{now.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"# 原文：{txt_file}（第{this_index}次处理）\n")
            f.write(f"# 目的：{purpose_name}\n")
            f.write(f"# 使用 prompt：{chosen_prompt}\n\n")
            f.write(f"## {chosen_prompt}\n\n")
            f.write(result)

        call_count += 1
        pending_renames.append((filepath, original_name, this_index))
        print(f"  → {output_name}")

    for filepath, original_name, this_index in pending_renames:
        new_name = f"{original_name}_第{this_index}次处理.txt"
        new_path = os.path.join(INPUT_DIR, new_name)
        try:
            os.rename(filepath, new_path)
            print(f"  → input 改名为 {new_name}")
        except OSError as e:
            print(f"  改名失败：{e}")

    if pending_renames:
        last_name = pending_renames[-1][1]
        last_out = f"日报_{now.strftime('%Y-%m-%d_%H-%M')}_{last_name}.md"
        last_out_path = os.path.join(OUTPUT_DIR, last_out)
        if os.path.exists(last_out_path):
            subprocess.Popen(["notepad", last_out_path])

    print(f"\n全部完成！共处理 {call_count} 篇，结果在 {OUTPUT_DIR}")


if __name__ == "__main__":
    main()