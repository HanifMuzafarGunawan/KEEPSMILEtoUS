# pico-vault -- boot.py
# Opsi A (default): drive USB Pico tetap TERLIHAT.
# Diperlukan karena vault.ps1, .enkripini, dan popup image dibaca dari drive Pico.
# Untuk menghindari prompt Windows "perlu diperbaiki/scan", selalu Safely Eject
# sebelum mencabut Pico (jangan cabut paksa saat drive sedang dipakai).
#
# GP15 tidak terhubung (pull-up internal) -> drive terlihat (default)
# GP15 dihubungkan ke GND                 -> drive disembunyikan
#   (catatan: mode ini membuat fungsi vault yang bergantung pada drive tidak bekerja)
#
# Lab use only, on your own computer.

import board
import digitalio
import storage

hide_pin = digitalio.DigitalInOut(board.GP15)
hide_pin.switch_to_input(pull=digitalio.Pull.UP)

if hide_pin.value:
    print("pico-vault: USB drive visible")
else:
    storage.disable_usb_drive()
    print("pico-vault: USB drive hidden (GP15 low)")
