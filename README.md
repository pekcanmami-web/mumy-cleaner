# Mumy Cleaner

![Mumy Cleaner ekran görüntüsü](docs/screenshot.png)
Windows için program kalıntısı temizleyici. Kaldırdığınız programların geride bıraktığı klasörleri (AppData, ProgramData, Program Files) ve kayıt defteri anahtarlarını bulur, **siz seçip onaylayınca** temizler. Python ve [customtkinter](https://github.com/TomSchimansky/CustomTkinter) ile yazıldı.

> **Önemli:** Bu araç dosya ve kayıt defteri siler. Silmeden önce listeyi mutlaka kontrol edin. Kullanımdan doğan her türlü sorumluluk size aittir (bkz. [Sorumluluk reddi](#sorumluluk-reddi)).

## İndir

[Releases sayfasından son sürümü](https://github.com/pekcanmami-web/mumy-cleaner/releases/latest) indirin: `MumyCleaner.exe`. Kurulum gerektirmez, çift tıklayınca açılır.

- Exe imzasızdır. Windows SmartScreen uyarı verirse **Ek bilgi → Yine de çalıştır** deyin.
- HKLM (tüm kullanıcılar) kayıt defteri işlemleri için exe'ye sağ tıklayıp **Yönetici olarak çalıştır** deyin.
- Kaynak koddan çalıştırmak isterseniz aşağıdaki [Kurulum](#kurulum) bölümüne bakın.

## Özellikler

- **Yüklü programlar:** Kayıt defterinden kurulu programların listesi (güncellemeler ve sistem bileşenleri gizlenir). Ad veya yayıncıya göre arama.
- **Kalıntıları tara:** Kaldırılmış programa ait klasör ve kayıt defteri anahtarlarını bulur. Program hâlâ kuruluysa taramayı yapmaz ve uyarır (kurulum klasörü ve anahtarları kalıntı değil, programın kendisidir).
- **Önbelleği boşalt:** Yalnızca programın önbellek klasörlerini (`Cache`, `GPUCache`, `Code Cache`, `Temp`...) temizler. Ayarlarınıza ve verilerinize dokunmaz.
- **Zorla kaldır:** Programın kendi kaldırıcısını çalıştırır, kurulum klasörünü siler, ardından kalan kalıntıları **listeler** (otomatik silmez).
- **Tüm sistemi tara:** Hiçbir kurulu programa ait görünmeyen klasör ve anahtarları arar. Tahmine dayanır, sonuçlar elle kontrol edilmelidir.
- **Dosya sil:** Elle eklediğiniz dosya/klasörleri siler. Yönetici olarak çalıştırılırsa kilitli dosyalar için zorla silme ve "yeniden başlatınca sil" desteği vardır.
- **Geri Dönüşüm Kutusu'nu boşalt** ve **geri yükleme noktası oluştur** düğmeleri.

## Güvenlik önlemleri

| Önlem | Ne yapar |
|---|---|
| Hiçbir öğe baştan seçili değil | Tarama sonucu listelenir, silinecekleri siz işaretlersiniz. |
| Geri Dönüşüm Kutusu | Klasörler varsayılan olarak kalıcı silinmez, kutuya gönderilir. "Kalıcı sil" kutucuğu bilerek işaretlenmelidir. |
| Kayıt defteri yedeği | Her anahtar silinmeden önce `.reg` dosyasına aktarılır. **Yedek alınamazsa anahtar silinmez.** Geri almak için `.reg` dosyasına çift tıklamanız yeterli. |
| İşlem günlüğü | Yapılan her işlem yedek klasöründeki `islem.log` dosyasına yazılır. |
| Korumalı yollar | Windows, Program Files kökü, kullanıcı klasörü, Masaüstü/Belgeler, `AppData\Local\Packages`, `Microsoft\Windows`, `Credentials` gibi yerler ve `SOFTWARE\Microsoft`, `Classes`, `Policies` gibi kayıt defteri anahtarları hiçbir koşulda silinmez. Sembolik bağlantılar ve junction'lar atlanır. |
| Kurulu program koruması | Program kayıt defterinde hâlâ kurulu görünüyorsa kalıntı taraması hiçbir şey listelemez. Liste eskimiş olsa bile kayıt defteri her taramada yeniden okunur. |
| Dar eşleşme | Genel kelimeler (`Code`, `Studio`, `Visual`...) tek başına eşleşme sayılmaz. Başka bir kurulu programın da kullandığı klasör (ör. Chrome kaldırılırken `Google`, Drive kuruluysa) atlanır. |
| Geri yükleme noktası | Kayıt defteri silmeden önce (yönetici olarak çalışıyorsanız) Windows geri yükleme noktası oluşturmayı önerir. |

Yedek ve günlük klasörü: `%LOCALAPPDATA%\MumyCleaner\yedekler\<tarih-saat>\` ("Yedek Klasörünü Aç" düğmesiyle açılır).

## Kurulum

Gereksinimler: Windows 10/11, Python 3.10 veya üzeri.

```bash
git clone https://github.com/pekcanmami-web/mumy-cleaner.git
cd mumy-cleaner
pip install -r requirements.txt
python main.py
```

Tek `.exe` oluşturmak isterseniz:

```bash
pip install pyinstaller
pyinstaller --noconsole --onefile --name MumyCleaner main.py
```

## Kullanım

1. Programı önce kaldırın (kendi kaldırıcısıyla ya da **Zorla Kaldır** ile). Kurulu programlar için kalıntı taraması yapılmaz.
2. **Yüklü Programlar** sekmesinde programı seçin (kaldırdıysanız listeyi yenilemeden seçip) ve **Kalıntıları Tara** ile bulunanları listeleyin. Klasör satırına çift tıklayınca Gezgin'de açılır, kayıt defteri satırına çift tıklayınca yolu panoya kopyalanır.
3. Silinmesini istediklerinizin **Seç** kutusunu işaretleyin ve **Seçilen Kalıntıları Sil**'e basın.
4. Bir şey yanlış giderse: dosyaları Geri Dönüşüm Kutusu'ndan geri yükleyin, kayıt defteri anahtarları için yedek klasöründeki `.reg` dosyasına çift tıklayın.

HKLM (tüm kullanıcılar) anahtarlarını silmek ve bazı programları kaldırmak için uygulamayı **yönetici olarak** çalıştırmanız gerekebilir. Gereken yerde uygulama sizi uyarır ve yeniden başlatmayı önerir.

## Nasıl çalışır?

- `scanner.py` yalnızca okur: kayıt defterindeki `Uninstall` anahtarlarından programları, `AppData`, `LocalAppData`, `ProgramData` ve `Program Files` altından klasörleri, `HKCU/HKLM\SOFTWARE` altından anahtarları listeler.
- `matching.py` program/yayıncı/klasör adlarını normalleştirip eşleştirir. Şüphe varsa öğeyi "kalıntı" saymaz.
- `safety.py` her silme işleminden önce yolu ve anahtarı korumalı listeyle kontrol eder.
- `cleaner.py` silmeyi yapar (Geri Dönüşüm Kutusu, `.reg` yedeği, günlük).
- `main.py` arayüzdür. Uzun işlemler arka planda çalışır, arayüz donmaz.

## Bilinen sınırlamalar

- Yalnızca Windows'ta çalışır.
- **Tüm sistem taraması bir tahmindir.** Portatif uygulamalar veya Microsoft Store dışı bileşenler "sahipsiz" görünebilir. Emin olmadığınız hiçbir öğeyi silmeyin.
- Çok büyük klasörler Geri Dönüşüm Kutusu'na sığmazsa Windows bunları doğrudan kalıcı silebilir.
- Bazı kaldırıcılar kendi penceresini açar ve kullanıcı onayı bekler. "Zorla Kaldır" bunu beklemeye çalışır (en fazla 15 dakika).
- Kayıt defterinde yalnızca `SOFTWARE` altındaki anahtarlar taranır (hizmetler, sürücüler, `Uninstall` girişleri vb. kapsam dışıdır).

## Testler

Testler Windows gerektirmez (sahte `winreg` kullanılır):

```bash
python -m unittest discover -s tests -v
```

## Katkıda bulunma

Hata bildirimleri ve pull request'ler memnuniyetle karşılanır. Silme davranışını değiştiren her katkıda `safety.py` kontrollerinin korunduğundan ve ilgili testin eklendiğinden emin olun.

## Sorumluluk reddi

Bu yazılım "olduğu gibi" sunulur, hiçbir garanti verilmez. Dosya ve kayıt defteri silme işlemleri sisteminizin veya programlarınızın bozulmasına yol açabilir. Önemli verilerinizi yedekleyin ve geri yükleme noktası oluşturun.

## Lisans

[MIT](LICENSE)
