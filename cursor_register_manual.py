import os
from colorama import Fore, Style, init
import time
import random
from cursor_auth import CursorAuth
from reset_machine_manual import MachineIDResetter

os.environ["PYTHONVERBOSE"] = "0"
os.environ["PYINSTALLER_VERBOSE"] = "0"

# Initialize colorama
init()

# Define emoji constants
EMOJI = {
    'START': '🚀',
    'FORM': '📝',
    'VERIFY': '🔄',
    'PASSWORD': '🔑',
    'CODE': '📱',
    'DONE': '✨',
    'ERROR': '❌',
    'WAIT': '⏳',
    'SUCCESS': '✅',
    'MAIL': '📧',
    'KEY': '🔐',
    'UPDATE': '🔄',
    'INFO': 'ℹ️'
}

class CursorRegistration:
    def __init__(self, translator=None):
        self.translator = translator
        # Set to display mode
        os.environ['BROWSER_HEADLESS'] = 'False'
        self.browser = None
        self.controller = None
        self.sign_up_url = "https://authenticator.cursor.sh/sign-up"
        self.settings_url = "https://www.cursor.com/settings"
        self.email_address = None
        self.signup_tab = None
        self.email_tab = None
        self._shop_mailbox = None
        
        # Generate account information
        self.password = self._generate_password()
        # Generate first name and last name separately
        first_name = random.choice([
            "James", "John", "Robert", "Michael", "William", "David", "Joseph", "Thomas",
            "Emma", "Olivia", "Ava", "Isabella", "Sophia", "Mia", "Charlotte", "Amelia",
            "Liam", "Noah", "Oliver", "Elijah", "Lucas", "Mason", "Logan", "Alexander"
        ])
        self.last_name = random.choice([
            "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
            "Anderson", "Wilson", "Taylor", "Thomas", "Moore", "Martin", "Jackson", "Lee",
            "Thompson", "White", "Harris", "Clark", "Lewis", "Walker", "Hall", "Young"
        ])
        
        # Modify first letter of first name
        new_first_letter = random.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        self.first_name = new_first_letter + first_name[1:]
        
        print(f"\n{Fore.CYAN}{EMOJI['PASSWORD']} {self.translator.get('register.password')}: {self.password} {Style.RESET_ALL}")
        print(f"{Fore.CYAN}{EMOJI['FORM']} {self.translator.get('register.first_name')}: {self.first_name} {Style.RESET_ALL}")
        print(f"{Fore.CYAN}{EMOJI['FORM']} {self.translator.get('register.last_name')}: {self.last_name} {Style.RESET_ALL}")

    def _generate_password(self, length=12):
        """Generate Random Password"""
        chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*"
        return ''.join(random.choices(chars, k=length))

    def _t(self, key, fallback, **kwargs):
        if self.translator:
            try:
                return self.translator.get(key, **kwargs)
            except Exception:
                pass
        return fallback.format(**kwargs) if kwargs else fallback

    def _open_shop_fallback(self, reason=""):
        from shop_otp import open_self_otp_page
        from config import load_shop_binding

        binding = load_shop_binding()
        url = open_self_otp_page(binding.get("base_url") or "https://shop.maven666.top")
        if reason:
            print(f"{Fore.YELLOW}{EMOJI['INFO']} {reason}{Style.RESET_ALL}")
        print(
            f"{Fore.CYAN}{EMOJI['INFO']} {self._t('shop_otp.opened_page', '已打开接码页')}: {url}{Style.RESET_ALL}"
        )

    def _try_shop_mailbox(self):
        """Prefer API lease when bound; return True if email_address set via shop."""
        from config import load_shop_binding
        from shop_otp import ShopApiError, ShopClient, ShopOtpMailbox, verify_binding

        binding = load_shop_binding()
        if not binding.get("enabled"):
            return False
        if not binding.get("token"):
            print(
                f"{Fore.YELLOW}{EMOJI['INFO']} {self._t('shop_otp.not_bound', '未绑定商城账号，可先在界面「绑定接码平台」或下方手输邮箱')}{Style.RESET_ALL}"
            )
            return False

        status = verify_binding(self.translator)
        if not status.get("ok"):
            print(
                f"{Fore.YELLOW}{EMOJI['INFO']} {self._t('shop_otp.token_invalid', '绑定已失效')}: {status.get('error')}{Style.RESET_ALL}"
            )
            self._open_shop_fallback(self._t("shop_otp.rebind_hint", "请在浏览器重新登录，或使用 GUI 重新绑定"))
            return False

        client = ShopClient(base_url=binding["base_url"], token=binding["token"])
        mailbox = ShopOtpMailbox(
            client,
            translator=self.translator,
            poll_interval=binding["poll_interval_sec"],
            poll_timeout=binding["poll_timeout_sec"],
        )
        try:
            email = mailbox.create_email()
        except ShopApiError as exc:
            self._open_shop_fallback(str(exc))
            return False

        if not email:
            self._open_shop_fallback(self._t("shop_otp.lease_failed", "租用失败，请在网页操作或手输邮箱"))
            return False

        self._shop_mailbox = mailbox
        self.email_tab = mailbox
        self.email_address = email
        return True

    def _manual_email_input(self):
        prompt = self._t("register.manual_email_input", "请输入邮箱地址（可从接码页复制）: ")
        self.email_address = input(prompt).strip()
        if "@" not in self.email_address:
            print(
                f"{Fore.RED}{EMOJI['ERROR']} {self._t('register.invalid_email', '无效的邮箱地址')}{Style.RESET_ALL}"
            )
            return False
        print(
            f"{Fore.CYAN}{EMOJI['MAIL']} {self._t('register.email_address', '邮箱地址')}: {self.email_address}\n{Style.RESET_ALL}"
        )
        return True

    def setup_email(self):
        """Setup Email — shop lease first, then manual / self-otp fallback."""
        try:
            if self._try_shop_mailbox():
                print(
                    f"{Fore.CYAN}{EMOJI['MAIL']} {self._t('register.email_address', '邮箱地址')}: {self.email_address}\n{Style.RESET_ALL}"
                )
                return True

            # Offer open page then manual paste
            try:
                choice = input(
                    self._t(
                        "shop_otp.fallback_choice",
                        "输入 O 打开接码页，或直接粘贴邮箱后回车: ",
                    )
                ).strip()
            except Exception:
                choice = ""

            if choice.lower() in ("o", "open", "1"):
                self._open_shop_fallback()
                return self._manual_email_input()
            if choice and "@" in choice:
                self.email_address = choice
                print(
                    f"{Fore.CYAN}{EMOJI['MAIL']} {self._t('register.email_address', '邮箱地址')}: {self.email_address}\n{Style.RESET_ALL}"
                )
                return True
            if choice:
                # user typed something that isn't email — treat as cancelled open attempt
                self.email_address = choice
                if "@" not in self.email_address:
                    print(
                        f"{Fore.RED}{EMOJI['ERROR']} {self._t('register.invalid_email', '无效的邮箱地址')}{Style.RESET_ALL}"
                    )
                    return False
                return True

            self._open_shop_fallback(
                self._t("shop_otp.use_web_hint", "未绑定或自动租用不可用，已打开接码页")
            )
            return self._manual_email_input()

        except Exception as e:
            print(
                f"{Fore.RED}{EMOJI['ERROR']} {self._t('register.email_setup_failed', '邮箱设置失败: {error}', error=str(e))}{Style.RESET_ALL}"
            )
            return False

    def get_verification_code(self):
        """Prefer shop mailbox polling; fall back to manual input + open page."""
        try:
            # When new_signup polls via controller while email_tab is set
            if self.email_tab:
                try:
                    self.email_tab.refresh_inbox()
                except Exception:
                    pass
                code = self.email_tab.get_verification_code()
                if code and str(code).isdigit():
                    return str(code)

                self._code_poll_attempts = getattr(self, "_code_poll_attempts", 0) + 1
                # Near end of new_signup's ~20 attempts: open web and ask once
                if self._code_poll_attempts >= 18:
                    self._open_shop_fallback(
                        self._t("shop_otp.poll_timeout", "自动取码超时，请在接码页查看并手动输入")
                    )
                    prompt = self._t("register.manual_code_input", "请输入验证码: ")
                    typed = input(prompt).strip()
                    if typed.isdigit() and len(typed) == 6:
                        return typed
                return None

            if self._shop_mailbox and self._shop_mailbox.lease_id:
                code = self._shop_mailbox.wait_for_code()
                if code:
                    return code
                self._open_shop_fallback(
                    self._t("shop_otp.poll_timeout", "自动取码超时，请在接码页查看并手动输入")
                )

            prompt = self._t("register.manual_code_input", "请输入验证码: ")
            code = input(prompt).strip()
            if not code.isdigit() or len(code) != 6:
                print(
                    f"{Fore.RED}{EMOJI['ERROR']} {self._t('register.invalid_code', '无效的验证码')}{Style.RESET_ALL}"
                )
                return None
            return code

        except Exception as e:
            print(
                f"{Fore.RED}{EMOJI['ERROR']} {self._t('register.code_input_failed', '验证码输入失败: {error}', error=str(e))}{Style.RESET_ALL}"
            )
            return None

    def register_cursor(self):
        """Register Cursor"""
        browser_tab = None
        try:
            print(f"{Fore.CYAN}{EMOJI['START']} {self.translator.get('register.register_start')}...{Style.RESET_ALL}")
            
            # Use new_signup.py directly for registration
            from new_signup import main as new_signup_main
            
            # Execute new registration process, passing translator
            result, browser_tab = new_signup_main(
                email=self.email_address,
                password=self.password,
                first_name=self.first_name,
                last_name=self.last_name,
                email_tab=self.email_tab,
                controller=self,
                translator=self.translator
            )
            
            if result:
                # Use the returned browser instance to get account information
                self.signup_tab = browser_tab  # Save browser instance
                success = self._get_account_info()
                
                # Close browser after getting information
                if browser_tab:
                    try:
                        browser_tab.quit()
                    except:
                        pass
                
                return success
            
            return False
            
        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('register.register_process_error', error=str(e))}{Style.RESET_ALL}")
            return False
        finally:
            # Ensure browser is closed in any case
            if browser_tab:
                try:
                    browser_tab.quit()
                except:
                    pass
                
    def _get_account_info(self):
        """Get Account Information and Token"""
        try:
            self.signup_tab.get(self.settings_url)
            time.sleep(2)
            
            usage_selector = (
                "css:div.col-span-2 > div > div > div > div > "
                "div:nth-child(1) > div.flex.items-center.justify-between.gap-2 > "
                "span.font-mono.text-sm\\/\\[0\\.875rem\\]"
            )
            usage_ele = self.signup_tab.ele(usage_selector)
            total_usage = "未知"
            if usage_ele:
                total_usage = usage_ele.text.split("/")[-1].strip()

            print(f"Total Usage: {total_usage}\n")
            print(f"{Fore.CYAN}{EMOJI['WAIT']} {self.translator.get('register.get_token')}...{Style.RESET_ALL}")
            max_attempts = 30
            retry_interval = 2
            attempts = 0

            while attempts < max_attempts:
                try:
                    cookies = self.signup_tab.cookies()
                    for cookie in cookies:
                        if cookie.get("name") == "WorkosCursorSessionToken":
                            token = cookie["value"].split("%3A%3A")[1]
                            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('register.token_success')}{Style.RESET_ALL}")
                            self._save_account_info(token, total_usage)
                            return True

                    attempts += 1
                    if attempts < max_attempts:
                        print(f"{Fore.YELLOW}{EMOJI['WAIT']} {self.translator.get('register.token_attempt', attempt=attempts, time=retry_interval)}{Style.RESET_ALL}")
                        time.sleep(retry_interval)
                    else:
                        print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('register.token_max_attempts', max=max_attempts)}{Style.RESET_ALL}")

                except Exception as e:
                    print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('register.token_failed', error=str(e))}{Style.RESET_ALL}")
                    attempts += 1
                    if attempts < max_attempts:
                        print(f"{Fore.YELLOW}{EMOJI['WAIT']} {self.translator.get('register.token_attempt', attempt=attempts, time=retry_interval)}{Style.RESET_ALL}")
                        time.sleep(retry_interval)

            return False

        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('register.account_error', error=str(e))}{Style.RESET_ALL}")
            return False

    def _save_account_info(self, token, total_usage):
        """Save Account Information to File"""
        try:
            # Update authentication information first
            print(f"{Fore.CYAN}{EMOJI['KEY']} {self.translator.get('register.update_cursor_auth_info')}...{Style.RESET_ALL}")
            if self.update_cursor_auth(email=self.email_address, access_token=token, refresh_token=token):
                print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('register.cursor_auth_info_updated')}...{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('register.cursor_auth_info_update_failed')}...{Style.RESET_ALL}")

            # Reset machine ID
            print(f"{Fore.CYAN}{EMOJI['UPDATE']} {self.translator.get('register.reset_machine_id')}...{Style.RESET_ALL}")
            resetter = MachineIDResetter(self.translator)  # Create instance with translator
            if not resetter.reset_machine_ids():  # Call reset_machine_ids method directly
                raise Exception("Failed to reset machine ID")
            
            # Save account information to file
            with open('cursor_accounts.txt', 'a', encoding='utf-8') as f:
                f.write(f"\n{'='*50}\n")
                f.write(f"Email: {self.email_address}\n")
                f.write(f"Password: {self.password}\n")
                f.write(f"Token: {token}\n")
                f.write(f"Usage Limit: {total_usage}\n")
                f.write(f"{'='*50}\n")
                
            print(f"{Fore.GREEN}{EMOJI['SUCCESS']} {self.translator.get('register.account_info_saved')}...{Style.RESET_ALL}")
            return True
            
        except Exception as e:
            print(f"{Fore.RED}{EMOJI['ERROR']} {self.translator.get('register.save_account_info_failed', error=str(e))}{Style.RESET_ALL}")
            return False

    def start(self):
        """Start Registration Process"""
        try:
            if self.setup_email():
                if self.register_cursor():
                    print(f"\n{Fore.GREEN}{EMOJI['DONE']} {self.translator.get('register.cursor_registration_completed')}...{Style.RESET_ALL}")
                    return True
            return False
        finally:
            for box in (self.email_tab, self._shop_mailbox, getattr(self, "temp_email", None)):
                if box is None:
                    continue
                try:
                    box.close()
                except Exception:
                    pass

    def update_cursor_auth(self, email=None, access_token=None, refresh_token=None):
        """Convenient function to update Cursor authentication information"""
        auth_manager = CursorAuth(translator=self.translator)
        return auth_manager.update_auth(email, access_token, refresh_token)

def main(translator=None):
    """Main function to be called from main.py"""
    print(f"\n{Fore.CYAN}{'='*50}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{EMOJI['START']} {translator.get('register.title')}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{'='*50}{Style.RESET_ALL}")

    registration = CursorRegistration(translator)
    registration.start()

    print(f"\n{Fore.CYAN}{'='*50}{Style.RESET_ALL}")
    input(f"{EMOJI['INFO']} {translator.get('register.press_enter')}...")

if __name__ == "__main__":
    from main import translator as main_translator
    main(main_translator)
