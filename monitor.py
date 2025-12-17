import time
import csv
import logging
import threading
from datetime import datetime
from queue import Queue, Empty
from pathlib import Path

# Rich Imports
from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.console import Console

# Local Modules
from interface.waveshare import WaveshareUSBCAN
from kelly.parser import KellyDecoder, KellyState

# --- Config ---
PORT = "/dev/ttyUSB0"
LOG_DIR = "logs"

class App:
    def __init__(self):
        self.queue = Queue()
        self.controllers = {} # Dict[int, KellyState]
        self.running = True
        self.decoder = KellyDecoder()
        
        # Setup Logging
        Path(LOG_DIR).mkdir(exist_ok=True)
        self.log_file = Path(LOG_DIR) / f"kelly_log_{datetime.now():%Y%m%d_%H%M%S}.csv"
        self._init_csv()

    def _init_csv(self):
        with open(self.log_file, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["Timestamp", "ID", "RPM", "Current", "Voltage", 
                             "Throttle", "CTemp", "MTemp", "Errors"])

    def worker(self):
        """Reading Thread"""
        can = WaveshareUSBCAN(PORT)
        try:
            can.connect()
            while self.running:
                msg = can.read()
                if msg:
                    self.queue.put(msg)
                else:
                    time.sleep(0.001)
        except Exception as e:
            logging.error(f"Driver Crash: {e}")
        finally:
            can.close()

    def update_state(self):
        """Process Queue"""
        while not self.queue.empty():
            msg = self.queue.get()
            sa = msg.can_id & 0xFF # Source Address
            
            # Update State
            state = self.controllers.get(sa, KellyState(controller_id=sa))
            state = self.decoder.decode(msg.can_id, msg.data, msg.timestamp, state)
            self.controllers[sa] = state
            
            # Log to File
            self.log_to_csv(state)

    def log_to_csv(self, s: KellyState):
        with open(self.log_file, 'a', newline='') as f:
            csv.writer(f).writerow([
                datetime.fromtimestamp(s.last_update).isoformat(),
                f"0x{s.controller_id:02X}", s.rpm, s.current, s.voltage,
                s.throttle, s.controller_temp, s.motor_temp, "|".join(s.errors)
            ])

    def get_ui(self):
        table = Table(title=f"Kelly Controllers (Port: {PORT})", expand=True)
        table.add_column("Param", style="cyan")
        
        ids = sorted(self.controllers.keys())
        for cid in ids:
            table.add_column(f"ID 0x{cid:02X}", justify="center")

        if not ids:
            return Panel("Waiting for CAN data...", title="Status")

        # --- Helper for Switch Formatting ---
        def fmt_switches(s):
            # Create a visual list of active switches
            active = []
            sw = s.switches
            
            # Logic: If True, show Bold Green text. If False, show Dim text.
            active.append(f"[bold green]FWD[/]" if sw["Forward"] else "[dim]fwd[/]")
            active.append(f"[bold green]REV[/]" if sw["Reverse"] else "[dim]rev[/]")
            active.append(f"[bold red]BRK[/]"   if sw["Brake"]   else "[dim]brk[/]")
            active.append(f"[bold yellow]FT[/]" if sw["Foot"]    else "[dim]ft[/]")
            active.append(f"[bold cyan]BST[/]"  if sw["Boost"]   else "[dim]bst[/]")
            
            # Halls are less critical for dashboard, grouped together
            halls = f"{'A' if sw['Hall A'] else '-'}{'B' if sw['Hall B'] else '-'}{'C' if sw['Hall C'] else '-'}"
            active.append(f"H:[{halls}]")
            
            return " ".join(active)

        rows = [
            ("Status",    lambda s: f"{s.feedback_status}"),
            ("RPM",       lambda s: f"{s.rpm}"),
            ("Current",   lambda s: f"{s.current:.1f} A"),
            ("Voltage",   lambda s: f"{s.voltage:.1f} V"),
            ("Throttle",  lambda s: f"{s.throttle}"),
            ("Temps",     lambda s: f"M:{s.motor_temp}°C  C:{s.controller_temp}°C"),
            # New Switch Row
            ("Switches",  fmt_switches),
            ("Errors",    lambda s: f"[bold red]{' '.join(s.errors)}[/]" if s.errors else "[green]OK[/]")
        ]

        for label, func in rows:
            row_data = [label]
            for cid in ids:
                s = self.controllers[cid]
                # Timeout check (gray out if > 1s old)
                if time.time() - s.last_update > 1.0:
                    row_data.append(f"[dim]{func(s)}[/]")
                else:
                    row_data.append(func(s))
            table.add_row(*row_data)

        return table

    def run(self):
        t = threading.Thread(target=self.worker, daemon=True)
        t.start()
        
        with Live(console=Console(), refresh_per_second=10, screen=True) as live:
            try:
                while True:
                    self.update_state()
                    live.update(self.get_ui())
                    time.sleep(0.1)
            except KeyboardInterrupt:
                self.running = False
                t.join()

if __name__ == "__main__":
    App().run()