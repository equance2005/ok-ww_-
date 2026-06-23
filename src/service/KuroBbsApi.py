"""
库街区 (KuroBbs) API 客户端 —— 基于 WutheringWavesTool (Java) 逆向的 API 接口。
使用 HTTP 直接调用，比 WebView JS 注入更可靠。
"""
import json
import time
import uuid
from datetime import datetime
from pathlib import Path

import requests

from ok import Logger, Config

logger = Logger.get_logger(__name__)

# ── API 端点 ──────────────────────────────────────────
API_BASE = "https://api.kurobbs.com"
LOGIN_URL = f"{API_BASE}/user/sdkLogin"
ROLE_LIST_URL = f"{API_BASE}/gamer/role/list"
INIT_SIGN_URL = f"{API_BASE}/encourage/signIn/initSignInV2"
DO_SIGN_URL = f"{API_BASE}/encourage/signIn/v2"
SIGN_RECORD_URL = f"{API_BASE}/encourage/signIn/queryRecordV2"
BAT_TOKEN_URL = f"{API_BASE}/aki/roleBox/requestToken"
IP_URL = "https://event.kurobbs.com/event/ip"

# ── 常量 ──────────────────────────────────────────────
GAME_ID = "3"
SERVER_ID = "76402e5b20be2c39f095a152090afddc"
DEV_CODE_TEMPLATE = (
    "{ip}, Mozilla/5.0 (Linux; Android 9; SM-G9550 Build/PPR1.180610.011; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6367.82 "
    "Mobile Safari/537.36 Kuro/2.5.0 KuroGameBox/2.5.0"
)

HEADERS_TEMPLATE = {
    "Content-Type": "application/x-www-form-urlencoded",
    "Accept": "application/json, text/plain, */*",
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 9; SM-G9550 Build/PPR1.180610.011; wv) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6367.82 "
        "Mobile Safari/537.36 Kuro/2.5.0 KuroGameBox/2.5.0"
    ),
    "sec-ch-ua": '"Chromium";v="124", "Android WebView";v="124", "Not-A.Brand";v="99"',
    "sec-ch-ua-platform": '"Android"',
    "origin": "https://web-static.kurobbs.com",
    "x-requested-with": "com.kurogame.kjq",
    "accept-language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
}

# ── 持久化配置 ────────────────────────────────────────
_config = Config("_kurobbs", {
    "token": "",
    "userId": "",
    "roleId": "",
    "roleName": "",
    "roleIcon": "",
    "last_sign_date": "",
    "dev_code": "",
})


def _get_dev_code() -> str:
    """获取设备码 (devCode)，缓存 24 小时。"""
    cached = _config.get("dev_code", "")
    if cached:
        return cached
    try:
        ip = requests.get(IP_URL, timeout=5).text.strip()
    except Exception:
        ip = "127.127.127.127"
    dev_code = DEV_CODE_TEMPLATE.format(ip=ip)
    _config["dev_code"] = dev_code
    return dev_code


def _headers(token: str = None) -> dict:
    """构建统一的请求头。"""
    h = dict(HEADERS_TEMPLATE)
    h["devcode"] = _get_dev_code()
    h["source"] = "h5"
    if token:
        h["token"] = token
    return h


def _post(url: str, token: str = None, **params) -> dict:
    """统一 POST 请求，自动加 params 到 query string。"""
    query = "&".join(f"{k}={v}" for k, v in params.items() if v)
    full_url = f"{url}?{query}" if query else url
    resp = requests.post(full_url, headers=_headers(token), timeout=20)
    resp.raise_for_status()
    return resp.json()


# ── 公开 API ──────────────────────────────────────────

def set_credentials(token: str, user_id: str, role_id: str, role_name: str = "", role_icon: str = ""):
    """手动设置凭证。"""
    _config["token"] = token
    _config["userId"] = user_id
    _config["roleId"] = role_id
    _config["roleName"] = role_name
    _config["roleIcon"] = role_icon


def get_credentials() -> dict:
    """获取已保存的凭证。"""
    return {
        "token": _config.get("token", ""),
        "userId": _config.get("userId", ""),
        "roleId": _config.get("roleId", ""),
        "roleName": _config.get("roleName", ""),
        "roleIcon": _config.get("roleIcon", ""),
    }


def has_credentials() -> bool:
    """是否已配置凭证。"""
    return bool(_config.get("token") and _config.get("userId") and _config.get("roleId"))


