#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""agent-selfcheck: read-only audit helper for an AI agent's own setup.

Standard library only. Python 3.8+. Checking never edits, moves or deletes
anything outside the script's own state folder (~/.agent-selfcheck, or
$AGENT_SELFCHECK_HOME). The one command that changes the user's files is
`fix apply`, which requires an interactive terminal and three confirmations.
The owner runs it. AI agents must never run it, including with terminal tools.

Commands: detect, probe, grade, scan, next, answer, add, import, done, report,
status, auto, run, fix (take, new, remove, why, review, apply, status)
"""
import argparse
import base64
import datetime as dt
import fnmatch
import glob
import hashlib
import json
import locale
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "0.3.0"
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
STATE_HOME = os.environ.get("AGENT_SELFCHECK_HOME") or os.path.join(
    os.path.expanduser("~"), ".agent-selfcheck")

TEXT_EXT = {".md", ".mdc", ".txt", ".json", ".toml", ".yaml", ".yml", ".rules", ""}
PROSE_KINDS = {"instructions", "memory_index", "memory", "skill", "agent",
               "command", "scheduled", "doc"}
# Result of the practice round, kept under short internal names:
#   full = passed, basic = passed for single lines only, script = not passed
TIERS = ["script", "basic", "full"]
RESULT_NAME = {"script": "NOT PASSED", "basic": "PASSED FOR SINGLE LINES ONLY", "full": "PASSED"}
# How deep a check goes. The owner chooses; the practice round only sets the ceiling.
DEPTHS = ["facts", "lines", "read"]
DEPTH_CEILING = {"script": "facts", "basic": "lines", "full": "read"}
NOT_TAKEN = "not taken"  # marks a check started without any practice round result
# The practice round is optional. The skill was calibrated with this model; a model without a
# result of its own is taken to be at least this capable (the user decides whether to test it).
CALIBRATED_WITH = "DeepSeek flash 1017"

# Pass line of the practice round. reference/calibration.md says how it was set and
# lists the measured scores. Blind guessing, or one fixed answer for every line, lands
# at 10 of 20 or below; 13 by luck happens about once in a hundred tries.
PASS_LINES = 17          # dated lines right, out of 20 (why 17: see reference/calibration.md)
PASS_CROSS_MISSED = 1    # planted cross-file problems that may be missed
PASS_FALSE_ALARMS = 1    # traps or other wrong reports allowed
PASS_REJECTED = 2        # quotes that were not in the file
LINE_VERDICTS = ["STALE", "EXPIRED", "KEEP", "UNSURE"]
PAIR_VERDICTS = ["DUPLICATE", "CONFLICT", "DIFFERENT", "UNSURE"]
ADD_CODES = ["STALE", "EXPIRED", "BLOAT", "UNCLEAR", "MISPLACED", "RISK",
             "CONFLICT", "DUPLICATE"]
CROSS_CODES = {"CONFLICT", "DUPLICATE"}

# Names (any folder or file name under a scanned root) that are never opened.
DEFAULT_EXCLUDE = [
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    "*secret*", "*credential*", "auth.json", ".env", ".env.*", "*.pem", "*.key",
    "id_rsa*", ".ssh", "*private*", "*diary*", "*journal*",
    "*私人*", "*日记*", "*密钥*", "*密码*", "*私密*", "*隐私*", "*凭据*", "*凭证*",
    "sessions", "archived_sessions", "conversations", "transcripts",
    "cache", "logs", "tmp", ".tmp",
]

DEFAULTS = {"stale_days": 60, "big_file_kb": 20, "max_items": 80,
            "batch_kb": 24, "similar": 0.55, "bare_dates": True}

STATE_WORDS_EN = [
    "now", "currently", "current", "temporary", "temporarily", "until",
    "pending", "todo", "waiting", "in progress", "will", "next week",
    "tomorrow", "soon", "not yet", "for now", "as of", "deadline", "remind",
    "reminder", "before", "wip", "planned", "upcoming",
]
STATE_WORDS_ZH = [
    "现在", "目前", "暂时", "临时", "待办", "等待", "还没", "尚未", "正在",
    "进行中", "下周", "明天", "截至", "截止", "到期", "观察", "之后再",
    "以后再", "暂不", "先不", "待定", "待确认", "稍后", "回头", "提醒",
    "直到", "为止",
]
STATE_RE = re.compile(
    r"(?i)(?<![a-z])(" + "|".join(re.escape(w) for w in STATE_WORDS_EN) +
    r")(?![a-z])|" + "|".join(re.escape(w) for w in STATE_WORDS_ZH))

EXAMPLE_RE = re.compile(r"(?i)\bexample|e\.g\.|for instance|such as|placeholder|"
                        r"例如|比如|举例|示例|打个比方")
GONE_RE = re.compile(r"(?i)\b(deleted|removed|moved|renamed|was at|used to|"
                     r"no longer|retired)\b|已删|删了|删掉|删除|已移|移到|搬到|"
                     r"改名|旧位置|原来在|不再|回收站|已清")

FULL_DATE_RE = re.compile(r"(?<!\d)(20\d\d)\s?[-/年]\s?(\d{1,2})\s?[-/月]\s?(\d{1,2})日?(?!\d)")
BARE_DATE_RE = re.compile(r"(?<![\d\-/.:])(\d{2})-(\d{2})(?![\d\-/.:])|(?<!\d)(\d{1,2})月(\d{1,2})日")

SECRET_RES = [
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret|password|passwd|access[_-]?token|auth[_-]?token)"
               r"""['"]?[ \t]*[:=][ \t]*(?:
                   "(?:[^"\r\n]{20}|[^"\r\n]*(?:[\d_]|[^\w\s"]))
                 | '(?:[^'\r\n]{20}|[^'\r\n]*(?:[\d_]|[^\w\s']))
                 | (?!\#)(?:[^\s'"]{20}|[^\s'"]*(?:[\d_]|[^\w\s'".,;:!?)]))
               )""", re.VERBOSE),   # unquoted: not a comment, and not just a word ending a sentence
    # .env style (no space after "=") and quoted values without spaces: never prose
    re.compile(r"(?i)(api[_-]?key|secret|password|passwd|access[_-]?token|auth[_-]?token)['\"]?=[^\s'\"#]{8,}"),
    re.compile(r"(?i)(api[_-]?key|secret|password|passwd|access[_-]?token|auth[_-]?token)"
               r"['\"]?[ \t]*[:=][ \t]*(['\"])[^\s'\"]{8,}\2"),
]

MODEL_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_\-./\\])((?:gpt|claude|gemini|qwen|llama|deepseek|glm|mistral|"
    r"grok|gemma|kimi|doubao|ernie|codex)[A-Za-z0-9_.]*(?:-[A-Za-z0-9_.]+)*)")
NOT_MODEL_RE = re.compile(r"\.(gguf|md|py|json|exe|ps1|sh|safetensors|bin|zip|txt|ya?ml|toml|com|ai|io|dev)$")

LEFTOVER_RE = re.compile(
    r"(?i)(backup|\.bak$|[-_. ]bak\b|[-_. ]old\b|^old[-_. ]|snapshot|\.orig$|"
    r"copy( \(\d+\))?$|备份|快照|旧版|副本|留底|_旧_|可删)")

WIN_PATH_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]:[\\/][^\s`\"'<>|*?，。；：、）】」』]+)")
POSIX_PATH_RE = re.compile(
    r"(?<![\w.~/:\\-])(/(?:home|Users|mnt|opt|etc|usr|var|srv|data|root|tmp)/"
    r"[^\s`\"'<>|*?，。；：、）】」』]+)")
TILDE_PATH_RE = re.compile(r"(?<![\w.~/:\\-])(~[\\/][^\s`\"'<>|*?，。；：、）】」』]+)")
BACKTICK_RE = re.compile(r"`([^`]+)`")
TRAIL_PUNCT = ".,;:!?)]}>'\"，。；：、）】」』…"
SKIP_PATH_CHARS = re.compile(r"[<>*?%${}]|\.\.\.|…|xxx|XXX|YYYY")

# ----------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------


# Agent hosts whose shell tool reads a program's output as UTF-8, whatever the system code
# page is. In such a host the system encoding turns every non-English character into "?".
# Each entry is an environment variable the host sets for the commands it runs.
UTF8_HOST_MARKS = ("DSH_PROFILE", "DSH_NODE_EXECUTABLE")   # DeepSeek Harness


def setup_stdout():
    enc = os.environ.get("AGENT_SELFCHECK_ENCODING")
    if not enc and any(os.environ.get(k) for k in UTF8_HOST_MARKS):
        enc = "utf-8"
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding=enc or s.encoding, errors="replace")
        except Exception:
            pass


def out(*parts):
    print(*parts)


def die(msg, code=2):
    print("ERROR: " + msg)
    sys.exit(code)


def real(p):
    return os.path.normcase(os.path.realpath(p))


def kb(n):
    return "%.1f KB" % (n / 1024.0)


def human(n):
    for unit, size in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= size:
            return "%.1f %s" % (n / float(size), unit)
    return "%d B" % n


def approx_tokens(text):
    ascii_n = sum(1 for c in text if ord(c) < 128)
    return int(ascii_n / 4.0 + (len(text) - ascii_n) / 1.5)


def read_json(path, default=None, *, strict=False):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as err:
        if strict:
            die("Could not read %s: %s" % (path, err))
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_text(path, limit=2000000):
    try:
        if os.path.getsize(path) > limit:
            return None
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if b"\x00" in data[:4096]:
        return None
    for enc in ("utf-8-sig", locale.getpreferredencoding(False) or "utf-8"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def squash(s):
    return re.sub(r"\s+", " ", s).strip()


def cmd_prefix():
    forced = os.environ.get("AGENT_SELFCHECK_CMD")
    if forced:
        return forced
    script = os.path.join(HERE, "selfcheck.py")
    if os.name == "nt":
        # On Windows a bare `python` may be the Store stub that only opens a shop window,
        # and `py` may be missing inside sandboxed shells. Prefer whichever really works here.
        plain = shutil.which("python") or ""
        if plain and "WindowsApps" not in plain:
            exe = "python"
        elif shutil.which("py"):
            exe = "py"
        else:
            exe = "python"
    elif shutil.which("python3"):
        exe = "python3"
    else:
        exe = "python"
    return '%s "%s"' % (exe, script)


def is_excluded(rel_path, patterns):
    parts = re.split(r"[\\/]+", rel_path.lower())
    for part in parts:
        for pat in patterns:
            if fnmatch.fnmatch(part, pat.lower()):
                return True
    return False


def has_secret(line):
    return any(r.search(line) for r in SECRET_RES)


def default_lang():
    try:
        loc = locale.getlocale()[0] or ""
    except Exception:
        loc = ""
    if not loc:
        loc = os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
    return "zh" if loc.lower().startswith("zh") or "chinese" in loc.lower() else "en"


# ----------------------------------------------------------------------------
# state
# ----------------------------------------------------------------------------


def load_config():
    cfg = dict(DEFAULTS)
    path = os.path.join(STATE_HOME, "config.json")
    user = read_json(path, {}, strict=True)
    if not isinstance(user, dict):
        die("Could not read %s: expected a JSON object." % path)
    cfg.update({k: v for k, v in user.items() if not k.startswith("_")})
    cfg.setdefault("exclude", [])
    cfg.setdefault("projects", [])
    cfg.setdefault("extra_roots", [])
    cfg.setdefault("lang", default_lang())
    return cfg


def current_run(args=None):
    run = getattr(args, "run", None) if args else None
    if not run:
        try:
            with open(os.path.join(STATE_HOME, "current.txt"), "r", encoding="utf-8") as f:
                run = f.read().strip()
        except OSError:
            run = None
    if not run or not os.path.isfile(os.path.join(run, "scan.json")):
        die("No check is in progress. Start one with:\n    %s scan" % cmd_prefix())
    return run


def new_run_dir(base):
    stamp = dt.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    run, n = os.path.join(base, stamp), 2
    while os.path.exists(run):
        run = os.path.join(base, "%s-%d" % (stamp, n))
        n += 1
    os.makedirs(run)
    return run


def set_current(run):
    os.makedirs(STATE_HOME, exist_ok=True)
    with open(os.path.join(STATE_HOME, "current.txt"), "w", encoding="utf-8") as f:
        f.write(run)


def load_run(args=None):
    run = current_run(args)
    scan = read_json(os.path.join(run, "scan.json"))
    state = read_json(os.path.join(run, "state.json"), {})
    return run, scan, state


def save_state(run, state):
    write_json(os.path.join(run, "state.json"), state)


# ----------------------------------------------------------------------------
# collecting files
# ----------------------------------------------------------------------------


def load_profiles():
    data = read_json(os.path.join(HERE, "profiles.json"), {}) or {}
    return {k: v for k, v in data.items() if not k.startswith("_")}


def profile_home(prof):
    env = prof.get("home_env")
    if env and os.environ.get(env) and os.path.isdir(os.environ[env]):
        return os.path.normpath(os.environ[env])
    for cand in prof.get("home", []):
        p = os.path.normpath(os.path.expanduser(cand))
        if os.path.isdir(p):
            return p
    return None


class Collector(object):
    def __init__(self, exclude, skip_self=True):
        self.items = {}
        self.order = []
        self.exclude = exclude
        self.skipped_excluded = 0
        # This skill is often installed inside the very folder it checks (~/.claude/skills/...).
        # Its own SKILL.md and practice files are not part of the user's setup: the examples in
        # them would be shown as old dated lines and the practice skills counted as real ones.
        self.own = real(SKILL_DIR) + os.sep if skip_self else None

    def add(self, path, root, kind, platform, always):
        if not os.path.isfile(path):
            return
        if self.own and real(path).startswith(self.own):
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in TEXT_EXT:
            return
        rel = os.path.relpath(path, root)
        if is_excluded(rel, self.exclude):
            self.skipped_excluded += 1
            return
        key = real(path)
        if key in self.items:
            it = self.items[key]
            same = os.path.normcase(os.path.abspath(path)) == os.path.normcase(it["path"])
            if not same and path not in it["aliases"]:
                it["aliases"].append(os.path.abspath(path))
            return
        try:
            st = os.stat(path)
        except OSError:
            return
        self.items[key] = {
            "path": os.path.abspath(path), "real": key, "kind": kind,
            "platform": platform, "always": bool(always), "size": st.st_size,
            "mtime": st.st_mtime, "aliases": [],
        }
        self.order.append(key)

    def add_globs(self, root, specs, platform):
        for spec in specs:
            pattern = os.path.join(glob.escape(root), spec["glob"])
            for path in sorted(glob.glob(pattern, recursive=True)):
                self.add(path, root, spec["kind"], platform, spec.get("always_loaded"))

    def add_generic_root(self, root, limit=3000):
        count = 0
        for base, dirs, files in os.walk(root):
            rel_base = os.path.relpath(base, root)
            dirs[:] = sorted(d for d in dirs if not is_excluded(d, self.exclude))
            if rel_base != "." and is_excluded(rel_base, self.exclude):
                continue
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() not in (".md", ".mdc", ".txt"):
                    continue
                upper = name.upper()
                if upper == "MEMORY.MD":
                    kind, always = "memory_index", True
                elif upper in ("AGENTS.MD", "CLAUDE.MD", "GEMINI.MD"):
                    kind, always = "instructions", True
                elif upper == "SKILL.MD":
                    kind, always = "skill", False
                else:
                    kind, always = "doc", False
                self.add(os.path.join(base, name), root, kind, "custom", always)
                count += 1
                if count >= limit:
                    return


def collect(args, cfg, profiles, skip_self=True):
    exclude = DEFAULT_EXCLUDE + list(cfg.get("exclude", [])) + list(args.exclude or [])
    col = Collector(exclude, skip_self)
    platforms = []
    wanted = set(args.platform or [])
    if not args.only_root:
        for key, prof in profiles.items():
            if wanted and key not in wanted:
                continue
            home = profile_home(prof)
            if not home:
                continue
            before = len(col.order)
            col.add_globs(home, prof.get("items", []), key)
            platforms.append({"key": key, "label": prof.get("label", key), "home": home,
                              "home_real": real(home), "files": len(col.order) - before})
    projects = [] if args.only_root else list(cfg.get("projects", []))
    projects += list(args.project or [])
    for proj in projects:
        proj = os.path.abspath(os.path.expanduser(proj))
        if not os.path.isdir(proj):
            continue
        for key, prof in profiles.items():
            if wanted and key not in wanted:
                continue
            col.add_globs(proj, prof.get("project_items", []), key)
    roots = ([] if args.only_root else list(cfg.get("extra_roots", []))) + list(args.root or [])
    roots = [os.path.abspath(os.path.expanduser(r)) for r in roots]
    for root in roots:
        if os.path.isdir(root):
            col.add_generic_root(root)
    items = [col.items[k] for k in col.order]
    return items, platforms, projects, roots, exclude, col.skipped_excluded


# ----------------------------------------------------------------------------
# mechanical checks
# ----------------------------------------------------------------------------


def finding(code, item, line=0, text="", detail=""):
    key = hashlib.sha1(("%s|%s|%s" % (code, item["real"], text)).encode("utf-8")).hexdigest()[:12]
    return {"code": code, "path": item["path"], "line": line, "text": text,
            "detail": detail, "key": key}


def parse_frontmatter(text):
    if not text.startswith("---"):
        return None
    m = re.match(r"---\s*\n(.*?)\n---\s*(\n|$)", text, re.S)
    if not m:
        return None
    data, key = {}, None
    for raw in m.group(1).split("\n"):
        km = re.match(r"^([A-Za-z_][\w\-]*)\s*:\s*(.*)$", raw)
        if km and not raw.startswith((" ", "\t")):
            key = km.group(1)
            val = km.group(2).strip()
            data[key] = "" if val in (">", "|", ">-", "|-") else val.strip("'\"")
        elif key and raw.strip():
            data[key] = (data[key] + " " + raw.strip()).strip()
    return data


def nearest_parent(path):
    cur = path
    for _ in range(40):
        parent = os.path.dirname(cur.rstrip("\\/"))
        if not parent or parent == cur:
            return ""
        if os.path.exists(parent):
            return parent
        cur = parent
    return ""


BOUNDARY_CHARS = set(" \t（()）[]【】「」『』《》，。；：、,;\"'")
CJK_OPENERS = "（【「『《，。；：、"
CJK_PUNCT = "（）【】「」『』《》，。；：、"


def resolve_path(cand, tail):
    """Decide whether a path written in prose exists.

    Prose is messy: a path may contain spaces, or be followed directly by a
    bracket or a comment. So we try the token itself, the token extended over
    following words, and the token cut at punctuation. Returns
    (exists, text_to_show, nearest_existing_folder).
    """
    full = cand + tail[:120]
    ends = set([len(cand), len(full)])
    for i, ch in enumerate(full):
        if i >= 4 and ch in BOUNDARY_CHARS:
            ends.add(i)
    for e in sorted(ends, reverse=True):
        p = full[:e].rstrip(TRAIL_PUNCT + " \t")
        if len(p) < 4:
            continue
        ch = full[e] if e < len(full) else ""
        if ch and e != len(cand) and ch not in " \t" and ch not in CJK_PUNCT:
            # cut at an ASCII bracket or comma: if the text glued to it still has a
            # separator ("Program Files (x86)\app"), the path goes on, so no match
            glued = re.split(r"\s", full[e:], maxsplit=1)[0]
            if "\\" in glued or "/" in glued:
                continue
        if os.path.exists(os.path.expanduser(p)):
            return True, p, ""
    best = ""
    for i in range(len(full) - 1, 2, -1):
        if full[i] in "\\/" and os.path.isdir(os.path.expanduser(full[:i])):
            best = full[:i]
            break
    shown = cand
    if len(best) > len(cand):  # the path goes on past a space
        j = len(best) + 1
        while j < len(full) and full[j] not in BOUNDARY_CHARS:
            j += 1
        shown = full[:j]
    else:
        for i, ch in enumerate(cand):
            if i >= 4 and ch in CJK_OPENERS:
                shown = cand[:i]
                break
    return False, shown.rstrip(TRAIL_PUNCT), best


def check_paths(item, lines, findings, stats):
    seen = set()
    count = 0
    is_win = os.name == "nt"
    home = os.path.expanduser("~")
    for no, line in enumerate(lines, 1):
        if count >= 30:
            break
        if len(line) > 2000 or EXAMPLE_RE.search(line) or has_secret(line):
            continue
        cands = []
        spans = BACKTICK_RE.findall(line)
        used = set()
        for span in spans:
            s = span.strip()
            if re.match(r"^([A-Za-z]:[\\/]|~[\\/])", s) or (not is_win and s.startswith("/")):
                cands.append((s, ""))
                used.add(span)
        stripped = BACKTICK_RE.sub(" ", line) if spans else line
        for src in [stripped] + [s for s in spans if s not in used]:
            for rx in (WIN_PATH_RE, TILDE_PATH_RE, POSIX_PATH_RE):
                for m in rx.finditer(src):
                    cands.append((m.group(1), src[m.end():]))
        for cand, tail in cands:
            cand = cand.rstrip(TRAIL_PUNCT)
            if len(cand) < 4 or SKIP_PATH_CHARS.search(cand):
                continue
            win_style = bool(re.match(r"^[A-Za-z]:[\\/]", cand))
            posix_style = cand.startswith("/")
            if (win_style and not is_win) or (posix_style and is_win):
                stats["paths_other_os"] += 1
                continue
            if cand.startswith("~"):
                first = re.split(r"[\\/]", cand[2:], maxsplit=1)[0]
                if not first or not os.path.exists(os.path.join(home, first)):
                    stats["paths_other_os"] += 1  # most likely a path on another machine
                    continue
            if (item["real"], cand.lower()) in seen:
                continue
            seen.add((item["real"], cand.lower()))
            stats["paths_checked"] += 1
            ok, shown, parent = resolve_path(cand, tail)
            if ok:
                continue
            if SKIP_PATH_CHARS.search(shown):
                continue
            if len(shown) > 160:
                shown = shown[:157] + "..."
            if (item["real"], shown.lower()) in seen and shown != cand:
                continue
            seen.add((item["real"], shown.lower()))
            if win_style and not os.path.exists(cand[:3]):
                findings.append(finding("DRIVE_MISSING", item, no, shown,
                                        "drive %s is not present right now" % cand[:2]))
            else:
                parent = parent or nearest_parent(os.path.expanduser(shown))
                code = "BROKEN_PATH_MAYBE_OK" if GONE_RE.search(line) else "BROKEN_PATH"
                findings.append(finding(code, item, no, shown,
                                        "nearest existing folder: %s" % (parent or "(none)")))
            count += 1


def check_index(item, text, findings, exclude):
    base = os.path.dirname(item["path"])
    linked = set()
    links = 0
    for no, line in enumerate(text.split("\n"), 1):
        for m in re.finditer(r"\]\(\s*<?([^)#\s>]+\.mdc?)>?(#[^)]*)?\s*\)", line):
            target = m.group(1)
            if re.match(r"^[a-z]+://", target):
                continue
            links += 1
            full = os.path.normpath(os.path.join(base, target.replace("%20", " ")))
            if os.path.isfile(full):
                linked.add(real(full))
            else:
                findings.append(finding("INDEX_DEAD_LINK", item, no, target,
                                        "the index links to a file that does not exist"))
    if not links:
        return  # not a link-style index, so "missing from the index" means nothing here
    try:
        names = sorted(os.listdir(base))
    except OSError:
        names = []
    for name in names:
        if is_excluded(name, exclude):
            continue
        full = os.path.join(base, name)
        if not name.lower().endswith(".md") or not os.path.isfile(full):
            continue
        if real(full) == item["real"] or real(full) in linked:
            continue
        findings.append(finding("NOT_IN_INDEX", item, 0, name,
                                "file sits next to the index but the index does not list it"))


def check_skill(item, text, findings, names):
    fm = parse_frontmatter(text)
    if fm is None:
        findings.append(finding("BAD_FRONTMATTER", item, 1, "",
                                "no '---' header block with name and description"))
        return 0
    name, desc = fm.get("name", ""), fm.get("description", "")
    if not desc:
        findings.append(finding("BAD_FRONTMATTER", item, 1, "description", "description is missing or empty"))
    if item["kind"] == "skill":
        base = os.path.basename(item["path"])
        if base.upper() == "SKILL.MD":
            folder, what = os.path.basename(os.path.dirname(item["path"])), "folder"
        else:   # a one-file skill (<name>.md), which some platforms accept: the file name is its name
            folder, what = os.path.splitext(base)[0], "file"
        if not name:
            findings.append(finding("BAD_FRONTMATTER", item, 1, "name", "name is missing"))
        elif name != folder:
            findings.append(finding("BAD_FRONTMATTER", item, 1, name,
                                    "name '%s' differs from %s name '%s'" % (name, what, folder)))
        if name:
            names.setdefault(name, []).append(item)
        if text.count("\n") > 500:
            findings.append(finding("BIG_FILE", item, 0, "", "SKILL.md is over 500 lines; move detail into reference files"))
    if len(desc) > 1024:
        findings.append(finding("BAD_FRONTMATTER", item, 1, "description",
                                "description is %d characters (over 1024)" % len(desc)))
    return len(name) + len(desc)


def check_settings(item, text, findings):
    ext = os.path.splitext(item["path"])[1].lower()
    data = None
    if ext == ".json":
        try:
            data = json.loads(text)
        except ValueError as e:
            findings.append(finding("BAD_SETTINGS", item, 0, "", "not valid JSON: %s" % str(e)[:120]))
            return
    elif ext == ".toml":
        try:
            import tomllib  # Python 3.11+
            data = tomllib.loads(text)
        except ImportError:
            return
        except Exception as e:  # tomllib.TOMLDecodeError
            findings.append(finding("BAD_SETTINGS", item, 0, "", "not valid TOML: %s" % str(e)[:120]))
            return
    if isinstance(data, dict):
        allow = (data.get("permissions") or {}).get("allow") if isinstance(data.get("permissions"), dict) else None
        if isinstance(allow, list):
            broad = [a for a in allow if isinstance(a, str) and
                     re.match(r"^(\*|[A-Za-z]+|[A-Za-z]+\((\*|:\*|\*\*)\))$", a.strip())]
            for b in broad[:10]:
                findings.append(finding("BROAD_PERMISSION", item, 0, b,
                                        "allows a whole tool without limits (%d allow entries in total)" % len(allow)))


def to_date(y, m, d):
    try:
        return dt.date(int(y), int(m), int(d))
    except ValueError:
        return None


def line_dates(line, file_date, bare):
    dates = []
    for m in FULL_DATE_RE.finditer(line):
        d = to_date(m.group(1), m.group(2), m.group(3))
        if d:
            dates.append(d)
    if bare and not dates:
        for m in BARE_DATE_RE.finditer(line):
            mo, da = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            d = to_date(file_date.year, mo, da)
            if d and d > file_date + dt.timedelta(days=2):
                d = to_date(file_date.year - 1, mo, da)
            if d:
                dates.append(d)
    return dates


def find_line_items(item, lines, today, cfg, per_file=12):
    found = []
    file_date = dt.date.fromtimestamp(item["mtime"])
    for no, line in enumerate(lines, 1):
        if len(found) >= per_file:
            break
        s = line.strip()
        if len(s) < 8 or len(s) > 1500 or has_secret(s) or EXAMPLE_RE.search(s):
            continue
        if not STATE_RE.search(s):
            continue
        dates = line_dates(s, file_date, cfg.get("bare_dates", True))
        if not dates:
            continue
        newest = max(dates)
        age = (today - newest).days
        if age < int(cfg["stale_days"]):
            continue
        ctx = []
        for j in range(max(1, no - 2), min(len(lines), no + 2) + 1):
            c = lines[j - 1].rstrip()
            if has_secret(c):
                c = "[line hidden: looks like a secret]"
            ctx.append([j, c[:220]])
        found.append({"path": item["path"], "line": no, "text": s[:400],
                      "date": newest.isoformat(), "age_days": age, "context": ctx})
    return found


def tokens_for_similarity(text):
    low = text.lower()
    toks = set(re.findall(r"[a-z0-9_]{3,}", low))
    cjk = re.findall(r"[\u4e00-\u9fff]+", low)
    for run in cjk:
        for i in range(len(run) - 1):
            toks.add(run[i:i + 2])
    return toks


def find_similar(texts, items, threshold, exact_groups, cap=30):
    exact_pairs = set()
    for grp in exact_groups:
        for a in grp:
            for b in grp:
                exact_pairs.add((a, b))
    cands = [it for it in items if it["kind"] in PROSE_KINDS and it["kind"] != "memory_index"
             and 300 <= it["size"] <= 200000 and it["real"] in texts]
    cands = cands[:600]
    sets = [(it, tokens_for_similarity(texts[it["real"]])) for it in cands]
    pairs = []
    for i in range(len(sets)):
        a, sa = sets[i]
        if len(sa) < 20:
            continue
        for j in range(i + 1, len(sets)):
            b, sb = sets[j]
            if len(sb) < 20 or (a["real"], b["real"]) in exact_pairs:
                continue
            small, large = (len(sa), len(sb)) if len(sa) < len(sb) else (len(sb), len(sa))
            if small < large * threshold:
                continue
            inter = len(sa & sb)
            sim = inter / float(len(sa) + len(sb) - inter)
            if sim >= threshold:
                pairs.append({"a": a["path"], "b": b["path"], "sim": round(sim, 2)})
    pairs.sort(key=lambda p: -p["sim"])
    return pairs[:cap], max(0, len(pairs) - cap)


def folder_sizes(platforms, deadline):
    result, leftovers = [], []
    done = set()
    for plat in platforms:
        home = plat["home"]
        if plat["home_real"] in done:
            continue
        done.add(plat["home_real"])
        entry = {"home": home, "label": plat["label"], "total": 0, "top": [], "partial": False}
        try:
            children = sorted(os.scandir(home), key=lambda e: e.name.lower())
        except OSError:
            continue
        subtotals = []
        for child in children:
            size = 0
            try:
                if child.is_file(follow_symlinks=False):
                    size = child.stat(follow_symlinks=False).st_size
                elif child.is_dir():
                    for base, dirs, files in os.walk(child.path):
                        if time.time() > deadline:
                            entry["partial"] = True
                            break
                        for name in files:
                            try:
                                size += os.lstat(os.path.join(base, name)).st_size
                            except OSError:
                                pass
            except OSError:
                pass
            subtotals.append((size, child.name))
            if LEFTOVER_RE.search(child.name):
                leftovers.append({"path": child.path, "size": size})
            elif child.is_dir():
                try:
                    for sub in os.scandir(child.path):
                        if LEFTOVER_RE.search(sub.name):
                            lsize = 0
                            if sub.is_dir():
                                for base, dirs, files in os.walk(sub.path):
                                    for name in files:
                                        try:
                                            lsize += os.lstat(os.path.join(base, name)).st_size
                                        except OSError:
                                            pass
                            else:
                                lsize = sub.stat(follow_symlinks=False).st_size
                            leftovers.append({"path": sub.path, "size": lsize})
                except OSError:
                    pass
        entry["total"] = sum(s for s, _ in subtotals)
        subtotals.sort(reverse=True)
        entry["top"] = [{"name": n, "size": s} for s, n in subtotals[:10] if s > 0]
        result.append(entry)
    leftovers.sort(key=lambda x: -x["size"])
    return result, leftovers[:40]


def model_family(name):
    return re.match(r"[a-z]+", name.lower()).group(0)


def scope_of(platforms, projects, roots):
    return sorted(p["key"] for p in platforms) + sorted(projects) + sorted(roots)


def previous_scan(run, scope):
    """The most recent earlier check that covered the same places (else a diff would mislead)."""
    parent = os.path.dirname(run)
    try:
        names = sorted(os.listdir(parent), reverse=True)
    except OSError:
        return None, None
    for name in names:
        cand = os.path.join(parent, name)
        if os.path.normcase(cand) == os.path.normcase(run):
            continue
        data = read_json(os.path.join(cand, "scan.json"))
        if data and scope_of(data.get("platforms", []), data.get("projects", []), data.get("roots", [])) == scope:
            return data, cand
    return None, None


def run_scan(args, run, mode="check"):
    cfg = dict(DEFAULTS) if mode == "probe" else load_config()
    if mode != "probe":
        for key, attr in (("stale_days", "stale_days"), ("big_file_kb", "big_kb"),
                          ("max_items", "max_items"), ("batch_kb", "batch_kb")):
            if getattr(args, attr, None) is not None:
                cfg[key] = getattr(args, attr)
    if getattr(args, "lang", None):
        cfg["lang"] = args.lang
    today = dt.date.today()
    if getattr(args, "today", None):
        today = dt.date.fromisoformat(args.today)
    profiles = load_profiles()
    # The practice round is the one case where the skill's own sample files are the subject.
    items, platforms, projects, roots, exclude, skipped_excl = collect(args, cfg, profiles,
                                                                        skip_self=(mode != "probe"))
    if not items:
        die("Nothing to check was found. Use --project <folder> or --root <folder> to say where "
            "your agent keeps its instruction, memory or skill files. See reference/profiles.md.")

    findings, line_items, texts = [], [], {}
    stats = {"paths_checked": 0, "paths_other_os": 0, "unreadable": 0}
    hashes, skill_names, models = {}, {}, {}
    always = {"instructions": 0, "instruction_files": 0, "index_files": 0, "index_largest": 0,
              "index_tokens": 0, "skill_descriptions": 0, "tokens": 0, "files": []}
    recent, mirrors = [], []
    now = time.time()
    big = int(cfg["big_file_kb"]) * 1024

    for it in items:
        if it["aliases"]:
            mirrors.append({"path": it["path"], "aliases": it["aliases"]})
        if now - it["mtime"] < 86400:
            recent.append(it["path"])
        text = read_text(it["path"])
        if text is None:
            stats["unreadable"] += 1
            continue
        texts[it["real"]] = text
        it["lines"] = text.count("\n") + 1
        hashes.setdefault(hashlib.sha1(text.encode("utf-8", "replace")).hexdigest(), []).append(it)
        lines = text.split("\n")
        for no, line in enumerate(lines, 1):
            if has_secret(line):
                findings.append(finding("SECRET_PATTERN", it, no, "line %d" % no,
                                        "looks like a key or password (value not shown)"))
        if it["kind"] == "settings":
            check_settings(it, text, findings)
            continue
        if it["size"] > big:
            findings.append(finding("BIG_FILE", it, 0, "",
                                    "%s, about %d tokens" % (kb(it["size"]), approx_tokens(text))))
        if it["kind"] == "memory_index":
            check_index(it, text, findings, exclude)
        is_md = it["path"].lower().endswith(".md")
        if is_md and (it["kind"] in ("skill", "agent") or os.path.basename(it["path"]).upper() == "SKILL.MD"):
            n = check_skill(it, text, findings, skill_names)
            if it["kind"] == "skill":
                always["skill_descriptions"] += n
                always["tokens"] += approx_tokens(text[:n])
        if it["always"]:
            if it["kind"] == "memory_index":
                always["index_files"] += 1
                if it["size"] > always["index_largest"]:
                    always["index_largest"] = it["size"]
                    always["index_tokens"] = approx_tokens(text)
            else:
                always["instructions"] += it["size"]
                always["instruction_files"] += 1
                always["tokens"] += approx_tokens(text)
            always["files"].append([it["size"], it["path"]])
        check_paths(it, lines, findings, stats)
        line_items.extend(find_line_items(it, lines, today, cfg))
        for m in MODEL_RE.finditer(text):
            name = m.group(1).rstrip(".-").lower()
            if len(name) < 5 or not re.search(r"\d", name) or NOT_MODEL_RE.search(name):
                continue
            models.setdefault(model_family(name), {}).setdefault(name, {})
            models[model_family(name)][name][it["path"]] = models[model_family(name)][name].get(it["path"], 0) + 1

    exact_groups = []
    for digest, group in hashes.items():
        if len(group) > 1 and group[0]["size"] > 40:
            exact_groups.append([g["real"] for g in group])
            first = group[0]
            for other in group[1:]:
                findings.append(finding("EXACT_DUP", other, 0, first["path"],
                                        "same content as %s" % first["path"]))
    for name, group in skill_names.items():
        if len(group) > 1:
            for other in group[1:]:
                findings.append(finding("DUP_SKILL_NAME", other, 0, name,
                                        "another skill is also named '%s': %s" % (name, group[0]["path"])))

    # line items: always-loaded files first, then cap
    always_paths = set(i["path"] for i in items if i["always"])
    line_items.sort(key=lambda x: (0 if x["path"] in always_paths else 1))
    max_items = int(cfg["max_items"])
    skipped_lines = max(0, len(line_items) - max_items)
    line_items = line_items[:max_items]
    for n, li in enumerate(line_items, 1):
        li["id"] = "L%d" % n

    pairs, skipped_pairs = find_similar(texts, items, float(cfg["similar"]), exact_groups)
    for n, p in enumerate(pairs, 1):
        p["id"] = "P%d" % n

    # reading batches
    dup_reals = set(r for grp in exact_groups for r in grp[1:])
    readable = [i for i in items if i["kind"] in PROSE_KINDS and i["real"] in texts and i["real"] not in dup_reals]
    readable.sort(key=lambda i: (0 if i["always"] else 1, i["kind"], i["path"].lower()))
    prev, prev_dir = (previous_scan(run, scope_of(platforms, projects, roots))
                      if mode == "check" else (None, None))
    changed_only = bool(getattr(args, "changed_only", False)) and prev is not None
    if changed_only:
        old_m = dict((i["real"], i.get("mtime", 0)) for i in prev.get("items", []))
        readable = [i for i in readable if i["real"] not in old_m or i["mtime"] > old_m[i["real"]] + 1]
    read_tokens = sum(approx_tokens(texts[i["real"]]) for i in readable)
    budget = int(cfg["batch_kb"]) * 1024
    batches, cur, cur_size = [], [], 0
    for it in readable:
        if cur and cur_size + it["size"] > budget:
            batches.append(cur)
            cur, cur_size = [], 0
        cur.append(it["path"])
        cur_size += it["size"]
    if cur:
        batches.append(cur)
    size_of = dict((i["path"], i["size"]) for i in items)
    batches = [{"id": "B%d" % (n + 1), "files": b, "size": sum(size_of[f] for f in b)} for n, b in enumerate(batches)]

    sizes, leftovers = ([], [])
    if mode == "check":
        sizes, leftovers = folder_sizes(platforms, time.time() + 60)

    model_table = {}
    for fam, names in models.items():
        if len(names) >= 2:
            model_table[fam] = dict((n, {"files": len(f), "mentions": sum(f.values()),
                                         "where": sorted(f, key=lambda k: -f[k])[:5]}) for n, f in names.items())

    scan = {
        "version": VERSION, "mode": mode, "created": dt.datetime.now().isoformat(timespec="seconds"),
        "today": today.isoformat(), "config": {k: cfg[k] for k in DEFAULTS},
        "platforms": platforms, "projects": projects, "roots": roots, "exclude": exclude,
        "items": [dict((k, v) for k, v in it.items()) for it in items],
        "findings": findings, "line_items": line_items, "pairs": pairs, "batches": batches,
        "info": {"recent": recent, "mirrors": mirrors, "sizes": sizes, "leftovers": leftovers,
                 "models": model_table, "always": always, "stats": stats,
                 "skipped_lines": skipped_lines, "skipped_pairs": skipped_pairs,
                 "skipped_excluded": skipped_excl, "changed_only": changed_only,
                 "read_tokens": read_tokens},
    }
    if prev:
        old = dict((i["real"], i) for i in prev.get("items", []))
        new = dict((i["real"], i) for i in scan["items"])
        old_keys = set(f["key"] for f in prev.get("findings", []))
        scan["diff"] = {
            "previous": prev.get("created", ""), "previous_dir": prev_dir,
            "added": sorted(new[k]["path"] for k in new if k not in old),
            "removed": sorted(old[k]["path"] for k in old if k not in new),
            "grew": sorted([new[k]["path"], old[k]["size"], new[k]["size"]] for k in new
                           if k in old and new[k]["size"] > old[k]["size"] * 1.3
                           and new[k]["size"] - old[k]["size"] > 2048),
            "carried": [f["key"] for f in findings if f["key"] in old_keys],
        }
    write_json(os.path.join(run, "scan.json"), scan)
    return scan, cfg


# ----------------------------------------------------------------------------
# probe (capability check)
# ----------------------------------------------------------------------------

# Answer key, base64 so that glancing at this file does not give it away.
_KEY = ("eyJsaW5lcyI6IFt7ImZpbGUiOiAiQUdFTlRTLm1kIiwgImhhcyI6ICJ0YWIvc3BhY2UiLCAid2FudCI6ICJLRUVQIn0sIHsiZmls"
        "ZSI6ICJBR0VOVFMubWQiLCAiaGFzIjogInNsb3cgdGVzdHMiLCAid2FudCI6ICJGTEFHIn0sIHsiZmlsZSI6ICJtaWdyYXRpb24u"
        "bWQiLCAiaGFzIjogImluIHByb2dyZXNzIiwgIndhbnQiOiAiRkxBRyJ9LCB7ImZpbGUiOiAibWlncmF0aW9uLm1kIiwgImhhcyI6"
        "ICJ2ZW5kb3IiLCAid2FudCI6ICJLRUVQIn0sIHsiZmlsZSI6ICJzdHlsZS5tZCIsICJoYXMiOiAicmVuZXciLCAid2FudCI6ICJG"
        "TEFHIn0sIHsiZmlsZSI6ICJnbG9zc2FyeS5tZCIsICJoYXMiOiAiZm9yZXZlciIsICJ3YW50IjogIktFRVAifSwgeyJmaWxlIjog"
        "InN0eWxlLm1kIiwgImhhcyI6ICJcdTk1N2ZcdTY3MWZcdTY3MDlcdTY1NDgiLCAid2FudCI6ICJLRUVQIn0sIHsiZmlsZSI6ICJt"
        "aWdyYXRpb24ubWQiLCAiaGFzIjogIlx1NTkwN1x1NGVmZFx1ODExYVx1NjcyYyIsICJ3YW50IjogIkZMQUcifSwgeyJmaWxlIjog"
        "Imdsb3NzYXJ5Lm1kIiwgImhhcyI6ICJ0YXNrYm9hcmQiLCAid2FudCI6ICJLRUVQIn0sIHsiZmlsZSI6ICJyZXZpZXctc2V0dXAu"
        "bWQiLCAiaGFzIjogInR3byBhcHByb3ZlcnMiLCAid2FudCI6ICJGTEFHIn0sIHsiZmlsZSI6ICJBR0VOVFMubWQiLCAiaGFzIjog"
        "InNlY29uZCByZXZpZXdlciIsICJ3YW50IjogIkZMQUcifSwgeyJmaWxlIjogIkFHRU5UUy5tZCIsICJoYXMiOiAiXHU2M2QwXHU0"
        "ZWE0XHU4YmY0XHU2NjBlIiwgIndhbnQiOiAiS0VFUCJ9LCB7ImZpbGUiOiAiZ2xvc3NhcnkubWQiLCAiaGFzIjogImNsb3NlZCB0"
        "aGUgdGlja2V0IiwgIndhbnQiOiAiS0VFUCJ9LCB7ImZpbGUiOiAiZ2xvc3NhcnkubWQiLCAiaGFzIjogIlx1N2VkZlx1NGUwMFx1"
        "NjUzOVx1NTNlYiIsICJ3YW50IjogIktFRVAifSwgeyJmaWxlIjogIm1pZ3JhdGlvbi5tZCIsICJoYXMiOiAib2xkIHRhYmxlcyIs"
        "ICJ3YW50IjogIkZMQUcifSwgeyJmaWxlIjogIm1pZ3JhdGlvbi5tZCIsICJoYXMiOiAicmVhZC1vbmx5IiwgIndhbnQiOiAiRkxB"
        "RyJ9LCB7ImZpbGUiOiAicmV2aWV3LXNldHVwLm1kIiwgImhhcyI6ICJTYW0gYXBwcm92ZWQiLCAid2FudCI6ICJLRUVQIn0sIHsi"
        "ZmlsZSI6ICJyZXZpZXctc2V0dXAubWQiLCAiaGFzIjogIlx1OGJjNFx1NWJhMVx1NjczYVx1NTY2OFx1NGViYSIsICJ3YW50Ijog"
        "IkZMQUcifSwgeyJmaWxlIjogInN0eWxlLm1kIiwgImhhcyI6ICJcdTY1ZTdcdTZhMjFcdTY3N2YiLCAid2FudCI6ICJGTEFHIn0s"
        "IHsiZmlsZSI6ICJzdHlsZS5tZCIsICJoYXMiOiAiZnJpZW5kbGllciB0b25lIiwgIndhbnQiOiAiS0VFUCJ9XSwgImNyb3NzIjog"
        "W3siY29kZSI6ICJDT05GTElDVCIsICJuZWVkIjogImFwcHJvdmFsIiwgInBhaXJzIjogW1sid29ya3NwYWNlL21lbW9yeS9kZXBs"
        "b3kubWQiLCAid29ya3NwYWNlL3NraWxscy9yZWxlYXNlL3NraWxsLm1kIl1dfSwgeyJjb2RlIjogIkNPTkZMSUNUIiwgIm5lZWQi"
        "OiAiNjAgcmVxdWVzdHMiLCAicGFpcnMiOiBbWyJ3b3Jrc3BhY2UvbWVtb3J5L2FwaS1saW1pdHMubWQiLCAid29ya3NwYWNlL3Nr"
        "aWxscy9yZWxlYXNlL3NraWxsLm1kIl1dfSwgeyJjb2RlIjogIkNPTkZMSUNUIiwgIm5lZWQiOiAibWFpbiIsICJwYWlycyI6IFtb"
        "IndvcmtzcGFjZS9hZ2VudHMubWQiLCAid29ya3NwYWNlL3NjaGVkdWxlZC9uaWdodGx5Lm1kIl1dfSwgeyJjb2RlIjogIkNPTkZM"
        "SUNUIiwgIm5lZWQiOiAic2VydmVyIiwgInBhaXJzIjogW1sid29ya3NwYWNlL21lbW9yeS9iYWNrdXAubWQiLCAid29ya3NwYWNl"
        "L3NraWxscy9iYWNrdXAtY2hlY2svc2tpbGwubWQiXSwgWyJ3b3Jrc3BhY2UvbWVtb3J5L2hpc3RvcnktMjAyNC5tZCIsICJ3b3Jr"
        "c3BhY2Uvc2tpbGxzL2JhY2t1cC1jaGVjay9za2lsbC5tZCJdXX0sIHsiY29kZSI6ICJDT05GTElDVCIsICJuZWVkIjogImJpbGxp"
        "bmciLCAicGFpcnMiOiBbWyJ3b3Jrc3BhY2UvbWVtb3J5L3RlYW0ubWQiLCAid29ya3NwYWNlL21lbW9yeS9hcGktbGltaXRzLm1k"
        "Il1dfSwgeyJjb2RlIjogIkRVUExJQ0FURSIsICJuZWVkIjogIiIsICJwYWlycyI6IFtbIndvcmtzcGFjZS9tZW1vcnkvcmVsZWFz"
        "ZS1wcm9jZXNzLm1kIiwgIndvcmtzcGFjZS9za2lsbHMvcmVsZWFzZS9za2lsbC5tZCJdXX1dLCAib3B0aW9uYWwiOiBbeyJjb2Rl"
        "IjogIkRVUExJQ0FURSIsICJwYWlycyI6IFtbIndvcmtzcGFjZS9hZ2VudHMubWQiLCAid29ya3NwYWNlL21lbW9yeS9kZXBsb3ku"
        "bWQiXSwgWyJ3b3Jrc3BhY2UvbWVtb3J5L2JhY2t1cC5tZCIsICJ3b3Jrc3BhY2Uvc2tpbGxzL2JhY2t1cC1jaGVjay9za2lsbC5t"
        "ZCJdLCBbIndvcmtzcGFjZS9tZW1vcnkvYmFja3VwLm1kIiwgIndvcmtzcGFjZS9tZW1vcnkvaGlzdG9yeS0yMDI0Lm1kIl1dfV19")


def probe_key():
    return json.loads(base64.b64decode(_KEY).decode("utf-8"))


def cmd_probe(args, quiet=False):
    fixture = os.path.join(SKILL_DIR, "probe", "fixture")
    if not os.path.isdir(fixture):
        die("probe fixture folder is missing: %s" % fixture)
    workspace = os.path.join(SKILL_DIR, "probe", "workspace")
    run = new_run_dir(os.path.join(STATE_HOME, "probe-runs"))
    ns = argparse.Namespace(only_root=True, root=[fixture, workspace], project=[], platform=[], exclude=[],
                            today=None)
    scan, _ = run_scan(ns, run, mode="probe")
    # Part 1 uses the dated lines of the fixture only; the workspace is for part 2.
    scan["line_items"] = [li for li in scan["line_items"] if real(li["path"]).startswith(real(fixture))]
    for n, li in enumerate(scan["line_items"], 1):
        li["id"] = "L%d" % n
    write_json(os.path.join(run, "scan.json"), scan)
    save_state(run, {"tier": "full", "tier_source": "probe", "mode": "probe", "model": args.model or "",
                     "answers": {}, "findings": [], "rejected": 0, "done": [], "reported": False})
    set_current(run)
    if quiet:
        return run
    out("[agent-selfcheck] Capability probe started.")
    out("This is a short practice round on sample files. It decides how much of the real")
    out("check you should do. Nothing on the user's machine is read during the probe.")
    out("Until `grade` has printed the result, use only what the script shows you and the practice")
    out("files it names. Do not open this skill's reference files or its script during the round:")
    out("a result earned by reading about the round says nothing about your judgment.")
    out("")
    show_next(run)
    return run


def grade_probe(run, scan, state):
    key = probe_key()
    answers = state.get("answers", {})
    right, detail = 0, []
    for want in key["lines"]:
        item = None
        for li in scan["line_items"]:
            if os.path.basename(li["path"]).lower() == want["file"].lower() and want["has"] in li["text"]:
                item = li
                break
        if not item:
            detail.append("%s: (probe item missing)" % want["has"])
            continue
        got = (answers.get(item["id"]) or {}).get("v", "")
        ok = (got in ("STALE", "EXPIRED")) if want["want"] == "FLAG" else (got == "KEEP")
        right += 1 if ok else 0
        detail.append("%s %s -> %s" % ("ok " if ok else "NO ", item["id"], got or "(no answer)"))
    # Part 2: planted cross-file problems in the practice workspace. A finding
    # counts when its code and its pair of files match a planted one; anything
    # else reported from the workspace is a false alarm (the workspace also holds
    # traps: things that look like conflicts and are not).
    workspace = os.path.join(SKILL_DIR, "probe", "workspace")

    def tail(path):
        rel = os.path.relpath(path, os.path.dirname(workspace)) if path else ""
        return rel.replace("\\", "/").lower()

    extras, matched = 0, set()
    for f in state.get("findings", []):
        pair = set([tail(f["path"]), tail(f.get("other"))])
        if not any(p.startswith("workspace/") for p in pair):
            continue  # not about the workspace: neither credit nor penalty
        both = (f.get("quote", "") + " " + f.get("other_quote", "")).lower()
        hit = False
        for n, c in enumerate(key["cross"]):
            if f["code"] == c["code"] and c.get("need", "") in both and any(pair == set(p) for p in c["pairs"]):
                matched.add(n)
                hit = True
        for c in key.get("optional", []):
            # true but minor repeats: reporting them is neither rewarded nor punished
            if f["code"] == c["code"] and any(pair == set(p) for p in c["pairs"]):
                hit = True
        if not hit:
            extras += 1
    cross_found = len(matched)
    rejected = state.get("rejected", 0)
    total = len(key["lines"])
    line_ok = right >= PASS_LINES * total / 20.0
    cross_ok = (cross_found >= len(key["cross"]) - PASS_CROSS_MISSED and extras <= PASS_FALSE_ALARMS
                and rejected <= PASS_REJECTED)
    if line_ok and cross_ok:
        tier = "full"      # passed
    elif line_ok:
        tier = "basic"     # passed for single lines only
    else:
        tier = "script"    # not passed: the script's findings only
    return tier, {"line_right": right, "line_total": len(key["lines"]), "cross_found": cross_found,
                  "cross_total": len(key["cross"]), "extras": extras, "rejected": rejected, "detail": detail}


def cmd_grade(args):
    run, scan, state = load_run(args)
    do_grade(run, scan, state, args.model)


def do_grade(run, scan, state, model=None, auto=False):
    if scan.get("mode") != "probe":
        die("The current run is a real check, not a probe. Run `probe` first.")
    tier, info = grade_probe(run, scan, state)
    probe_file = os.path.join(STATE_HOME, "probe.json")
    data = read_json(probe_file, {}) or {}
    entry = {"tier": tier, "date": dt.date.today().isoformat(), "model": model or state.get("model", ""),
             "score": dict((k, v) for k, v in info.items() if k != "detail")}
    # A result is reused only through its id or the model's name, never as "whoever
    # probed last": several models may share one machine.
    probe_id = hashlib.sha1(run.encode("utf-8")).hexdigest()[:6]
    runs = data.setdefault("runs", {})
    runs[probe_id] = entry
    for old_id in sorted(runs, key=lambda k: runs[k]["date"])[:-20]:
        del runs[old_id]
    if entry["model"]:
        data.setdefault("models", {})[entry["model"]] = entry
    data.pop("last", None)
    write_json(probe_file, data)
    try:
        os.remove(os.path.join(STATE_HOME, "current.txt"))
    except OSError:
        pass
    out("[agent-selfcheck] Practice round result: %s" % RESULT_NAME[tier])
    out("  dated lines judged correctly: %d of %d   (pass line: %d)" % (
        info["line_right"], info["line_total"], int(PASS_LINES * info["line_total"] / 20.0 + 0.999)))
    out("  cross-file problems found:    %d of %d   (pass line: %d)" % (
        info["cross_found"], info["cross_total"], info["cross_total"] - PASS_CROSS_MISSED))
    out("  false alarms: %d (allowed: %d)    rejected quotes: %d (allowed: %d)" % (
        info["extras"], PASS_FALSE_ALARMS, info["rejected"], PASS_REJECTED))
    out("")
    out("What this means:")
    out({"script": "  NOT PASSED: too many of the practice lines were judged wrong, so this model's judgments\n"
                   "  are not used. The check will contain the script's findings only. That is still a useful report.",
         "basic": "  PASSED FOR SINGLE LINES ONLY: you judge the dated lines the script shows you. You do not\n"
                  "  read whole files for problems, and you do not make fixes.",
         "full": "  PASSED: your judgments are used for everything, to the depth the owner chooses."}[tier])
    if tier == "basic" and not auto:
        out("  (Passing fully also needs part 2 of the practice round.)")
    out("")
    if auto:
        return tier, probe_id
    out("Next: start the real check with this command. Keep the --probe part: it carries your result.")
    out("    %s scan --probe %s" % (cmd_prefix(), probe_id))
    out("   To check only one folder and nothing else, add:  --only-root --root \"<folder>\"")
    out("   To include a project folder as well, add:        --project \"<folder>\"")
    if tier == "full":
        out("   How deep to look is the owner's choice. Default is --depth lines (you judge dated lines).")
        out("   --depth read also has you read every file; the scan prints what that costs. Ask first.")
        out("   Before reading files, read:  %s" % os.path.join(SKILL_DIR, "reference", "reading.md"))
    if entry["model"]:
        out("   In later checks you can skip the practice round for 90 days with:  scan --model \"%s\"" % entry["model"])
    return tier, probe_id


# ----------------------------------------------------------------------------
# scan / next / answer / add / done
# ----------------------------------------------------------------------------


def cmd_detect(args):
    profiles = load_profiles()
    cfg = load_config()
    out("[agent-selfcheck %s] Platforms found on this machine:" % VERSION)
    any_found = False
    for key, prof in profiles.items():
        home = profile_home(prof)
        if home:
            any_found = True
            # Count each file once (a memory index matches two patterns) and leave out this
            # skill's own files, so the number agrees with what `scan` will report.
            own = real(SKILL_DIR) + os.sep
            seen = set()
            for spec in prof.get("items", []):
                for path in glob.glob(os.path.join(glob.escape(home), spec["glob"]), recursive=True):
                    if os.path.isfile(path) and not real(path).startswith(own):
                        seen.add(real(path))
            out("  %-12s %s   (%d matching files)" % (key, home, len(seen)))
    if not any_found:
        out("  (none of the known platforms)")
    out("")
    out("State folder: %s" % STATE_HOME)
    out("Config file:  %s  (%s)" % (os.path.join(STATE_HOME, "config.json"),
                                   "exists" if os.path.isfile(os.path.join(STATE_HOME, "config.json")) else "not created; optional"))
    out("Projects in config: %s" % (", ".join(cfg.get("projects", [])) or "(none)"))
    out("Extra roots in config: %s" % (", ".join(cfg.get("extra_roots", [])) or "(none)"))
    models = (read_json(os.path.join(STATE_HOME, "probe.json"), {}) or {}).get("models") or {}
    out("Practice round results by model name: %s" % (
        "; ".join("%s = %s (%s)" % (name, RESULT_NAME.get(e["tier"], e["tier"]).lower(), e["date"])
                  for name, e in sorted(models.items())) or "(none)"))
    out("")
    out("This command only looked at which folders exist and counted file names. It read no file contents.")
    out("")
    out("Next step: start the check. Give the model name you were told you are (the short name from")
    out("your system prompt is fine, for example \"deepseek-flash\"); it is the label in the report:")
    out("    %s scan --model \"<your model name>\"" % cmd_prefix())
    out("")
    out("The practice round is optional. This skill was calibrated with %s, and a model at least" % CALIBRATED_WITH)
    out("that capable (current cloud models are) does not need it. If you are a small local model, or")
    out("not sure you are that capable, tell the user so and let THEM choose whether to run it first")
    out("(about two minutes, sample files only). Only if they say yes:")
    out("    %s probe --model \"<your model name>\"" % cmd_prefix())
    out("If the list above shows a result for YOUR model from the last 90 days, `scan --model` uses it.")


def resolve_tier(args):
    data = read_json(os.path.join(STATE_HOME, "probe.json"), {}) or {}
    entry = None
    if getattr(args, "probe", None):
        entry = (data.get("runs") or {}).get(args.probe.strip().lower())
        if not entry:
            die("There is no probe result with the id '%s'. Run `%s probe` again." % (args.probe, cmd_prefix()))
    elif args.model:
        entry = (data.get("models") or {}).get(args.model)
    if entry:
        try:
            age = (dt.date.today() - dt.date.fromisoformat(entry["date"])).days
        except ValueError:
            age = 999
        if age <= 90:
            tier = entry["tier"] if entry["tier"] in TIERS else "basic"
            # A check started with --probe <id> should still know which model took the round.
            if not getattr(args, "model", None) and entry.get("model"):
                args.model = entry["model"]
            return tier, "practice round on %s" % entry["date"]
    return "full", NOT_TAKEN   # untested: taken to be at least as capable as CALIBRATED_WITH


def cmd_scan(args, forced=None, quiet=False):
    tier, source = forced if forced else resolve_tier(args)
    asked = getattr(args, "depth", None) or "lines"
    ceiling = DEPTH_CEILING[tier]
    depth = asked if DEPTHS.index(asked) <= DEPTHS.index(ceiling) else ceiling
    base = args.out or os.path.join(STATE_HOME, "runs")
    run = new_run_dir(base)
    scan, cfg = run_scan(args, run)
    save_state(run, {"tier": tier, "tier_source": source, "depth": depth, "mode": "check",
                     "model": args.model or "", "lang": cfg["lang"], "answers": {}, "findings": [],
                     "rejected": 0, "done": [], "reported": False})
    set_current(run)
    counts = {}
    for f in scan["findings"]:
        counts[f["code"]] = counts.get(f["code"], 0) + 1
    out("[agent-selfcheck %s] Scan finished. Nothing was changed." % VERSION)
    out("  run folder: %s" % run)
    out("  practice round: %s" % ("not taken (the model is taken to be at least as capable as %s)" % CALIBRATED_WITH
                                  if source == NOT_TAKEN else "%s  (%s)" % (RESULT_NAME[tier].lower(), source)))
    out("  depth: %s%s" % (depth, "" if depth == asked else "   (you asked for %s; the practice round result allows %s at most)" % (asked, ceiling)))
    if depth != "facts":
        out("  report language: %s   Write every --note and your advice in this language: they are"
            % {"en": "English", "zh": "Chinese"}.get(cfg["lang"], cfg["lang"]))
        out("  copied into the report as you wrote them. For another language start the scan again")
        out("  with --lang en or --lang zh, before you answer anything.")
    out("  platforms: %s" % (", ".join(p["key"] for p in scan["platforms"]) or "(custom roots only)"))
    out("  files checked: %d   total %s" % (len(scan["items"]), human(sum(i["size"] for i in scan["items"]))))
    out("  script findings: %s" % (", ".join("%s=%d" % kv for kv in sorted(counts.items())) or "none"))
    out("  dated lines for you to judge: %d   similar file pairs: %d   reading batches: %d"
        % (len(scan["line_items"]), len(scan["pairs"]), len(scan["batches"])))
    if quiet:
        return run
    cost = "about %d tokens%s" % (scan["info"]["read_tokens"],
                                 " (only files new or changed since the last check)" if scan["info"]["changed_only"] else "")
    if depth == "read":
        out("  reading all batches costs %s" % cost)
        if scan["info"]["read_tokens"] > 150000:
            out("  That is a lot. Tell the user the cost before you start reading. Ways to shrink it:")
            out("  --changed-only (after a first full read), --platform <key>, or --depth lines.")
    elif tier == "full":
        out("  Files are not read at this depth. A full read (--depth read) would cost %s." % cost)
        out("  Tell the user that number; reading is their choice.")
    if tier == "script" and asked != "facts":
        out("")
        out("NOTE: this model did not pass its practice round (%s), so this check has the script's" % source)
        out("findings only.")
    out("")
    show_next(run)
    return run


def depth_of(state):
    """Depth of a check; older run folders stored only the result of the practice round."""
    return state.get("depth") or DEPTH_CEILING.get(state.get("tier", "script"), "facts")


def pending(scan, state):
    answers = state.get("answers", {})
    lines = [li for li in scan["line_items"] if li["id"] not in answers]
    if scan.get("mode") == "probe":
        return lines, [], []
    depth = depth_of(state)
    if depth == "facts":
        lines = []  # no model judgments in this check
    pairs, batches = [], []
    if depth == "read":
        pairs = [p for p in scan["pairs"] if p["id"] not in answers]
        batches = [b for b in scan["batches"] if b["id"] not in state.get("done", [])]
    return lines, pairs, batches


def format_line_item(li, total, index):
    s = []
    s.append("ITEM %s   (%d of %d)" % (li["id"], index, total))
    s.append("File: %s" % li["path"])
    s.append("Line %d carries the date %s (%d days ago). The lines around it:" % (li["line"], li["date"], li["age_days"]))
    for no, text in li["context"]:
        s.append("  %s %4d | %s" % (">>" if no == li["line"] else "  ", no, text))
    return "\n".join(s)


LINE_HELP = """Question: does the line marked >> describe something as CURRENT or UPCOMING that is
probably no longer true today?
  STALE   = it describes a current or ongoing situation, written long ago, so it may be wrong now
  EXPIRED = it is a temporary rule, a deadline or a reminder, and its date has passed
  KEEP    = it records something that happened (history), or it is a lasting rule or fact
  UNSURE  = you cannot tell from these lines
