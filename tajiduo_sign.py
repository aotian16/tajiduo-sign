#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
塔吉多自动签到脚本 - 青龙面板版 v2 (自动登录版)

环境变量:
  TGD_PHONE       手机号（推荐，自动登录用）
  TGD_PASSWORD    密码（推荐，自动登录用）
  TGD_UID         BBS用户ID（可选，自动登录时自动获取）
  TGD_DEVICE_ID   设备ID（可选，首次自动生成并回写）
  TGD_REFRESH_TOKEN  刷新令牌（备选路径：未配置手机号/密码时使用）

流程:
  1. 自动登录（手机号+密码 → laohu → BBS accessToken）每次运行都是新 token
  2. 社区签到（幻塔社区 + 异环社区）
  3. 获取游戏角色卡（getGameRecordCard）
  4. 游戏角色签到（H5 头 + Origin/Referer）
  5. 推送通知

依赖: pycryptodome (仅自动登录需要)
"""

import hashlib, random, string, time, json, os, re, sys, uuid, secrets, base64
import urllib.request, urllib.parse, ssl

try:
    from Crypto.Cipher import AES
except ImportError:
    AES = None

# ═══════════════════════════════════════════════
# 协议常量（2026-08 抓包验证）
# ═══════════════════════════════════════════════
BBS_HOST   = 'https://bbs-api.tajiduo.com'
LAOHU_HOST = 'https://user.laohu.com'
APP_VER    = '1.2.5'        # BBS 接口版本（抓包验证 ds 匹配）
DS_SALT    = 'pUds3dfMkl'   # BBS ds 签名密钥
UA_BBS     = 'HTAssistant/123 CFNetwork/3860.600.12 Darwin/25.5.0'

# laohu 账号系统常量
LH_APP_ID     = '10551'
LH_BID        = 'com.pwrd.htassistant'
LH_CHANNEL_ID = '2'
LH_SDK_VER    = '4.131.0'
LH_APP_VER    = '1.2.2'
LH_SECRET     = '5fd254cc0c8740d7a57376415ce40ede'
AES_KEY       = b'a57376415ce40ede'   # AES-128-ECB key (LH_SECRET 后 16 字符)
UA_LH         = 'HTAssistant/1.2.2 (iPhone; iOS 26.1; Scale/3.00)'

H5_ORIGIN = 'https://webstatic.tajiduo.com'
H5_UA     = ('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) '
             'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148')

GAME_IDS    = {1256: '幻塔', 1289: '异环'}
COMMUNITIES = [('1', '幻塔社区'), ('2', '异环社区')]

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE
_ALPH = string.ascii_letters + string.digits


# ═══════════════════════════════════════════════
# 签名 & 加密
# ═══════════════════════════════════════════════

def make_ds():
    """BBS ds 头: ts,nonce,md5(ts+nonce+APP_VER+DS_SALT)"""
    ts = str(int(time.time()))
    nonce = ''.join(random.choices(_ALPH, k=8))
    sig = hashlib.md5(f'{ts}{nonce}{APP_VER}{DS_SALT}'.encode()).hexdigest()
    return f'{ts},{nonce},{sig}'


def laohu_sign(params):
    """laohu 签名: MD5(按 key 排序拼接 values + LH_SECRET)"""
    concat = ''.join(params[k] for k in sorted(params))
    return hashlib.md5((concat + LH_SECRET).encode('utf-8')).hexdigest()


def laohu_encrypt(plaintext):
    """AES-128-ECB + PKCS7 + base64"""
    if AES is None:
        sys.exit('需要 pycryptodome: 青龙依赖管理里安装 pycryptodome')
    raw = plaintext.encode('utf-8')
    pad = 16 - (len(raw) % 16)
    raw += bytes([pad]) * pad
    return base64.b64encode(AES.new(AES_KEY, AES.MODE_ECB).encrypt(raw)).decode()


# ═══════════════════════════════════════════════
# HTTP 封装
# ═══════════════════════════════════════════════

def _request(method, url, data=None, headers=None):
    H = {
        'Accept': 'application/json, text/plain, */*',
        'platform': 'ios',
        'Content-Type': 'application/x-www-form-urlencoded',
        'User-Agent': UA_BBS,
        'Accept-Language': 'zh-CN,zh-Hans;q=0.9',
    }
    if headers:
        H.update(headers)
    if isinstance(data, dict):
        data = urllib.parse.urlencode(data).encode()
    elif data == '':
        data = b''
    req = urllib.request.Request(url, data=data, headers=H, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=30, context=_CTX)
        return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode())
        except Exception:
            body = {'msg': str(e)}
        return e.code, body
    except Exception as e:
        return 0, {'msg': str(e)}


def _laohu_post(path, params):
    body = dict(params)
    body['sign'] = laohu_sign(body)
    data = urllib.parse.urlencode(body).encode()
    req = urllib.request.Request(LAOHU_HOST + path, data=data, method='POST', headers={
        'Content-Type': 'application/x-www-form-urlencoded',
        'User-Agent': UA_LH, 'Host': 'user.laohu.com'})
    try:
        resp = urllib.request.urlopen(req, timeout=20, context=_CTX)
        return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode())
        except Exception:
            body = {'code': e.code, 'message': str(e)}
        return e.code, body
    except Exception as e:
        return 0, {'message': str(e)}


# ═══════════════════════════════════════════════
# 登录流程
# ═══════════════════════════════════════════════

def gen_fingerprint():
    """生成设备指纹（服务端不校验结构，随机即可，同账号保持复用）"""
    return {
        'deviceid': secrets.token_hex(16).upper(),
        'openudid': str(uuid.uuid4()).upper(),
        'vendorid': str(uuid.uuid4()).upper(),
    }


def stable_fingerprint(device_id):
    """基于已存 device_id 派生稳定的 openudid/vendorid"""
    def uuid_from(seed):
        return str(uuid.UUID(hashlib.md5(seed.encode()).hexdigest())).upper()
    return {
        'deviceid': device_id,
        'openudid': uuid_from(f'openudid_{device_id}'),
        'vendorid': uuid_from(f'vendorid_{device_id}'),
    }


def login_with_password(phone, password, fp):
    """手机号+密码自动登录 → 返回 (accessToken, uid, refreshToken)"""
    # Step 1: laohu 账号密码登录
    p = {
        'adid': fp['deviceid'], 'adm': '', 'appId': LH_APP_ID, 'bid': LH_BID,
        'channelId': LH_CHANNEL_ID, 'deviceId': fp['deviceid'], 'iOSAppOnMac': '0',
        'mac': fp['deviceid'], 'openudid': fp['openudid'], 'osType': '1',
        'sdkVersion': LH_SDK_VER, 't': str(int(time.time() * 1000)),
        'vendorid': fp['vendorid'], 'version': LH_APP_VER,
        'deviceModel': 'iPhone', 'deviceName': 'iPhone', 'deviceSys': '26.1',
        'deviceType': 'iPhone17,2', 'idfa': '00000000-0000-0000-0000-000000000000',
        'username': laohu_encrypt(phone), 'password': laohu_encrypt(password),
    }
    st, j = _laohu_post('/openApi/secureLogin', p)
    if st != 200 or j.get('code') != 0:
        return False, None, None, f'laohu登录失败: {j.get("message", j)}'
    result = j.get('result') or {}
    laohu_token = result.get('token')
    laohu_uid = result.get('userId')
    if not laohu_token:
        return False, None, None, 'laohu登录未返回 token'

    # Step 2: BBS 换 accessToken
    data = urllib.parse.urlencode({
        'token': laohu_token, 'userIdentity': str(laohu_uid), 'appId': LH_APP_ID}).encode()
    req = urllib.request.Request(BBS_HOST + '/usercenter/api/login', data=data, method='POST', headers={
        'Accept': 'application/json, text/plain, */*', 'Authorization': '',
        'appversion': APP_VER, 'platform': 'ios', 'uid': '0',
        'deviceid': fp['deviceid'], 'ds': make_ds(),
        'Content-Type': 'application/x-www-form-urlencoded',
        'User-Agent': UA_BBS, 'Host': 'bbs-api.tajiduo.com'})
    try:
        resp = urllib.request.urlopen(req, timeout=20, context=_CTX)
        st2, j2 = resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            j2 = json.loads(e.read().decode())
        except Exception:
            j2 = {'code': e.code, 'message': str(e)}
        st2 = e.code
    except Exception as e:
        return False, None, None, f'BBS登录网络错误: {e}'

    if st2 == 200 and j2.get('code') == 0:
        d = j2.get('data') or {}
        return True, d.get('accessToken'), d.get('uid'), d.get('refreshToken')
    return False, None, None, f'BBS换token失败: {j2.get("msg", j2)}'


def refresh_token_flow(refresh_token_val, uid, device_id):
    """备选：用 refreshToken 刷新 accessToken"""
    st, body = _request(
        'POST', f'{BBS_HOST}/usercenter/api/refreshToken', '',
        {'uid': uid, 'authorization': refresh_token_val,
         'deviceid': device_id, 'appversion': APP_VER, 'ds': make_ds()})
    if st == 200 and body.get('code') == 0 and body.get('msg') == 'ok':
        d = body.get('data', {})
        return True, d.get('accessToken'), d.get('refreshToken')
    if st == 402:
        return False, None, None  # token 过期
    return False, None, body.get('msg', f'刷新失败 HTTP {st}')


# ═══════════════════════════════════════════════
# 业务接口
# ═══════════════════════════════════════════════

def app_signin(access_token, uid, device_id, community_id):
    """社区签到。返回 (ok, 结果dict/消息)"""
    st, body = _request(
        'POST', f'{BBS_HOST}/apihub/api/signin', {'communityId': community_id},
        {'authorization': access_token, 'uid': uid, 'deviceid': device_id,
         'appversion': APP_VER, 'ds': make_ds()})
    if st == 200 and body.get('code') == 0:
        return True, body.get('data', {})
    return False, body


def get_game_cards(access_token, uid, device_id):
    """获取游戏角色卡列表（新接口）"""
    st, body = _request(
        'GET', f'{BBS_HOST}/apihub/api/getGameRecordCard?uid={uid}',
        headers={'authorization': access_token, 'uid': uid, 'deviceid': device_id,
                 'appversion': APP_VER, 'ds': make_ds()})
    if st == 200 and body.get('code') == 0:
        return True, body.get('data') or []
    return False, body.get('msg', f'HTTP {st}')


def game_sign_state(access_token, game_id):
    """游戏签到状态（H5 头）"""
    st, body = _request(
        'GET', f'{BBS_HOST}/apihub/awapi/signin/state?gameId={game_id}',
        headers={'Authorization': access_token, 'Origin': H5_ORIGIN,
                 'Referer': H5_ORIGIN + '/', 'User-Agent': H5_UA})
    if st == 200 and body.get('code') == 0:
        return True, body.get('data', {})
    return False, {}


def game_signin(access_token, game_id, role_id):
    """游戏角色签到（H5 头，无 ds）"""
    st, body = _request(
        'POST', f'{BBS_HOST}/apihub/awapi/sign',
        {'gameId': str(game_id), 'roleId': str(role_id)},
        {'Authorization': access_token, 'Origin': H5_ORIGIN,
         'Referer': H5_ORIGIN + '/', 'User-Agent': H5_UA})
    if st == 200 and body.get('code') == 0:
        return True, 'ok'
    return False, body


def is_already_signed(code, msg=''):
    """已签到判定: 社区 code 5001 / 游戏 code 5052 / 文本标记"""
    if code in (5001, 5052):
        return True
    if isinstance(msg, str):
        return any(m in msg for m in ('已经签到', '签到过', '重复签到', '已签到'))
    return False


# ═══════════════════════════════════════════════
# 青龙环境变量 & 通知
# ═══════════════════════════════════════════════

def get_env(key, default=None):
    val = os.environ.get(key) or os.environ.get(key.lower())
    if val:
        return val
    for path in ['/ql/config/config.sh', '/ql/config/env.sh', '/ql/data/config/env.sh']:
        if os.path.exists(path):
            try:
                out = os.popen(f'source {path} 2>/dev/null; echo ${{{key}}}').read().strip()
                if out:
                    return out
            except Exception:
                pass
    return default


def set_env(key, value):
    """QLAPI 写入环境变量"""
    try:
        envs = QLAPI.getEnvs({'searchValue': key})
        if envs and envs.get('code') == 200 and envs.get('data'):
            env_item = envs['data'][0]
            env_item['value'] = value
            return QLAPI.updateEnv({'env': env_item}).get('code') == 200
        return QLAPI.createEnv({'envs': [{'name': key, 'value': value}]}).get('code') == 200
    except Exception as e:
        print(f'  ⚠️ QLAPI 写入失败: {e}')
        return False


def notify(title, content):
    """通知: QLAPI（青龙内置）+ Bark 双通道，保证必达"""
    # 通道1: 青龙内置 API (调度器运行时注入 QLAPI)
    try:
        QLAPI.systemNotify({'title': title, 'content': content})
        print('  ✅ 青龙通知已发送')
    except Exception:
        pass
    # 通道2: Bark 直推 iPhone (青龙未配通知渠道时也能收到)
    bark_key = get_env('TGD_BARK_KEY')
    if bark_key:
        try:
            payload = urllib.parse.urlencode(
                {'title': title, 'body': content, 'group': '塔吉多'}).encode()
            req = urllib.request.Request(
                f'https://api.day.app/{bark_key}/', data=payload,
                method='POST', headers={'Content-Type': 'application/x-www-form-urlencoded'})
            with urllib.request.urlopen(req, timeout=10, context=_CTX) as r:
                r.read()
            print('  📱 Bark 通知已发送')
        except Exception as e:
            print(f'  ⚠️ Bark 推送失败: {e}')
    else:
        print('  ℹ️ 未配置 TGD_BARK_KEY，仅青龙通知')


# ═══════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════

def main():
    phone = get_env('TGD_PHONE')
    password = get_env('TGD_PASSWORD')
    uid = get_env('TGD_UID')
    device_id = get_env('TGD_DEVICE_ID')
    refresh_token_val = get_env('TGD_REFRESH_TOKEN')

    lines = []
    access_token = None

    # ── Step 0: 获取 accessToken ──
    if phone and password:
        print(f'【塔吉多】自动登录: {phone[:3]}****{phone[-4:]}')
        fp = stable_fingerprint(device_id) if device_id else gen_fingerprint()
        ok, at, uid_new, _rt = login_with_password(phone, password, fp)
        if not ok:
            msg = f'登录失败: {at}'
            print(f'  ❌ {msg}')
            notify('塔吉多签到失败', msg)
            sys.exit(1)
        access_token = at
        if uid_new:
            uid = str(uid_new)
        if not device_id:
            set_env('TGD_DEVICE_ID', fp['deviceid'])
            print('  ✅ 已生成并保存设备ID')
        print(f'  ✅ 登录成功 UID={uid} (每次运行自动换新 token)')
    elif refresh_token_val and uid:
        print('【塔吉多】使用 refreshToken 模式')
        ok, at, new_rt = refresh_token_flow(refresh_token_val, uid, device_id or '')
        if not ok:
            if at is None:
                msg = 'refreshToken 已过期，请配置 TGD_PHONE/TGD_PASSWORD 或用 App 重新抓包'
                print(f'  ❌ {msg}')
                notify('塔吉多签到失败', msg)
                sys.exit(1)
            print(f'  ❌ 刷新失败: {new_rt}')
            sys.exit(1)
        access_token = at
        if new_rt and new_rt != refresh_token_val:
            set_env('TGD_REFRESH_TOKEN', new_rt)
            print('  ✅ refreshToken 已自动回写')
    else:
        print('【错误】请配置 TGD_PHONE+TGD_PASSWORD（推荐）或 TGD_REFRESH_TOKEN+TGD_UID')
        sys.exit(1)

    if not device_id:
        device_id = ''
    print()

    # ── Step 1: 社区签到 ──
    print('[1/3] 社区签到（幻塔 + 异环）...')
    for comm_id, comm_name in COMMUNITIES:
        ok, result = app_signin(access_token, uid, device_id, comm_id)
        if ok:
            exp = result.get('exp', 0)
            gold = result.get('goldCoin', 0)
            print(f'  ✅ {comm_name} 签到成功 (经验={exp}, 金币={gold})')
            lines.append(f'✅ {comm_name} 签到成功 (经验={exp}, 金币={gold})')
        elif isinstance(result, dict) and is_already_signed(result.get('code'), result.get('msg', '')):
            print(f'  ✅ {comm_name} 今日已签到')
            lines.append(f'✅ {comm_name} 今日已签到')
        else:
            msg = result.get('msg', result) if isinstance(result, dict) else result
            print(f'  ❌ {comm_name} 签到失败: {msg}')
            lines.append(f'❌ {comm_name} 签到失败: {msg}')
    print()

    # ── Step 2: 获取游戏角色卡 ──
    print('[2/3] 获取游戏角色...')
    ok, cards = get_game_cards(access_token, uid, device_id)
    if not ok:
        print(f'  ⚠️ 角色卡获取失败: {cards}')
        cards = []
    else:
        print(f'  ✅ 找到 {len(cards)} 个绑定游戏')
    print()

    # ── Step 3: 游戏角色签到 ──
    print('[3/3] 游戏角色签到...')
    if not cards:
        print('  ℹ️ 无绑定游戏，跳过')
        lines.append('ℹ️ 无绑定游戏，跳过')
    for card in cards:
        gid = card.get('gameId')
        role = card.get('bindRoleInfo') or {}
        rid = role.get('roleId')
        gname = card.get('gameName') or GAME_IDS.get(gid, f'gid={gid}')
        if not rid:
            print(f'  • {gname}: 未绑定角色，跳过')
            continue
        ok, st_data = game_sign_state(access_token, gid)
        if ok and st_data.get('todaySign'):
            print(f'  ✅ {gname}: 今日已签到 (本月 {st_data.get("days", 0)} 天)')
            lines.append(f'✅ {gname} 今日已签到 (累计 {st_data.get("days", 0)} 天)')
            continue
        time.sleep(random.uniform(0.5, 1.5))
        ok, r = game_signin(access_token, gid, rid)
        if ok:
            print(f'  ✅ {gname}: 签到成功 (角色 {role.get("roleName", "?")})')
            lines.append(f'✅ {gname} 签到成功')
        elif isinstance(r, dict) and is_already_signed(r.get('code'), r.get('msg', '')):
            print(f'  ✅ {gname}: 已签到')
            lines.append(f'✅ {gname} 已签到')
        else:
            msg = r.get('msg', r) if isinstance(r, dict) else r
            print(f'  ❌ {gname}: 签到失败 {msg}')
            lines.append(f'❌ {gname} 签到失败: {msg}')
    print()

    # ── 汇总 ──
    result = '\n'.join(lines)
    print('=' * 50)
    print('签到完成!')
    print('=' * 50)
    print()
    print(result)
    notify('塔吉多签到完成', result)


if __name__ == '__main__':
    main()