def fetch_roles(token: str) -> list[dict]:
    """获取绑定角色列表。

    Returns:
        [{"roleId": "...", "roleName": "...", "userId": "...", "roleIcon": "..."}, ...]
    """
    data = _post(ROLE_LIST_URL, token=token, gameId=GAME_ID)
    if data.get("code") != 200:
        raise Exception(f"获取角色列表失败: {data.get('msg', 'unknown')}")

    roles = []
    for item in data.get("data", []):
        roles.append({
            "roleId": str(item.get("roleId", "")),
            "roleName": item.get("roleName", ""),
            "userId": str(item.get("userId", "")),
            "roleIcon": item.get("roleIcon", ""),
        })
    return roles


def init_sign() -> dict:
    """初始化签到信息（获取本月奖励列表和签到状态）。

    Returns:
        {"isSigIn": bool, "sigInNum": int, "goods": [...]}
    """
    token = _config.get("token")
    user_id = _config.get("userId")
    role_id = _config.get("roleId")
    if not all([token, user_id, role_id]):
        return {"isSigIn": False, "sigInNum": 0, "goods": [], "error": "未配置凭证"}

    data = _post(
        INIT_SIGN_URL, token=token,
        gameId=GAME_ID, serverId=SERVER_ID,
        roleId=role_id, userId=user_id,
    )
    if data.get("code") != 200:
        return {"isSigIn": False, "sigInNum": 0, "goods": [], "error": data.get("msg", "")}

    return {
        "isSigIn": data.get("data", {}).get("isSigIn", False),
        "sigInNum": data.get("data", {}).get("sigInNum", 0),
        "goods": data.get("data", {}).get("signInGoodsConfigs", []),
    }


def do_sign() -> dict:
    """执行签到。

    Returns:
        {"success": bool, "message": str, "already_signed": bool}
    """
    token = _config.get("token")
    user_id = _config.get("userId")
    role_id = _config.get("roleId")
    if not all([token, user_id, role_id]):
        return {"success": False, "message": "未配置凭证，请先在库街区 Tab 中登录并提取 Token", "already_signed": False}

    # 检查今天是否已签
    today = datetime.now().strftime("%Y-%m-%d")
    if _config.get("last_sign_date") == today:
        return {"success": True, "message": "今日已签到", "already_signed": True}

    month = datetime.now().strftime("%m")
    try:
        data = _post(
            DO_SIGN_URL, token=token,
            gameId=GAME_ID, serverId=SERVER_ID,
            roleId=role_id, userId=user_id,
            reqMonth=month,
        )
        msg = data.get("msg", "")
        body_str = str(data)

        if "请求成功" in body_str:
            _config["last_sign_date"] = today
            return {"success": True, "message": "签到成功", "already_signed": False}
        elif "请勿重复签到" in body_str or "重复签到" in body_str or "已签到" in body_str:
            _config["last_sign_date"] = today
            return {"success": True, "message": "今日已签到", "already_signed": True}
        else:
            return {"success": False, "message": f"签到失败: {msg}", "already_signed": False}
    except Exception as e:
        return {"success": False, "message": str(e), "already_signed": False}


def get_sign_records() -> list[dict]:
    """获取签到历史记录。"""
    token = _config.get("token")
    user_id = _config.get("userId")
    role_id = _config.get("roleId")
    if not all([token, user_id, role_id]):
        return []

    data = _post(
        SIGN_RECORD_URL, token=token,
        gameId=GAME_ID, serverId=SERVER_ID,
        roleId=role_id, userId=user_id,
    )
    return data.get("data", []) if data.get("code") == 200 else []


# ── SMS 验证码登录 ─────────────────────────────────────
# 基于 WutheringWavesTool (Java) SendSmsTask / LoginUserTask 逆向实现

# 发送验证码 API (kurogame SDK)
_SMS_SEND_URL = "https://sdkapi.kurogame.com/sdkcom/v2/login/getPhoneCode.lg"
_SMS_CLIENT_ID = "vvkewnskrxxwfo0yi61cy24l"
_SMS_CLIENT_SECRET = "g9ej0i1jf3y68wchb0ncm266"
_SMS_PROJECT_ID = "G152"
_SMS_PRODUCT_ID = "A1493"
_SMS_CHANNEL_ID = "211"
_SMS_PKG = "com.kurogame.mingchao"


