# relay_control.py
# Clasa pentru a gestiona starea pinului releului.

from machine import Pin

class Relay:
    """Clasă pentru a gestiona un releu conectat la un pin GPIO."""
    def __init__(self, pin_number, initial_state=0):
        # Releul tipic folosește GND/LOW (0) pentru ON și VCC/HIGH (1) pentru OFF
        # Dar pentru simplitate, folosim logica 1=ON, 0=OFF, tipic pentru LED-uri.
        # Pinul GP15 este fizic PIN 20 pe Pico W
        self.pin = Pin(pin_number, Pin.OUT)
        self.state = initial_state
        self.pin.value(initial_state)
        print(f"[Releu] Inițializat pe GP{pin_number}. Stare inițială: {'ON' if self.state else 'OFF'}")

    def set_state(self, new_state):
        """Setează starea releului (1 pentru ON, 0 pentru OFF)."""
        if new_state in (0, 1) and new_state != self.state:
            self.state = new_state
            self.pin.value(self.state)
            print(f"[RELEU] Stare schimbată: {'ON' if self.state else 'OFF'} (Pin GP{self.pin.id()})")
            return True # Starea s-a schimbat
        return False # Nicio schimbare

    def get_state(self):
        """Returnează starea curentă (1 sau 0)."""
        return self.state

