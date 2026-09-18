"""
Maven Shop OTP client — bind storefront account & lease temp mail for Cursor signup.

Uses https://shop.maven666.top (or configured base_url) user JWT APIs only.
Does not touch the shop repository.
"""
from __future__ import annotations

import re
import time
import webbrowser
from typing import Any, Dict, Optional

import requests
from colorama import Fore, Style

DEFAULT_BASE_URL = "https://shop.maven666.top"
API_PREFIX = "/api/v1"

# Map known business error keys to short Chinese hints
_ERROR_HINTS = {
    "error.otp_disabled": "接码功能未开启",
    "error.otp_not_configured": "接码上游未配置",
    "error.otp_sold_out": "邮箱库存不足",
    "error.otp_active_exists": "已有进行中的租用，请先用完或等过期",
    "error.otp_user_limit": "今日租用次数已达上限",
    "error.otp_insufficient_balance": "钱包余额不足，请先充值",
    "error.otp_lease_not_found": "租用不存在或不属于当前账号",
    "error.otp_upstream_limited": "上游限流，请稍后重试",
    "error.otp_upstream_auth": "上游鉴权失败",
}


class ShopApiError(Exception):
    def __init__(self, message: str, status_code: int = -1, raw: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.raw = raw


def open_self_otp_page(base_url: str = DEFAULT_BASE_URL) -> str:
    url = base_url.rstrip("/") + "/self-otp"
    webbrowser.open(url)
    return url


def open_login_page(base_url: str = DEFAULT_BASE_URL) -> str:
    url = base_url.rstrip("/") + "/auth/login?redirect=/self-otp"
    webbrowser.open(url)
    return url


def _resolve_local_browser() -> tuple:
    """Return (browser_exe, user_data_dir, profile_name) for the user's daily browser."""
    import os
    import sys

    from utils import get_default_chrome_path

    browser = get_default_chrome_path()
    name = os.path.basename(browser or "").lower()
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        if "msedge" in name:
            candidates = [os.path.join(local, r"Microsoft\Edge\User Data")]
        elif "brave" in name:
            candidates = [os.path.join(local, r"BraveSoftware\Brave-Browser\User Data")]
        else:
            candidates = [
                os.path.join(local, r"Google\Chrome\User Data"),
                os.path.join(local, r"Chromium\User Data"),
                os.path.join(local, r"Microsoft\Edge\User Data"),
            ]
    elif sys.platform == "darwin":
        if "edge" in name:
            candidates = [os.path.expanduser("~/Library/Application Support/Microsoft Edge")]
        elif "brave" in name:
            candidates = [os.path.expanduser("~/Library/Application Support/BraveSoftware/Brave-Browser")]
        else:
            candidates = [
                os.path.expanduser("~/Library/Application Support/Google/Chrome"),
                os.path.expanduser("~/Library/Application Support/Chromium"),
            ]
    else:
        candidates = [
            os.path.expanduser("~/.config/google-chrome"),
            os.path.expanduser("~/.config/chromium"),
            os.path.expanduser("~/.config/microsoft-edge"),
        ]

    user_data = next((p for p in candidates if p and os.path.isdir(p)), "")
    profile = "Default"
    # Prefer last-used profile from Local State if available
    try:
        import json
        from pathlib import Path

        state_path = Path(user_data) / "Local State"
        if state_path.is_file():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            last = (state.get("profile") or {}).get("last_used") or ""
            if last and (Path(user_data) / last).is_dir():
                profile = last
    except Exception:
        pass
    return browser, user_data, profile


def _soft_close_browser(browser_path: str) -> None:
    """Release profile lock so DrissionPage can attach to the local user data dir."""
    import os

    try:
        if os.name == "nt":
            names = ["chrome.exe", "msedge.exe", "brave.exe", "chromium.exe"]
            if browser_path:
                names.append(os.path.basename(browser_path))
            for proc in dict.fromkeys(names):
                os.system(f'taskkill /f /im "{proc}" >nul 2>&1')
        else:
            names = ["chrome", "chromium", "msedge", "brave", "brave-browser"]
            for proc in dict.fromkeys(names):
                os.system(f"pkill -f {proc} >/dev/null 2>&1")
        time.sleep(1.2)
    except Exception:
        pass


def authorize_via_browser(
    base_url: str = DEFAULT_BASE_URL,
    timeout: float = 300,
    translator=None,
    status_cb=None,
) -> Dict[str, Any]:
    """Open shop in the user's local Chrome/Edge profile and capture localStorage.user_token.

    Uses the daily browser profile (already-logged-in session), not a blank/incognito profile.
    Returns {ok, token, email, user_id, error}.
    """
    import os

    from config import save_shop_binding

    base = (base_url or DEFAULT_BASE_URL).rstrip("/")
    # Prefer self-otp: if already logged in locally, token is present immediately
    target_url = f"{base}/self-otp"
    login_url = f"{base}/auth/login?redirect=/self-otp"
    result: Dict[str, Any] = {"ok": False, "token": "", "email": "", "user_id": "", "error": ""}

    def _status(msg: str):
        if status_cb:
            try:
                status_cb(msg)
            except Exception:
                pass
        print(f"{Fore.CYAN}{msg}{Style.RESET_ALL}")

    page = None
    try:
        from DrissionPage import ChromiumOptions, ChromiumPage
    except ImportError as exc:
        result["error"] = f"缺少 DrissionPage: {exc}"
        return result

    try:
        browser, user_data, profile = _resolve_local_browser()
        if not browser or not os.path.isfile(browser):
            result["error"] = _t(translator, "shop_otp.browser_not_found", "未找到本机 Chrome/Edge，请先安装浏览器")
            return result
        if not user_data:
            result["error"] = _t(translator, "shop_otp.profile_not_found", "未找到本机浏览器用户数据目录")
            return result

        _status(
            _t(
                translator,
                "shop_otp.browser_auth_local",
                "将使用本机浏览器配置（已登录会话）。若浏览器正开着，会先短暂关闭以读取登录态…",
            )
        )
        _soft_close_browser(browser)

        co = ChromiumOptions()
        try:
            co.set_paths(browser_path=browser, user_data_path=user_data)
        except Exception:
            co.set_browser_path(browser)
            co.set_user_data_path(user_data)
        co.set_argument(f"--profile-directory={profile}")
        co.set_argument("--no-first-run")
        co.set_argument("--no-default-browser-check")
        try:
            co.headless(False)
        except Exception:
            pass

        _status(
            _t(
                translator,
                "shop_otp.browser_auth_start",
                "正在用本机浏览器打开接码页（若已登录将自动完成授权）…",
            )
        )
        page = ChromiumPage(co)
        page.get(target_url)
        time.sleep(1.5)

        deadline = time.time() + max(60.0, float(timeout))
        last_hint = 0.0
        redirected_login = False
        while time.time() < deadline:
            try:
                token = page.run_js('return localStorage.getItem("user_token") || "";') or ""
            except Exception:
                result["error"] = _t(translator, "shop_otp.browser_closed", "浏览器已关闭，授权取消")
                return result

            token = str(token).strip()
            if token and token.lower() not in ("null", "undefined"):
                email = ""
                user_id = ""
                try:
                    import json

                    profile_raw = page.run_js('return localStorage.getItem("user_profile") || "";') or ""
                    if profile_raw and str(profile_raw) not in ("null", "undefined"):
                        profile_obj = json.loads(profile_raw)
                        if isinstance(profile_obj, dict):
                            email = str(profile_obj.get("email") or "")
                            user_id = str(profile_obj.get("id") or "")
                except Exception:
                    pass

                client = ShopClient(base_url=base, token=token)
                try:
                    me = client.me()
                    user = me.get("user") if isinstance(me.get("user"), dict) else me
                    if isinstance(user, dict):
                        email = str(user.get("email") or email)
                        user_id = str(user.get("id") or user_id)
                except ShopApiError as exc:
                    result["error"] = str(exc)
                    return result

                save_shop_binding(
                    email=email,
                    token=token,
                    user_id=user_id,
                    base_url=base,
                    enabled=True,
                )
                result.update({"ok": True, "token": token, "email": email, "user_id": user_id})
                _status(_t(translator, "shop_otp.browser_auth_ok", "网页授权成功，已保存登录态"))
                return result

            # Not logged in yet — send to login once
            if not redirected_login:
                try:
                    cur = ""
                    try:
                        cur = page.url or ""
                    except Exception:
                        pass
                    if "/auth/login" not in cur:
                        page.get(login_url)
                    redirected_login = True
                    _status(
                        _t(
                            translator,
                            "shop_otp.browser_need_login",
                            "本机浏览器尚未登录商城，请在打开的窗口完成登录…",
                        )
                    )
                except Exception:
                    redirected_login = True

            now = time.time()
            if now - last_hint >= 8:
                remaining = int(deadline - now)
                _status(
                    _t(
                        translator,
                        "shop_otp.browser_auth_waiting",
                        "等待网页登录中…（剩余 {remaining}s）请在本机浏览器窗口登录",
                        remaining=remaining,
                    )
                )
                last_hint = now
            time.sleep(1.2)

        result["error"] = _t(translator, "shop_otp.browser_auth_timeout", "网页授权超时，请重试")
        return result
    except Exception as exc:
        result["error"] = str(exc)
        return result
    finally:
        if page is not None:
            try:
                page.quit()
            except Exception:
                pass


def _t(translator, key: str, fallback: str, **kwargs) -> str:
    if translator:
        try:
            return translator.get(key, **kwargs)
        except Exception:
            pass
    return fallback.format(**kwargs) if kwargs else fallback


class ShopClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL, token: str = "", timeout: int = 30):
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.token = (token or "").strip()
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json", "X-Lang": "zh-CN"})

    def _url(self, path: str) -> str:
        if not path.startswith("/"):
            path = "/" + path
        return f"{self.base_url}{API_PREFIX}{path}"

    def _headers(self, auth: bool = True) -> Dict[str, str]:
        h: Dict[str, str] = {}
        if auth and self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def _parse(self, resp: requests.Response) -> Any:
        try:
            body = resp.json()
        except Exception as exc:
            raise ShopApiError(f"无效响应 HTTP {resp.status_code}: {resp.text[:200]}", raw=resp.text) from exc

        if resp.status_code == 401:
            raise ShopApiError("登录已失效，请重新绑定商城账号", status_code=401, raw=body)

        if isinstance(body, dict) and "status_code" in body:
            code = body.get("status_code", -1)
            if code != 0:
                msg = str(body.get("msg") or "请求失败")
                hint = _ERROR_HINTS.get(msg, msg)
                raise ShopApiError(hint, status_code=int(code) if isinstance(code, int) else -1, raw=body)
            return body.get("data")

        if not resp.ok:
            raise ShopApiError(f"HTTP {resp.status_code}", status_code=resp.status_code, raw=body)
        return body

    def login(self, email: str, password: str, remember_me: bool = True) -> Dict[str, Any]:
        resp = self.session.post(
            self._url("/auth/login"),
            json={
                "email": email.strip(),
                "password": password,
                "remember_me": remember_me,
                "captcha_payload": {},
            },
            headers=self._headers(auth=False),
            timeout=self.timeout,
        )
        data = self._parse(resp) or {}
        if data.get("requires_totp"):
            raise ShopApiError(
                "该账号开启了两步验证，请在浏览器打开接码页登录后，改用「粘贴 Token」绑定",
                raw=data,
            )
        token = data.get("token") or ""
        if not token:
            raise ShopApiError("登录成功但未返回 token", raw=data)
        self.token = token
        return data

    def me(self) -> Dict[str, Any]:
        resp = self.session.get(self._url("/me"), headers=self._headers(), timeout=self.timeout)
        return self._parse(resp) or {}

    def wallet(self) -> Dict[str, Any]:
        resp = self.session.get(self._url("/wallet"), headers=self._headers(), timeout=self.timeout)
        return self._parse(resp) or {}

    def public_otp_config(self) -> Dict[str, Any]:
        resp = self.session.get(
            self._url("/otp/public-config"),
            headers=self._headers(auth=False),
            timeout=self.timeout,
        )
        return self._parse(resp) or {}

    def create_lease(self) -> Dict[str, Any]:
        resp = self.session.post(
            self._url("/otp/leases"),
            json={},
            headers=self._headers(),
            timeout=max(self.timeout, 45),
        )
        return self._parse(resp) or {}

    def refresh_lease(self, lease_id: int) -> Dict[str, Any]:
        resp = self.session.post(
            self._url(f"/otp/leases/{lease_id}/refresh"),
            json={},
            headers=self._headers(),
            timeout=max(self.timeout, 45),
        )
        return self._parse(resp) or {}

    def wait_for_code(
        self,
        lease_id: int,
        timeout: float = 180,
        interval: float = 8,
        translator=None,
    ) -> Optional[str]:
        deadline = time.time() + timeout
        interval = max(5.0, float(interval))
        while time.time() < deadline:
            view = self.refresh_lease(lease_id)
            lease = view.get("lease") if isinstance(view.get("lease"), dict) else view
            code = (lease or {}).get("parsed_code") or ""
            if code and str(code).isdigit():
                return str(code)
            code = extract_code_from_view(view)
            if code:
                return code
            remaining = int(deadline - time.time())
            print(
                f"{Fore.CYAN}{_t(translator, 'shop_otp.polling', '正在轮询验证码… 剩余 {remaining}s', remaining=remaining)}{Style.RESET_ALL}"
            )
            time.sleep(interval)
        return None