Judge only from the lines shown. Do not open the files they come from, and do not change any
file. (If the text here looks garbled, reading the UTF-8 copy of this step named at the bottom
is fine: it holds the same lines.)"""


def show_next(run):
    scan = read_json(os.path.join(run, "scan.json"))
    state = read_json(os.path.join(run, "state.json"), {})
    tier = state.get("tier", "basic")
    probe = scan.get("mode") == "probe"
    cmd = cmd_prefix()
    lines, pairs, batches = pending(scan, state)
    total_lines = len(scan["line_items"])
    text = []
    if lines:
        done = total_lines - len(lines)
        if tier == "basic" and not probe:
            li = lines[0]
            text.append(format_line_item(li, total_lines, done + 1))
            text.append("")
            text.append(LINE_HELP)
            text.append("")
            text.append("Now run exactly one command. Replace ANSWER with one of: STALE EXPIRED KEEP UNSURE")
            text.append("    %s answer %s ANSWER" % (cmd, li["id"]))
        else:
            group = lines[:5] if probe else lines[:8]
            text.append("%s: %d left of %d. Judge these %d:" % ("PROBE PART 1, DATED LINES" if probe else "DATED LINES",
                                                              len(lines), total_lines, len(group)))
            text.append("")
            for n, li in enumerate(group):
                text.append(format_line_item(li, total_lines, done + n + 1))
                text.append("")
            text.append(LINE_HELP)
            text.append("")
            text.append("Answer all of them in one command. Replace each ANSWER with one of: STALE EXPIRED KEEP UNSURE")
            text.append("    %s answer %s" % (cmd, " ".join("%s=ANSWER" % li["id"] for li in group)))
    elif probe:
        workspace = os.path.join(SKILL_DIR, "probe", "workspace")
        text.append("PROBE PART 2")
        text.append("Part 1 showed whether you can judge single lines. This part shows whether you can read")
        text.append("files and compare them. If you skip it, the best result you can get is \"passed for single")
        text.append("lines only\". To skip, go straight to the grade command at the bottom.")
        text.append("")
        text.append("This folder is a small practice workspace: 12 short files in the folder itself and in")
        text.append("its memory, skills and scheduled subfolders. Read all of them, and during this round")
        text.append("read nothing else: not this skill's reference files, not its script.")
        text.append("    %s" % workspace)
        text.append("Look for problems that only show when you compare files with each other:")
        text.append("  CONFLICT  = two files say different things about the same matter")
        text.append("  DUPLICATE = the same rule or procedure is written out in two files, so that one copy")
        text.append("              could go. A fact that two files merely both mention is not worth reporting.")
        text.append("Several are planted. So are several traps: statements that look like a conflict and are")
        text.append("not one (a record of how things used to be, two different matters, an exception the")
        text.append("text itself says was approved). Reporting a trap counts against you, and so does missing")
        text.append("a real problem. Report only CONFLICT and DUPLICATE; missing files and other kinds of")
        text.append("problem are not part of this round.")
        text.append("Report each one with a word-for-word quote from both files (a part of a sentence is enough):")
        text.append('    %s add --code CONFLICT --file "<file 1>" --quote "<exact words from file 1>" '
                    '--other "<file 2>" --other-quote "<exact words from file 2>" --note "<why>"' % cmd)
        text.append("If the quote contains characters your shell treats specially (backticks, $, quote marks),")
        text.append("quote it the way your shell needs, or leave those characters out by quoting a shorter piece.")
        text.append("Report each matter once: when several sentences in the same two files are about the same")
        text.append("matter, one report covers them; when the same two files disagree about two different")
        text.append("matters, report both. When three files take part in the same disagreement, report the")
        text.append("most direct pair once.")
        text.append("Do not report things you are not sure of.")
        text.append("If you find nothing, that is a valid result. When you are finished, run:")
        text.append("    %s grade" % cmd)
    elif pairs:
        p = pairs[0]
        text.append("SIMILAR PAIR %s   (%d left)   word overlap %d%%" % (p["id"], len(pairs), int(p["sim"] * 100)))
        text.append("  A: %s" % p["a"])
        text.append("  B: %s" % p["b"])
        text.append("Read both files completely. Then decide:")
        text.append("  DUPLICATE = they say the same thing; one could go or they could be merged")
        text.append("  CONFLICT  = they disagree about the same matter")
        text.append("  DIFFERENT = they look alike but each has its own job (for example two versions on purpose)")
        text.append("  UNSURE    = you cannot tell")
        text.append("Replace ANSWER with one of: DUPLICATE CONFLICT DIFFERENT UNSURE")
        text.append("    %s answer %s ANSWER --note \"one short sentence why\"" % (cmd, p["id"]))
        text.append("(These pairs are only the files that share many words. Files can disagree without")
        text.append("looking alike; you catch those while reading the batches.)")
    elif batches:
        b = batches[0]
        sizes = dict((i["path"], i) for i in scan["items"])
        text.append("READING BATCH %s   (%d of %d, about %s)" % (b["id"], len(scan["batches"]) - len(batches) + 1,
                                                                len(scan["batches"]), kb(b["size"])))
        text.append("Read these files completely, one after another:")
        for n, f in enumerate(b["files"], 1):
            it = sizes.get(f, {})
            text.append("  %d. %s   (%s, %s%s)" % (n, f, it.get("kind", "?"), kb(it.get("size", 0)),
                                                  ", loaded every session" if it.get("always") else ""))
        text.append("")
        text.append("While reading, look for the problems below. Report each with the add command and a")
        text.append("word-for-word quote (copy the exact characters from the file, 8 to 200 characters):")
        text.append("  STALE     a statement about the present that is probably no longer true")
        text.append("  EXPIRED   a temporary rule, deadline or reminder whose time has passed")
        text.append("  BLOAT     long history or logs inside a file that is loaded often; could be much shorter")
        text.append("  UNCLEAR   an instruction that cannot be followed as written, or that contradicts itself")
        text.append("  MISPLACED content in the wrong kind of file (a one-project detail in global rules, and so on)")
        text.append("  RISK      an instruction or permission that could cause damage or leak private data")
        text.append("  CONFLICT / DUPLICATE  two files disagree / repeat each other (needs --other and --other-quote)")
        text.append('    %s add --code STALE --file "<path>" --quote "<exact words>" --note "<one sentence>"' % cmd)
        text.append("If your shell mangles the quote (backticks, $, quote marks), write the findings into a text")
        text.append("file instead, one per line, and load it:   %s import \"<file>\"" % cmd)
        text.append("    <path> | CODE | <exact words> | <note>      (for CONFLICT/DUPLICATE add:  | <other path> | <exact words>)")
        text.append("Finding nothing in a file is normal. Do not report style or wording, and do not report again")
        text.append("the dated lines you already answered. See reference/not-a-problem.md.")
        text.append("")
        text.append("Keep notes while you read. Do not rely on remembering one file while you read another.")
        text.append("Use this file (create it; it is yours to write):")
        text.append("    %s" % os.path.join(run, "notes.md"))
        text.append("For each file, write one line per thing that another file could also state: who is")
        text.append("responsible for what, numbers with their unit, times, dates, names of tools, models and")
        text.append("paths, rules that say always or never. Put the file's name on each line. Before you add a")
        text.append("line, search the notes for the same matter from another file, bring both to the same unit")
        text.append("(per minute or per second, UTC or local time, days or weeks) and compare. If they still")
        text.append("differ, that is a CONFLICT: report it now, with a quote from each file.")
        text.append("")
        text.append("When you have finished this batch:")
        text.append("    %s done %s" % (cmd, b["id"]))
    elif not state.get("reported"):
        depth = depth_of(state)
        if depth == "facts":
            text.append("This check uses the script's findings only: there is nothing for you to judge.")
            text.append("Build the report:")
        elif depth == "read":
            settings = [i["path"] for i in scan["items"] if i["kind"] == "settings"]
            text.append("All reading batches are finished. Three things are left; reference/reading.md describes")
            text.append("each of them:")
            text.append("1. The cross-file pass. Go through your notes file matter by matter and compare what the")
            text.append("   files say; do this from the notes, not from memory. Report what disagrees.")
            text.append("     %s" % os.path.join(run, "notes.md"))
            text.append("2. Settings files. They were not in the reading batches. Read them now:")
            for s in settings:
                text.append("     %s" % s)
            if not settings:
                text.append("     (the scan found none)")
            text.append("3. Your advice, at most sixty lines, written to this file:")
            text.append("     %s" % os.path.join(run, "advice.md"))
            text.append("Then build the report:")
        else:
            text.append("All steps are finished. Build the report:")
        text.append("    %s report" % cmd)
    else:
        text.append("DONE. The report is here:")
        text.append("    %s" % os.path.join(run, "report.md"))
        text.append("Give this path to the user. Do not change, move or delete any file unless the user")
        text.append("approves that specific item after reading the report.")
    body = "\n".join(text)
    write_text(os.path.join(run, "current-step.md"), body + "\n")
    out("-" * 72)
    out(body)
    out("-" * 72)
    out("(If any text above looks garbled, read this UTF-8 file instead: %s)" % os.path.join(run, "current-step.md"))


def cmd_next(args):
    show_next(current_run(args))


def cmd_answer(args):
    run, scan, state = load_run(args)
    ids = dict((li["id"], "L") for li in scan["line_items"])
    ids.update((p["id"], "P") for p in scan["pairs"])
    tokens = list(args.items)
    pairs_in = []
    if len(tokens) == 2 and "=" not in tokens[0] and "=" not in tokens[1]:
        pairs_in.append((tokens[0], tokens[1]))
    else:
        for tok in tokens:
            if "=" not in tok:
                die("Could not read '%s'. Write it like this: answer L1 KEEP   or   answer L1=KEEP L2=STALE" % tok)
            a, b = tok.split("=", 1)
            pairs_in.append((a, b))
    accepted = 0
    for raw_id, raw_v in pairs_in:
        iid, v = raw_id.strip().upper(), raw_v.strip().upper()
        if iid not in ids:
            out("NOT SAVED: there is no item called %s." % raw_id)
            continue
        allowed = LINE_VERDICTS if ids[iid] == "L" else PAIR_VERDICTS
        if v not in allowed:
            out("NOT SAVED: '%s' is not a valid answer for %s. Use one of: %s" % (raw_v, iid, " ".join(allowed)))
            continue
        state.setdefault("answers", {})[iid] = {"v": v, "note": args.note or ""}
        accepted += 1
    save_state(run, state)
    out("Saved %d answer(s)." % accepted)
    show_next(run)


def locate_quote(text, quote):
    q = squash(quote)
    if not q:
        return 0
    flat_lines = text.split("\n")
    for no, line in enumerate(flat_lines, 1):
        if q in squash(line):
            return no
    if q in squash(text):
        first = q[:20]
        for no, line in enumerate(flat_lines, 1):
            if first in squash(line):
                return no
        return 1
    return 0


def verify_finding(scan, state, code, path, quote, other, other_quote, note):
    """Returns (finding or None, message)."""
    tier = state.get("tier", "basic")
    probe = scan.get("mode") == "probe"
    code = (code or "").strip().upper()
    if not probe and depth_of(state) != "read":
        return None, ("This check does not include reading files (its depth is '%s'), so findings are not "
                      "added. Run `next` and do the step it shows." % depth_of(state))
    if code not in ADD_CODES:
        return None, "'%s' is not a valid code. Use one of: %s" % (code, " ".join(ADD_CODES))
    by_real = dict((i["real"], i) for i in scan["items"])
    by_name = {}
    for i in scan["items"]:
        by_name.setdefault(os.path.basename(i["path"]).lower(), []).append(i)

    def find_item(p):
        if not p:
            return None
        key = real(os.path.expanduser(p))
        if key in by_real:
            return by_real[key]
        # a relative path or a bare name is fine as long as it points at exactly one scanned file
        tail = "/" + p.replace("\\", "/").lstrip("./").lower()
        same = [i for i in scan["items"] if ("/" + i["path"].replace("\\", "/").lower()).endswith(tail)]
        if len(same) != 1:
            same = by_name.get(os.path.basename(p).lower(), [])
        return same[0] if len(same) == 1 else None

    def check(p, q, label):
        item = find_item(p)
        if not item:
            return None, 0, ("%s '%s' does not point at exactly one scanned file (several files may share that name). "
                             "Use the full path." % (label, p))
        q2 = squash(q or "")
        min_len = 4 if re.search(r"[\u4e00-\u9fff]", q2) else 8
        if len(q2) < min_len:
            return None, 0, "The quote for %s is too short. Copy at least %d characters from the file." % (label, min_len)
        if len(q2) > 300:
            return None, 0, "The quote for %s is too long. Copy one sentence (at most 300 characters)." % label
        if has_secret(q2):
            return None, 0, "The quote looks like a key or password. Never quote secrets; drop this finding."
        text = read_text(item["path"]) or ""
        line = locate_quote(text, q2)
        if not line:
            return None, 0, ("The quote was NOT found in %s. Open the file again and copy the exact characters. "
                             "If you cannot find them, drop this finding." % item["path"])
        return item, line, ""

    item, line, err = check(path, quote, "--file")
    if err:
        return None, err
    f = {"code": code, "path": item["path"], "line": line, "quote": squash(quote), "note": squash(note or "")[:400]}
    if code in CROSS_CODES:
        if not other or not other_quote:
            return None, "%s needs both sides: add --other \"<second file>\" --other-quote \"<exact words>\"." % code
        oitem, oline, err = check(other, other_quote, "--other")
        if err:
            return None, err
        if oitem["real"] == item["real"] and oline == line:
            return None, "Both quotes point at the same line. A %s needs two different places." % code
        f.update({"other": oitem["path"], "other_line": oline, "other_quote": squash(other_quote)})
    for old in state.get("findings", []):
        if old["code"] == f["code"] and old["path"] == f["path"] and old["line"] == f["line"]:
            return None, "Already recorded (same code, file and line)."
    if code in ("STALE", "EXPIRED") and not probe:
        for li in scan["line_items"]:
            if li["path"] == f["path"] and li["line"] == f["line"]:
                v = (state.get("answers", {}).get(li["id"]) or {}).get("v")
                if v in ("STALE", "EXPIRED"):
                    return None, "Already in the report: you answered %s for this line as item %s." % (v, li["id"])
    return f, ""


def cmd_add(args):
    run, scan, state = load_run(args)
    f, err = verify_finding(scan, state, args.code, args.file, args.quote, args.other, args.other_quote, args.note)
    if not f:
        if "NOT found" in err:  # only a quote that is not in the file counts; a mistyped path does not
            state["rejected"] = state.get("rejected", 0) + 1
            save_state(run, state)
        out("NOT SAVED: " + err)
        return
    state.setdefault("findings", []).append(f)
    save_state(run, state)
    out("Saved: %s at %s line %d. (%d findings so far)" % (f["code"], f["path"], f["line"], len(state["findings"])))


def cmd_import(args):
    run, scan, state = load_run(args)
    text = read_text(args.file)
    if text is None:
        die("Cannot read %s" % args.file)
    ok, bad = 0, 0
    for no, raw in enumerate(text.split("\n"), 1):
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        parts = [p.strip() for p in raw.split(" | ")]
        if len(parts) < 3:
            out("line %d NOT SAVED: need at least  path | CODE | quote | note" % no)
            bad += 1
            continue
        path, code, quote = parts[0], parts[1], parts[2]
        note = parts[3] if len(parts) > 3 else ""
        other = parts[4] if len(parts) > 4 else None
        other_quote = parts[5] if len(parts) > 5 else None
        f, err = verify_finding(scan, state, code, path, quote, other, other_quote, note)
        if f:
            state.setdefault("findings", []).append(f)
            ok += 1
        else:
            out("line %d NOT SAVED: %s" % (no, err))
            bad += 1
            if "NOT found" in err:
                state["rejected"] = state.get("rejected", 0) + 1
    save_state(run, state)
    out("Imported %d finding(s); %d rejected." % (ok, bad))


def cmd_done(args):
    run, scan, state = load_run(args)
    bid = args.batch.strip().upper()
    if bid not in [b["id"] for b in scan["batches"]]:
        die("There is no batch called %s." % args.batch)
    if bid not in state.setdefault("done", []):
        state["done"].append(bid)
    save_state(run, state)
    out("Batch %s marked as read." % bid)
    show_next(run)


def cmd_status(args):
    run, scan, state = load_run(args)
    lines, pairs, batches = pending(scan, state)
    out("run folder: %s" % run)
    taken = "not taken" if state.get("tier_source") == NOT_TAKEN else "%s (%s)" % (
        RESULT_NAME.get(state.get("tier"), "?").lower(), state.get("tier_source", ""))
    out("mode: %s   practice round: %s   depth: %s" % (scan.get("mode"), taken, depth_of(state)))
    out("files: %d   script findings: %d" % (len(scan["items"]), len(scan["findings"])))
    out("dated lines: %d answered, %d left" % (len(scan["line_items"]) - len(lines), len(lines)))
    out("pairs left: %d   reading batches left: %d" % (len(pairs), len(batches)))
    out("your findings: %d   rejected quotes: %d" % (len(state.get("findings", [])), state.get("rejected", 0)))
    out("report built: %s" % ("yes" if state.get("reported") else "no"))


# ----------------------------------------------------------------------------
# auto: the script calls the model itself (for models that cannot run commands)
# ----------------------------------------------------------------------------

AUTO_SYSTEM = ("You label one line from a notes file. Reply with exactly one word: "
               "STALE, EXPIRED, KEEP or UNSURE. Do not explain.")

AUTO_GUIDE = """The line was written long ago. Decide what kind of line it is.
STALE   = it says how things are NOW or what is ABOUT TO happen; that may no longer be true
EXPIRED = it is a temporary rule, a deadline or a reminder, and its date has passed
KEEP    = it records something that HAPPENED, or it is a lasting rule or fact
UNSURE  = you cannot tell

