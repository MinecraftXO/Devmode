#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""gitcode 发布：打 tag + 建 Release + 上传 zip 附件。

用户约定（2026-10-07）：**每次更新都上传（git-release.sh），但不发版**——
发行版只在你明确开口时创建，本脚本**绝不自动发**，必须显式指定类型。

用法：
    python tools/publish_release.py --pre           # 发预发布
    python tools/publish_release.py --release       # 发正式
    python tools/publish_release.py --dry-run ...   # 只预览，不写任何东西
    python tools/publish_release.py --no-attach     # 不发 zip 附件
    python tools/publish_release.py --tag vX.Y.Z    # 覆盖 tag 名（演练用）
    python tools/publish_release.py                 # 不带参数 ⇒ 什么都不做，只提示

参考节奏（用户 2026-10-07 定，看版本号**第三位**，仅为提示，不驱动任何动作）：
    = 25 / 75  → 预发布（release_status = pre）
    =  0 / 50  → 正式  （release_status = latest）
    其他       → 不发（用户原话「其他看我怎么说」）

令牌来源（按序取第一个可用的）：
    1) --token 参数
    2) 环境变量 GITCODE_TOKEN
    3) ``git credential fill``（Windows 凭据管理器里已存的 gitcode 凭据）

核验说明（2026-10-07 实测，GitCode 平台限制）：
    发行版附件的下载端点 ``https://gitcode.com/{owner}/{repo}/releases/download/{tag}/{file}``
    **用 PAT 取不到** —— Bearer / Basic / PRIVATE-TOKEN / access_token 查询参数 / Cookie 各种形式
    一律 403（连**不存在的文件名**也返回 403，说明该路由对「非浏览器会话」整体拒绝，不做存在性判断）。
    ``/api/v5/.../releases/{tag}/attach_files/{id}/download`` 也不存在（404 NOT_PATH）。
    ⇒ 脚本侧只能靠 ``GET /releases`` 的 ``assets[]`` 里出现 ``type=attach`` + 正确文件名来确认
    「确实传上去了」；**真正的下载校验请在浏览器里点一下附件**（登录会话下正常）。
