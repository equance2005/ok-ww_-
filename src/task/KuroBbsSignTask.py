"""
库街区 (KuroBbs) 每日签到任务 - 使用 API 直接签到。
可作为 TriggerTask 后台自动运行，也可配合调度器每日定时执行。
"""
from datetime import datetime

from qfluentwidgets import FluentIcon

from ok import TriggerTask, Logger
from src.service.KuroBbsApi import do_sign, has_credentials, get_credentials

logger = Logger.get_logger(__name__)


class KuroBbsSignTask(TriggerTask):
    """库街区鸣潮每日签到任务。

    使用前提：先在「库街区签到」Tab 中登录并提取 Token。
    本任务使用 API 直接签到，无需 WebView 参与。
    可配合 Schedule 功能设为每日自动运行。
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "KuroBbs Daily Sign"
        self.description = "Auto sign in at KuroBbs (库街区) via API for Wuthering Waves daily rewards"
        self.icon = FluentIcon.CALENDAR
        self.group_name = "Daily"
        self.group_icon = FluentIcon.CALENDAR
        self.support_schedule_task = True
        self.default_config = {
            '_enabled': True,
            'Sign Hour': 8,
            'Sign Minute': 5,  # 偏移 5 分钟避免高峰
        }
        self.config_description = {
            'Sign Hour': '签到时间（小时 0-23），默认早上 8 点',
            'Sign Minute': '签到时间（分钟 0-59），默认 5 分',
        }
        self.trigger_interval = 1800  # 每 30 分钟检查一次

    def run(self):
        """执行签到。"""
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")

        # 检查凭证
        if not has_credentials():
            return False

        # 检查是否到了设定时间
        target_hour = self.config.get('Sign Hour', 8)
        target_min = self.config.get('Sign Minute', 5)

        if now.hour < target_hour or (now.hour == target_hour and now.minute < target_min):
            return False

        # 执行 API 签到
        logger.info("KuroBbsSignTask: calling do_sign() via API")
        result = do_sign()

        if result["success"]:
            logger.info(f"KuroBbsSignTask: {result['message']}")
            self.info_set('KuroBbs sign', result['message'])
            return True
        else:
            logger.warning(f"KuroBbsSignTask failed: {result['message']}")
            self.info_set('KuroBbs sign', f"失败: {result['message']}")
            return False
        from datetime import datetime
        today = datetime.now().strftime("%Y-%m-%d")
        self._last_sign_date = getattr(self, '_last_sign_date', '')
        self._signed_today = (self._last_sign_date == today)
