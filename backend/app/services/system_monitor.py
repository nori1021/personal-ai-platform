import asyncio
import logging
import re
import shutil
import subprocess
import sys
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

import psutil

logger = logging.getLogger("pap.system")

GPU_QUERY_FIELDS = (
    "name",
    "driver_version",
    "utilization.gpu",
    "memory.total",
    "memory.used",
    "memory.free",
    "temperature.gpu",
    "power.draw",
    "power.limit",
)
_CUDA_PATTERNS = (
    re.compile(r"CUDA Version:\s*([\d.]+)"),
    re.compile(r"CUDA UMD Version:\s*([\d.]+)"),
)
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


@dataclass
class GpuStatus:
    available: bool
    error: str | None = None
    name: str | None = None
    driver_version: str | None = None
    cuda_version: str | None = None
    utilization_percent: float | None = None
    memory_total_mb: float | None = None
    memory_used_mb: float | None = None
    memory_free_mb: float | None = None
    temperature_c: float | None = None
    power_draw_w: float | None = None
    power_limit_w: float | None = None


@dataclass
class SystemSnapshot:
    timestamp: str
    cpu_percent: float | None
    cpu_count: int | None
    ram_total_mb: float | None
    ram_used_mb: float | None
    ram_available_mb: float | None
    ram_percent: float | None
    gpu: GpuStatus = field(default_factory=lambda: GpuStatus(available=False))

    def to_dict(self) -> dict:
        return asdict(self)


def _number(value: str) -> float | None:
    value = value.strip()
    if not value or value.startswith("[") or value.upper() in {"N/A", "NOT SUPPORTED"}:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _text(value: str) -> str | None:
    value = value.strip()
    return None if not value or value.startswith("[") or value.upper() == "N/A" else value


def parse_gpu_csv(output: str) -> GpuStatus:
    """Parse `nvidia-smi --query-gpu=... --format=csv,noheader,nounits` (first GPU only)."""
    line = next((line for line in output.splitlines() if line.strip()), "")
    values = [part.strip() for part in line.split(",")]
    if len(values) != len(GPU_QUERY_FIELDS):
        return GpuStatus(available=False, error="Unexpected nvidia-smi output")
    row = dict(zip(GPU_QUERY_FIELDS, values, strict=True))
    return GpuStatus(
        available=True,
        name=_text(row["name"]),
        driver_version=_text(row["driver_version"]),
        utilization_percent=_number(row["utilization.gpu"]),
        memory_total_mb=_number(row["memory.total"]),
        memory_used_mb=_number(row["memory.used"]),
        memory_free_mb=_number(row["memory.free"]),
        temperature_c=_number(row["temperature.gpu"]),
        power_draw_w=_number(row["power.draw"]),
        power_limit_w=_number(row["power.limit"]),
    )


def parse_cuda_version(output: str) -> str | None:
    for pattern in _CUDA_PATTERNS:
        match = pattern.search(output)
        if match:
            return match.group(1)
    return None


class SystemMonitor:
    """Reads real metrics via psutil and nvidia-smi. Missing data is reported as None, never invented."""

    def __init__(self, nvidia_smi_timeout: float = 5.0, history_size: int = 720):
        self.nvidia_smi_timeout = nvidia_smi_timeout
        self.history: deque[dict] = deque(maxlen=history_size)
        self._nvidia_smi = shutil.which("nvidia-smi")
        self._cuda_version: str | None = None
        self._cuda_checked_at = 0.0
        self._latest: SystemSnapshot | None = None
        self._latest_at = 0.0
        self._lock = asyncio.Lock()
        psutil.cpu_percent(interval=None)  # prime: the first call always returns 0.0

    def _run_smi(self, args: list[str]) -> str:
        assert self._nvidia_smi is not None
        result = subprocess.run(  # noqa: S603 - fixed executable and arguments, no shell
            [self._nvidia_smi, *args],
            capture_output=True, text=True, timeout=self.nvidia_smi_timeout,
            creationflags=_NO_WINDOW, check=False,
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout).strip()[:200] or "nvidia-smi failed")
        return result.stdout

    def read_gpu(self) -> GpuStatus:
        if not self._nvidia_smi:
            return GpuStatus(available=False, error="nvidia-smi not found")
        try:
            status = parse_gpu_csv(self._run_smi(
                [f"--query-gpu={','.join(GPU_QUERY_FIELDS)}", "--format=csv,noheader,nounits"]
            ))
        except (subprocess.TimeoutExpired, OSError, RuntimeError) as exc:
            return GpuStatus(available=False, error=f"nvidia-smi failed: {exc}")
        now = time.monotonic()
        if now - self._cuda_checked_at > 300:
            self._cuda_checked_at = now
            try:
                self._cuda_version = parse_cuda_version(self._run_smi([]))
            except (subprocess.TimeoutExpired, OSError, RuntimeError):
                self._cuda_version = None
        status.cuda_version = self._cuda_version
        return status

    def read_snapshot(self) -> SystemSnapshot:
        try:
            memory = psutil.virtual_memory()
            ram = {
                "ram_total_mb": round(memory.total / 1048576, 1),
                "ram_used_mb": round((memory.total - memory.available) / 1048576, 1),
                "ram_available_mb": round(memory.available / 1048576, 1),
                "ram_percent": memory.percent,
            }
        except Exception:  # noqa: BLE001
            ram = {"ram_total_mb": None, "ram_used_mb": None, "ram_available_mb": None, "ram_percent": None}
        try:
            cpu = psutil.cpu_percent(interval=None)
        except Exception:  # noqa: BLE001
            cpu = None
        return SystemSnapshot(
            timestamp=datetime.now(UTC).isoformat(),
            cpu_percent=cpu,
            cpu_count=psutil.cpu_count(logical=True),
            gpu=self.read_gpu(),
            **ram,
        )

    async def snapshot(self, max_age_seconds: float = 2.0) -> SystemSnapshot:
        async with self._lock:
            if self._latest is None or time.monotonic() - self._latest_at > max_age_seconds:
                self._latest = await asyncio.to_thread(self.read_snapshot)
                self._latest_at = time.monotonic()
            return self._latest

    async def sample_forever(self, interval_seconds: float) -> None:
        while True:
            try:
                snap = await self.snapshot(max_age_seconds=0)
                point = {
                    "timestamp": snap.timestamp,
                    "cpu_percent": snap.cpu_percent,
                    "ram_used_mb": snap.ram_used_mb,
                    "ram_percent": snap.ram_percent,
                    "gpu_utilization_percent": snap.gpu.utilization_percent,
                    "vram_used_mb": snap.gpu.memory_used_mb,
                    "gpu_temperature_c": snap.gpu.temperature_c,
                }
                self.history.append(point)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - monitoring must never crash the app
                logger.exception("System sampling failed")
            await asyncio.sleep(interval_seconds)