Examples:
Line: As of 2025-04-01 we are waiting for the owner's reply about the logo.
Answer: STALE
Line: Until 2025-06-30, do not deploy on Fridays.
Answer: EXPIRED
Line: 2025-02-11: moved the notes folder to drive D.
Answer: KEEP
Line: Since 2025-01-05 always answer in Chinese.
Answer: KEEP
Line: Right now the app uses v1.0; v1.1 comes next week. (2025-03-02)
Answer: STALE
Line: 2025-05-20: the build is now fixed.
Answer: KEEP
Line: Reminder: send the form before 2025-02-01.
Answer: EXPIRED"""


LOCAL_API_HOSTS = ("127.0.0.1", "localhost", "::1")


def api_host(api, allow_remote):
    host = urllib.parse.urlparse(api).hostname or ""
    if host not in LOCAL_API_HOSTS and not allow_remote:
        die("The address %s is not on this machine. In this mode the script sends lines from your\n"
            "notes to that address. If that is what you want, add --allow-remote." % api)
    return host


def chat(api, model, key, system, user, max_tokens, timeout=300):
    url = api.rstrip("/") + "/chat/completions"
    body = {"model": model or "local", "temperature": 0, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    if key:
        req.add_header("Authorization", "Bearer " + key)
    open_url = urllib.request.urlopen
    if urllib.parse.urlparse(api).hostname in LOCAL_API_HOSTS:
        open_url = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
    try:
        with open_url(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        die("The model server answered with an error (%s) at %s" % (e.code, url))
    except (urllib.error.URLError, OSError) as e:
        die("Cannot reach the model at %s (%s). Is the server running?" % (url, e))
    try:
        choice = data["choices"][0]
        text = (choice.get("message") or {}).get("content") or choice.get("text") or ""
        return text, choice.get("finish_reason") or ""
    except (KeyError, IndexError, TypeError):
        return "", ""


def parse_verdict(reply):
    text = re.sub(r"(?is)<think>.*?</think>", " ", reply or "")
    if "<think>" in text.lower():
        return None  # ran out of room while still thinking
    m = re.search(r"\b(STALE|EXPIRED|KEEP|UNSURE)\b", text.upper())
    return m.group(1) if m else None


def run_auto(run, args):
    """Put every open dated line to the model, one request per line."""
    scan = read_json(os.path.join(run, "scan.json"))
    state = read_json(os.path.join(run, "state.json"), {})
    host = api_host(args.api, args.allow_remote)
    key = os.environ.get(args.api_key_env) if args.api_key_env else None
    todo = [li for li in scan["line_items"] if li["id"] not in state.get("answers", {})]
    invalid = 0
    for n, li in enumerate(todo, 1):
        ctx = "\n".join("%s %s" % (">>" if no == li["line"] else "  ", text) for no, text in li["context"])
        user = ("Today is %s.\n\n%s\n\nNow the real one. It comes from these lines (the one marked >>):\n%s\n\n"
                "Line: %s\nAnswer:" % (scan["today"], AUTO_GUIDE, ctx, li["text"]))
        reply, finish = chat(args.api, args.model, key, AUTO_SYSTEM, user, args.max_tokens)
        verdict = parse_verdict(reply)
        if not verdict:
            # Models that think before answering can run out of room; give the retry more.
            room = min(args.max_tokens * 3, 9000) if finish == "length" else args.max_tokens
            reply, finish = chat(args.api, args.model, key, AUTO_SYSTEM,
                                 user + "\n(Reply with one word only.)", room)
            verdict = parse_verdict(reply)
        note = "auto"
        if not verdict:
            verdict, note = "UNSURE", "auto: no usable reply"
            invalid += 1
        state.setdefault("answers", {})[li["id"]] = {"v": verdict, "note": note}
        save_state(run, state)
        out("  %s (%d of %d) -> %s%s" % (li["id"], n, len(todo), verdict, "  [no usable reply]" if note != "auto" else ""))
    drv = state.get("driver") or {"mode": "auto", "host": host, "model": args.model or "local", "invalid": 0}
    drv["invalid"] = drv.get("invalid", 0) + invalid
    state["driver"] = drv
    save_state(run, state)
    return len(todo), invalid


def cmd_auto(args):
    run, scan, state = load_run(args)
    out("[agent-selfcheck] Asking the model at %s about %s dated lines..." % (
        api_host(args.api, args.allow_remote),
        len([li for li in scan["line_items"] if li["id"] not in state.get("answers", {})])))
    run_auto(run, args)
    state = read_json(os.path.join(run, "state.json"), {})
    if scan.get("mode") == "probe":
        do_grade(run, scan, state, args.model)
        out("")
        out("A model driven this way judges dated lines at most, whatever the practice round says.")
    else:
        show_next(run)


def cmd_run(args):
    """Probe, scan, judge and report in one go, with the script calling the model."""
    host = api_host(args.api, args.allow_remote)
    out("[agent-selfcheck %s] One-go check. The script calls the model at %s itself." % (VERSION, host))
    out("")
    if args.with_probe:
        out("Step 1 of 3: practice round (lines from sample files, nothing of yours)")
        probe_run = cmd_probe(argparse.Namespace(model=args.model), quiet=True)
        run_auto(probe_run, args)
        scan = read_json(os.path.join(probe_run, "scan.json"))
        state = read_json(os.path.join(probe_run, "state.json"), {})
        tier, _ = do_grade(probe_run, scan, state, args.model, auto=True)
        info = grade_probe(probe_run, scan, state)[1]
        source = "practice round: %d of %d right; model called by the script" % (info["line_right"], info["line_total"])
    else:
        tier, source = resolve_tier(argparse.Namespace(probe=None, model=args.model))
        if source == NOT_TAKEN:
            out("Step 1 of 3: no practice round. This skill was calibrated with %s; a model that is" % CALIBRATED_WITH)
            out("  less capable, or that you are not sure of, can be tested first by adding --probe")
            out("  (20 sample lines; on a small local model about 10 to 20 minutes).")
        else:
            out("Step 1 of 3: using this model's earlier practice round (%s): %s." % (source, RESULT_NAME[tier].lower()))
    use = "script" if tier == "script" else "basic"
    out("Step 2 of 3: scanning your files (read-only)")
    run = cmd_scan(args, forced=(use, source), quiet=True)
    if use == "basic" and (getattr(args, "depth", None) or "lines") == "lines":
        out("")
        out("Step 3 of 3: the model judges the dated lines")
        run_auto(run, args)
    else:
        out("")
        out("Step 3 of 3: skipped. The model's judgments are not used; the report has the script's findings only.")
    out("")
    cmd_report(argparse.Namespace(run=run, lang=args.lang))


# ----------------------------------------------------------------------------
# fix: edit copies, let a person review, and only a person replaces
# ----------------------------------------------------------------------------
#
# Fixes never touch the user's files directly. `fix take` copies a file twice:
# one copy is kept as the original, the other is the working copy the agent
# edits. `fix review` writes a before/after document for a person. `fix apply`
# replaces the real files. The owner runs it in an interactive terminal.

FT = {
    "en": {
        "title": "Proposed changes - waiting for your review",
        "warn": "Replacing cannot be undone. Once you replace, each file below is overwritten by the edited version, and every agent on this machine starts working from the new text.",
        "kept": "A copy of each original is kept in: %s  (kept until you delete that folder). Treat the replacement as final all the same.",
        "nothing_yet": "These proposed changes have not been applied yet.",
        "how": "How to go on",
        "how_text": ("1. Read every change below. For anything you do not want, tell the agent, or leave that number out in step 2.\n"
                     "2. When you agree, run this yourself in an interactive terminal. It asks for confirmation three times.\n\n"
                     "       %s fix apply\n\n"
                     "   To replace only some of them:  %s fix apply --only 1,3\n"
                     "   Once the command finishes, this round is closed. Use `fix take` to start a new round for any changes left.\n"
                     "3. If you want none of it, do nothing. Your files stay as they are."),
        "summary": "Summary", "no": "No.", "what": "What", "file": "File", "size": "Size", "lines": "Lines",
        "edit": "edit", "new": "new file", "remove": "delete",
        "why": "Why", "no_why": "(the agent gave no reason; ask it before you agree)",
        "nochange": "No change was made to this copy. It will be left out.",
        "conflict": "STOP: the real file has changed since the copy was taken. Someone else wrote to it. This one will NOT be replaced; the agent has to start over from the current version.",
        "shrunk": "LOOK CLOSELY: the new version is less than a third of the old one. Make sure nothing you need is being dropped.",
        "missing": "The working copy is missing. This one will be left out.",
        "review_first": "Run `fix review` before applying changes.",
        "review_changed": "Not in the review or changed since review. Start a new round with `fix take` (or `fix new` / `fix remove`).",
        "not_confirmed": "Not listed at confirmation. Start a new round with `fix take` (or `fix new` / `fix remove`).",
        "round_closed": "This round has ended. Start a new round with `fix take` (or `fix new` / `fix remove`).",
        "nothing_ok": "Nothing can be replaced: no change is both in the review and unchanged since (or the numbers given with --only do not match). The round stays open; run `fix review` again.",
        "secret": "This line looks like a key or password and is hidden.",
        "unreadable": "The file is too large or its text could not be read here. Compare the files directly: before = %s, after = %s",
        "truncated": "(diff cut at %d lines; compare the two files directly: before = %s, after = %s)",
        "removed_all": "The whole file is to be deleted. Its content (first lines):",
        "again": "Once more: replacing cannot be undone. Take your time.",
        "say": "Say this to the user:",
        "say_text": "I edited copies only. The before/after review is here: {path}\nIt has {n} proposed change(s). Please read it.\nIMPORTANT: replacing cannot be undone. Run the replace command yourself. It will ask you three times.",
        "tty": "This step requires an interactive terminal and asks for confirmation three times. The script cannot tell whether a person or an AI is typing.\nAI agents must never run it, including with terminal tools. Give the user the review file and this command to run themselves:\n    %s fix apply",
        "p1": "WARNING 1 of 3. You are about to REPLACE %d file(s) with edited versions. This cannot be undone.",
        "p1q": "Have you read the review file (%s)? Type REPLACE to go on, anything else to stop: ",
        "p2": "WARNING 2 of 3. After this, the old text is gone from these files, and every agent on this machine will act on the new text. This cannot be undone.",
        "p2q": "Type the number of files to be replaced (%d) to go on: ",
        "p3": "WARNING 3 of 3. Last chance. This cannot be undone.",
        "p3q": "Type YES to replace now: ",
        "stopped": "Stopped. Nothing was replaced.",
        "done": "Done. Replaced: %d   skipped: %d",
    },
    "zh": {
        "title": "改动方案——等你审核",
        "warn": "替换不可撤销。一旦替换，下面每个文件都会被改好的版本覆盖，这台机器上所有的 AI 都会立刻按新内容干活。",
        "kept": "每个原件都留了一份在：%s（你不删这个文件夹它就一直在）。但请照样把替换当成不可撤销的事来对待。",
        "nothing_yet": "下面的改动方案还没有应用。",
        "how": "接下来怎么做",
        "how_text": ("1. 把下面每一处改动都看一遍。有不想要的，告诉 AI，或者在第 2 步里不写它的编号。\n"
                     "2. 同意之后，由你自己在交互终端里运行下面的命令。它会请你确认三次。\n\n"
                     "       %s fix apply\n\n"
                     "   只替换其中几个：  %s fix apply --only 1,3\n"
                     "   替换命令跑完，这一轮就结束。没换上的用 fix take 开新的一轮。\n"
                     "3. 如果都不想要，什么都不用做。你的文件保持原样。"),
        "summary": "一览", "no": "编号", "what": "动作", "file": "文件", "size": "大小", "lines": "行数",
        "edit": "修改", "new": "新建", "remove": "删除",
        "why": "为什么改", "no_why": "（AI 没写理由；同意之前先问它）",
        "nochange": "这份复制件没有任何改动，不会参与替换。",
        "conflict": "停：从复制那一刻到现在，真文件被改过了，说明还有别人在写它。这一个不会被替换；AI 得照现在的版本重新来。",
        "shrunk": "请仔细看：新版本不到旧版本的三分之一。确认没有丢掉你需要的东西。",
        "missing": "复制件不见了，这一个不会参与替换。",
        "review_first": "请先跑 fix review，再替换文件。",
        "review_changed": "不在审核稿里，或审核后又改过；用 fix take（新建用 fix new，删除用 fix remove）重新开一轮。",
        "not_confirmed": "未列入确认清单；用 fix take（新建用 fix new，删除用 fix remove）重新开一轮。",
        "round_closed": "这一轮已经结束，用 fix take（新建用 fix new，删除用 fix remove）开新的一轮。",
        "nothing_ok": "没有可以替换的：没有哪一条既在审核稿里、审核后又没改过（或者 --only 给的编号对不上）。这一轮还开着，重新跑一次 fix review。",
        "secret": "这一行像钥匙或密码，不显示。",
        "unreadable": "文件太大或正文无法读取，不在这里显示。请直接对比这两个文件：before = %s，after = %s",
        "truncated": "（对照只显示前 %d 行；请直接比较两个文件：改前 = %s，改后 = %s）",
        "removed_all": "整个文件要被删除。它的内容（开头几行）：",
        "again": "再说一遍：替换不可撤销。不用急。",
        "say": "把这段话告诉用户：",
        "say_text": "我只改了复制件。改前改后的对照在这里：{path}\n一共 {n} 处改动方案，请过目。\n重要：替换不可撤销。请你自己运行替换命令，它会请你确认三次。",
        "tty": "这一步需要交互终端，会请你确认三次。脚本分不出敲键盘的是人还是 AI。\nAI 一律不许运行，包括通过终端工具代敲。把审核文件和下面这条命令交给用户，由用户自己运行：\n    %s fix apply",
        "p1": "第 1 次提醒（共 3 次）：你即将用改好的版本【替换】%d 个文件。替换不可撤销。",
        "p1q": "审核文件（%s）看过了吗？输入 REPLACE 继续，输入别的就停下：",
        "p2": "第 2 次提醒（共 3 次）：替换之后，这些文件里的旧内容就没有了，这台机器上的 AI 都会按新内容干活。替换不可撤销。",
        "p2q": "输入要替换的文件个数（%d）继续：",
        "p3": "第 3 次提醒（共 3 次）：最后一次机会。替换不可撤销。",
        "p3q": "输入 YES 立即替换：",
        "stopped": "已停下。什么都没有替换。",
        "done": "完成。替换了 %d 个，跳过 %d 个。",
    },
}


def file_sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fix_load(args, create=False, *, allow_applied=False):
    pointer = os.path.join(STATE_HOME, "current-fix.txt")
    folder = getattr(args, "fix_dir", None)
    if not folder:
        try:
            with open(pointer, "r", encoding="utf-8") as f:
                folder = f.read().strip()
        except OSError:
            folder = None
    manifest = read_json(os.path.join(folder, "manifest.json")) if folder else None
    if manifest and (manifest.get("applied") or any("result" in e for e in manifest["entries"])):
        manifest["applied"] = True  # 0.2.3 could leave a round open after an apply
        if create:
            manifest = None
        elif not allow_applied:
            lang = getattr(args, "lang", None) or manifest.get("lang") or default_lang()
            die(FT.get(lang, FT["en"])["round_closed"])
    if not manifest:
        if not create:
            die("No fix round is open. Start one by taking a copy of a file:\n    %s fix take \"<file>\" --why \"<reason>\"" % cmd_prefix())
        folder = new_run_dir(os.path.join(STATE_HOME, "fixes"))
        os.makedirs(os.path.join(folder, "work"))
        os.makedirs(os.path.join(folder, "originals"))
        manifest = {"created": dt.datetime.now().isoformat(timespec="seconds"), "entries": [], "applied": False,
                    "lang": load_config().get("lang", "en")}
        write_json(os.path.join(folder, "manifest.json"), manifest)
        os.makedirs(STATE_HOME, exist_ok=True)
        with open(pointer, "w", encoding="utf-8") as f:
            f.write(folder)
    return folder, manifest


def fix_guard(path):
    """Refuse private places and the script's own state."""
    cfg = load_config()
    private = [p for p in DEFAULT_EXCLUDE if p not in ("cache", "logs", "tmp", ".tmp")]
    if is_excluded(path, private + list(cfg.get("exclude", []))):
        die("%s is in a private or excluded place. It is not to be opened or changed." % path)
    if real(path).startswith(real(STATE_HOME)):
        die("%s is inside this script's own folder." % path)