def extract_code_from_view(view: Dict[str, Any]) -> Optional[str]:
    lease = view.get("lease") if isinstance(view.get("lease"), dict) else {}
    code = (lease or {}).get("parsed_code") or ""
    if code and str(code).isdigit() and 4 <= len(str(code)) <= 8:
        return str(code)

    messages = view.get("messages") or []
    for msg in messages:
        blob = " ".join(
            str(x or "")
            for x in (
                msg.get("subject"),
                msg.get("snippet"),
                msg.get("body_text"),
                msg.get("from_address"),
            )
        )
        found = _extract_otp(blob)
        if found:
            return found
    return None


def _extract_otp(text: str) -> Optional[str]:
    if not text:
        return None
    if not re.search(
        r"(verification(?:\s+code)?|verify(?:\s+code)?|otp|\bcode\b|验证码|驗證碼|校验码)",
        text,
        re.I,
    ):
        # Cursor mails often still contain bare 6-digit codes
        m = re.search(r"\b(\d{6})\b", text)
        return m.group(1) if m else None
    for m in re.finditer(r"\d{4,8}", text):
        token = m.group(0)
        if 4 <= len(token) <= 8:
            return token
    return None


class ShopOtpMailbox:
    """email_tab-compatible mailbox backed by Shop OTP leases."""

    def __init__(self, client: ShopClient, translator=None, poll_interval: float = 8, poll_timeout: float = 180):
        self.client = client
        self.translator = translator
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout
        self.lease_id: Optional[int] = None
        self.email: Optional[str] = None
        self._last_view: Dict[str, Any] = {}
        self._cached_code: Optional[str] = None

    def create_email(self) -> Optional[str]:
        try:
            print(
                f"{Fore.CYAN}{_t(self.translator, 'shop_otp.creating_lease', '正在商城租用临时邮箱…')}{Style.RESET_ALL}"
            )
            lease = self.client.create_lease()
            self.lease_id = int(lease.get("id"))
            self.email = (lease.get("email") or "").strip()
            if not self.email:
                raise ShopApiError("租用成功但未返回邮箱", raw=lease)
            print(
                f"{Fore.GREEN}{_t(self.translator, 'shop_otp.lease_ok', '租用成功')}: {self.email}{Style.RESET_ALL}"
            )
            return self.email
        except ShopApiError as exc:
            print(f"{Fore.RED}{_t(self.translator, 'shop_otp.lease_failed', '租用失败')}: {exc}{Style.RESET_ALL}")
            return None
        except Exception as exc:
            print(f"{Fore.RED}{_t(self.translator, 'shop_otp.lease_failed', '租用失败')}: {exc}{Style.RESET_ALL}")
            return None

    def refresh_inbox(self) -> bool:
        if not self.lease_id:
            return False
        try:
            self._last_view = self.client.refresh_lease(self.lease_id)
            code = extract_code_from_view(self._last_view)
            if code:
                self._cached_code = code
            print(
                f"{Fore.GREEN}{_t(self.translator, 'shop_otp.refresh_ok', '收件箱已同步')}{Style.RESET_ALL}"
            )
            return True
        except ShopApiError as exc:
            print(f"{Fore.YELLOW}{_t(self.translator, 'shop_otp.refresh_failed', '同步失败')}: {exc}{Style.RESET_ALL}")
            return False

    def check_for_cursor_email(self) -> bool:
        if not self._last_view:
            self.refresh_inbox()
        if self._cached_code:
            return True
        lease = self._last_view.get("lease") if isinstance(self._last_view.get("lease"), dict) else {}
        if lease.get("has_inbound") or lease.get("parsed_code"):
            return True
        for msg in self._last_view.get("messages") or []:
            blob = f"{msg.get('from_address', '')} {msg.get('subject', '')}".lower()
            if "cursor" in blob or "no-reply" in blob:
                return True
            if msg.get("body_text") or msg.get("snippet"):
                return True
        return False

    def get_verification_code(self) -> Optional[str]:
        if self._cached_code:
            return self._cached_code
        if self.lease_id and not self._cached_code:
            # One refresh attempt; caller may poll again
            self.refresh_inbox()
            if self._cached_code:
                print(
                    f"{Fore.GREEN}{_t(self.translator, 'shop_otp.code_found', '已获取验证码')}: {self._cached_code}{Style.RESET_ALL}"
                )
                return self._cached_code
        return None

    def wait_for_code(self) -> Optional[str]:
        if not self.lease_id:
            return None
        code = self.client.wait_for_code(
            self.lease_id,
            timeout=self.poll_timeout,
            interval=self.poll_interval,
            translator=self.translator,
        )
        if code:
            self._cached_code = code
        return code

    def close(self):
        return None


