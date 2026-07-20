import cv2
import numpy as np

def bul():
    img_path = r"C:\riseofkingdom\vision\anlik_ekran.png"
    img = cv2.imread(img_path)
    if img is None:
        print("anlik_ekran.png bulunamadı.")
        return

    # HSV formatına çevirip mavi rengi tespit edelim (ARA butonu mavidir)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    
    # Açık mavi (buton rengi) için HSV aralığı
    lower_blue = np.array([90, 100, 150])
    upper_blue = np.array([120, 255, 255])
    
    mask = cv2.inRange(hsv, lower_blue, upper_blue)
    
    # Konturları bul
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    bulundu = False
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        # ARA butonu oldukça geniş (tahminen 150-300 piksel) ve yüksek (40-80 piksel) bir butondur
        if 150 < w < 400 and 40 < h < 150 and y > 400:
            print(f"Büyük Mavi Buton Tespit Edildi: X={x}, Y={y}, Genişlik={w}, Yükseklik={h}")
            print(f"MERKEZ NOKTASI => X: {x + w//2}, Y: {y + h//2}")
            bulundu = True
            
    if not bulundu:
        print("ARA butonu (Mavi alan) eşleşmedi. Kontur bulunamadı.")

if __name__ == "__main__":
    bul()
