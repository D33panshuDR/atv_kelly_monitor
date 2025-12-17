import struct
from dataclasses import dataclass, field
from typing import List, Dict, Optional

@dataclass
class KellyState:
    controller_id: int = 0
    # --- Message 1 Data ---
    rpm: int = 0
    current: float = 0.0
    voltage: float = 0.0
    errors: List[str] = field(default_factory=list)
    
    # --- Message 2 Data ---
    throttle: int = 0
    controller_temp: int = 0
    motor_temp: int = 0
    command_status: str = "Neutral"
    feedback_status: str = "Stationary"
    
    # New: Detailed Switch States
    switches: Dict[str, bool] = field(default_factory=lambda: {
        "Hall A": False, "Hall B": False, "Hall C": False,
        "Brake": False, "Reverse": False, "Forward": False,
        "Foot": False, "Boost": False
    })
    
    last_update: float = 0.0

class KellyDecoder:
    # PGNs masked (ignoring the last byte Source Address)
    PGN_STATUS_1 = 0x0CF11E00 
    PGN_STATUS_2 = 0x0CF11F00 

    ERROR_MAP = {
        0x0001: "Identification Error", 0x0002: "Over Voltage",
        0x0004: "Low Voltage",        0x0008: "Reserved",
        0x0010: "Stall",              0x0020: "Internal Volts Fault",
        0x0040: "Controller OverTemp",0x0080: "Throttle Error on Start",
        0x0100: "Reserved",           0x0200: "Internal Reset",
        0x0400: "Hall/Throttle Short",0x0800: "Angle Sensor Error",
        0x4000: "Motor OverTemp",     0x8000: "Hall Galvanometer Error"
    }

    @staticmethod
    def decode(can_id: int, data: bytes, timestamp: float, current_state: Optional[KellyState] = None) -> KellyState:
        source_address = can_id & 0xFF
        pgn_base = can_id & 0xFFFFFF00

        if current_state is None:
            current_state = KellyState(controller_id=source_address)
        
        current_state.last_update = timestamp

        # --- Message 1: RPM, Current, Voltage, Errors ---
        if pgn_base == KellyDecoder.PGN_STATUS_1 and len(data) >= 8:
            rpm, current_raw, volt_raw, error_flags = struct.unpack('<HHHH', data)
            current_state.rpm = rpm
            current_state.current = current_raw / 10.0
            current_state.voltage = volt_raw / 10.0
            
            current_state.errors = []
            for mask, msg in KellyDecoder.ERROR_MAP.items():
                if error_flags & mask:
                    current_state.errors.append(msg)

        # --- Message 2: Throttle, Temps, Switches ---
        elif pgn_base == KellyDecoder.PGN_STATUS_2 and len(data) >= 6:
            current_state.throttle = data[0]
            current_state.controller_temp = data[1] - 40
            current_state.motor_temp = data[2] - 30
            
            # Byte 5: Status (Command & Feedback)
            current_state.command_status = ["Neutral", "Forward", "Reverse", "Res"][data[4] & 0x07]
            current_state.feedback_status = ["Stationary", "Forward", "Reverse", "Res"][(data[4] >> 4) & 0x07]

            # Byte 6: Switches (Bit Mapped) 
            # BIT0: Hall A, BIT1: Hall B, BIT2: Brake, BIT3: Hall C
            # BIT4: Backward, BIT5: Forward, BIT6: Foot, BIT7: Boost
            sw = data[5]
            current_state.switches = {
                "Hall A":  bool(sw & 0x01),
                "Hall B":  bool(sw & 0x02),
                "Brake":   bool(sw & 0x04),
                "Hall C":  bool(sw & 0x08),
                "Reverse": bool(sw & 0x10),
                "Forward": bool(sw & 0x20),
                "Foot":    bool(sw & 0x40),
                "Boost":   bool(sw & 0x80),
            }

        return current_state