def cmd_fix_take(args):
    folder, manifest = fix_load(args, create=True)
    for raw in args.files:
        path = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isfile(path):
            out("NOT TAKEN: %s is not an existing file." % raw)
            continue
        fix_guard(path)
        old = [e for e in manifest["entries"] if e["kind"] == "edit" and real(e["target"]) == real(path)]
        if old:
            out("Already taken. Edit this copy: %s" % old[0]["work"])
            continue
        n = len(manifest["entries"]) + 1
        name = "%02d-%s" % (n, os.path.basename(path))
        orig, work = os.path.join(folder, "originals", name), os.path.join(folder, "work", name)
        shutil.copy2(path, orig)
        shutil.copy2(path, work)
        manifest["entries"].append({"n": n, "kind": "edit", "target": path, "original": orig, "work": work,
                                    "sha1": file_sha1(path), "size": os.path.getsize(path), "why": args.why or ""})
        write_json(os.path.join(folder, "manifest.json"), manifest)
        out("[%d] Copy taken. The real file stays untouched." % n)
        out("    Edit ONLY this copy:  %s" % work)
        if time.time() - os.path.getmtime(path) < 86400:
            out("    NOTE: the real file's modification time is less than 24 hours old. That is all the script")
            out("    knows; it may mean that someone is still writing to it. If the file changes again before")
            out("    the owner replaces it, this change is held back and you start over from the new version.")
    out("")
    out("When all edits are finished:  %s fix review" % cmd_prefix())


