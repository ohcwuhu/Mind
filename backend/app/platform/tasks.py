"""后台任务登记表。

``asyncio.create_task`` 只保留弱引用，事件循环之外没有其他引用时任务可能
在完成前被回收，表现为「留痕偶发丢失」。本模块统一创建并持有强引用，
任务结束由回调释放；任务内异常只记日志，不向主流程冒泡。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

log = logging.getLogger(__name__)

_tasks: set[asyncio.Task] = set()


def spawn_task(coro: Coroutine[Any, Any, Any], *, name: str | None = None) -> asyncio.Task | None:
    """创建后台任务并持有强引用。

    当前没有运行中的事件循环时关闭协程并返回 ``None``，避免
    "coroutine was never awaited" 警告。
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        coro.close()
        log.warning("后台任务 %s 未创建：当前没有运行中的事件循环", name or "<anonymous>")
        return None

    task = loop.create_task(coro, name=name)
    _tasks.add(task)
    task.add_done_callback(_on_task_done)
    return task


def _on_task_done(task: asyncio.Task) -> None:
    _tasks.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        log.warning("后台任务 %s 异常（已忽略）：%s", task.get_name(), exc, exc_info=exc)


def pending_count() -> int:
    """在跑的后台任务数（健康检查与测试用）。"""
    return len(_tasks)


def reset() -> None:
    """清空登记表，不取消任务；仅测试隔离使用。"""
    _tasks.clear()


async def drain_tasks(max_wait_seconds: float = 5.0) -> int:
    """关停时等待已登记任务，返回超时仍未完成的数量。"""
    pending = {task for task in _tasks if not task.done()}
    if not pending:
        return 0
    _, unfinished = await asyncio.wait(pending, timeout=max(0.0, max_wait_seconds))
    if unfinished:
        log.warning(
            "关停排空超时，仍有 %d 个后台任务未完成：%s",
            len(unfinished),
            ", ".join(sorted(task.get_name() for task in unfinished)),
        )
    return len(unfinished)