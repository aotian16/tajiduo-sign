#!/usr/bin/env python3
"""
塔吉多自动签到脚本 - 青龙面板版

环境变量:
  TGD_REFRESH_TOKEN   - 刷新令牌（必填）
  TGD_UID             - 用户ID（必填）
  TGD_DEVICE_ID       - 设备ID（可选，不填自动生成）

首次使用:
  1. 用抓包工具抓塔吉多App登录 POST /usercenter/api/login
  2. 从响应中提取 refreshToken 和 uid
  3. 添加到青龙环境变量

流程:
  1. 刷新 accessToken（自动回写新 refreshToken）
  2. 社区签到（幻塔社区 + 异环社区）
  3. 获取游戏角色（幻塔 + 异环）
  4. 游戏角色签到
  5. 推送通知
"""

import hashlib, random, string, time, json, os
import urllib.request, urllib.parse, ssl, sys


APP_VERSION = "1.2.2"
DS_SALT = "pUds3dfMkl"
GAME_IDS = {"1256": "幻塔", "1289": "异环"}
COMMUNITIES = [("1", "幻塔社区"), ("2", "异环社区")]
USER_AGENT = "okhttp/4.12.0"
BASE_URL = "https://bbs-api.tajiduo.com"
ALREADY_MARKERS = ["已经签到", "签到过", "重复签到"]

_CHARS = string.ascii_letters + string.digits


def generate_ds():
    ts = str(int(time.time()))
    nonce = ''.join(random.choices(_CHARS, k=8))
    digest = hashlib.md5(f"{ts}{nonce}{APP_VERSION}{DS_SALT}".encode()).hexdigest()
    return f"{ts},{nonce},{digest}"

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE


def _request(method, url, data=None, headers=None):
    """通用 HTTP 请求"""
    hdrs = {
        "platform": "android",
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": USER_AGENT,
    }
    if headers:
        hdrs.update(headers)

    if isinstance(data, dict):
        data = urllib.parse.urlencode(data).encode()
    elif data == "":
        data = b""

    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=30, context=_CTX)
        return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode())
        except Exception:
            body = {"msg": str(e)}
        return e.code, body
    except Exception as e:
        return 0, {"msg": str(e)}

def refresh_token(refresh_token_val, uid, device_id):
    """刷新 accessToken。POST /usercenter/api/refreshToken"""
    st, body = _request(
        "POST", f"{BASE_URL}/usercenter/api/refreshToken", "",
        {"uid": uid, "authorization": refresh_token_val,
         "deviceid": device_id, "appversion": APP_VERSION, "ds": generate_ds()}
    )
    if st == 200 and body.get("code") == 0 and body.get("msg") == "ok":
        d = body.get("data", {})
        print("accessToken")
        print(d.get("accessToken"))
        print("refreshToken")
        print(d.get("refreshToken"))
        return True, d.get("accessToken"), d.get("refreshToken")
    if st == 402:
        return False, None, None  # token expired
    return False, None, body.get("msg", "刷新token失败")


def app_signin(access_token, uid, device_id, community_id):
    """社区签到。POST /apihub/api/signin"""
    st, body = _request(
        "POST", f"{BASE_URL}/apihub/api/signin",
        {"communityId": community_id},
        {"authorization": access_token, "uid": uid,
         "deviceid": device_id, "appversion": APP_VERSION, "ds": generate_ds()}
    )
    if st == 200 and body.get("code") == 0 and body.get("msg") == "ok":
        return True, body.get("data", {})
    return False, body.get("msg", "签到失败")


def get_game_roles(access_token, uid, device_id, game_id):
    """获取游戏角色。GET /usercenter/api/v2/getGameRoles"""
    st, body = _request(
        "GET", f"{BASE_URL}/usercenter/api/v2/getGameRoles?gameId={game_id}",
        headers={"authorization": access_token, "uid": uid,
                 "deviceid": device_id, "appversion": APP_VERSION, "ds": generate_ds()}
    )
    if st != 200 or body.get("code") != 0:
        return False, body.get("msg", f"HTTP {st}")

    raw = body.get("data", [])
    if isinstance(raw, list):
        roles = [r for r in raw if not r.get("gameId")
                 or str(r.get("gameId")) == game_id]
        return True, roles
    elif isinstance(raw, dict):
        roles = raw.get("roles") or raw.get("list") or raw.get("data") or []
        roles = [r for r in roles if not r.get("gameId")
                 or str(r.get("gameId")) == game_id]
        return True, roles
    return True, []


