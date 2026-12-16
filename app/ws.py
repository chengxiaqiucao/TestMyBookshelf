"""WebSocket 实时推送（需求 1.4；S2-F09 已于 sprint3 修复）。

完成率口径与 HTTP 接口统一：均取 overview['completion_rate']（已 round）。
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import asyncio

from .services import statistics as stats_service

router = APIRouter()


@router.websocket("/ws/stats")
async def stats_ws(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            overview = stats_service.get_overview()
            # S2-F09 修复：直接复用统一统计服务的完成率，与 HTTP 口径一致
            await websocket.send_json({"type": "stats", **overview})
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        pass