def client_from_binding(binding: Optional[Dict[str, Any]] = None) -> ShopClient:
    from config import load_shop_binding

    b = binding if binding is not None else load_shop_binding()
    return ShopClient(base_url=b.get("base_url") or DEFAULT_BASE_URL, token=b.get("token") or "")


def verify_binding(translator=None) -> Dict[str, Any]:
    """Return {ok, email, user_id, balance, error} for UI status."""
    from config import load_shop_binding, save_shop_binding

    binding = load_shop_binding()
    result = {
        "ok": False,
        "email": binding.get("email") or "",
        "user_id": binding.get("user_id") or "",
        "balance": "",
        "error": "",
        "enabled": binding.get("enabled", True),
    }
    if not binding.get("token"):
        result["error"] = _t(translator, "shop_otp.not_bound", "未绑定商城账号")
        return result
    try:
        client = client_from_binding(binding)
        me = client.me()
        user = me.get("user") if isinstance(me.get("user"), dict) else me
        email = (user or {}).get("email") or binding.get("email") or ""
        uid = str((user or {}).get("id") or binding.get("user_id") or "")
        wallet = {}
        try:
            wallet = client.wallet()
        except Exception:
            pass
        balance = ""
        if isinstance(wallet, dict):
            balance = str(wallet.get("balance") or wallet.get("available") or wallet.get("amount") or "")
        save_shop_binding(email=email, user_id=uid, token=client.token)
        result.update({"ok": True, "email": email, "user_id": uid, "balance": balance})
        return result
    except Exception as exc:
        result["error"] = str(exc)
        return result