def game_signin(access_token, role_id, game_id):
    """游戏角色签到。POST /apihub/awapi/sign"""
    st, body = _request(
        "POST", f"{BASE_URL}/apihub/awapi/sign",
        {"roleId": role_id, "gameId": game_id},
        {"authorization": access_token, "ds": generate_ds()}
    )
    if st == 200 and body.get("code") == 0 and body.get("msg") == "ok":
        return True, "ok"
    return False, body.get("msg", "签到失败")


def get_signin_state(access_token, game_id):
    """获取签到状态。GET /apihub/awapi/signin/state"""
    st, body = _request(
        "GET", f"{BASE_URL}/apihub/awapi/signin/state?gameId={game_id}",
        headers={"Authorization": access_token}
    )
    if st == 200 and body.get("code") == 0 and body.get("msg") == "ok":
        return True, body.get("data", {}).get("days", 0)
    return False, 0


def get_signin_rewards(access_token, game_id):
    """获取签到奖励列表。GET /apihub/awapi/sign/rewards"""
    st, body = _request(
        "GET", f"{BASE_URL}/apihub/awapi/sign/rewards?gameId={game_id}",
        headers={"Authorization": access_token}
    )
    if st == 200 and body.get("code") == 0 and body.get("msg") == "ok":
        d = body.get("data", [])
        return True, d if isinstance(d, list) else []
    return False, []


def is_already_signed(msg):
    """检查是否已是重复签到"""
    return any(m in msg for m in ALREADY_MARKERS)

def get_env(key, default=None):
    """读取环境变量，支持青龙面板"""
    # 先从 Python 环境变量读取
    val = os.environ.get(key) or os.environ.get(key.lower())
    if val:
        return val
    # 再从青龙配置文件读取（兼容）
    for path in ["/ql/config/config.sh", "/ql/config/env.sh"]:
        if os.path.exists(path):
            try:
                out = os.popen(
                    f'source {path} 2>/dev/null; echo ${{{key}}}'
                ).read().strip()
                if out:
                    return out
            except Exception:
                pass
    return default


def set_env(key, value):
    """使用青龙面板内置 API (QLAPI) 写入环境变量"""
    try:
        # Step 1: 查找现有环境变量，获取 id
        envs = QLAPI.getEnvs({"searchValue": key})
        if envs and envs.get("code") == 200 and envs.get("data"):
            env_item = envs["data"][0]
            env_item["value"] = value
            result = QLAPI.updateEnv({"env": env_item})
            if result.get("code") == 200:
                return True
            return False
        # Step 2: 没找到则新建
        result = QLAPI.createEnv({"envs": [{"name": key, "value": value}]})
        return result.get("code") == 200
    except Exception as e:
        print(f"  ⚠️ QLAPI 写入失败: {e}")
        return False


def notify(title, content):
    """使用青龙面板内置 API 发送系统通知"""
    try:
        QLAPI.systemNotify({"title": title, "content": content})
    except Exception:
        pass

