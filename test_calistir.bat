@echo off
echo =======================================
echo SEHIR TESPITI VE BENZERLIK TESTI
echo =======================================
echo.
call venv\Scripts\activate.bat
python test_sehir_tespiti.py
echo.
echo Islem tamamlandi! "debug_ekran_goruntusu.png" dosyasini kontrol edebilirsiniz.
pause