def _generate_device_id() -> str:
    """生成模拟浏览器指纹的设备 ID（仿 Java UUIDHelper）。"""
    import hashlib
    import random
    ts_hex = format(int(time.time() * 1000), 'x')[-6:]
    rand_hex = ''.join(random.choice('0123456789abcdef') for _ in range(15))
    ua_hash = str(sum(ord(c) for c in HEADERS_TEMPLATE["User-Agent"]) % 0xFFFF)
    return f"{ts_hex}-{rand_hex}-{ua_hash}-1080x1920-{ts_hex}"


def _sms_headers() -> dict:
    """SMS 接口专用请求头。"""
    return {
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "Accept": "application/json, text/plain, */*",
        "User-Agent": HEADERS_TEMPLATE["User-Agent"],
        "kr-ver": "1.9.0",
        "Origin": "https://web-static.kurobbs.com",
    }


def send_sms(phone: str) -> dict:
    """发送短信验证码。

    Args:
        phone: 11 位手机号

    Returns:
        {"success": bool, "message": str, "need_captcha": bool}
    """
    device_id = _generate_device_id()
    params = {
        "redirect_uri": "1",
        "__e__": "1",
        "pack_mark": "1",
        "projectId": _SMS_PROJECT_ID,
        "productId": _SMS_PRODUCT_ID,
        "platform": "h5",
        "channelId": _SMS_CHANNEL_ID,
        "deviceNum": device_id,
        "version": "2.1.2",
        "sdkVersion": "2.1.2",
        "response_type": "code",
        "phone": phone,
        "pkg": _SMS_PKG,
        "client_id": _SMS_CLIENT_ID,
        "client_secret": _SMS_CLIENT_SECRET,
    }
    # Build form body
    from urllib.parse import urlencode
    body = urlencode(params)

    try:
        resp = requests.post(_SMS_SEND_URL, headers=_sms_headers(), data=body, timeout=15)
        data = resp.json()
        code = data.get("code", -1)
        msg = data.get("msg", "")

        if code == 0:
            return {"success": True, "message": "验证码已发送，请查收短信", "need_captcha": False,
                    "data": data.get("data", {})}
        elif code == 41000:
            return {"success": False, "message": "需要人机验证，请通过 WebView 或浏览器登录", "need_captcha": True}
        else:
            return {"success": False, "message": f"发送失败: {msg}", "need_captcha": False}
    except Exception as e:
        return {"success": False, "message": str(e), "need_captcha": False}


def sms_login(phone: str, code: str) -> dict:
    """使用手机号 + 短信验证码登录，获取 token。

    Args:
        phone: 11 位手机号
        code: 6 位短信验证码

    Returns:
        {"success": bool, "token": str, "message": str}
    """
    did = uuid.uuid4().hex  # 随机设备 ID
    dev_code = _get_dev_code()

    login_url = f"{LOGIN_URL}?code={code}&mobile={phone}&devCode={did}"

    login_headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "source": "h5",
        "devcode": dev_code,
        "did": did,
    }

    try:
        resp = requests.post(login_url, headers=login_headers, timeout=15)
        data = resp.json()

        if data.get("code") == 200 and data.get("data"):
            token = data["data"].get("token", "")
            if token:
                # 保存
                _config["token"] = token
                _config["dev_code"] = did
                logger.info(f"sms_login success, token length={len(token)}")
                return {"success": True, "token": token, "message": "登录成功，正在获取角色..."}
            else:
                return {"success": False, "token": "", "message": "登录响应中未找到 token"}
        else:
            msg = data.get("msg", "登录失败")
            return {"success": False, "token": "", "message": msg}
    except Exception as e:
        return {"success": False, "token": "", "message": str(e)}


def login_and_fetch_roles(phone: str, code: str) -> dict:
    """一键登录 + 获取角色 + 保存凭证。

    Returns:
        {"success": bool, "token": str, "message": str, "roles": list}
    """
    # Step 1: SMS 登录
    login_result = sms_login(phone, code)
    if not login_result["success"]:
        return {"success": False, "token": "", "message": login_result["message"], "roles": []}

    token = login_result["token"]

    # Step 2: 获取角色
    try:
        roles = fetch_roles(token)
    except Exception as e:
        return {"success": False, "token": token, "message": f"获取角色失败: {e}", "roles": []}

    if not roles:
        return {"success": False, "token": token, "message": "未找到绑定角色", "roles": []}

    # Step 3: 保存第一个角色
    role = roles[0]
    set_credentials(token, role["userId"], role["roleId"], role["roleName"], role.get("roleIcon", ""))

    return {
        "success": True,
        "token": token,
        "message": f"登录成功！角色: {role['roleName']}",
        "roles": roles,
    }
