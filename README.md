# Cursor Premium Refill Service

Windows 桌面工具：Cursor 机器码重置、自定义邮箱注册、接码平台绑定（Maven Shop OTP）等。

## 功能

- 启动健康检查（管理员权限 + Cursor 路径）
- 商城接码平台网页授权绑定（本机 Chrome/Edge 会话）
- 手动注册 Cursor（自动租邮箱 / 轮询验证码）
- 机器 ID 重置、禁用自动更新等

## 环境要求

- Windows 10/11
- Python 3.10+
- Google Chrome 或 Microsoft Edge

## 安装

```bash
pip install -r requirements.txt
```

## 运行

```bash
python main.py
```

或直接运行 GUI：

```bash
python gui_app.py
```

## 配置

首次运行会在用户文档目录生成配置：

`%USERPROFILE%\Documents\.cursor-free-vip\config.ini`

其中 `ShopOtp` 段保存商城 JWT（不保存密码）。请勿将 `config.ini` 提交到仓库。

## 接码绑定

1. 打开 GUI → **绑定接码平台**
2. 点击 **网页登录授权（本机浏览器）**
3. 在浏览器完成商城登录后自动保存 Token

备用：浏览器控制台执行 `localStorage.getItem('user_token')` 后手动粘贴绑定。

## 免责声明

仅供学习研究，请遵守 Cursor 及相关服务条款。