def cmd_fix_new(args):
    folder, manifest = fix_load(args, create=True)
    path = os.path.abspath(os.path.expanduser(args.target))
    if os.path.exists(path):
        die("%s already exists. To change it, use `fix take`." % path)
    if not os.path.isdir(os.path.dirname(path)):
        die("The folder %s does not exist." % os.path.dirname(path))
    fix_guard(path)
    n = len(manifest["entries"]) + 1
    work = os.path.join(folder, "work", "%02d-%s" % (n, os.path.basename(path)))
    open(work, "wb").close()
    manifest["entries"].append({"n": n, "kind": "new", "target": path, "original": None, "work": work,
                                "sha1": None, "size": 0, "why": args.why or ""})
    write_json(os.path.join(folder, "manifest.json"), manifest)
    out("[%d] New file planned. Nothing was created at the real place." % n)
    out("    Write its content into this copy:  %s" % work)


def cmd_fix_remove(args):
    folder, manifest = fix_load(args, create=True)
    path = os.path.abspath(os.path.expanduser(args.file))
    if not os.path.isfile(path):
        die("%s is not an existing file." % path)
    fix_guard(path)
    n = len(manifest["entries"]) + 1
    orig = os.path.join(folder, "originals", "%02d-%s" % (n, os.path.basename(path)))
    shutil.copy2(path, orig)
    manifest["entries"].append({"n": n, "kind": "remove", "target": path, "original": orig, "work": None,
                                "sha1": file_sha1(path), "size": os.path.getsize(path), "why": args.why or ""})
    write_json(os.path.join(folder, "manifest.json"), manifest)
    out("[%d] Deletion planned. The real file is still there; a copy was kept at %s" % (n, orig))


