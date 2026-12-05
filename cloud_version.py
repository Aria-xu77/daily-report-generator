import os
import re
import sys
import json
import time
import requests
import subprocess
from datetime import datetime
from tkinter import Tk, Listbox, Button, Label, messagebox, MULTIPLE, SINGLE

# ================= 配置（相对路径） =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_DIR = os.path.join(BASE_DIR, "input")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
PROMPT_DIR = os.path.join(BASE_DIR, "prompts")
ENV_PATH = os.path.join(BASE_DIR, ".env")  # 真实key放这里，不上传

MODEL = "deepseek-chat"
BASE_URL = "https://api.deepseek.com"
API_ENDPOINT = "/chat/completions"
MAX_TOTAL_CALLS = 50

# ================= 自动建文件夹 =================
for d in [INPUT_DIR, OUTPUT_DIR, PROMPT_DIR]:
    if not os.path.exists(d):
        os.makedirs(d)

# ================= 加载 API Key =================
def load_env_key(env_path, key_name):
    if not os.path.exists(env_path):
        raise FileNotFoundError(f"找不到 .env 文件，请在项目根目录建 .env，写入 {key_name}=你的key")
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == key_name:
                    return v.strip().strip('"').strip("'")
    raise ValueError(f"未找到 {key_name}")

