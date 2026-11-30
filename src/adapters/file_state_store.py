import json
import os
import tempfile
import time
from pathlib import Path
from typing import Dict

from src.ports.state_store import StateStore


class FileStateStore(StateStore):
    def __init__(self, log_dir: Path, enable_backup_rotation: bool = False, backup_count: int = 3):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.enable_backup_rotation = enable_backup_rotation
        self.backup_count = backup_count

    def _file_path(self, sn: str) -> Path:
        return self.log_dir / f"last_info_{sn}"

    def _create_backup_if_enabled(self, sn: str):
        if not self.enable_backup_rotation:
            return

        file_path = self._file_path(sn)
        if not file_path.exists():
            return

        try:
            for i in range(self.backup_count - 1, 0, -1):
                old_backup = file_path.with_name(f"{file_path.name}.bak{i}")
                new_backup = file_path.with_name(f"{file_path.name}.bak{i + 1}")
                if old_backup.exists():
                    if i == self.backup_count - 1:
                        old_backup.unlink()
                    else:
                        os.replace(old_backup, new_backup)

            backup_one = file_path.with_name(f"{file_path.name}.bak1")
            backup_one.write_bytes(file_path.read_bytes())
        except Exception:
            pass

    def _restore_from_backup_if_needed(self, sn: str) -> Dict:
        if not self.enable_backup_rotation:
            return {}

        file_path = self._file_path(sn)
        for i in range(1, self.backup_count + 1):
            backup_path = file_path.with_name(f"{file_path.name}.bak{i}")
            if not backup_path.exists():
                continue

            try:
                data = json.loads(backup_path.read_text(encoding="utf-8").strip())
                required_fields = ["last_dt", "last_service", "last_cache"]
                if all(field in data for field in required_fields):
                    return data
            except Exception:
                continue

        return {}

    def read(self, sn: str, max_retries: int = 3) -> Dict:
        file_path = self._file_path(sn)

        for attempt in range(max_retries):
            try:
                if not file_path.exists():
                    return {}

                if file_path.stat().st_size == 0:
                    return {}

                content = file_path.read_text(encoding="utf-8").strip()
                if not content:
                    return {}

                data = json.loads(content)
                required_fields = ["last_dt", "last_service", "last_cache"]
                if all(field in data for field in required_fields):
                    return data
                return {}
            except Exception:
                if attempt < max_retries - 1:
                    time.sleep(0.1 * (attempt + 1))

        return self._restore_from_backup_if_needed(sn)

    def write(self, sn: str, data: Dict) -> bool:
        file_path = self._file_path(sn)
        self._create_backup_if_enabled(sn)

        temp_fd = None
        temp_path = None
        try:
            temp_fd, temp_path = tempfile.mkstemp(
                suffix=".tmp",
                prefix=f"{file_path.name}_",
                dir=str(self.log_dir),
            )

            with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
                temp_fd = None
                f.write(json.dumps(data, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())

            os.replace(temp_path, file_path)
            temp_path = None
            return True
        except Exception:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

            try:
                file_path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
                return True
            except Exception:
                return False
        finally:
            if temp_fd is not None:
                os.close(temp_fd)