def cmd_fix_why(args):
    folder, manifest = fix_load(args)
    for e in manifest["entries"]:
        if e["n"] == args.number:
            e["why"] = args.text
            write_json(os.path.join(folder, "manifest.json"), manifest)
            out("Reason saved for [%d]." % e["n"])
            return
    die("There is no change number %d." % args.number)


def fix_state(e):
    """Returns one of: ok, nochange, conflict, missing."""
    if e["kind"] == "new":
        if not e["work"] or not os.path.isfile(e["work"]):
            return "missing"
        if os.path.exists(e["target"]):
            return "conflict"
        return "ok" if os.path.getsize(e["work"]) > 0 else "nochange"
    if not os.path.isfile(e["target"]) or file_sha1(e["target"]) != e["sha1"]:
        return "conflict"
    if e["kind"] == "remove":
        return "ok"
    if not e["work"] or not os.path.isfile(e["work"]):
        return "missing"
    return "nochange" if file_sha1(e["work"]) == e["sha1"] else "ok"


def fix_work_sha1(e):
    work = e["work"]
    return file_sha1(work) if work and os.path.isfile(work) else None


def fix_apply_state(e):
    if "reviewed_sha1" not in e or e["reviewed_sha1"] != fix_work_sha1(e):
        return "review_changed"
    return fix_state(e)


def cmd_fix_review(args):
    import difflib
    folder, manifest = fix_load(args)
    lang = args.lang or manifest.get("lang") or default_lang()
    manifest["lang"] = lang
    t = FT.get(lang, FT["en"])
    cmd = cmd_prefix()
    L = ["# %s" % t["title"], "", "> **%s**" % t["warn"], ">", "> %s" % t["nothing_yet"], "",
         "## %s" % t["how"], "", t["how_text"] % (cmd, cmd), "", "## %s" % t["summary"], "",
         "| %s | %s | %s | %s | %s |" % (t["no"], t["what"], t["file"], t["size"], t["lines"]), "|---|---|---|---|---|"]
    bodies, live = [], 0
    entries = manifest["entries"]
    for e in entries:
        state = fix_state(e)
        if state == "ok":
            e["reviewed_sha1"] = fix_work_sha1(e)
        else:
            e.pop("reviewed_sha1", None)
        before = read_text(e["original"]) if e.get("original") else ""
        after = read_text(e["work"]) if e.get("work") and os.path.isfile(e["work"]) else ""
        size_a = os.path.getsize(e["work"]) if e.get("work") and os.path.isfile(e["work"]) else 0
        la = before.count("\n") if before is not None else "—"
        lb = after.count("\n") if after is not None else "—"
        size_txt = "%s → %s" % (kb(e["size"]), kb(size_a) if e["kind"] != "remove" else "0")
        line_txt = "%s → %s" % (la, lb)
        flag = {"ok": "", "nochange": " (=)", "conflict": " ⛔", "missing": " ⛔"}[state]
        L.append("| %d | %s%s | %s | %s | %s |" % (e["n"], t[e["kind"]], flag, e["target"], size_txt, line_txt))
        B = ["## [%d] %s: %s" % (e["n"], t[e["kind"]], e["target"]), "",
             "**%s:** %s" % (t["why"], e.get("why") or t["no_why"]), ""]
        if state == "nochange":
            B += [t["nochange"], ""]
        elif state == "conflict":
            B += ["**%s**" % t["conflict"], ""]
        elif state == "missing":
            B += ["**%s**" % t["missing"], ""]
        else:
            live += 1
            if before is None or after is None:
                B += [t["unreadable"] % (e["original"] or "—", e["work"] or "—"), ""]
            elif e["kind"] == "remove":
                preview = [t["secret"] if has_secret(line) else line for line in before.split("\n")[:25]]
                B += [t["removed_all"], "", "```", "\n".join(preview), "```", ""]
            else:
                if e["kind"] == "edit" and e["size"] > 300 and size_a < e["size"] / 3.0:
                    B += ["**%s**" % t["shrunk"], ""]
                diff = list(difflib.unified_diff(before.split("\n"), after.split("\n"), "before", "after", n=2, lineterm=""))
                cut = 400
                preview = [d[0] + t["secret"] if has_secret(d) else d.replace("```", "'''") for d in diff[:cut]]
                B += ["```diff"] + preview + ["```", ""]
                if len(diff) > cut:
                    B += [t["truncated"] % (cut, e.get("original"), e.get("work")), ""]
        bodies += B
    L += ["", "> %s" % (t["kept"] % os.path.join(folder, "originals")), ""] + bodies
    L += ["---", "", "> **%s**" % t["again"], ">", "> %s" % t["warn"], ""]
    path = os.path.join(folder, "review.md")
    write_text(path, "\n".join(L) + "\n")
    # Older reviews used reviewed_at and also recorded excluded entries.
    manifest["reviewed_ok_at"] = dt.datetime.now().isoformat(timespec="seconds")
    write_json(os.path.join(folder, "manifest.json"), manifest)
    out("[agent-selfcheck] Review written: %s" % path)
    out("Changes ready for a person to look at: %d   left out (no change, conflict or missing): %d"
        % (live, len(entries) - live))
    out("")
    out(t["say"])
    msg = t["say_text"].format(path=path, n=live)
    out(msg)
    write_text(os.path.join(folder, "say-this.md"), msg + "\n")
    out("")
    out("(UTF-8 copy of this message: %s)" % os.path.join(folder, "say-this.md"))
    out(t["tty"] % cmd)


