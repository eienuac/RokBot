"""Test: Python subprocess üzerinden sendevent tıklama testi"""
import subprocess
import time

adb = r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe"
port = "5605"
dev = "/dev/input/event5"

# Ekranın ortasına tıklama (960, 540) -> abs: 32767, 32767
abs_x = 32767
abs_y = 32767
btn = 272

# Yeni protokol (Reset + Click)
full_cmd = (
    f"sendevent {dev} 3 0 0 ; "
    f"sendevent {dev} 3 1 0 ; "
    f"sendevent {dev} 0 0 0 ; "
    f"sendevent {dev} 3 0 {abs_x} ; "
    f"sendevent {dev} 3 1 {abs_y} ; "
    f"sendevent {dev} 1 {btn} 1 ; "
    f"sendevent {dev} 0 0 0 ; "
    f"usleep 80000 ; "
    f"sendevent {dev} 1 {btn} 0 ; "
    f"sendevent {dev} 0 0 0"
)

komut = f'"{adb}" -s 127.0.0.1:{port} shell "{full_cmd}"'

print(f"Komut uzunluğu: {len(komut)} karakter")
print(f"Komut:\n{komut}\n")

print("--- Tıklama 1 gönderiliyor... ---")
result1 = subprocess.run(komut, shell=True, capture_output=True, text=True)
print(f"Return code: {result1.returncode}")
print(f"Stdout: '{result1.stdout}'")
print(f"Stderr: '{result1.stderr}'")

time.sleep(1.5)

print("\n--- Tıklama 2 (aynı koordinat) gönderiliyor... ---")
result2 = subprocess.run(komut, shell=True, capture_output=True, text=True)
print(f"Return code: {result2.returncode}")
print(f"Stdout: '{result2.stdout}'")
print(f"Stderr: '{result2.stderr}'")

print("\nBitti! Ekranda iki tıklama olmalı.")