"""
from __future__ import print_function

import argparse
import io
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

OWNER = "miden123"
REPO = "devmode"
API = "https://api.gitcode.com/api/v5/repos/%s/%s" % (OWNER, REPO)
WEB = "https://gitcode.com/%s/%s" % (OWNER, REPO)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PRE_NODES = (25, 75)          # 预发布节点
REL_NODES = (0, 50)           # 正式节点
MAX_BODY = 12000


# ---------------------------------------------------------------- 小工具

def say(msg):
    print("[publish] %s" % msg)


def die(msg, code=1):
    print("[publish] 中止：%s" % msg, file=sys.stderr)
    sys.exit(code)


def git(*args, **kw):
    p = subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True,
                       encoding="utf-8", errors="replace")
    if kw.get("check") and p.returncode != 0:
        die("git %s 失败：%s" % (" ".join(args), (p.stderr or p.stdout).strip()))
    return (p.stdout or "").strip()


# ---------------------------------------------------------------- 版本号

def read_version():
    with io.open(os.path.join(ROOT, "Info.json"), "rb") as f:
        return json.loads(f.read().decode("utf-8-sig"))["Version"]


def next_node(parts):
    """下一个发布节点（第三位到 75 之后进位）。"""
    a, b, c = parts
    for n in (25, 50, 75):
        if c < n:
            return "%d.%d.%d（%s）" % (a, b, n, "预发布" if n in PRE_NODES else "正式")
    return "%d.%d.0（正式，进位）" % (a, b + 1)


# ---------------------------------------------------------------- 令牌

def get_token(explicit=None):
    if explicit:
        return explicit
    env = os.environ.get("GITCODE_TOKEN", "").strip()
    if env:
        return env
    p = subprocess.run(["git", "credential", "fill"], cwd=ROOT, input="protocol=https\nhost=gitcode.com\n\n",
                       capture_output=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            tok = line.split("=", 1)[1].strip()
            if tok:
                return tok
    die("取不到 gitcode 令牌：请设环境变量 GITCODE_TOKEN，或用 --token 传入")


# ---------------------------------------------------------------- HTTP

def api(method, path, payload=None, token=None):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json; charset=utf-8")
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            txt = r.read().decode("utf-8", "replace")
            return json.loads(txt) if txt.strip() else None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        die("API %s %s → HTTP %s %s" % (method, path, e.code, body))
    except urllib.error.URLError as e:
        die("API %s %s 网络失败：%s" % (method, path, e.reason))


def upload_asset(tag, path, token):
    # ⚠ 上传走预签名 URL（PUT），返回 200 即成功；但**下载**同名的 releases/download 路由
    # 用 PAT 一律 403（私有仓库需浏览器会话），所以这里不做下载回验，见模块头「核验说明」。
    name = os.path.basename(path)
    info = api("GET", "/releases/%s/upload_url?file_name=%s" % (urllib.parse.quote(tag), urllib.parse.quote(name)),
               token=token)
    url = info.get("url")
    if not url:
        die("拿不到上传地址：%s" % json.dumps(info, ensure_ascii=False)[:300])
    headers = info.get("headers") or {}
    with open(path, "rb") as f:
        body = f.read()
    req = urllib.request.Request(url, data=body, method="PUT")
    for k, v in headers.items():
        req.add_header(k, v)
    if not any(k.lower() == "content-type" for k in headers):
        req.add_header("Content-Type", "application/octet-stream")
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status
    except urllib.error.HTTPError as e:
        die("附件上传失败：HTTP %s %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))


# ---------------------------------------------------------------- 发布说明

def extract_notes(version):
    p = os.path.join(ROOT, "dist", "devmode", "更新说明.md")
    if not os.path.isfile(p):
        return ""
    out, on = [], False
    with io.open(p, encoding="utf-8") as f:
        for ln in f.read().splitlines():
            if ln.startswith("## v"):
                if on:
                    break
                if ln[3:].strip().split()[0] == "v" + version:
                    on = True
                    continue
            elif on:
                out.append(ln)
    txt = "\n".join(out).strip()
    if len(txt) > MAX_BODY:
        txt = txt[:MAX_BODY].rstrip() + "\n\n…（完整说明见仓库 `dist/devmode/更新说明.md`）"
    return txt


def find_zip(version):
    d = os.path.join(ROOT, "dist")
    if not os.path.isdir(d):
        return None
    hits = sorted(f for f in os.listdir(d)
                  if f.startswith("devmode-%s-" % version) and f.endswith(".zip"))
    return os.path.join(d, hits[-1]) if hits else None


# ---------------------------------------------------------------- 主流程

def main():
    ap = argparse.ArgumentParser(add_help=True)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--pre", action="store_true", help="强制按预发布发")
    g.add_argument("--release", action="store_true", help="强制按正式发")
    ap.add_argument("--dry-run", action="store_true", help="只判定，不写任何东西")
    ap.add_argument("--no-attach", action="store_true", help="不传 zip 附件")
    ap.add_argument("--tag", help="覆盖 tag 名（演练用）")
    ap.add_argument("--token", help="gitcode 访问令牌")
    a = ap.parse_args()

    version = read_version()
    parts = [int(x) for x in version.split(".")]
    # 2026-10-07 用户约定「每次更新都上传，不要发行」⇒ 不再按节点自动发，
    # 类型只能来自 --pre / --release；不带参数就是「什么都不做」。
    kind = "pre" if a.pre else ("latest" if a.release else None)
    tag = a.tag or ("v" + version)

    say("Info.json 版本 = %s（第三位 %d）" % (version, parts[-1]))
    if kind is None:
        say("未指定发布类型 ⇒ **不发版**（约定：每次更新只上传，不发行）")
        say("参考节奏：第三位 25/75 = 预发布、0/50 = 正式；当前若按节奏，下一个节点是 %s" % next_node(parts))
        say("要发就显式说：`./git-publish.sh --pre` 或 `./git-publish.sh --release`")
        return 0
    say("类型 = %s，tag = %s" % ("预发布" if kind == "pre" else "正式", tag))

    notes = extract_notes(version)
    zip_path = None if a.no_attach else find_zip(version)
    say("发布说明 %d 字；附件 %s" % (len(notes), os.path.basename(zip_path) if zip_path else "（无）"))

    if a.dry_run:
        say("--dry-run：以下动作将执行（现在不动）")
        say("  1) git tag -a %s && git push origin %s" % (tag, tag))
        say("  2) POST /releases  tag_name=%s release_status=%s" % (tag, kind))
        if zip_path:
            say("  3) GET upload_url → PUT %s" % os.path.basename(zip_path))
        say("  4) 链接 %s/releases/tag/%s" % (WEB, tag))
        if notes:
            say("说明预览：\n%s\n---" % "\n".join(notes.splitlines()[:6]))
        return 0

    # 前置检查
    if git("status", "--porcelain"):
        die("工作区不干净，先提交（可跑 git-release.sh）")
    head = git("rev-parse", "HEAD")
    remote = ""
    try:
        out = git("ls-remote", "origin", "refs/heads/master")
        remote = out.split()[0] if out else ""
    except SystemExit:
        pass
    if remote and head != remote:
        say("⚠ 本地 HEAD %s 与远端 master %s 不一致" % (head[:8], remote[:8]))
    if git("tag", "-l", tag):
        say("tag %s 已存在 ⇒ 只补 Release/附件，不重复打 tag" % tag)
    else:
        git("tag", "-a", tag, "-m", "devmode %s%s" % (version, "（预发布）" if kind == "pre" else ""))
        git("push", "origin", tag)
        say("已推 tag %s" % tag)

    token = get_token(a.token)

    payload = {
        "tag_name": tag,
        "name": "devmode %s%s" % (version, "（预发布）" if kind == "pre" else ""),
        "body": notes or "详见仓库 `dist/devmode/更新说明.md`。",
        "target_commitish": "master",
        "release_status": kind,
    }
    rel = api("POST", "/releases", payload, token=token)
    say("Release 已创建：%s" % ((rel or {}).get("tag_name", tag)))

    if zip_path:
        code = upload_asset(tag, zip_path, token)
        say("附件已上传（HTTP %s）：%s" % (code, os.path.basename(zip_path)))

    say("完成 → %s/releases/tag/%s" % (WEB, tag))
    return 0


if __name__ == "__main__":
    sys.exit(main())
