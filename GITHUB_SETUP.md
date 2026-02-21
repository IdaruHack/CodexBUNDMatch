# 上传到 GitHub 配置说明

## 1. 配置 Git 用户（首次必须，否则无法 commit）

**推荐：在 Cursor 里一步到位，对本机所有项目生效**

1. 在 Cursor 按 **Ctrl+`** 打开终端（或菜单 终端 → 新建终端）
2. 复制下面两行，把 `你的名字` 和 `你的邮箱` 改成自己的，粘贴到终端回车：

```bash
git config --global user.name "你的名字"
git config --global user.email "你的邮箱"
```

3. 配置一次即可，以后所有项目（包括其他仓库）都不用再设。

邮箱建议用 GitHub 账号邮箱；若在 GitHub 开启了邮箱隐私，可用：`用户名@users.noreply.github.com`。

**只想对当前项目生效**时再用（一般不必要）：

```bash
git config user.name "你的名字"
git config user.email "你的邮箱"
```

## 2. 确认不要提交的内容

已通过 `.gitignore` 排除，**不会**被提交：

- `config.py`（含 API 密钥）
- `venv/`、`dist/`、`build/`
- `__pycache__/`、`playwright-browsers/`

请勿删除 `.gitignore`，也不要强制添加 `config.py`。

## 3. 提交并推送到 GitHub

```bash
cd d:\project_code

# 查看将要提交的文件
git status

# 添加所有文件（会遵守 .gitignore）
git add .

# 提交
git commit -m "初始提交：德甲比赛优秀球员分析"

# 推送到 GitHub（当前远程为 origin，主分支一般为 main 或 master）
git push -u origin main
```

若默认分支是 `master`，则：

```bash
git push -u origin master
```

## 4. 若 push 时提示需要登录

- **HTTPS**：会提示输入 GitHub 用户名和密码；密码处需填 **Personal Access Token**（不再支持账号密码）。
  - 创建 Token：GitHub → Settings → Developer settings → Personal access tokens → Generate new token，勾选 `repo`。
- **SSH**：若已配置 SSH 密钥并添加到 GitHub，可把远程改为 SSH 再 push：
  ```bash
  git remote set-url origin git@github.com:IdaruHack/CodexBUNDMatch.git
  git push -u origin main
  ```

## 5. 当前远程地址

- 已配置：`https://github.com/IdaruHack/CodexBUNDMatch.git`
- 查看：`git remote -v`
