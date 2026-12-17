# UESTC MoonDesk

晚安成电群组登记工作台。组长可以在手机或电脑上记录当天需要核对的成员，逐人更正情况，按状态筛选。管理员使用独立的桌面入口开通账号。可选的 QQ 机器人只接收指定账号的私聊。

这是社区维护的自托管项目。**工作台登记与学校确认分开。** 公开版不托管学校密码、微信凭据或浏览器会话，不会自动向学校提交。校方结果以[晚安成电页面](https://jzsz.uestc.edu.cn/daily-checkin-h5/index.html?appId=294#/pages/student/fill-out-today/home/index)为准。

![MoonDesk 桌面登录页，左侧为校园夜景，右侧为工作人员登录表单](docs/login.png)

## 界面预览

手机和电脑默认跟随系统的深浅色设置。今日登记按北京时间分日，支持按状态筛选。离开标签页时，已经展开的密码会自动隐藏。

<p align="center">
  <img src="docs/today.png" width="37%" alt="手机深色模式下的今日登记与状态筛选">
  &nbsp;&nbsp;
  <img src="docs/accounts.png" width="37%" alt="管理中心的账号列表和开通入口">
</p>

截图均使用虚构数据。管理中心仍需通过已配对的设备访问。

## 日常使用

| 使用者 | 可以做什么 |
| --- | --- |
| 管理员 | 通过已配对的电脑进入管理中心，开通、停用、恢复或重置账号。账号列表不展示其他组长的登记。 |
| 工作人员 | 用一次性激活码设置独立密码，在「今日登记」输入姓名或 13 位学号，逐行修改或撤销。 |
| QQ 私聊接收人 | 发送「未签到 示例甲 示例乙」「撤销 示例甲」「查询」，与管理员自己的工作台同步。 |

新登记默认为「待核对」。重复登记保留最近一次更正。若两台设备同时编辑，旧页面必须先核对新版本。按北京时间分日，名单为空只代表当前没有登记。

## 启动前验证

使用 Python 3.11 或 3.12、Node.js 22 或更高版本。以下命令从仓库根目录运行。

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -q
node --test desktop/test.mjs
python smoke.py
```

在 Windows PowerShell 中，激活虚拟环境用 `.\.venv\Scripts\Activate.ps1`。冒烟测试使用临时目录、临时设备密钥和本机空闲端口 8472、8473，不需要学校账号或 QQ 密钥。请在启动正式服务前运行。

## 自托管

### 1. 在管理员的电脑上配对

```sh
node desktop/pair.mjs
```

只把生成的 `~/.moondesk/desktop.pub` 传给服务器。私钥 `desktop.pem` 留在原电脑。请确保该目录只允许本人读取。脚本不会覆盖已有配对。

### 2. 在服务器初始化并启动

把示例域名替换成自己的真实 HTTPS 域名。请用同一个低权限系统账号运行两个进程。状态目录应位于源码和网站静态目录之外。

```sh
python server.py init --state /srv/moondesk/state --public-key /path/to/desktop.pub
python server.py web --state /srv/moondesk/state --origin https://desk.example.org
```

在另一个终端启动管理端。

```sh
python server.py admin --state /srv/moondesk/state --origin https://desk.example.org
```

初始化仅运行一次。常驻部署时可用进程管理器分别托管两个命令。备份状态目录时要同时保留数据库、数据密钥和设备公钥。

### 3. 只对外发布工作人员端

将同机的 HTTPS 反向代理指向 `127.0.0.1:8472`。保留配置的域名，并覆盖传入的代理头。例如在已配置 TLS 的 Nginx 站点中加入以下规则。

```nginx
location / {
    proxy_pass http://127.0.0.1:8472;
    proxy_set_header Host desk.example.org;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Real-IP $remote_addr;
}
```

**不要公开 8473。** 这是管理员的本机端口，必须留在回环网络。管理员在另一台电脑上时，用自己的受限 SSH 通道做本地转发。

```sh
ssh -N -T -L 127.0.0.1:8473:127.0.0.1:8473 user@your-server
```

在已配对的电脑上验证后打开管理中心。同机部署可跳过 SSH 步骤。

```sh
node desktop/launch.mjs --verify
node desktop/launch.mjs
```

在「账号管理」中生成工作人员邀请。激活码只显示一次，24 小时内有效。邀请链接始终指向配置的公网域名。不要把管理端链接或配对私钥发给工作人员。

### 4. 可选的 QQ 私聊

默认关闭。准备好自己的官方 QQ 机器人后，在仓库外建立权限受限的 JSON 配置文件。字段为 `app_id`、`app_secret`、`callback_key` 和 `owner`。其中 `owner` 为指定接收人在该机器人下的私聊 OpenID。`callback_key` 由部署者使用安全随机源生成，格式为 64 位小写十六进制字符。

给工作人员端启动命令增加 `--qq-file /path/to/private.json`。在 QQ 开放平台订阅单聊事件，回调地址为公网域名下的 `/api/qq/callback/<callback_key>`。启用前请在代理中关闭该路径的访问日志。群消息和其他账号的私聊均不处理。

## 公开版范围

- `staff.py`、`private_admin.py` 和 `desk/` 负责独立账号、管理入口和当日登记。
- `qq_inbox.py` 和 `qq_bot.py` 负责可选的私聊登记、验签、去重及回复。
- `receipt_policy.py` 是独立的离线校验模块，提供时间、群组范围、空名单和状态一致性测试。它不连接校方，也不构成校方回执。

请阅读[安全和数据边界](SECURITY.md)、[代码来源](THIRD_PARTY_NOTICES.md)及 [MIT 许可证](LICENSE)。