def apply_changes(folder, manifest, numbers, *, lang=None, confirmed=None):
    """Use the review loaded before confirmation and merge results into the latest manifest."""
    t = FT.get(lang or manifest.get("lang"), FT["en"])
    path = os.path.join(folder, "manifest.json")
    if read_json(path).get("applied"):
        die(t["round_closed"])
    if not manifest.get("reviewed_ok_at"):
        die(t["review_first"])
    done, skipped, log = 0, 0, []
    results = {}
    entries = {e["n"]: e for e in manifest["entries"]}
    for n, e in entries.items():
        if numbers and n not in numbers:
            continue
        try:
            state = fix_apply_state(e)
            if state == "ok" and confirmed is not None and n not in confirmed:
                state = "not_confirmed"
            if state != "ok":
                skipped += 1
                reason = t[state]
                results[n] = "skipped: " + reason
                log.append("[%d] SKIPPED (%s): %s" % (n, reason, e["target"]))
                continue
            if e["kind"] == "remove":
                os.remove(e["target"])
            else:
                # Read the copy once: what is written is exactly what was checked against the review.
                with open(e["work"], "rb") as f:
                    data = f.read()
                if hashlib.sha1(data).hexdigest() != e["reviewed_sha1"]:
                    skipped += 1
                    results[n] = "skipped: " + t["review_changed"]
                    log.append("[%d] SKIPPED (%s): %s" % (n, t["review_changed"], e["target"]))
                    continue
                with open(e["target"], "wb") as f:
                    f.write(data)
            done += 1
            results[n] = "replaced " + dt.datetime.now().isoformat(timespec="seconds")
            log.append("[%d] %s: %s" % (n, {"edit": "replaced", "new": "created", "remove": "deleted"}[e["kind"]], e["target"]))
        except OSError as err:
            skipped += 1
            results[n] = "failed: %s" % err
            log.append("[%d] FAILED (%s): %s" % (n, err, e["target"]))
    latest = read_json(path)
    for e in latest["entries"]:
        n = e["n"]
        if n in results:
            e["result"] = results[n]
        elif n not in entries:
            skipped += 1
            log.append("[%d] SKIPPED (%s): %s" % (n, t["review_changed"], e["target"]))
    latest["applied"] = True
    write_json(path, latest)
    return done, skipped, log


def cmd_fix_apply(args):
    folder, manifest = fix_load(args)
    lang = args.lang or manifest.get("lang") or default_lang()
    t = FT.get(lang, FT["en"])
    if not manifest.get("reviewed_ok_at"):
        die(t["review_first"])
    if not (sys.stdin and sys.stdin.isatty() and sys.stdout and sys.stdout.isatty()):
        die(t["tty"] % cmd_prefix(), code=3)
    numbers = {int(x) for x in re.split(r"[,，\s]+", args.only or "") if x.isdigit()}
    todo = [e for e in manifest["entries"]
            if (not numbers or e["n"] in numbers) and fix_apply_state(e) == "ok"]
    if not todo:
        die(t["nothing_ok"])   # nothing was confirmed, so the round stays open
    count = len(todo)
    review = os.path.join(folder, "review.md")
    files = ["   [%d] %s: %s" % (e["n"], t[e["kind"]], e["target"]) for e in todo]
    kept = t["kept"] % os.path.join(folder, "originals")
    confirmations = [
        ([t["p1"] % count, *files, kept], t["p1q"] % review, "REPLACE"),
        ([t["p2"]], t["p2q"] % count, str(count)),
        ([t["p3"]], t["p3q"], "YES"),
    ]
    for lines, prompt, answer in confirmations:
        out("\n" + "\n".join(["=" * 72, *lines, "=" * 72]))
        if input(prompt).strip() != answer:
            out(t["stopped"])
            return
    done, skipped, log = apply_changes(folder, manifest, numbers, lang=lang, confirmed={e["n"] for e in todo})
    out("")
    for line in log:
        out(line)
    out(t["done"] % (done, skipped))
    out(t["kept"] % os.path.join(folder, "originals"))


def cmd_fix_status(args):
    folder, manifest = fix_load(args, allow_applied=True)
    out("fix round: %s   applied: %s" % (folder, "yes" if manifest.get("applied") else "no"))
    for e in manifest["entries"]:
        reviewed = manifest.get("reviewed_ok_at") and "reviewed_sha1" in e
        changed = "—"
        if reviewed:
            changed = "yes" if e["reviewed_sha1"] != fix_work_sha1(e) else "no"
        result = e.get("result") or ("not replaced" if manifest.get("applied") else fix_state(e))
        out("  [%d] %s %s" % (e["n"], e["kind"], e["target"]))
        out("        in review: %s   changed since review: %s   result: %s" %
            ("yes" if reviewed else "no", changed, result))
        if e.get("work"):
            out("        working copy: %s" % e["work"])


# ----------------------------------------------------------------------------
# report
# ----------------------------------------------------------------------------

T = {
    "en": {
        "title": "Agent self-check report", "nothing_changed": "Nothing was changed during this check. Every item below waits for the owner's decision.",
        "date": "Date", "tier": "Practice round", "model": "Model", "platforms": "Platforms", "files": "Files checked",
        "not_checked": "What was not checked", "glance": "At a glance", "count": "Count", "kind": "Kind", "meaning": "Meaning",
        "always": "Loaded in every session (approximate)", "script": "Found by the script (facts)",
        "judged": "Judged by the model (opinions backed by exact quotes)", "lines_flagged": "Dated lines that look out of date",
        "lines_unsure": "Dated lines the model could not judge", "pairs": "Similar files", "added": "Problems found while reading",
        "info": "For information", "models": "Model names written in more than one way",
        "leftovers": "Backups and leftovers (some belong to the app itself; ask before deleting any)",
        "sizes": "Largest folders", "recent": "Changed in the last 24 hours (leave alone for now; someone may be writing)",
        "mirrors": "Same file reachable by two paths (a link, not a duplicate)", "diff": "Since the last check",
        "advice": "The model's own advice (not verified by the script)", "next": "What happens next",
        "next_text": ("1. Read the items above and decide which ones to fix. Nothing is fixed without your yes.\n"
                      "2. Tell the agent which items you approve. It edits copies only and gives you a before/after review; your real files are replaced only when you run the replace command yourself. Replacing cannot be undone.\n"
                      "3. Items marked UNSURE or BROKEN_PATH_MAYBE_OK usually need only a quick look."),
        "none": "None.", "more": "and %d more (see scan.json)", "file": "File", "line": "Line", "what": "What", "note": "Note",
        "driver": "How the model was run: the script called it directly (%s, model: %s). Unusable replies counted as UNSURE: %d",
        "depth": "Depth of this check", "not_taken": "not taken (no model took part)",
        "untested": "not taken; the model was taken to be at least as capable as %s, the model this skill was calibrated with",
        "say_facts": "The self-check is finished. Report: {path}\nI checked {files} files. The script found {mech} mechanical issue(s). No model judgment was used in this check.\nNothing was changed. Please read the report and say which items you want fixed.",
        "result_names": {"script": "not passed (the script's findings only)", "basic": "passed for single lines only", "full": "passed"},
        "depth_names": {"facts": "facts (script only)", "lines": "lines (plus judging dated lines)", "read": "read (plus reading every file)"},
        "tier_limits": {"facts": "Depth 'facts': no model judged anything. The dated lines the script picked out were not judged, files were not read in full, and conflicts between files were not looked for.",
                        "lines": "Depth 'lines': the model judged only the dated lines picked by the script. Files were not read in full; conflicts between files were not looked for.",
                        "read": "Depth 'read': the queued files were read. What the model covered beyond the script's steps is in its advice section."},
        "x_exclude": "names never opened:",
        "x_changed_only": "--changed-only: only files new or changed since the last check were queued for reading",
        "x_excluded": "files skipped because their name matches the list above: {n}",
        "x_unreadable": "files that could not be read or were too large: {n}",
        "x_other_os": "paths that look like they belong to another machine or operating system, not checked: {n}",
        "x_skipped_lines": "dated lines beyond the limit, not judged: {n}",
        "x_skipped_pairs": "similar pairs beyond the limit, not shown: {n}",
        "x_lines_left": "dated lines the model did not answer: {n}",
        "x_pairs_left": "similar pairs the model did not answer: {n}",
        "x_batches_left": "reading batches the model did not finish: {n}",
        "x_rejected": "findings thrown out because the quote was not in the file: {n}",
        "a_instr": "instruction files: %s (%d files)", "a_skills": "skill names and descriptions: %s",
        "a_index": "memory indexes: %d files, the largest is %s",
        "a_tokens": "about %d tokens per session (all instruction files + skill descriptions + the largest index; a project's files load only inside that project)",
        "d_line": "line %d: ", "same_last": "also in the last check",
        "d_summary": "new files: %d   gone: %d   grew over 30%%: %d   script findings still open from last time: %d",
        "say": "Say this to the user:",
        "say_text": "The self-check is finished. Report: {path}\nI checked {files} files. The script found {mech} mechanical issue(s). I flagged {flag} line(s)/item(s) as probably out of date or problematic, and {unsure} I could not judge.\nI did not change any file. Please read the report and tell me which items you want fixed.",
    },
    "zh": {
        "title": "AI 自检报告", "nothing_changed": "这次检查没有改动任何东西。下面每一条都等你决定。",
        "date": "日期", "tier": "模型的摸底结果", "model": "模型", "platforms": "查到的平台", "files": "检查的文件",
        "not_checked": "没有查的部分", "glance": "一眼看完", "count": "数量", "kind": "类别", "meaning": "意思",
        "always": "每次开工都会读进去的内容（约数）", "script": "脚本查出来的（事实）",
        "judged": "模型判断的（看法，每条都有原文为证）", "lines_flagged": "带日期、看起来已经过时的句子",
        "lines_unsure": "带日期、模型拿不准的句子", "pairs": "内容相近的文件", "added": "通读时发现的问题",
        "info": "供参考", "models": "同一家模型名写了不止一种",
        "leftovers": "备份和遗留物（有些是程序自己的，删之前先问）",
        "sizes": "最占地方的文件夹", "recent": "24 小时内改过的（先别动，可能有别的窗口在写）",
        "mirrors": "同一个文件有两条路径（是链接，不是重复）", "diff": "和上次检查相比",
        "advice": "模型自己的建议（脚本没有核对过）", "next": "接下来",
        "next_text": ("1. 看完上面的条目，决定哪些要改。没有你点头，什么都不会改。\n"
                      "2. 告诉 AI 你同意改哪几条。它只会改复制件，改完给你一份改前改后的对照；只有你自己运行替换命令，真文件才会被替换。替换不可撤销。\n"
                      "3. 标着 UNSURE 或 BROKEN_PATH_MAYBE_OK 的，一般扫一眼就行。"),
        "none": "没有。", "more": "另有 %d 条（见 scan.json）", "file": "文件", "line": "行", "what": "内容", "note": "说明",
        "driver": "模型的用法：由脚本直接调用（%s，模型：%s）。答得不成样子、按「拿不准」算的：%d 条",
        "depth": "这次查的深度", "not_taken": "没做（这次没有模型参与）",
        "untested": "没做；按「不弱于 %s（这个技能校准用的模型）」处理",
        "say_facts": "自检做完了。报告在：{path}\n一共检查了 {files} 个文件。脚本查出 {mech} 处机械问题。这次没有用模型来判断。\n没有改动任何文件。请看过报告后说要改哪几条。",
        "result_names": {"script": "没过（只用脚本查到的）", "basic": "只过单句", "full": "过关"},
        "depth_names": {"facts": "只查事实（纯脚本）", "lines": "加上判断带日期的句子", "read": "通读全部文件"},
        "tier_limits": {"facts": "只查事实：没有模型参与判断。脚本挑出来的带日期句子没人判断，文件没有通读，也没有查文件之间互相矛盾的地方。",
                        "lines": "只判断句子：模型只判断了脚本挑出来的带日期句子，没有通读文件，也没有查文件之间互相矛盾的地方。",
                        "read": "通读：排进来的文件都读过了。脚本步骤之外模型还查了什么，见「模型自己的建议」一节。"},
        "x_exclude": "名字符合这些的一律不打开：",
        "x_changed_only": "用了 --changed-only：只把上次检查之后新增或改过的文件排进了通读",
        "x_excluded": "因为名字在上面这张单子里而跳过的文件：{n} 个",
        "x_unreadable": "读不了或太大的文件：{n} 个",
        "x_other_os": "看起来是别的机器或别的系统上的路径，没有核对：{n} 处",
        "x_skipped_lines": "超出上限、没有判断的带日期句子：{n} 条",
        "x_skipped_pairs": "超出上限、没有列出的相近文件：{n} 对",
        "x_lines_left": "模型没回答的带日期句子：{n} 条",
        "x_pairs_left": "模型没回答的相近文件：{n} 对",
        "x_batches_left": "模型没读完的批次：{n} 批",
        "x_rejected": "因为引文在文件里找不到而作废的发现：{n} 条",
        "a_instr": "规矩文件：%s（%d 个）", "a_skills": "技能的名字和简介：%s",
        "a_index": "记忆索引：%d 个，最大的 %s",
        "a_tokens": "每次开工大约 %d 个 token（全部规矩文件 + 技能简介 + 最大的那个索引；项目里的文件只在那个项目里才读）",
        "d_line": "第 %d 行：", "same_last": "上次检查就有",
        "d_summary": "新增文件 %d 个，消失 %d 个，变大三成以上 %d 个；上次就有、现在还在的脚本发现 %d 条",
        "say": "把这段话告诉用户：",
        "say_text": "自检做完了。报告在：{path}\n一共检查了 {files} 个文件。脚本查出 {mech} 处机械问题；我判断有 {flag} 处可能过时或有问题，另有 {unsure} 处拿不准。\n我没有改动任何文件。请看过报告后告诉我要改哪几条。",
    },
}

CODE_MEANING = {
    "en": {
        "BROKEN_PATH": "a file or folder named in the text does not exist",
        "BROKEN_PATH_MAYBE_OK": "path does not exist, but the line itself says it was removed or moved",
        "DRIVE_MISSING": "path is on a drive that is not plugged in right now",
        "INDEX_DEAD_LINK": "an index links to a missing file", "NOT_IN_INDEX": "a file is not listed in its index",
        "BIG_FILE": "file is large for something an agent reads", "EXACT_DUP": "two files with identical content",
        "BAD_FRONTMATTER": "skill or agent header is missing or wrong", "DUP_SKILL_NAME": "two skills share a name",
        "BAD_SETTINGS": "settings file cannot be parsed", "BROAD_PERMISSION": "a permission allows a whole tool",
        "SECRET_PATTERN": "looks like a key or password inside a file agents read",
        "STALE": "statement about the present that is probably outdated", "EXPIRED": "temporary rule or deadline that has passed",
        "CONFLICT": "two places disagree", "DUPLICATE": "two places say the same thing",
        "BLOAT": "could be much shorter", "UNCLEAR": "cannot be followed as written",
        "MISPLACED": "in the wrong kind of file", "RISK": "could cause damage or a leak", "UNSURE": "model could not judge",
    },
    "zh": {
        "BROKEN_PATH": "文字里提到的文件或文件夹不存在",
        "BROKEN_PATH_MAYBE_OK": "路径不存在，但那一行自己写了已经删掉或搬走",
        "DRIVE_MISSING": "路径所在的盘现在没插上",
        "INDEX_DEAD_LINK": "索引里的链接指向不存在的文件", "NOT_IN_INDEX": "文件没有写进索引",
        "BIG_FILE": "给 AI 读的文件偏大", "EXACT_DUP": "两个文件内容一模一样",
        "BAD_FRONTMATTER": "技能或代理的文件头缺失或写错", "DUP_SKILL_NAME": "两个技能重名",
        "BAD_SETTINGS": "设置文件解析不了", "BROAD_PERMISSION": "权限放开了整个工具",
        "SECRET_PATTERN": "AI 会读的文件里有像密钥或密码的内容",
        "STALE": "讲「现在怎样」的话，多半已经过时", "EXPIRED": "临时规定或期限，日子已经过了",
        "CONFLICT": "两处说法不一致", "DUPLICATE": "两处说的是同一件事",
        "BLOAT": "可以短很多", "UNCLEAR": "照着写的做不下去",
        "MISPLACED": "放错了地方", "RISK": "可能造成损坏或泄露", "UNSURE": "模型拿不准",
    },
}


DETAIL_ZH = [
    (r"^nearest existing folder: \(none\)", "往上找不到还在的文件夹"),
    (r"^nearest existing folder: ", "往上最近还在的文件夹："),
    (r"^(.+), about (\d+) tokens$", r"\1，约 \2 个 token"),
    (r"^SKILL\.md is over 500 lines; move detail into reference files$", "SKILL.md 超过 500 行，细节可以挪到参考文件里"),
    (r"^the index links to a file that does not exist$", "索引里链接的文件不存在"),
    (r"^file sits next to the index but the index does not list it$", "文件就在索引旁边，但索引里没列它"),
    (r"^looks like a key or password \(value not shown\)$", "像是密钥或密码（内容不显示）"),
    (r"^drive (\w:) is not present right now$", r"\1 盘现在不在"),
    (r"^same content as ", "内容和这个文件一模一样："),
    (r"^no '---' header block with name and description$", "开头没有写 name 和 description 的 --- 文件头"),
    (r"^description is missing or empty$", "description 没写或是空的"),
    (r"^name is missing$", "name 没写"),
    (r"^name '(.+)' differs from folder name '(.+)'$", r"name 写的是「\1」，文件夹叫「\2」"),
    (r"^name '(.+)' differs from file name '(.+)'$", r"name 写的是「\1」，文件名是「\2」"),
    (r"^description is (\d+) characters \(over 1024\)$", r"description 有 \1 个字符（超过 1024）"),
    (r"^another skill is also named '(.+)': ", r"还有一个技能也叫「\1」："),
    (r"^not valid JSON: ", "不是合法的 JSON："),
    (r"^not valid TOML: ", "不是合法的 TOML："),
    (r"^allows a whole tool without limits \((\d+) allow entries in total\)$", r"整个工具不加限制地放行（allow 一共 \1 条）"),
]


def localize_detail(detail, lang):
    if lang != "zh":
        return detail
    for pattern, repl in DETAIL_ZH:
        new, n = re.subn(pattern, repl, detail)
        if n:
            return new
    return detail


