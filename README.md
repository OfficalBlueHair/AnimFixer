# AnimFixer

Açık kaynak, ücretsiz animasyon dosyası onarma ve kurtarma aracı.

Türk animatörler ve Adobe lisansı olmayan herkes için. Kırık indirmeler, bozulmuş proje dosyaları ve farklı formatlardaki hataları düzeltmeye yardımcı olur.

## Özellikler

- **FLA / XFL (Adobe Animate)** — ZIP tabanlı bozuk projeyi onar, içeri XML'yi temizle.
- **AEP / AEPX (After Effects)** — null bayt ve encoding temizliği.
- **ZIP / RAR arşivi kurtarması** — yarım indirilen/bozuk ZIP'ten imza taramayla dosya çıkar (RAR için `unrar` gerekir).
- **Dosya başlığı (magic byte) düzeltici** — yanlış uzantılı dosyanın gerçek türünü bulur (.dat → .png vb.).
- **Metin tabanlı proje dosyası temizleyici** — null bayt, satır sonu, encoding düzeltmesi.
- **Yedek / otomatik kayıt bulucu** — `.bak`, `.auto`, `.tmp` gibi dosyaları bulur.
- **Çıkış raporu** — tüm işlemler günlüğe ve panele kaydedilir.

## Platformlar

**Linux, macOS, Windows.**  
Python kurulu olmayan bilgisayarlarda da çalışan tek dosyalık (`--onefile`) çalıştırılabilir üretilir.

> **Önemli:** PyInstaller cross-compile yapmaz. Windows `.exe`'i Windows'ta, macOS `.app`'i macOS'ta, Linux ikilisini Linux'ta derlemelisiniz. Aşağıdaki komutlar her platformda kendi içinde çalışır.

## Kurulum (geliştirici modu, Python gerekli)

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.main
```

## Tek dosyalık çalıştırıcı üretimi (son kullanıcı için)

### Linux
```bash
bash build/build.sh
```
Çıktı: `dist/AnimFixer`

### Windows
```bat
build\build.bat
```
Çıktı: `dist\AnimFixer.exe`

### macOS
```bash
bash build/build.sh
```
Çıktı: `dist/AnimFixer` (tek dosya). macOS'ta `.app` paketi istiyorsanız `--onefile` yerine `--windowed` ve `--osx-bundle-identifier` seçenekleriyle derleyebilirsiniz.

## Kullanım

1. Uygulamayı çalıştırın (Python gerekmez, `dist/` içindeki dosyaya çift tıklayın).
2. Soldan sekme seçin (FLA/XFL, AEP/AEPX, Arşiv, Başlık, Temizle, Yedek).
3. Dosya / klasör seçin.
4. **Onarla / Kurtar** düğmesine basın.
5. Sonucu kaydedin veya raporu kopyalayın.

Her işlemden önce otomatik yedek (`.bak_<zaman>`) oluşturulur ve `logs/animfixer.log` dosyasına yazılır.

## Proje yapısı

```
app/               # Kaynak kod (Python)
  main.py          # tkinter arayüz
  modules/         # Her bir sorun için ayrı onarma modülü
  utils/           # Dosya/ZIP yardımcıları
  config.py        # Sabitler ve yollar
  i18n.py          # Türkçe/İngilizce metinler
build/             # Derleme betikleri (Linux .sh, Windows .bat)
dist/              # Üretilen tek dosyalık çalıştırıcılar
```

## Lisans

MIT