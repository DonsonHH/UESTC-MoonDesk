# UESTC MoonDesk

为「晚安成电」组长设计的自托管工作台。用手机登记需要核对的成员，回到电脑按姓名、学号或状态查找，逐人更新情况。每位组长只看得到自己的名单。

[下载最新版](https://github.com/DonsonHH/UESTC-MoonDesk/releases/latest) · [部署与验证](docs/deployment.md) · [使用指南](docs/guide.md) · [安全说明](SECURITY.md)

![今日工作台的登记名单与核对进度，使用虚构数据](docs/workspace.png)

**进度环统计本站已核对的登记。** 公开版不托管学校密码或微信凭据，也不会向学校提交签到。最终结果请在[校方页面](https://jzsz.uestc.edu.cn/daily-checkin-h5/index.html?appId=294#/pages/student/fill-out-today/home/index)核对。

## 第一次使用

- **管理员**在[配对电脑](docs/deployment.md)上打开管理中心，开通账号并私下发送一次性激活码。
- **工作人员**在登录页选择「激活账号」，设置独立密码。进入「今日工作台」后可批量登记，名单按北京时间分日。
- **维护者**使用 Python 3.11 或 3.12、Node.js 22 及以上版本。解压后可先[运行本地测试](docs/deployment.md#启动前验证)，无需学校账号或 QQ 密钥。

[MIT 许可](LICENSE) · [代码来源](docs/NOTICE.md)
