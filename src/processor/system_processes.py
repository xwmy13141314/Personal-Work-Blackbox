"""系统界面进程名单

这些进程是 Windows 外壳组件（锁屏、通知中心、开始菜单等），
不代表用户在做任何真实工作。采集与展示时统一排除，避免虚假活跃时长。
"""

# 系统界面进程：不建会话、不截图、不计入统计
SKIP_PROCESSES = frozenset({
    "lockapp.exe",                # 锁屏界面
    "applicationframehost.exe",   # UWP 容器
    "shellexperiencehost.exe",    # 通知中心 / 任务栏浮层
    "searchhost.exe",             # 搜索面板
    "startmenuexperiencehost.exe",  # 开始菜单
    "credentialuibroker.exe",     # Windows 安全提示
    "splwow64.exe",               # 打印后台
    "webviewhost.exe",            # WebView 宿主（非用户应用）
    "openwith.exe",               # "打开方式"对话框
    "pickerhost.exe",             # 文件选择器
    "sogfeedbackhelper.exe",      # 搜狗反馈助手
    "consenthost.exe",            # 隐私同意提示
})

# 应用自身进程：不建会话（避免自己记录自己）
SELF_PROCESSES = frozenset({
    "worktrace.exe", "worktrace1.exe", "personalworkblackbox.exe",
    "blackbox.exe",
})

ALL_SKIP_PROCESSES = SKIP_PROCESSES | SELF_PROCESSES
