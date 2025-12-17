import serial
import time
import struct
import logging
from dataclasses import dataclass

logger = logging.getLogger("CAN_Driver")

@dataclass
class CANMessage:
    can_id: int
    data: bytes
    timestamp: float

class WaveshareUSBCAN:
    def __init__(self, port: str, baudrate: int = 250000):
        self.port = port
        self.baud_code = {250000: 0x05}.get(baudrate, 0x05) # Default 250k [cite: 2]
        self.ser = None
        self._buffer = bytearray()

    def connect(self):
        self.ser = serial.Serial(self.port, 2000000, timeout=0.1)
        # Configure for 250k [cite: 2]
        # Header AA 55, Type 0x12 (Var), Baud 0x05, Ext 0x02
        cmd = bytes([0xaa, 0x55, 0x12, self.baud_code, 0x02] + [0]*13)
        checksum = sum(cmd[2:]) & 0xff
        self.ser.write(cmd + bytes([checksum]))
        time.sleep(0.1)

    def close(self):
        if self.ser: self.ser.close()

    def read(self) -> CANMessage | None:
        if not self.ser: return None
        
        if self.ser.in_waiting:
            self._buffer.extend(self.ser.read(self.ser.in_waiting))

        while len(self._buffer) >= 4:
            # Check Header 0xAA
            if self._buffer[0] != 0xaa:
                self._buffer.pop(0)
                continue
                
            # Check Second Byte (0xC0 mask for standard/ext frames)
            # Your raw data shows 0xE8, which matches mask 0xC0 (1110 & 1100 = 1100)
            if (self._buffer[1] & 0xc0) != 0xc0:
                self._buffer.pop(0)
                continue

            payload_len = self._buffer[1] & 0x0f
            is_extended = (self._buffer[1] & 0x20) != 0
            
            # Calc frame size: Header(2) + ID(2/4) + Data(len) + End(1)
            overhead = 7 if is_extended else 5 
            total_len = payload_len + overhead

            if len(self._buffer) < total_len:
                return None # Wait for data

            packet = self._buffer[:total_len]
            self._buffer = self._buffer[total_len:]

            if packet[-1] != 0x55: continue # Bad footer

            # ID extraction (Little Endian in USB packet)
            if is_extended:
                can_id = struct.unpack('<I', packet[2:6])[0]
                data = packet[6:6+payload_len]
            else:
                can_id = struct.unpack('<H', packet[2:4])[0]
                data = packet[4:4+payload_len]

            return CANMessage(can_id, data, time.time())
        return None