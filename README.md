# 塔吉多自动签到

自动完成塔吉多 App 每日签到：幻塔社区 + 异环社区签到、游戏角色签到（异环等），签到结果推送通知。

## ✨ 特性

| 特性 | 说明 |
|---|---|
| 自动登录 | 手机号+密码登录，每次运行自动换新 token，**不用手动抓包续期** |
| 社区签到 | 幻塔社区 + 异环社区每日签到 |
| 游戏签到 | 自动获取绑定角色并签到（getGameRecordCard + H5 接口） |
| 双通道通知 | 青龙内置通知 + Bark 直推 iPhone |
| 青龙适配 | QLAPI 环境变量回写、系统通知、定时任务 |

## 环境变量

| 变量 | 必填 | 说明 |
|---|---|---|
| `TGD_PHONE` | 推荐 | 塔吉多登录手机号 |
| `TGD_PASSWORD` | 推荐 | 塔吉多登录密码 |
| `TGD_UID` | 可选 | BBS 用户 ID（自动登录时自动获取） |
| `TGD_DEVICE_ID` | 可选 | 设备 ID，不填自动生成并回写 |
| `TGD_BARK_KEY` | 可选 | Bark 推送 key（`https://api.day.app/<key>/`） |
| `TGD_REFRESH_TOKEN` | 备选 | 未配置手机号/密码时的刷新令牌模式 |

> **推荐**配置 `TGD_PHONE` + `TGD_PASSWORD`：脚本每次运行自动登录拿全新 token，永不过期。
> 只配 `TGD_REFRESH_TOKEN` 也能跑，但 token 几天后会过期，需要重新抓包（响应里的 `refreshToken` 字段，注意别填成 `accessToken`）。

## 青龙面板部署

1. 将 `tajiduo_sign.py` 放入青龙脚本目录（或订阅本仓库 `tajiduo-sign`）
2. 依赖：`pycryptodome`（青龙「依赖管理」里安装，仅自动登录需要）
3. 添加环境变量（见上表）
4. 创建定时任务：`task tajiduo_sign.py`，推荐 `0 30 9 * * *`（每天 9:30）

## 本地运行测试

```bash
pip3 install pycryptodome
TGD_PHONE=手机号 TGD_PASSWORD=密码 python3 tajiduo_sign.py
```

## 通知说明

- 青龙内运行：走 `QLAPI.systemNotify`（青龙系统通知）+ Bark 直推，双通道
- 青龙未配置通知渠道时，Bark 直推保证能收到
- 本地运行：无 QLAPI 时自动降级为 Bark（需 `TGD_BARK_KEY`）

## 参考项目

本脚本的接口协议参考了以下开源项目（感谢原作者）：

| 项目 | 用途 |
|---|---|
| [SkyBlue997/tjd-daily](https://github.com/SkyBlue997/tjd-daily) | 自动登录流程（laohu 账号系统 + BBS token 换取）、H5 头游戏签到 |
| [pynickle/koishi-plugin-tgd-sign](https://github.com/pynickle/koishi-plugin-tgd-sign) | ds 签名算法、refreshToken 刷新流程 |

> 接口可能随 App 版本更新而变化，如遇失效可参考上述项目的最新实现或重新抓包对比。

## 免责声明

本脚本仅用于学习交流，请勿用于商业用途。