def main():
    # 读取配置
    refresh_token_val = get_env("TGD_REFRESH_TOKEN")
    uid = get_env("TGD_UID")
    device_id = get_env("TGD_DEVICE_ID")

    if not refresh_token_val:
        print("【错误】未配置 TGD_REFRESH_TOKEN")
        print("请先在青龙面板环境变量中添加 TGD_REFRESH_TOKEN 和 TGD_UID")
        notify("塔吉多签到失败", "未配置 TGD_REFRESH_TOKEN")
        sys.exit(1)

    if not uid:
        print("【错误】未配置 TGD_UID")
        notify("塔吉多签到失败", "未配置 TGD_UID")
        sys.exit(1)

    if not device_id:
        # 根据 uid+token 生成稳定设备ID
        device_id = hashlib.md5(
            f"{uid}_{refresh_token_val}_tgd".encode()
        ).hexdigest()[:32]

    print(f"【塔吉多签到】UID: {uid}")
    print(f"【塔吉多签到】设备ID: {device_id[:8]}...{device_id[-8:]}")
    print()

    lines = []

    # ── Step 1: 刷新 Token ──
    print("[1/5] 刷新 accessToken...")
    ok, access_token, new_refresh = refresh_token(
        refresh_token_val, uid, device_id
    )
    if not ok:
        if access_token is None and new_refresh is None:
            msg = "refreshToken 已过期(HTTP 402)，需要重新抓包"
            print(f"  ❌ {msg}")
            notify("塔吉多签到失败", msg)
            sys.exit(1)
        else:
            msg = f"刷新 token 失败: {new_refresh}"
            print(f"  ❌ {msg}")
            notify("塔吉多签到失败", msg)
            sys.exit(1)

    print(f"  ✅ accessToken 刷新成功")
    if new_refresh and new_refresh != refresh_token_val:
        # 回写新的 refreshToken 和 deviceId
        set_env("TGD_REFRESH_TOKEN", new_refresh)
        new_device_id = hashlib.md5(
            f"{uid}_{new_refresh}_tgd".encode()
        ).hexdigest()[:32]
        set_env("TGD_DEVICE_ID", new_device_id)
        device_id = new_device_id
        print(f"  ✅ 新 refreshToken 已自动回写环境变量")
        lines.append("✅ Token 自动续期")
    print()

    # ── Step 2: 社区签到 ──
    print("[2/5] 社区签到（幻塔 + 异环）...")
    for comm_id, comm_name in COMMUNITIES:
        ok, result = app_signin(access_token, uid, device_id, comm_id)
        if ok:
            exp = result.get("exp", 0)
            gold = result.get("goldCoin", 0)
            print(f"  ✅ {comm_name} 签到成功 (经验={exp}, 金币={gold})")
            lines.append(f"✅ {comm_name} 签到成功 (经验={exp}, 金币={gold})")
        elif isinstance(result, str) and is_already_signed(result):
            print(f"  ✅ {comm_name} 今日已签到")
            lines.append(f"✅ {comm_name} 今日已签到")
        else:
            print(f"  ❌ {comm_name} 签到失败: {result}")
            lines.append(f"❌ {comm_name} 签到失败: {result}")
    print()

    # ── Step 3: 获取游戏角色 ──
    print("[3/5] 获取游戏角色...")
    roles_by_game = {}
    for game_id, game_name in GAME_IDS.items():
        ok, roles = get_game_roles(access_token, uid, device_id, game_id)
        if ok and roles:
            print(f"  ✅ {game_name}: 找到 {len(roles)} 个角色")
            roles_by_game[game_id] = roles
        elif ok:
            print(f"  ℹ️  {game_name}: 没有绑定角色")
        else:
            print(f"  ⚠️  {game_name}: {roles}")

    if not roles_by_game:
        print("  ⚠️  没有游戏角色，跳过游戏签到")
        lines.append("ℹ️ 无游戏角色，跳过游戏签到")
    print()

    # ── Step 4: 签到状态 & 奖励 ──
    print("[4/5] 查询签到状态...")
    rewards_by_game = {}
    for game_id in roles_by_game:
        ok, days = get_signin_state(access_token, game_id)
        if ok:
            print(f"  ✅ {GAME_IDS[game_id]}: 已连续签到 {days} 天")
        ok, reward_list = get_signin_rewards(access_token, game_id)
        if ok and reward_list:
            rewards_by_game[game_id] = reward_list
    print()

    # ── Step 5: 游戏角色签到 ──
    print("[5/5] 游戏角色签到...")
    for game_id, roles in roles_by_game.items():
        game_name = GAME_IDS[game_id]

        # 获取当前签到天数对应的奖励
        _, state_days = get_signin_state(access_token, game_id)
        rws = rewards_by_game.get(game_id, [])
        bonus = ""
        if rws and state_days >= 0 and state_days < len(rws):
            b = rws[state_days]
            bonus = f" [奖励: {b.get('name', '?')} x{b.get('num', '?')}]"

        for role in roles:
            role_id = role.get("roleId", "")
            role_name = role.get("roleName", role_id)
            server = role.get("serverName", "")
            tag = f"[{game_name}] {role_name}"
            if server:
                tag += f" ({server})"

            # 随机延迟，避免请求过快
            time.sleep(random.uniform(0.5, 1.5))

            ok, msg = game_signin(access_token, role_id, game_id)
            if ok:
                print(f"  ✅ {tag} 签到成功{bonus}")
                lines.append(f"✅ {tag} 签到成功{bonus}")
            elif is_already_signed(msg):
                print(f"  ✅ {tag} 今日已签到")
                lines.append(f"✅ {tag} 今日已签到")
            else:
                print(f"  ❌ {tag} 签到失败: {msg}")
                lines.append(f"❌ {tag} 签到失败: {msg}")
    print()

    # ── 汇总 ──
    print("=" * 50)
    print("  签到完成!")
    print("=" * 50)
    result = "\n".join(lines)
    print()
    print(result)
    notify("塔吉多签到完成", result)


if __name__ == '__main__':
    main()