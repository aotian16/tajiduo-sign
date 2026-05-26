# 塔吉多自动签到 (tajiduo-sign)

> [Hermes Agent](https://hermes-agent.nousresearch.com/docs) 生成的青龙面板签到脚本
> 参考自 [koishi-plugin-tgd-sign](https://github.com/pynickle/koishi-plugin-tgd-sign) by [pynickle](https://github.com/pynickle)

塔吉多 App（完美世界）社区自动签到脚本，支持幻塔社区、异环社区的签到以及游戏角色签到。

## 功能

- ✅ Token 自动刷新 & 回写（无需手动更新 refreshToken）
- ✅ 社区签到（幻塔社区 + 异环社区）
- ✅ 游戏角色签到（幻塔 + 异环）
- ✅ 重复签到检测（不会重复签到）
- ✅ 推送通知（青龙面板内置通知）
- ✅ 连续签到天数 & 奖励显示

## 环境变量

| 变量 | 必填 | 说明 |
|---|---|---|
| `TGD_REFRESH_TOKEN` | ✅ | 刷新令牌（登录抓包获取） |
| `TGD_UID` | ✅ | 用户 ID |
| `TGD_DEVICE_ID` | ❌ | 设备 ID，不填自动根据 UID+Token 生成 |

### 首次获取 Token

1. 用抓包工具（如 HttpCanary、Charles、Proxyman）抓取塔吉多 App 登录请求
2. 拦截 `POST /usercenter/api/login` 的响应
3. 从响应 JSON 中提取 `refreshToken` 和 `uid`
4. 添加到青龙面板环境变量

## 青龙面板配置

### 方式一：订阅仓库（推荐）

```
https://github.com/aotian16/tajiduo-sign.git
```

添加后脚本路径：`tajiduo-sign/tajiduo_sign.py`

然后在青龙面板添加环境变量：
- `TGD_REFRESH_TOKEN` = 你的刷新令牌
- `TGD_UID` = 你的用户 ID

### 方式二：手动添加

1. 在青龙面板「脚本管理」中新建 `tajiduo_sign.py`
2. 复制本脚本内容粘贴保存
3. 添加环境变量 `TGD_REFRESH_TOKEN` 和 `TGD_UID`
4. 创建定时任务，执行命令：`python3 /ql/scripts/tajiduo_sign.py`

## Token 自动续期

脚本每次运行会自动刷新 accessToken，如果刷新后的 refreshToken 发生了变化，会自动回写到青龙面板环境变量，无需手动更新。

登录过期时（HTTP 402），会推送通知提醒重新抓包。

## 注意

- 本脚本依赖于青龙面板的内置 API（`QLAPI`）进行 Token 回写和通知推送
- 如果脱离青龙面板运行，需要自行处理 Token 持久化和通知逻辑
