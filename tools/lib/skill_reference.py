"""Build the offline, machine-local Skill index without third-party dependencies."""
import json
from pathlib import Path
import re
import sys
import tempfile

TOOLS = Path(__file__).resolve().parents[1]
DOCS = TOOLS.parent / "docs"
PAGE = DOCS / "SKILL_QUICK_REFERENCE_ZH.html"
CATEGORIES = ["沟通与提示词", "图像与品牌", "界面与原型", "视频与音频", "演示与图解", "文档与协作",
              "数据与分析", "搜索与自动化", "开发与排错", "计划与复盘", "模型与工具", "成品模板"]
CORE = ("sharpen grilling image-prompt-reverse translator caveman bro handoff humanizer reframe "
        "imagegen chinese-lettering gpt-image-2-style-library ppt-master systematic-debugging "
        "code-review pdf documents Presentations Spreadsheets in-your-own-words retro").split()
COMMON = ("video-understanding figma-use transcribe screenshot anysearch firecrawl ppt-master "
          "playwright openai-docs google-docs google-slides google-sheets google-drive visualize "
          "plan browser-use hyperframes").split()


def scene(name, owner, tag):
    if name in "bro caveman translator humanizer grilling in-your-own-words reframe sharpen writing-for-agents".split():
        return 0
    if owner == "openai-templates":
        return 11
    if name in "diagram-design figma-use-slides google-slides Presentations convert-to-slides template-creator".split() or "演示文稿" in tag:
        return 4
    if name in ("frontend-design", "sites", "sites-remix") or owner in ("product-design", "figma"):
        return 2
    if (name in "video-depth-pose floral-texture-motion-poster media-use video-understanding".split()
            or name.startswith("hyperframes") or tag.startswith(("视频", "音频"))):
        return 3
    if (name in "chinese-lettering image-prompt-reverse floral-texture-poster xianxia-visual-director promote-creative-workflow".split()
            or tag.startswith(("视觉", "图像", "字体"))):
        return 1
    if name in ("google-sheets", "Spreadsheets", "excel-live-control") or owner in ("data-analytics", "visualize"):
        return 6
    if owner in ("notion", "google-drive", "pages") or tag.startswith(("文档", "知识", "协作")) or name in ("dws", "cangjie-skill"):
        return 5
    if name in "handoff correct retro to-spec to-tickets planning-with-files plan brainstorming executing-plans writing-plans".split():
        return 9
    if tag.startswith(("自动", "搜索", "信息")) or name in ("cli-anything", "find-skills", "openai-docs"):
        return 7
    if tag.startswith("代码") or name in ("tdd", "improve-codebase-architecture", "no-prose", "create-verification-skill"):
        return 8
    return 10


def interface(path):
    """Only read single-line interface fields. Never load YAML tags or expand references."""
    if not path.is_file() or path.resolve() != path:
        return {}
    fields = {}
    inside = False
    for line in path.read_text("utf-8-sig").splitlines():
        if line and not line[0].isspace() and not line.startswith("#"):
            inside = line.strip() == "interface:"
        if inside:
            match = re.fullmatch(r"\s+(display_name|short_description|default_prompt):\s*(.+)", line)
            if not match:
                continue
            key, value = match.groups()
            if value.startswith('"'):
                try:
                    value = json.loads(value)
                except ValueError:
                    continue
            elif value.startswith("'"):
                value = value.strip("'").replace("''", "'")
            if re.search("[一-龥]", value):
                fields[key] = value
    return fields


def inventory(home):
    for root in (home / "skills", home / "plugins/cache"):
        if not root.is_dir():
            continue
        for skill in sorted(root.rglob("SKILL.md")):
            parts = skill.relative_to(root).parts
            if skill.resolve() != skill or ".git" in parts or "node_modules" in parts:
                continue
            if root.name == "cache":
                if len(parts) < 5:
                    continue
                market, owner, version = parts[:3]
            else:
                market, version = "", ""
                owner = "系统" if parts[0] == ".system" else "全局"
            with skill.open("rb") as stream:
                header = stream.read(16384).decode("utf-8-sig", "ignore").split("---", 2)
            if len(header) < 3:
                continue
            match = re.search(r"""(?m)^name:[ \t]*["']?([\w.-]+)["']?[ \t]*(?:#.*)?\r?$""", header[1])
            if match:
                yield match[1], owner, market, version, skill.parent


