"""SCS-001 conformance tests using pytest's managed asyncio event loop."""
import pytest

from app.core.soul_core import EngineState, EventClass, SoulEvent
from app.core.soul_core.kernel import SoulKernel


class EchoEngine:
    id, name, version, handles = "echo", "Echo", "1.0.0", ["echo"]

    def __init__(self):
        self.state = EngineState.CREATED

    async def initialize(self, ctx):
        self.state = EngineState.READY

    async def start(self):
        self.state = EngineState.RUNNING

    async def stop(self):
        self.state = EngineState.STOPPED

    async def pause(self):
        self.state = EngineState.PAUSED

    async def resume(self):
        self.state = EngineState.RUNNING

    async def handle(self, ev):
        return {"echo": ev.payload.get("x")}

    def heartbeat(self):
        from app.core.soul_core import EngineMetrics
        return EngineMetrics(version=self.version)

    def serialize(self):
        return {"s": 1}

    def restore(self, snap):
        return None


class BoomEngine(EchoEngine):
    id, name, handles = "boom", "Boom", ["echo"]

    async def handle(self, ev):
        raise RuntimeError("boom")


@pytest.fixture
def kernel():
    instance = SoulKernel()
    instance.register(EchoEngine())
    instance.register(BoomEngine())
    return instance


@pytest.mark.asyncio
async def test_boot_active(kernel):
    await kernel.boot()
    try:
        assert kernel.state.value == "active"
    finally:
        await kernel.shutdown()


@pytest.mark.asyncio
async def test_handle_echo(kernel):
    await kernel.boot()
    try:
        result = await kernel.dispatch(SoulEvent("echo", {"x": 7}))
        assert result.get("echo") == 7
    finally:
        await kernel.shutdown()


@pytest.mark.asyncio
async def test_error_isolation(kernel):
    await kernel.boot()
    try:
        result = await kernel.dispatch(SoulEvent("echo", {"x": 1}))
        assert kernel.state.value == "active"
        assert result.get("echo") == 1
        assert result.get("error") == "engine_execution_failed"
        assert result.get("error") != "boom"  # raw exception details stay inside the process
    finally:
        await kernel.shutdown()


@pytest.mark.asyncio
async def test_presence_bypass(kernel):
    with pytest.raises(ValueError, match="presence events bypass the kernel"):
        await kernel.dispatch(SoulEvent("presence", event_class=EventClass.PRESENCE))


@pytest.mark.asyncio
async def test_sleep_wake(kernel):
    await kernel.boot()
    try:
        await kernel.sleep()
        assert kernel.state.value == "sleep"
        await kernel.wake()
        assert kernel.state.value == "active"
    finally:
        await kernel.shutdown()


def test_status_metrics(kernel):
    status = kernel.status()
    assert status["engines"]["echo"]["metrics"]["version"] == "1.0.0"