# ================= 文本清洗（你的原逻辑全保留） =================
def clean_article(text, deep=False):
    if deep:
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'&[a-zA-Z]+;', '', text)
        text = re.sub(r'&#\d+;', '', text)
        text = re.sub(r'!\[.*?\]\(.*?\)', '', text)
        text = re.sub(r'\[图片\]', '', text)
        text = re.sub(r'^\s*#{1,6}\s+', '', text, flags=re.MULTILINE)
        text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
        text = re.sub(r'\*(.+?)\*', r'\1', text)
        text = re.sub(r'`(.+?)`', r'\1', text)
        text = re.sub(r'^>\s?', '', text, flags=re.MULTILINE)
        text = re.sub(r'^[-*+]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = '\n'.join(line.strip() for line in text.splitlines())
    return text.strip()

def read_text_file(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return f.read()

# ================= 费用预估 =================
def estimate_cost(text):
    est_tokens = int(len(text) * 0.7)
    input_cost = est_tokens / 1_000_000 * 0.5
    output_cost = int(est_tokens * 0.3) / 1_000_000 * 2.0
    return est_tokens, input_cost + output_cost

# ================= 弹窗（中文全保留，字体兼容） =================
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
    win = Tk()
    win.title(title)
    win.geometry("520x420")
    Label(win, text=title, font=("Arial", 12)).pack(pady=10)  # 兼容字体
    listbox = Listbox(win, selectmode=MULTIPLE if multiple else SINGLE, font=("Arial", 10), height=12)
    listbox.pack(fill="both", expand=True, padx=20, pady=5)
    for opt in options:
        label = opt
        if preview_map and opt in preview_map:
            label = f"{opt}\n       预览：{preview_map[opt]}"
        listbox.insert("end", label)
    Button(win, text="确定", command=on_ok, width=10).pack(pady=10)
    win.mainloop()
    return result

def load_last_purpose():
    mem_file = os.path.join(BASE_DIR, ".last_purpose.txt")
    if os.path.exists(mem_file):
        try:
            with open(mem_file, "r", encoding="utf-8") as f:
                return f.read().strip()
        except:
            pass
    return None

def save_last_purpose(purpose_name):
    try:
        with open(os.path.join(BASE_DIR, ".last_purpose.txt"), "w", encoding="utf-8") as f:
            f.write(purpose_name)
    except:
        pass

# ================= 主流程 =================
def main():
    try:
        API_KEY = load_env_key(ENV_PATH, "DP_API_KEY")
    except Exception as e:
        print(f"API Key 加载失败：{e}")
        input("按回车退出...")
        return
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}

    all_txts = [f for f in os.listdir(INPUT_DIR) if f.endswith(".txt") and os.path.isfile(os.path.join(INPUT_DIR, f))]
    if not all_txts:
        print("input 里没有 txt 文件，请先放文章进去。")
        input("按回车退出...")
        return

    selected_inputs = popup_select("选文章：要处理哪些？", all_txts, multiple=True)
    if not selected_inputs:
        print("没选文章，退出。"); input("按回车退出..."); return

    purposes = {"快速了解": "长文速读，只要核心信息", "提取干货": "拿方法、步骤、工具",
                "深度分析": "理解价值和局限", "行动转化": "看完知道怎么落地", "观点碰撞": "不同角度评价"}
    purpose_options = [f"{k} — {v}" for k, v in purposes.items()]
    last = load_last_purpose()
    if last:
        for i, opt in enumerate(purpose_options):
            if opt.startswith(last):
                purpose_options[i] = f"{opt}  ◀ 上次选过"
    selected_purposes = popup_select("选目的：你想对文章干什么？（单选）", purpose_options, multiple=False)
    if not selected_purposes:
        print("没选目的，退出。"); input("按回车退出..."); return
    purpose_full = selected_purposes[0]
    purpose_name = purpose_full.split(" — ")[0].replace("  ◀ 上次选过", "")
    save_last_purpose(purpose_name)

    purpose_prompts = {
        "快速了解": ["一句话总结.txt", "核心要点.txt", "关键词提取.txt"],
        "提取干货": ["方法步骤.txt", "工具资源.txt", "数据结论.txt"],
        "深度分析": ["先进性分析.txt", "局限性分析.txt", "技术原理.txt"],
        "行动转化": ["我能怎么用.txt", "下一步行动.txt", "风险评估.txt"],
        "观点碰撞": ["正反辩论.txt", "同类对比.txt"]
    }
    available = purpose_prompts.get(purpose_name, [])
    if not available:
        print("没有对应的 prompt 文件。"); input("按回车退出..."); return
    preview_map = {}
    for pf in available:
        pf_path = os.path.join(PROMPT_DIR, pf)
        preview_map[pf] = read_text_file(pf_path)[:60].replace('\n', ' ') if os.path.exists(pf_path) else "【文件不存在】"
    selected_prompts = popup_select(f"选 Prompt（单选）\n目的：{purpose_name}", available, multiple=False, preview_map=preview_map)
    if not selected_prompts:
        print("没选 prompt，退出。"); input("按回车退出..."); return
    chosen_prompt = selected_prompts[0]

    def choose_clean():
        win = Tk(); win.withdraw()
        ans = messagebox.askyesno("清洗模式", "选择清洗强度：\n\n「是」= 深度清洗（去 Markdown 符号，适合公众号）\n「否」= 标准清洗（保留格式）\n\n推荐：公众号选「是」，自己写的选「否」")
        win.destroy(); return ans
    deep_clean = choose_clean()

    total_tokens, total_cost = 0, 0
    for txt_file in selected_inputs:
        cleaned = clean_article(read_text_file(os.path.join(INPUT_DIR, txt_file)), deep=deep_clean)
        t, c = estimate_cost(cleaned)
        total_tokens += t; total_cost += c
    est_msg = f"共 {len(selected_inputs)} 篇 × 1 次 = {len(selected_inputs)} 次请求\n预计输入 token 约 {total_tokens} 个\n预计费用约 ¥{total_cost:.4f}\n\n继续？"
    win = Tk(); win.withdraw()
    if not messagebox.askyesno("费用预估（云端版）", est_msg):
        print("用户取消。"); input("按回车退出..."); return
    win.destroy()

    prompt_path = os.path.join(PROMPT_DIR, chosen_prompt)
    if not os.path.exists(prompt_path):
        print("prompt 文件不存在"); input("按回车退出..."); return
    prompt_template = read_text_file(prompt_path)

    call_count = 0; pending_renames = []; now = datetime.now()
    for txt_file in selected_inputs:
        if call_count >= MAX_TOTAL_CALLS:
            win = Tk(); win.withdraw()
            messagebox.showwarning("熔断触发", f"已达最大请求次数（{MAX_TOTAL_CALLS}），还有 {len(selected_inputs)-call_count} 篇未处理")
            win.destroy(); break
        base_name = os.path.splitext(txt_file)[0]
        m = re.match(r"^(.+?)_第(\d+)次处理$", base_name)
        original_name, this_index = (m.group(1), int(m.group(2))+1) if m else (base_name, 1)
        filepath = os.path.join(INPUT_DIR, txt_file)
        cleaned = clean_article(read_text_file(filepath), deep=deep_clean)
        print(f"\n处理：{txt_file}（第{this_index}次）... 请求 DeepSeek 中...")
        payload = {"model": MODEL, "messages": [{"role": "user", "content": prompt_template + "\n\n---\n\n" + cleaned}], "stream": False}
        try:
            r = requests.post(BASE_URL + API_ENDPOINT, headers=headers, json=payload, timeout=120)
            r.raise_for_status()
            result = r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            result = f"（请求失败：{e}）"
        output_name = f"日报_{now.strftime('%Y-%m-%d_%H-%M')}_{original_name}.md"
        with open(os.path.join(OUTPUT_DIR, output_name), "w", encoding="utf-8-sig") as f:
            f.write(f"# 处理时间：{now.strftime('%Y-%m-%d %H:%M:%S')}\n# 原文：{txt_file}（第{this_index}次）\n# 目的：{purpose_name}\n# Prompt：{chosen_prompt}\n\n## {chosen_prompt}\n\n{result}")
        call_count += 1; pending_renames.append((filepath, original_name, this_index))
        print(f"  → 结果：{output_name}")

    for fp, oname, idx in pending_renames:
        new_path = os.path.join(INPUT_DIR, f"{oname}_第{idx}次处理.txt")
        try:
            os.rename(fp, new_path)
        except FileExistsError:
            print(f"警告：{new_path} 已存在，跳过")
    print(f"\n全部完成！共处理 {call_count} 篇")
    if pending_renames:
        last_out = os.path.join(OUTPUT_DIR, f"日报_{now.strftime('%Y-%m-%d_%H-%M')}_{pending_renames[-1][1]}.md")
        if os.path.exists(last_out):
            subprocess.Popen(["notepad", last_out])
        if len(pending_renames) > 1:
            win = Tk(); win.withdraw()
            if messagebox.askyesno("打开全部结果", f"共生成 {len(pending_renames)} 个文件，是否全部打开？"):
                for _, orig, _ in pending_renames:
                    out = os.path.join(OUTPUT_DIR, f"日报_{now.strftime('%Y-%m-%d_%H-%M')}_{orig}.md")
                    if os.path.exists(out):
                        subprocess.Popen(["notepad", out])
            win.destroy()
    input("按回车关闭...")

if __name__ == "__main__":
    main()
