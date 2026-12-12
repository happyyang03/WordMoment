"""维护任务与诊断信息入口。"""
import logging

from . import config, maintenance
from .logging_setup import diagnostic_summary

log = logging.getLogger(__name__)


class MaintenanceService:
    def __init__(self, store):
        self.store = store

    def compact_events(self, days=None):
        days = config.EVENT_RETENTION_DAYS if days is None else days
        removed = maintenance.compact_events(self.store.db, days)
        log.info('清理过期事件 %s 条（保留期 %s 天）', removed, days)
        return removed

    def rebuild_daily_stats(self):
        count = maintenance.rebuild_daily_rollup(self.store.db)
        log.info('重建按日统计：%s 天', count)
        return count

    def run_periodic(self):
        """定时维护：清理过期事件，重建按日汇总。

        按配置处理事件保留期，返回各项处理数量。
        """
        result = {
            'events': self.compact_events(),
            'daily_days': self.rebuild_daily_stats(),
        }
        log.debug('周期维护完成：%s', result)
        return result

    def diagnostic(self, exc=None):
        return diagnostic_summary(exc)
