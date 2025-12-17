import csv
import logging
import datetime
from pathlib import Path
from queue import Queue, Empty
from threading import Thread

class AsyncLogger:
    def __init__(self, log_dir="logs"):
        self.queue = Queue()
        self.running = False
        self.thread = None
        
        # Setup File
        Path(log_dir).mkdir(exist_ok=True)
        filename = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S_can_log.csv")
        self.filepath = Path(log_dir) / filename
        
        # Write Header
        with open(self.filepath, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["Timestamp", "ControllerID", "RPM", "Current_A", "Voltage_V", "Throttle", "MotorTemp_C", "Errors"])

    def start(self):
        self.running = True
        self.thread = Thread(target=self._worker, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join()

    def log(self, state):
        self.queue.put(state)

    def _worker(self):
        while self.running or not self.queue.empty():
            try:
                state = self.queue.get(timeout=1)
                with open(self.filepath, 'a', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow([
                        datetime.datetime.fromtimestamp(state.last_update).isoformat(),
                        state.controller_id,
                        state.rpm,
                        state.current,
                        state.voltage,
                        state.throttle,
                        state.motor_temp,
                        "|".join(state.errors)
                    ])
            except Empty:
                continue
            except Exception as e:
                logging.error(f"Logging write failed: {e}")