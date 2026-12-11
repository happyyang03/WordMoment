"""基础服务层：维护任务与诊断的后端入口。

UI 暂不改动；这些服务可被设置页、命令行或后续封装的托盘菜单直接调用。
"""
import logging

from . import config, maintenance
from .logging_setup import diagnostic_summary

log = logging.getLogger(__name__)


class MaintenanceService:
    def __init__(self, store, libraries=None):
        self.store = store
        self.libraries = libraries

    def compact_events(self, days=None):
        days = config.EVENT_RETENTION_DAYS if days is None else days
        removed = maintenance.compact_events(self.store.db, days)
        log.info('清理过期事件 %s 条（保留期 %s 天）', removed, days)
        return removed

    def rebuild_daily_stats(self):
        count = maintenance.rebuild_daily_rollup(self.store.db)
        log.info('重建按日统计：%s 天', count)
        return count

    def prune_backups(self, keep=None):
        if self.libraries is None:
            return 0
        keep = config.BACKUP_RETENTION if keep is None else keep
        total = 0
        for library in self.libraries.libraries():
            total += maintenance.prune_backups(
                library.directory / 'backups', keep)
        log.info('清理过期备份 %s 份', total)
        return total

    def run_periodic(self):
        """定时维护：清理过期事件与备份，重建按日汇总。

        所有子任务都按配置决定是否真正删除数据；默认保留期下不改动历史。
        返回各项处理数量，便于日志与诊断。
        """
        result = {
            'events': self.compact_events(),
            'backups': self.prune_backups(),
            'daily_days': self.rebuild_daily_stats(),
        }
        log.debug('周期维护完成：%s', result)
        return result

    def diagnostic(self, exc=None):
        return diagnostic_summary(exc)