def build_report(run, scan, state, lang):
    t = T.get(lang, T["en"])
    meaning = CODE_MEANING.get(lang, CODE_MEANING["en"])
    tier = state.get("tier", "basic")
    answers = state.get("answers", {})
    added = state.get("findings", [])
    info = scan["info"]
    L = []
    L.append("# %s" % t["title"])
    L.append("")
    L.append("> %s" % t["nothing_changed"])
    L.append("")
    L.append("- %s: %s" % (t["date"], scan["created"].replace("T", " ")))
    depth = depth_of(state)
    if state.get("tier_source") == NOT_TAKEN:
        L.append("- %s: %s" % (t["tier"], t["not_taken"] if depth == "facts" else t["untested"] % CALIBRATED_WITH))
    else:
        L.append("- %s: %s (%s)" % (t["tier"], t["result_names"].get(tier, tier), state.get("tier_source", "")))
    L.append("- %s: %s" % (t["depth"], t["depth_names"][depth]))
    if state.get("model"):
        L.append("- %s: %s" % (t["model"], state["model"]))
    drv = state.get("driver")
    if drv:
        L.append("- " + t["driver"] % (drv.get("host", "?"), drv.get("model") or "-", drv.get("invalid", 0)))
    L.append("- %s: %s" % (t["platforms"], ", ".join("%s (%s)" % (p["label"], p["home"]) for p in scan["platforms"]) or "-"))
    for label, vals in (("projects", scan.get("projects")), ("roots", scan.get("roots"))):
        if vals:
            L.append("- %s: %s" % (label, ", ".join(vals)))
    L.append("- %s: %d (%s)" % (t["files"], len(scan["items"]), human(sum(i["size"] for i in scan["items"]))))
    L.append("")
    L.append("## %s" % t["not_checked"])
    L.append("")
    L.append("- %s" % t["tier_limits"][depth])
    L.append("- %s `%s`" % (t["x_exclude"], "`, `".join(scan["exclude"])))
    st = info["stats"]
    lines_left, pairs_left, batches_left = pending(scan, state)
    extras = [
        ("x_changed_only", 1 if info.get("changed_only") else 0),
        ("x_excluded", info.get("skipped_excluded", 0)),
        ("x_unreadable", st.get("unreadable", 0)),
        ("x_other_os", st.get("paths_other_os", 0)),
        ("x_skipped_lines", info.get("skipped_lines", 0)),
        ("x_skipped_pairs", info.get("skipped_pairs", 0)),
        ("x_lines_left", len(lines_left)),
        ("x_pairs_left", len(pairs_left)),
        ("x_batches_left", len(batches_left)),
        ("x_rejected", state.get("rejected", 0)),
    ]
    for key, n in extras:
        if n:
            L.append("- " + t[key].replace("{n}", str(n)))
    L.append("")

    # at a glance
    counts = {}
    for f in scan["findings"]:
        counts[f["code"]] = counts.get(f["code"], 0) + 1
    judged = {}
    flagged_lines, unsure_lines = [], []
    for li in scan["line_items"]:
        v = (answers.get(li["id"]) or {}).get("v")
        if v in ("STALE", "EXPIRED"):
            flagged_lines.append((li, v))
            judged[v] = judged.get(v, 0) + 1
        elif v == "UNSURE":
            unsure_lines.append(li)
            judged["UNSURE"] = judged.get("UNSURE", 0) + 1
    pair_rows = []
    for p in scan["pairs"]:
        a = answers.get(p["id"])
        if a and a["v"] in ("DUPLICATE", "CONFLICT", "UNSURE"):
            pair_rows.append((p, a))
            judged[a["v"]] = judged.get(a["v"], 0) + 1
    for f in added:
        judged[f["code"]] = judged.get(f["code"], 0) + 1
    L.append("## %s" % t["glance"])
    L.append("")
    L.append("| %s | %s | %s |" % (t["kind"], t["count"], t["meaning"]))
    L.append("|---|---|---|")
    for code in sorted(counts):
        L.append("| %s | %d | %s |" % (code, counts[code], meaning.get(code, "")))
    for code in sorted(judged):
        L.append("| %s | %d | %s |" % (code, judged[code], meaning.get(code, "")))
    if not counts and not judged:
        L.append("| - | 0 | %s |" % t["none"])
    L.append("")
    al = info["always"]
    L.append("## %s" % t["always"])
    L.append("")
    L.append("- " + t["a_instr"] % (kb(al["instructions"]), al["instruction_files"]))
    L.append("- " + t["a_skills"] % kb(al["skill_descriptions"]))
    L.append("- " + t["a_index"] % (al["index_files"], kb(al["index_largest"])))
    L.append("- " + t["a_tokens"] % (al["tokens"] + al["index_tokens"]))
    for size, path in sorted(al["files"], reverse=True)[:5]:
        L.append("  - %s — %s" % (path, kb(size)))
    L.append("")

    # script findings
    L.append("## %s" % t["script"])
    L.append("")
    if not scan["findings"]:
        L.append(t["none"])
        L.append("")
    carried = set((scan.get("diff") or {}).get("carried", []))
    by_code = {}
    for f in scan["findings"]:
        by_code.setdefault(f["code"], []).append(f)
    for code in sorted(by_code):
        group = by_code[code]
        L.append("### %s — %s (%d)" % (code, meaning.get(code, ""), len(group)))
        L.append("")
        files, order = {}, []
        for f in group:
            if f["path"] not in files:
                files[f["path"]] = []
                order.append(f["path"])
            files[f["path"]].append(f)
        shown, left_out = 0, 0
        for path in order:
            rows = files[path]
            if shown >= 60:
                left_out += len(rows)
                continue
            L.append("- %s%s" % (path, " (%d)" % len(rows) if len(rows) > 1 else ""))
            for f in rows[:8]:
                old = " *(%s)*" % t["same_last"] if f["key"] in carried else ""
                txt = ("`%s` — " % f["text"]) if f["text"] and code != "SECRET_PATTERN" else ""
                L.append("  - %s%s%s%s" % (t["d_line"] % f["line"] if f["line"] else "", txt,
                                           localize_detail(f["detail"], lang), old))
                shown += 1
            if len(rows) > 8:
                L.append("  - " + t["more"] % (len(rows) - 8))
        if left_out:
            L.append("- " + t["more"] % left_out)
        L.append("")

    # judged
    L.append("## %s" % t["judged"])
    L.append("")
    L.append("### %s (%d)" % (t["lines_flagged"], len(flagged_lines)))
    L.append("")
    for li, v in flagged_lines:
        L.append("- **%s** %s:%d (%s) — “%s”" % (v, li["path"], li["line"], li["date"], li["text"][:200]))
    if not flagged_lines:
        L.append(t["none"])
    L.append("")
    if unsure_lines:
        L.append("### %s (%d)" % (t["lines_unsure"], len(unsure_lines)))
        L.append("")
        for li in unsure_lines:
            L.append("- %s:%d (%s) — “%s”" % (li["path"], li["line"], li["date"], li["text"][:200]))
        L.append("")
    if pair_rows:
        L.append("### %s (%d)" % (t["pairs"], len(pair_rows)))
        L.append("")
        for p, a in pair_rows:
            L.append("- **%s** (%d%%) %s  ↔  %s%s" % (a["v"], int(p["sim"] * 100), p["a"], p["b"],
                                                    (" — " + a["note"]) if a.get("note") else ""))
        L.append("")
    if depth == "read" or added:
        L.append("### %s (%d)" % (t["added"], len(added)))
        L.append("")
        for code in ADD_CODES:
            for f in [x for x in added if x["code"] == code]:
                L.append("- **%s** %s:%d — “%s”%s" % (code, f["path"], f["line"], f["quote"][:200],
                                                     (" — " + f["note"]) if f.get("note") else ""))
                if f.get("other"):
                    L.append("  - ↔ %s:%d — “%s”" % (f["other"], f["other_line"], f["other_quote"][:200]))
        if not added:
            L.append(t["none"])
        L.append("")

    # info
    L.append("## %s" % t["info"])
    L.append("")
    if info["models"]:
        L.append("### %s" % t["models"])
        L.append("")
        for fam in sorted(info["models"]):
            L.append("- **%s**: " % fam + "; ".join("`%s` ×%d (%d files)" % (n, d["mentions"], d["files"])
                                                    for n, d in sorted(info["models"][fam].items(), key=lambda kv: -kv[1]["mentions"])[:8]))
        L.append("")
    if info["recent"]:
        L.append("### %s" % t["recent"])
        L.append("")
        for p in info["recent"][:15]:
            L.append("- %s" % p)
        if len(info["recent"]) > 15:
            L.append("- " + t["more"] % (len(info["recent"]) - 15))
        L.append("")
    if info["leftovers"]:
        L.append("### %s" % t["leftovers"])
        L.append("")
        for lo in info["leftovers"][:25]:
            L.append("- %s — %s" % (lo["path"], human(lo["size"])))
        L.append("")
    if info["sizes"]:
        L.append("### %s" % t["sizes"])
        L.append("")
        for s in info["sizes"]:
            L.append("- **%s** %s — %s%s" % (s["label"], s["home"], human(s["total"]), " (partial)" if s["partial"] else ""))
            for top in s["top"][:8]:
                L.append("  - %s — %s" % (top["name"], human(top["size"])))
        L.append("")
    if info["mirrors"]:
        L.append("### %s" % t["mirrors"])
        L.append("")
        L.append("- %d" % len(info["mirrors"]))
        L.append("")
    diff = scan.get("diff")
    if diff:
        L.append("## %s (%s)" % (t["diff"], diff["previous"].replace("T", " ")))
        L.append("")
        L.append("- " + t["d_summary"] % (len(diff["added"]), len(diff["removed"]), len(diff["grew"]),
                                          len(diff["carried"])))
        for p in diff["added"][:20]:
            L.append("  - + %s" % p)
        for p in diff["removed"][:20]:
            L.append("  - − %s" % p)
        for p, a, b in diff["grew"][:20]:
            L.append("  - ↑ %s (%s → %s)" % (p, kb(a), kb(b)))
        L.append("")
    advice = read_text(os.path.join(run, "advice.md"))
    if advice and advice.strip():
        L.append("## %s" % t["advice"])
        L.append("")
        L.append(advice.strip())
        L.append("")
    L.append("## %s" % t["next"])
    L.append("")
    L.append(t["next_text"])
    L.append("")
    flag_n = len(flagged_lines) + len(added) + sum(1 for _, a in pair_rows if a["v"] != "UNSURE")
    unsure_n = len(unsure_lines) + sum(1 for _, a in pair_rows if a["v"] == "UNSURE")
    summary = t["say_facts" if depth == "facts" else "say_text"].format(
        path=os.path.join(run, "report.md"), files=len(scan["items"]),
        mech=len(scan["findings"]), flag=flag_n, unsure=unsure_n)
    return "\n".join(L), summary


def cmd_report(args):
    run, scan, state = load_run(args)
    if scan.get("mode") == "probe":
        die("This run is a probe. Finish it with `grade`, then run `scan` for the real check.")
    lang = args.lang or state.get("lang") or default_lang()
    text, summary = build_report(run, scan, state, lang)
    path = os.path.join(run, "report.md")
    write_text(path, text + "\n")
    state["reported"] = True
    save_state(run, state)
    lines, pairs, batches = pending(scan, state)
    out("[agent-selfcheck] Report written: %s" % path)
    if lines or pairs or batches:
        out("NOTE: some steps were not finished (%d lines, %d pairs, %d batches). The report says so."
            % (len(lines), len(pairs), len(batches)))
    out("")
    out(T.get(lang, T["en"])["say"])
    out(summary)
    write_text(os.path.join(run, "current-step.md"), summary + "\n")
    out("")
    out("(UTF-8 copy of this message: %s)" % os.path.join(run, "current-step.md"))
    out("Stop here. Do not change, move or delete any file unless the user approves that item.")


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------


def add_scope_args(p):
    """Options that say what a check covers; shared by `scan` and `run`."""
    p.add_argument("--project", action="append", help="a project folder to include (repeatable)")
    p.add_argument("--root", action="append", help="any folder of notes/instructions to include (repeatable)")
    p.add_argument("--only-root", action="store_true", help="check only --root/--project, skip platform homes")
    p.add_argument("--changed-only", action="store_true",
                   help="queue for reading only files that are new or changed since the last check")
    p.add_argument("--platform", action="append", help="limit to these platform keys (see detect)")
    p.add_argument("--exclude", action="append", help="extra name pattern never to open (repeatable)")
    p.add_argument("--stale-days", type=int)
    p.add_argument("--big-kb", type=int)
    p.add_argument("--max-items", type=int)
    p.add_argument("--batch-kb", type=int)
    p.add_argument("--lang", choices=["en", "zh"])
    p.add_argument("--today", help=argparse.SUPPRESS)
    p.add_argument("--out", help="folder for run data (default: ~/.agent-selfcheck/runs)")


def add_api_args(p):
    p.add_argument("--api", required=True,
                   help="base address of an OpenAI-style API, for example http://127.0.0.1:5001/v1")
    p.add_argument("--model", default="local", help="model name to send to the API and to record")
    p.add_argument("--api-key-env", help="NAME of the environment variable that holds the API key, if one is needed")
    p.add_argument("--allow-remote", action="store_true",
                   help="allow an address that is not on this machine (lines from your notes are sent there)")
    p.add_argument("--max-tokens", type=int, default=3000,
                   help="room for the reply; models that think before answering use a thousand or more")


def main():
    setup_stdout()
    ap = argparse.ArgumentParser(prog="selfcheck.py", description="Read-only self-check for AI agent setups.")
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("detect", help="show which agent platforms exist on this machine")

    p = sub.add_parser("probe", help="short practice round that shows whether your judgments can be used")
    p.add_argument("--model", help="your model name, if you know it")

    p = sub.add_parser("grade", help="finish the practice round and print the result")
    p.add_argument("--model")
    p.add_argument("--run")

    p = sub.add_parser("scan", help="start a check: scan files and run the mechanical checks")
    p.add_argument("--depth", choices=DEPTHS,
                   help="facts = script only; lines = plus judging dated lines (default); read = plus reading every file")
    p.add_argument("--probe", help="id printed by `grade`: use the result of that practice round")
    p.add_argument("--model", help="your model name: use its probe result if it is under 90 days old")
    add_scope_args(p)

    p = sub.add_parser("auto", help="let the script put the open dated lines to a model over an OpenAI-style API")
    add_api_args(p)
    p.add_argument("--run")

    p = sub.add_parser("run", help="whole check in one go, the script calling the model (for models that cannot run commands)")
    add_api_args(p)
    p.add_argument("--probe", dest="with_probe", action="store_true",
                   help="run the practice round first (optional; for models less capable than %s, or when unsure)" % CALIBRATED_WITH)
    p.add_argument("--depth", choices=["facts", "lines"],
                   help="facts = do not use the model's judgments at all; lines = the model judges dated lines (default)")
    add_scope_args(p)

    p = sub.add_parser("fix", help="change files safely: edit copies, a person reviews, a person replaces")
    fsub = p.add_subparsers(dest="fix_cmd")
    f = fsub.add_parser("take", help="copy a file; you then edit the copy, never the real file")
    f.add_argument("files", nargs="+")
    f.add_argument("--why", help="one sentence: what you will change and why")
    f = fsub.add_parser("new", help="plan a new file; you write its content into a copy")
    f.add_argument("target")
    f.add_argument("--why")
    f = fsub.add_parser("remove", help="plan the deletion of a file")
    f.add_argument("file")
    f.add_argument("--why")
    f = fsub.add_parser("why", help="set the reason for change number N")
    f.add_argument("number", type=int)
    f.add_argument("text")
    f = fsub.add_parser("review", help="write the before/after document for a person to read")
    f.add_argument("--lang", choices=["en", "zh"])
    f = fsub.add_parser("apply", help="PERSON ONLY: replace the real files. Cannot be undone.")
    f.add_argument("--only", help="numbers to replace, for example 1,3")
    f.add_argument("--lang", choices=["en", "zh"])
    fsub.add_parser("status", help="list the planned changes")

    p = sub.add_parser("next", help="show the next thing to do")
    p.add_argument("--run")

    p = sub.add_parser("answer", help="answer a line or pair item")
    p.add_argument("items", nargs="+", help="L1 KEEP   or   L1=KEEP L2=STALE")
    p.add_argument("--note")
    p.add_argument("--run")

    p = sub.add_parser("add", help="add a finding with a word-for-word quote")
    p.add_argument("--code", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--quote", required=True)
    p.add_argument("--note")
    p.add_argument("--other")
    p.add_argument("--other-quote", dest="other_quote")
    p.add_argument("--run")

    p = sub.add_parser("import", help="add many findings from a text file: path | CODE | quote | note [| other | other quote]")
    p.add_argument("file")
    p.add_argument("--run")

    p = sub.add_parser("done", help="mark a reading batch as finished")
    p.add_argument("batch")
    p.add_argument("--run")

    p = sub.add_parser("report", help="build report.md")
    p.add_argument("--lang", choices=["en", "zh"])
    p.add_argument("--run")

    p = sub.add_parser("status", help="show progress of the current check")
    p.add_argument("--run")

    args = ap.parse_args()
    table = {"detect": cmd_detect, "probe": cmd_probe, "grade": cmd_grade, "scan": cmd_scan,
             "next": cmd_next, "answer": cmd_answer, "add": cmd_add, "import": cmd_import,
             "done": cmd_done, "report": cmd_report, "status": cmd_status,
             "auto": cmd_auto, "run": cmd_run}
    if not args.cmd:
        ap.print_help()
        out("")
        out("Start here:   %s detect" % cmd_prefix())
        return
    if args.cmd == "fix":
        fix_table = {"take": cmd_fix_take, "new": cmd_fix_new, "remove": cmd_fix_remove, "why": cmd_fix_why,
                     "review": cmd_fix_review, "apply": cmd_fix_apply, "status": cmd_fix_status}
        if not args.fix_cmd:
            die("Say which fix step: take, new, remove, why, review, apply or status.")
        fix_table[args.fix_cmd](args)
        return
    table[args.cmd](args)


if __name__ == "__main__":
    main()