def build(home):
    def load(filename):
        return json.loads((TOOLS / "config" / filename).read_text("utf8"))

    catalog = {(x.get("owner", "*"), x["name"]): x for x in load("codex_skills_zh-CN.json")["skills"]}
    overrides = load("skill_reference.json")
    quick = dict(re.findall(r"\x60\$([\w-]+)\x60 \| \x60\$[\w-]+ ([^\x60]+)", (DOCS / "SKILL_QUICK_REFERENCE_ZH.md").read_text("utf8")))
    data = []
    seen = set()
    for name, owner, market, version, folder in inventory(home):
        key = (market, owner, name, version)
        if key in seen:
            continue
        seen.add(key)
        ui = interface(folder / "agents/openai.yaml")
        entry = catalog.get((owner, name), catalog.get(("*", name), {}))
        fix = overrides.get(name, {})
        label = ui.get("display_name") or entry.get("displayName") or name
        tags = re.findall("【([^】]+)】", label)
        category = scene(name, owner, tags[-1] if tags else "")
        title = fix.get("title") or re.split(r"【| [(（]", label)[0]
        desc = fix.get("description") or ui.get("short_description") or entry.get("shortDescription")
        desc = desc or "本机技能，暂无中文说明。请先确认适用范围和所需输入。"
        prompt = ui.get("default_prompt") or entry.get("defaultPrompt", "")
        prompt = quick.get(name) or fix.get("prompt") or re.sub(r"^使用 \$[\w.-]+\s*(?:完成当前任务：)?", "", prompt).strip()
        if category == 11:
            prompt = f"用{title}整理我提供的材料。{desc}缺失数据标注为待补，先给出结构草稿。"
        elif not prompt or "完成当前任务" in prompt:
            prompt = f"根据我提供的材料，{desc}先给出第一版方案和需要确认的事项。"
        elif prompt == desc:
            prompt = f"根据我提供的材料，{desc}列出结果和需要确认的事项。"
        rank = CORE.index(name) if name in CORE else 100
        common = name in quick or category in (0, 1, 4, 9) or name in COMMON
        level = 1 if rank < 100 else 2 if common else 3
        data.append(dict(n=name, s=owner, m=market, t=title, d=desc, p=prompt,
                         c=category, v=version, l=level, r=rank))
    if not data:
        raise ValueError("未发现可用技能，停止更新。")
    template = (TOOLS / "templates/skill_reference.html").read_text("utf8")
    if any(template.count(marker) != 1 for marker in ("__CATS__", "__DATA__")):
        raise ValueError("速查表模板不完整。")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    html = template.replace("__CATS__", json.dumps(CATEGORIES, ensure_ascii=False)).replace("__DATA__", payload)
    return html.encode("utf8"), len(data)


def update(home, page):
    if page.resolve() != page:
        raise ValueError("速查表路径指向链接。")
    previous = page.read_bytes() if page.exists() else None
    content, count = build(home)
    if content == previous:
        return count, False
    if previous is not None and b"cd-skill-desk-v1" not in previous:
        raise ValueError("同名 HTML 非速查表，保留原文件。")
    with tempfile.NamedTemporaryFile(dir=page.parent, suffix=".tmp", delete=False) as f:
        pending = Path(f.name)
        f.write(content)
    try:
        if pending.read_bytes() != content or (page.read_bytes() if page.exists() else None) != previous:
            raise ValueError("检测到并发修改，停止更新。")
        pending.replace(page)
    finally:
        pending.unlink(missing_ok=True)
    return count, True


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    try:
        count, changed = update(Path.home() / ".codex", PAGE)
        print("Skill 中文速查表%s，共 %d 个入口。" % ("已更新" if changed else "无变化", count))
    except (OSError, ValueError, KeyError) as error:
        print("速查表生成失败：" + (str(error) if type(error) is ValueError else type(error).__name__))
        sys.exit(1)
