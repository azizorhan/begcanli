"""kanallar.m3u içindeki yayın adreslerini iptv-org listesinden yeniler.

Yalnızca listede zaten olan kanalların adresi değişir; yeni kanal eklenmez.
Yeni adres, güvenilen yayıncı sunucularından birinde değilse alınmaz, yalnızca bildirilir.
"""
import json, re, sys, urllib.request
from urllib.parse import quote, urlparse

KAYNAK = 'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/tr.m3u'
DOSYA = 'kanallar.m3u'
GUVENILEN = set('''
4utv.live artidijitalmedya.com castpin.com cine1.com.tr
daioncdn.net duhnet.tv edessatv.com ekoturk.net
emsal.im ercdn.net fasttvcdn.com fatihdemirsoy.com
ilketv.com.tr itworkscdn.net mediatriple.net mncdn.com
netmedya.net powerapp.com.tr radyogunes.com radyotelekom.com.tr
rocketcdn.com rtmp.org sercemtv.com.tr streamlock.net
taksimbilisim.com tgrthaber.com tjk.org trt.com.tr
tv42.com.tr tvden.com.tr yayin.com.tr zaroktv.com.tr
'''.split())
EN_FAZLA = 3  # bir kanal için yeni adres + yedekler


def alan(url):
    p = (urlparse(url).hostname or '').lower().split('.')
    if len(p) > 1 and all(x.isdigit() for x in p):
        return ''  # çıplak IP adresi kabul edilmez
    n = 3 if len(p) > 2 and len(p[-1]) == 2 and p[-2] in ('com', 'org', 'net', 'gov', 'edu', 'tv') else 2
    return '.'.join(p[-n:])


def kimlik(satir):
    m = re.search(r'tvg-id="([^"]*)"', satir)
    return m[1].split('.')[0] if m else ''


def kaynak_oku(metin):
    """kimlik -> adresler. Özel başlık isteyen (#EXTVLCOPT) girişler atlanır."""
    r, k, ozel = {}, None, False
    for s in metin.splitlines():
        s = s.strip()
        if s.startswith('#EXTINF'):
            k, ozel = kimlik(s), False
        elif s.startswith('#'):
            ozel = ozel or k is not None
        elif s and k:
            if not ozel and re.match(r'https?://', s):
                r.setdefault(k, []).append(s)
            k = None
    return r


def liste_oku(metin):
    """Sıralı [EXTINF satırı, [adresler]]; art arda aynı kanal birleştirilir."""
    r, bas = [], None
    for s in metin.splitlines():
        s = s.strip()
        if s.startswith('#EXTINF'):
            bas = s
        elif s and not s.startswith('#') and bas:
            if r and r[-1][0] == bas:
                r[-1][1].append(s)
            else:
                r.append([bas, [s]])
            bas = None
    return r


def yenile(liste, kaynak):
    degisen, inceleme = [], []
    for k in liste:
        ad = k[0].split('",', 1)[-1]
        yeni = []
        for u in dict.fromkeys(kaynak.get(kimlik(k[0]), [])):
            if alan(u) in GUVENILEN:
                yeni.append(u)
            elif u not in k[1]:
                inceleme.append(f'{ad}: {urlparse(u).hostname}')
        if not yeni:
            continue
        ayni = lambda a, b: a.split('://', 1)[-1] == b.split('://', 1)[-1]
        yeni = [u for u in yeni if not (u.startswith('http:') and any(v != u and ayni(u, v) for v in yeni))]
        if all(u in k[1] for u in yeni):
            continue  # kaynakta yeni bir şey yok
        k[1] = (yeni + [u for u in k[1] if u not in yeni])[:max(EN_FAZLA, len(yeni))]
        degisen.append(ad)
    return degisen, inceleme


def yaz(liste):
    return '#EXTM3U\n' + ''.join(f'{b}\n{u}\n' for b, us in liste for u in us)


FUTBOL = ['TRT 1', 'TRT Spor (TR)', 'TRT Spor Yildiz (TR)', 'A Spor', 'ATV', 'TRT Avaz', 'TRT Kurdî']


# TV'nin kendi oynatıcısının açamadığı, HLS eklentisiyle açılan sunucular (Philips'te denendi).
HLS_SUNUCU = {'ercdn.net'}


def tv_eylem(url, yedek=False):
    """yedek=True, kanalın öbür oynatıcıyla açılan halidir."""
    if (alan(url) in HLS_SUNUCU) != yedek:
        return 'video:plugin:http://msx.benzac.de/plugins/hls.html?url=' + quote(url, safe='')
    return 'video:' + url


def tv_menu(liste):
    """Media Station X (Philips, Samsung, LG vb. TV) menüsü; tek dosyada bütün kategoriler."""
    grup, gorulen = {}, set()
    for bas, us in liste:
        ad = bas.split('",', 1)[-1]
        g = re.search(r'group-title="([^"]*)"', bas)[1]
        if (g, ad) not in gorulen:
            gorulen.add((g, ad))
            grup.setdefault(g, []).append((ad, us[0]))
    hepsi = {ad: u for l in grup.values() for ad, u in l}
    sira = [('Futbol', [(a, hepsi[a]) for a in FUTBOL if a in hepsi])] + list(grup.items())
    sayfalar = [(g, l, False) for g, l in sira if l]
    sayfalar.append(('Açılmayanlar için yedek', [x for l in grup.values() for x in l], True))
    return {'headline': 'Beg Canlı', 'menu': [{'label': g, 'data': {
        'type': 'list', 'headline': g,
        'template': {'type': 'button', 'layout': '0,0,3,1'},
        'items': [{'label': ad, 'playerLabel': ad, 'action': tv_eylem(u, yedek)} for ad, u in l],
    }} for g, l, yedek in sayfalar]}


if __name__ == '__main__':
    with urllib.request.urlopen(KAYNAK, timeout=60) as r:
        kaynak = kaynak_oku(r.read().decode('utf-8'))
    if len(kaynak) < 50:
        sys.exit('Kaynak liste eksik görünüyor, değişiklik yapılmadı.')
    with open(DOSYA, encoding='utf-8') as f:
        liste = liste_oku(f.read())
    if len(liste) < 50:
        sys.exit('kanallar.m3u eksik görünüyor, değişiklik yapılmadı.')
    degisen, inceleme = yenile(liste, kaynak)
    if degisen:
        with open(DOSYA, 'w', encoding='utf-8') as f:
            f.write(yaz(liste))
    with open('tv.json', 'w', encoding='utf-8') as f:
        json.dump(tv_menu(liste), f, ensure_ascii=False, indent=1)
    print('Yenilenen kanallar:', ', '.join(degisen) or 'yok')
    print('Elle bakılacak yeni sunucular:', '; '.join(inceleme) or 'yok')
