# Telegram Görüntülenme Botu

Bu proje, elinizdeki Telegram hesaplarını (`tdata`) **hiçbir gruptan çıkış yapmadan ve hesap ayarlarını değiştirmeden** sadece belirlediğiniz kanal/gruplardaki yeni mesajların görüntülenme (`views`) sayısını artırmak için kullanır.

## Nasıl Çalışır?
1. **Özel Kanal / Grup Yöntemi (Önerilen):**
   - Bir özel **Kanal** (veya grup) oluşturun ve hesaplarınızı bu kanala ekleyin. *(Not: Telegram'da mesaj görüntülenme sayacı `views` yalnızca **Kanallar** ve kanaldan iletilen mesajlar üzerinde görünür.)*
   - Bu özel kanala mesaj attığınızda bot tüm bağlı hesaplarla mesajı otomatik okur ve görüntülenme sayısını artırır.
   - Ardından o mesajı istediğiniz hedef gruba/kanala iletebilirsiniz (`Forward`).
2. **Doğrudan Kanal Yöntemi:**
   - Hesaplar zaten hedef kanalınızda bulunuyorsa `TARGET_CHATS` içine o kanalın ID'sini veya `@kullaniciadi` bilgisini yazmanız yeterlidir.

## Kurulum (Lokal - `tdata` Dönüştürme)
`50tr20kasim.zip` ve `sessions.json` güvenlik nedeniyle GitHub'a yüklenmez (`.gitignore` içindedir).

```bash
pip install -r requirements.txt
python convert_tdata.py
```
Bu komut `50tr20kasim.zip` içindeki `tdata` klasörlerini okuyup `sessions.json` dosyasını oluşturur.

## Render Üzerinde Otomatik Deploy
1. Bu repoyu Render'da **New -> Blueprint** (veya **Web Service**) olarak bağlayın (`render.yaml` hazırdır).
2. Render Environment Variables kısmına şu değişkenleri ekleyin:
   - `API_ID`: Telegram API ID (`my.telegram.org`)
   - `API_HASH`: Telegram API Hash (`my.telegram.org`)
   - `TARGET_CHATS`: İzlenecek kanal/grup ID'leri veya kullanıcı adları (virgülle ayrılmış, örn: `-1001234567890,@kanaladi`)
   - `SESSIONS_JSON`: `convert_tdata.py` ile ürettiğiniz `sessions.json` dosyasının içeriği
   - `MIN_DELAY` / `MAX_DELAY`: Hesaplar arası rastgele bekleme süresi (varsayılan `0.5` - `3.0` saniye)
