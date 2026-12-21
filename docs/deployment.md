# 部署 MoonDesk

## 启动前验证

使用 Python 3.11 或 3.12、Node.js 22 或更高版本。以下命令从仓库根目录运行。

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -q
node --test tests/desktop.test.mjs
python -m tests.smoke
```

在 Windows PowerShell 中，激活虚拟环境用 `.\.venv\Scripts\Activate.ps1`。冒烟测试使用临时目录、临时设备密钥和本机空闲端口 8472、8473，不需要学校账号或 QQ 密钥。请在启动正式服务前运行。

如需在浏览器中验证开通账号、激活、登记和停用，可在同一虚拟环境运行以下可选测试。测试使用临时数据库，拦截所有外部请求。

```sh
python -m pip install "playwright>=1.50,<2"
python -m playwright install chromium
python -m tests.ui_smoke
```

## 只读检查

在本地读取工作台日志。工具只输出错误分类和计数，不会上传文件或发送消息。

~~~sh
python -m moondesk.diagnostics /path/to/moondesk.log
~~~

发现私聊回调失败、回复排队失败、发送结果不明或后台异常时，命令返回非零退出码。文件读取失败时，输出中的 `collection_ok` 为假，计数为空。检查通过只说明输入中没有匹配的错误，无法证明收件人已读消息。

如果另有账号状态采集程序，可追加 `--probe /path/to/status.json`。文件只需提供 `bound` 和 `live_state`。已绑定但状态不可达会使检查失败。明确读到「仅会话可用」表示采集成功，不能据此判断授权能否续期。

集成方可使用 `moondesk.receipt_policy` 的两个独立检查。`authorization_is_current` 要求操作开始与生效前的授权版本相同，重新授权时需生成新版本。`preflight_retry_allowed` 只允许重试明确标为暂时故障、无需重新授权且尚未尝试写入的操作。两个检查都不会发起请求。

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

使用前请阅读[安全说明](../SECURITY.md)。

## 升级与缓存

先备份状态目录，将新版本解压到独立目录。启动时沿用原来的 `--state`，不要重复执行 `init`。保留最近可用的旧版本，便于回滚。

只有带版本号的公开样式、脚本和校园插画允许长期缓存。HTML、管理端、接口和错误响应都应保留 `no-store`。代理不要覆盖这些响应头。

若要让升级前打开的页面仍能加载旧资源，切换前将上一版的 `desk.css`、`desk.js` 和 `campus.svg` 从旧版 `desk/` 复制到新版 `desk/.previous/`。服务按文件内容校验版本。首次使用带版本号资源的版本时无需复制。
