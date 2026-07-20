import os
import cv2
import numpy as np
import pytesseract
import ctypes
import ctypes.wintypes

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.wintypes.DWORD),
        ("biWidth", ctypes.wintypes.LONG),
        ("biHeight", ctypes.wintypes.LONG),
        ("biPlanes", ctypes.wintypes.WORD),
        ("biBitCount", ctypes.wintypes.WORD),
        ("biCompression", ctypes.wintypes.DWORD),
        ("biSizeImage", ctypes.wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.wintypes.LONG),
        ("biYPelsPerMeter", ctypes.wintypes.LONG),
        ("biClrUsed", ctypes.wintypes.DWORD),
        ("biClrImportant", ctypes.wintypes.DWORD)
    ]

class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", ctypes.wintypes.DWORD * 3)
    ]

def get_render_hwnd():
    user32 = ctypes.windll.user32
    hwnds = []
    
    def callback(hwnd, param):
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if 'LDPlayerMainFrame' in cls.value:
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            hwnds.append((hwnd, title.value))
        return True
    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))(callback), 0)
    
    if not hwnds: 
        print("Sistemde 'LDPlayerMainFrame' sınıfında hiçbir pencere bulunamadı!")
        return None
        
    print(f"Bulunan ana pencereler: {[(h, t) for h, t in hwnds]}")
    
    for main_hwnd, title in hwnds:
        render_hwnds = []
        def child_callback(hwnd, param):
            cls = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls, 256)
            if 'RenderWindow' in cls.value:
                render_hwnds.append(hwnd)
            return True
        user32.EnumChildWindows(main_hwnd, ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))(child_callback), 0)
        
        if render_hwnds: 
            print(f"'{title}' penceresi içinde RenderWindow bulundu: {render_hwnds[0]}")
            return render_hwnds[0]
            
    print("Ana pencereler bulundu ama içlerinde 'RenderWindow' bulunamadı!")
    return None
    return None

def ekran_goruntusu_al():
    hwnd = get_render_hwnd()
    if not hwnd:
        print("LDPlayer Render penceresi bulunamadı!")
        return None

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    rect = ctypes.wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    width = rect.right - rect.left
    height = rect.bottom - rect.top

    if width <= 0 or height <= 0: 
        print(f"Hata: Genişlik veya yükseklik 0 veya negatif! W:{width} H:{height}")
        return None

    print(f"Pencere boyutları: W:{width} H:{height}")

    hdc_screen = user32.GetDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    hbitmap = gdi32.CreateCompatibleBitmap(hdc_screen, width, height)
    old_bitmap = gdi32.SelectObject(hdc_mem, hbitmap)
    
    result = user32.PrintWindow(hwnd, hdc_mem, 2)
    print(f"PrintWindow (flag 2) sonucu: {result}")
    
    if not result:
        print("PrintWindow flag 2 ile başarısız oldu, flag 0 deneniyor...")
        result = user32.PrintWindow(hwnd, hdc_mem, 0)
        print(f"PrintWindow (flag 0) sonucu: {result}")
        if not result:
            print("PrintWindow flag 0 ile başarısız oldu, flag 3 deneniyor...")
            result = user32.PrintWindow(hwnd, hdc_mem, 3)
            print(f"PrintWindow (flag 3) sonucu: {result}")
    
    bmp_header = BITMAPINFO()
    bmp_header.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmp_header.bmiHeader.biWidth = width
    bmp_header.bmiHeader.biHeight = -height
    bmp_header.bmiHeader.biPlanes = 1
    bmp_header.bmiHeader.biBitCount = 32
    bmp_header.bmiHeader.biCompression = 0

    buf = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(hdc_mem, hbitmap, 0, height, buf, ctypes.cast(ctypes.pointer(bmp_header), ctypes.POINTER(BITMAPINFO)), 0)
    
    gdi32.SelectObject(hdc_mem, old_bitmap)
    gdi32.DeleteObject(hbitmap)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_screen)
    
    if result:
        nparr = np.frombuffer(buf, dtype=np.uint8).reshape((height, width, 4))
        return cv2.cvtColor(nparr, cv2.COLOR_BGRA2BGR)
    
    print("PrintWindow tüm flaglarla başarısız oldu!")
    return None

def main():
    print("Test başlatılıyor...")
    
    tesseract_yolu = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(tesseract_yolu):
        pytesseract.pytesseract.tesseract_cmd = tesseract_yolu
    else:
        print("Tesseract bulunamadı! C:\\Program Files\\Tesseract-OCR\\tesseract.exe yüklü olmalı.")
        return

    print("LDPlayer penceresi aranıyor ve Windows PrintWindow API ile ekran görüntüsü alınıyor...")
    img = ekran_goruntusu_al()
    
    if img is None:
        print("Hata: Ekran görüntüsü alınamadı.")
        return

    kayit_yolu = "test_ocr_okunan.png"
    cv2.imwrite(kayit_yolu, img)
    print(f"Ekran görüntüsü '{kayit_yolu}' olarak kaydedildi.")
    
    # Görüntüyü OCR için hazırla
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    print("\n--- OCR SONUCU (Ham Görüntü + PSM 11) ---")
    custom_config = r'--oem 3 --psm 11'
    try:
        yazi_ham = pytesseract.image_to_string(gray, lang='tur', config=custom_config)
        print(yazi_ham.strip() if yazi_ham.strip() else "[Hiçbir yazı okunamadı]")
    except Exception as e:
        print(f"Hata oluştu: {e}")

    print("\n--- OCR SONUCU (Görüntü İşleme + PSM 11) ---")
    # Görüntü işleme adımları (oyun içi yazıları netleştirmek için)
    # 1. Büyütme (küçük yazıları okumak için)
    buyuk = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    # 2. Thresholding (arka planı yok edip yazıları siyah/beyaz yapmak için)
    # Bazen ters (THRESH_BINARY_INV) veya normal threshold gerekir. Oyun beyaz metin/siyah arkaplan kullanabiliyor.
    _, thresh = cv2.threshold(buyuk, 150, 255, cv2.THRESH_BINARY)
    
    cv2.imwrite("test_ocr_islenmis.png", thresh)
    
    try:
        yazi_islenmis = pytesseract.image_to_string(thresh, lang='tur', config=custom_config)
        print(yazi_islenmis.strip() if yazi_islenmis.strip() else "[Hiçbir yazı okunamadı]")
    except Exception as e:
        print(f"Hata oluştu: {e}")
    
    print("\n-------------------------")
    print("TEST TAMAMLANDI")

if __name__ == "__main__":
    main()
