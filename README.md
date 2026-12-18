# ROBO-PUSH

INF444 – Intelligence Artificielle. Planification de stockage en entrepôt sur grille 2D (problème de Sokoban).

**Ekip:** Ahmet Cemil YALÇINDAĞ, Ahmet Faruk YETKİN, Onur Deniz ÖZDEMİR, Onur KILIÇASLAN

Bir robot, 2D grid üzerindeki kutuları hedef hücrelere itiyor. Amaç: tüm kutuları hedeflere yerleştiren **en kısa hamle dizisini** bulmak. Karşılaştırılan yöntemler: BFS (baseline), A* (Manhattan ve eşleştirme heuristikleri), A* + deadlock pruning.

Yapılacaklar ve öncelikler: [TODO.md](TODO.md)

## Kurulum

Python 3.11+ gerekir (3.14 ile test edildi).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Çalıştırma

**En kolayı:** `run.bat` dosyasına çift tıklayın. Hangi klasörden açılırsa açılsın kendi klasörüne geçer ve venv'deki Python ile uygulamayı başlatır; argümanları da iletir (ör. `run.bat --stats`). Komut satırından:

```powershell
cd C:\Belgeler\Ders\Yapayzeka\robopush
.\.venv\Scripts\python.exe -m robopush
```

Not: `python -m robopush` komutu **repo klasöründen** çalıştırılmalı (üst klasörden çalıştırınca `No module named robopush.__main__` hatası verir). `run.bat` bu sorunu ortadan kaldırır.

```powershell
python -m robopush                      # ana ekran (Problems · Statistics · Algorithms)
python -m robopush --stats              # doğrudan istatistikler
python -m robopush --level 3            # doğrudan 3. örnek seviye
python -m robopush --code 48213-8-3     # doğrudan bir seed seviyesi (seed-N-kutu)
python -m robopush --random --size 10 --boxes 4    # rastgele seed, 10×10, 4 kutu
python -m robopush --scale 1.5          # arayüz ölçeği (varsayılan: Windows ekran ölçeği)
python -m robopush.experiment           # büyük deney -> results/experiment.csv (kaldığı yerden devam eder)
python -m robopush.plots                # bütün grafikler PNG (Fransızca) + tables.md -> results/figures/
python -m robopush.plots --lang both    # Fransızca ve İngilizce
python -m robopush.plots --report       # rapordaki 3 figür -> report/figures/ (sonra report/ içinde: latexmk)
python -m robopush.benchmark            # 5 solver, levels/ içindeki seviyeler -> results/benchmark.csv
python -m robopush.benchmark --random 30 --seed 0 --size 8 --boxes 2-5 --time-limit 10
                                        # her kutu sayısı için 30 seed seviyesi, özet tablo -> results/benchmark_random.csv
pytest                                  # testler
```

### Ana ekran (HOME)

Uygulama üç kartlı bir ana ekranla açılır. Her kartta pygame ile çizilmiş bir ikon, kısa açıklama ve kısayol tuşu var:

| Kart | Tuş | İçerik |
|---|---|---|
| **PROBLEMS** | `1` | örnek seviyeler + seed üreteci, oradan oyun ekranı |
| **STATISTICS** | `2` | deney sonuçları: 6 grafik, açılır paneller, tablo görünümü, PNG dışa aktarma |
| **ALGORITHMS** | `3` | her solver'ın fikri, frontier yapısı, optimalliği, karmaşıklığı ve ölçülen değerleri |

- `←`/`→` kart seçer, `ENTER` ya da tıklama açar, `Q` çıkar. Alt ortada veri setinin özeti yazar.
- Başlıkta konum izi var (`HOME › PROBLEMS › SAMPLE 5 / 5`); önceki parçalar tıklanabilir.

### İstatistikler (STATISTICS)

`results/experiment.csv` dosyasını okur. Dosya değişirse (deney hâlâ çalışıyorsa) ekrana her girişte yeniden yüklenir.
- **Solda – CHARTS:** Explored states, Run time, Memory, Solved in time, Pruning effect, Heuristic quality (b\*). `↑`/`↓` ya da `1`–`6`.
- **Ortada:** oda boyutu filtresi (6×6 / 8×8 / 10×10, `←`/`→`) ve seçili grafik. Fare grafiğin üstündeyken dikey kılavuz çizgi ve bütün solver'ların değerlerini gösteren bir ipucu kutusu çıkar.
- **Sağda – DATASET + FINDINGS:** koşu sayısı, süre sınırı, sınıra takılan koşular, optimallik kontrolü ("all agree": aynı seviyede bütün solver'lar aynı uzunluk) ve veriden hesaplanan bulgular.
- **`ENTER` / tıklama → açılır panel:** büyük grafik, `T` tablo görünümü, `E` PNG (İngilizce + Fransızca, `results/figures/`), `ESC` kapatır.
- Grafik kuralları: her solver'ın sabit bir rengi **ve** işaret şekli var (BFS mavi daire, Manhattan turuncu kare, Matching turkuaz üçgen, pruning sarı elmas). Çizgi uçlarında doğrudan etiket ve tek y ekseni kullanılıyor. Süre sınırına takılan koşular yüzünden medyan bir alt sınırsa işaret içi boş çizilir ve değer "≥" ile yazılır.

### Algoritmalar (ALGORITHMS)

Solda 5 solver ve 2 kavram (Heuristics, Deadlocks). Ortada seçilen öğe *Idea · Frontier · Optimal? · Time / memory* bölümleriyle anlatılır. Sağda AT A GLANCE (tam mı, optimal mi, frontier, heuristik) ve deneyden ölçülen değerler yer alır (8×8, 3 kutu, medyan). `ENTER` ("Try it") PROBLEMS menüsünü o solver seçili olarak açar. Sunumdaki soru-cevap için başvuru ekranı olarak düşünüldü.

### Problems (seviye seçimi)

Oyun ekranıyla aynı simetrik ızgaraya sahip:
- **Solda – SAMPLE LEVELS:**
  - `levels/` klasöründeki elle çizilmiş seviyeler
  - altında **SAVED SEEDS** başlığıyla `E` ile kaydedilmiş seed seviyeleri
- **Ortada – önizleme:** odaktaki seviye, oyundaki çizimin aynısıyla. Altında boyut, kutu sayısı, ölü hücre sayısı ve `h · Matching` yazar.
- **Sağda – SEED GENERATOR:**
  - Seed, Size (N×N) ve Crates alanları
  - rakam yazılır, ←/→ ile değer değişir, `R` rastgele seed verir
  - alana tam bir **seviye kodu** (`48213-8-3`) yazmak da mümkün

`TAB` panel değiştirir, `ENTER` seviyeyi açar. Oyundayken `M` (manuel modda `ESC` de) bu menüye döner. Menüde `SPACE` açık seviyeye geri döner, `ESC` ana ekrana çıkar. Liste öğeleri, alanlar ve ◀ ▶ okları fareyle tıklanabilir.

### Seed ile seviye üretimi

`robopush/generator.py` içinde: `generate(seed, size=8, boxes=3)` → N×N oda (dış duvarlar dahil). **Şimdilik üst sınır 10×10 ve 5 kutu**: N = 5…10, en fazla min(N−3, 5) kutu. Sınırlar `generator.py` içindeki `MAX_SIZE` ve `MAX_BOXES` sabitlerinde; menü, CLI ve benchmark bunları kullanıyor.

- **Seviye kodu:** `seed-N-k` (ör. `48213-8-3`). Bir seviyeyi tek başına tanımlar ve paylaşılabilir. Başlıkta görünür; menüde yazılabilir; `--code` ile açılır.
- **Tekrarlanabilirlik:** Aynı kod her makinede aynı seviyeyi verir. Bunun için yalnızca `random.Random(seed)` kullanılıyor ve seçimler her zaman sıralı listelerden yapılıyor.
- **Geri üretim:** Kutular önce hedeflere konur. Robot oyunu tersten oynar, yani yürür ve kutuları çeker. Her ters hamle geçerli bir ileri hamlenin tersi olduğu için **her seviye çözülebilir**, solver ile doğrulamaya gerek kalmaz.
- **Hiçbir kutu hedefte başlamaz:**
  - geri yürüyüş sonunda hedefte kutu kalan denemeler reddedilir
  - hiçbir deneme uygun değilse aynı seed akışından yeni bir oda ve hedef seti çekilir
  - kalan denemeler arasından `h_matching` değeri en yüksek olan seçilir
- **Arayüzde:**
  - `N` / `P` sonraki ve önceki seed'e geçer (aynı N ve kutu sayısı)
  - `G` yeni bir rastgele seed açar
  - `E` seviyeyi `levels/generated/seed_<seed>_<N>x<N>_<k>.txt` olarak kaydeder

### Arayüz

Arayüz İngilizce ve simetrik bir yerleşime sahip:
- üstte başlık, seviye adı ve mod rozeti
- ortada solda LEVEL kartı, ortada tahta, sağda SOLVER kartı
- altta solda hareket tuşları, ortada durum ve replay zaman çizelgesi, sağda kontroller

Tuşlar ekranda piksel tarzı klavye tuşları olarak çiziliyor: tuşun adı üstünde, işlevi altında yazıyor. Basılan tuş ekranda da basılı görünüyor. Tuşlara fareyle de tıklanabilir. O anda etkisiz olan tuşlar soluk çiziliyor.

**Net görüntü (HiDPI):** Windows'ta %125 veya %150 ekran ölçeğinde süreç DPI-aware yapılır ve arayüz ekranın gerçek çözünürlüğünde, sistem ölçeğiyle büyütülerek çizilir. Böylece Windows'un bulanık büyütmesi devre dışı kalır. Tahta simgeleri 4 kat büyük çizilip yumuşak küçültülür (kenar yumuşatma); şekil ve renkleri değişmedi.

| Tuş | MANUAL | LIVE (canlı arama) | REPLAY (çözüm oynatma) |
|---|---|---|---|
| Oklar / WASD | robotu hareket ettir | ↑ ↓ hız, → tek düğüm | ← → adım adım, ↑ ↓ hız |
| Z / Backspace | geri al | | |
| R | seviyeyi sıfırla | | manuel moda dön |
| Space | | duraklat / devam | oynat / duraklat |
| Home / End | | | ilk / son adım |
| Esc | menüye dön | aramayı iptal et | manuel moda dön |
| Enter | seçili solver ile anında çöz (arka planda; Esc iptal eder) | | |
| L | aramayı canlı izle | | |
| Tab | solver değiştir (BFS → A\* · Manhattan → A\* · Matching → A\* · Matching + pruning → A\* · Walk + pruning) | | |
| X | ölü hücre katmanı | | |
| H | ısı haritası: kapalı → robot → kutular | | |
| N / P | sonraki / önceki seviye ya da seed | | |
| G | yeni rastgele seed | | |
| C | **karşılaştırma paneli**: 5 solver bu seviyede | | aynı |
| E | seed seviyesini kaydet | | |
| M | PROBLEMS menüsü | | |
| Q | çıkış | | |

**Görselleştirmeler**
- **Ölü hücreler (X):** Kutu bu hücreye girerse hiçbir hedefe ulaşamaz. Hesaplanırken bir kutu, hedeflerden geriye doğru "çekilerek" taranır.
- **Deadlock uyarısı:** Manuel modda sol kartta bir **Deadlock** satırı var (`—`, `dead cell` ya da `2×2 block`). Kutu ölü hücreye itilirse ya da 2×2 blokta donarsa nedeniyle birlikte uyarı çıkar.
- **Adım bilgisi:**
  - REPLAY'de her adım için aksiyon (move ya da push), g (şimdiye kadarki maliyet), h (tahmin), f = g + h ve gerçek kalan maliyet h\* gösterilir. h ≤ h\* olduğu görülür, yani heuristik kabul edilebilir.
  - MANUAL'de iki heuristiğin o anki değeri görünür.
- **Isı haritası (H):** Genişletilen durumlarda robotun ya da kutuların her hücrede kaç kez bulunduğunu gösterir. Hücredeki sayılar mutlak değerdir, böylece BFS ile A\* karşılaştırılabilir.
  - Her solver'ın sonucu seviye başına ayrı saklanır. Heatmap açıkken `TAB` seçilen algoritmanın haritasını gösterir; o algoritma henüz çalışmadıysa arka planda çalıştırılır.
  - REPLAY'de heatmap adımı takip eder: aramanın o duruma ulaşana kadar genişlettiği durumları sayar (ör. "23,479 of 88,146"). Renk ölçeği tüm çalıştırmanınki olduğu için harita adım ilerledikçe dolar.
  - REPLAY'de `TAB`, aynı adımda diğer algoritmanın çözümüne ve heatmap'ine geçer.
- **Canlı arama (L):**
  - Arama saniyede 2 ile 20.000 düğüm arasında ayarlanabilen hızla ilerler.
  - Tahta o an genişletilen düğümü, sol kart onun g/h/f değerlerini, sağ kart sayaçları gösterir.
  - Pruning solver'ında o düğümde budanan itmeler tahtada **kırmızı üstü çizili hayalet kutu** olarak görünür. Sağ kartta toplam "Pruned" sayacı vardır.
  - Duraklatıp düğüm düğüm ilerlemek mümkün. Arama bitince sonuç otomatik oynatılır.
- **Karşılaştırma (C):** Açılır panel, bu seviyede henüz çalışmamış solver'ları arka planda sırayla çalıştırır (her biri en fazla 15 s; önceki koşular yeniden kullanılır). Yan yana üç küçük grafik gösterir: genişletilen durum, süre ve bellekteki durum, her biri log eksende nokta grafiği. Altında çözüm uzunluklarının aynı olduğu (optimallik) ve en az durum açan solver yazar. `↑`/`↓` ile seçilen solver'ın çözümü `ENTER` ile oynatılır.
- **SOLVER kartı:** her solver kendi renk ve şekliyle gösterilir. Bu seviyede çalışmış olanların sağında bir nokta var: yeşil (çözdü) ya da turuncu (sınır).

Tasarım spesifikasyonları: [docs/prompts/01-gui-redesign.md](docs/prompts/01-gui-redesign.md), [docs/prompts/02-pruning-menu-hidpi.md](docs/prompts/02-pruning-menu-hidpi.md), [docs/prompts/03-statistics-home.md](docs/prompts/03-statistics-home.md)

## Deney

`python -m robopush.experiment` ızgarası: oda N ∈ {6, 8, 10}, kutu 1 → `max_boxes(N)`, her hücrede 20 seed, 5 solver, koşu başına 10 s sınır, toplam 1.300 koşu (~27 dk). Sonradan eklenen bir solver için aynı komut sadece eksik koşuları çalıştırır ve o solver'ın bellek kalibrasyonunu ekler. Her koşu bir satır olarak hemen `results/experiment.csv` dosyasına yazılır; deney yarıda kesilirse aynı komut kaldığı yerden devam eder. Bu dosya ve `results/experiment_meta.json` (ızgara, makine, tracemalloc kalibrasyonu) git'te, böylece herkes aynı istatistikleri görür.

Ölçülenler (`metrics.py`): durum, çözüm uzunluğu, genişletilen ve saklanan durum (`stored` = uzay karmaşıklığı), `peak_frontier`, budanan itme, süre, düğüm başına süre, `h0`, etkin dallanma faktörü b\* (`N + 1 = 1 + b + … + b^d`). **Sansürlü veri:** süre sınırına takılan koşunun değerleri alt sınırdır. Böyle koşular medyanı etkileyebiliyorsa medyan "≥" ile yazılır ve grafikte içi boş işaretle gösterilir.

**Büyük deney** (13 Aralık, `results/experiment.csv`): 1,300 koşu, hücre başına 20 seed, koşu başına 10 s sınır; 95 koşu sınıra takıldı. 260 seviyenin 252'sini en az bir solver çözüyor; birden çok solver'ın çözdüğü 250 seviyenin hiçbirinde uzunluklar farklı değil (optimallik korunuyor). Walk solver'ı (`astar_walk`) aynı gün eklendi ve aynı makinede, aynı seed'lerle çalıştı.

Medyan genişletilen durum (parantezde 10 s içinde çözülen seviye oranı; `≥` = alt sınır, bazı koşular sınıra takıldı):

**8×8**

| Kutu | BFS | A\* · Manhattan | A\* · Matching | A\* · Matching + pruning | A\* · Walk + pruning | Pruning kazancı | Pruning / Walk medyan süre |
|---|---|---|---|---|---|---|---|
| 1 | 314 | 60 | 60 | 56 | 12 | 12 % | 0.6 / 1.3 ms |
| 2 | 4.3K | 1.0K | 767 | 550 | 126 | 33 % | 5.6 / 4.4 ms |
| 3 | 38K | 6.9K | 5.7K | 2.5K | 1.0K | 36 % | 28.2 / 34.3 ms |
| 4 | 110K | 15K | 9.8K | 5.2K | 2.8K | 48 % | 66.9 / 122 ms |
| 5 | 694K (60 %) | 123K (95 %) | 72K (95 %) | 21K | 12K | 63 % (n=19) | 291 / 297 ms |

**10×10**

| Kutu | BFS | A\* · Manhattan | A\* · Matching | A\* · Matching + pruning | A\* · Walk + pruning | Pruning kazancı | Pruning / Walk medyan süre |
|---|---|---|---|---|---|---|---|
| 1 | 732 | 88 | 88 | 81 | 16 | 4 % | 0.8 / 3.3 ms |
| 2 | 20K | 3.8K | 2.5K | 1.9K | 360 | 36 % | 19.9 / 14.3 ms |
| 3 | 407K | 48K | 29K | 16K | 4.7K | 34 % | 173 / 156 ms |
| 4 | ≥ 1.1M (25 %) | 258K (85 %) | 144K (95 %) | 82K (95 %) | 42K (95 %) | 37 % (n=19) | 990 / 1,124 ms |
| 5 | ≥ 1.0M (0 %) | ≥ 695K (25 %) | ≥ 559K (35 %) | 376K (60 %) | 187K (60 %) | 28 % (n=7) | 5,488 / 5,951 ms |

Gözlemler:
- **Optimallik:** birden çok solver'ın çözdüğü 250 seviyenin hepsinde çözüm uzunluğu aynı. Pruning ve Walk hiçbir çözümü kaybettirmedi.
- **Ölçeklenme:** genişletilen durum sayısı kutu sayısıyla üstel artıyor. 8×8'de BFS 1 kutuda 314, 5 kutuda 694K durum açıyor (≈ 2.200 kat).
- **Heuristikler:** Matching, Manhattan'a göre 8×8 / 5 kutuda %41, 10×10 / 4 kutuda %44 daha az durum açıyor. Etkin dallanma faktörü b\* 2 ve daha fazla kutuda her hücrede BFS > Manhattan > Matching > pruning > Walk sırasında (8×8 / 4 kutu: 1,544 → 1,445 → 1,403 → 1,366 → 1,309). Durum sayısı ≈ (b\*)^d olduğu için d = 24'te bu, BFS'e göre pruning'de ~19, Walk'ta ~53 kat daha az durum demek. 1 kutuda Manhattan = Matching, çünkü tek kutuda iki heuristik aynı değeri verir; Walk ise tek kutuda tam (h = h\*).
- **Walk:** Matching başlangıçta itme sayısını neredeyse tam buluyor ama gerçek maliyetin sadece %43'ünü görüyor; optimal planların %55'i yürüme. Walk bu yürümeyi ekliyor (başlangıçta %57) ve pruning'li Matching'e göre 8×8 / 5 kutuda %45, 10×10 / 5 kutuda %50 daha az durum açıyor. Durum başına hesabı (robotun yürüme mesafesi) daha pahalı olduğu için süre neredeyse aynı kalıyor; çözülen seviye oranı da aynı (10×10 / 5 kutuda %60).
- **Pruning:** kazanç kutu sayısıyla büyüyor (8×8'de 1 kutuda %12, 5 kutuda %63); daha çok kutu, daha çok çıkmaz durum demek.
- **Bellek:** BFS ve A\* gördükleri her durumu sakladığı için bellek zamanla aynı hızda büyüyor. BFS 10×10 / 5 kutuda 10 s içinde ≥ 1,4M durum tutuyor (≈ 430 MB, tracemalloc kalibrasyonuyla); pruning'li A\* 8×8 / 5 kutuda 27K durumla ≈ 7,6 MB, Walk 16K durumla ≈ 5,5 MB.
- **Sınırlar:** 10×10 / 5 kutuda 10 s sınırı BFS'i 20/20, Manhattan'ı 15/20, Matching'i 13/20, pruning'li A\*'ı ve Walk'u 8/20 seviyede durduruyor. Walk bile başlangıçta gerçek maliyetin %57'sini görüyor. Sıradaki adaylar: yürüme mesafesinin artımlı hesabı, daha çok deadlock deseni, Weighted A\* (TODO 1. bölüm).

## Proje yapısı

```
robopush/
├── robopush/
│   ├── level.py          # Level (statik: duvar, hedef) + State (robot, kutular) + XSB parser
│   ├── game.py           # kurallar: step(), successors(), is_solved(), replay(), to_lurd()
│   ├── generator.py      # seed'li N×N seviye üretimi (çözülebilir, kutu hedefte başlamaz), seviye kodu
│   ├── gui/
│   │   ├── app.py        # oyun ekranı: manuel, canlı arama, replay; sahne yönetimi, uygulama döngüsü
│   │   ├── home.py       # ana ekran: Problems / Statistics / Algorithms kartları
│   │   ├── menu.py       # Problems: örnek seviyeler, seed üreteci, önizleme
│   │   ├── stats.py      # istatistik ekranı + açılır grafik paneli
│   │   ├── charts.py     # pygame grafikleri: çizgi, çubuk, tablo, tooltip, PNG dışa aktarma
│   │   ├── algorithms.py # algoritma açıklamaları + ölçülen değerler
│   │   ├── compare.py    # oyunda C: 5 solver'ın karşılaştırma paneli
│   │   ├── painter.py    # çizim araçları: kartlar, piksel keycap'ler, tahta (supersampling)
│   │   └── theme.py      # renkler (solver renkleri dahil), ölçüler, yazı tipleri, HiDPI ölçeği S()
│   ├── metrics.py        # bir koşunun ölçümleri: stored, peak_frontier, b*, h0, tracemalloc
│   ├── experiment.py     # büyük deney: N × kutu × seed × solver ızgarası, devam edebilir CSV
│   ├── analysis.py       # CSV'den medyanlar (sansürlü veri), tablolar, bulgular (pygame'siz)
│   ├── plots.py          # bütün grafikleri PNG'ye aktarır (rapor için)
│   ├── benchmark.py      # karşılaştırma tablosu + CSV (dosya seviyeleri ya da seed'li örnek grupları)
│   └── solvers/
│       ├── base.py       # SearchResult, Progress, Heat, run(): adım adım çalışan arama altyapısı
│       ├── bfs.py        # ✅ BFS baseline
│       ├── astar.py      # ✅ A* (heap, lazy deletion, h önbelleği, prune=True ile deadlock pruning)
│       ├── heuristics.py # ✅ Manhattan (en yakın hedef) + Matching (Macar algoritması) + Walk (itme + yürüme)
│       └── deadlock.py   # ✅ ölü hücreler (statik) + 2×2 donma (dinamik)
├── levels/               # seviyeler (.txt, XSB formatı)
├── tests/
├── report/               # rapor: rapport.tex (LaTeX, Fransızca), figures/; report/ içinde latexmk ile derlenir
├── run.bat               # çift tıklamayla başlatıcı
└── results/              # experiment.csv + experiment_meta.json git'te; diğer çıktılar (figures/, benchmark) girmez
```

## Modelleme

- **State** = (robot konumu, kutu konumları kümesi). Duvarlar ve hedefler `Level` içinde, aramada değişmez.
- **Aksiyonlar**: 4 yön. Her hamle (itme dahil) maliyet 1 → optimal çözüm = en az hamle.
- Kutu itilir, çekilmez; arkasında duvar ya da başka kutu varsa itilemez.
- Hedef testi: tüm kutular bir hedefin üzerinde (`boxes ⊆ goals`).

**Deadlock pruning** (`astar_pruning`): A\* · Matching, bir itmenin ardılını kuyruğa eklemeden önce iki kontrol yapar:
1. **Statik:** Kutu ölü hücreye gidiyorsa ardıl atılır.
2. **Dinamik (2×2 donma):** Kutu, yalnızca kutu ve duvardan oluşan bir 2×2 karenin parçası oluyorsa ve bu karede hedefte olmayan bir kutu varsa ardıl atılır.

Atılan durumlardan hedefe hiç ulaşılamaz, bu yüzden A\* optimal kalır (testlerde BFS ile karşılaştırılıyor). Budanan itme sayısı `SearchResult.pruned` içinde tutulur.

**Walk heuristiği** (`astar_walk`, aynı pruning ile): Manhattan ve Matching sadece itmeleri sayıyor; Matching itme sayısını neredeyse tam buluyor ama optimal planın yarıdan fazlası robotun yürümesi. Walk yürümeyi ekliyor ve kabul edilebilir kalıyor:

`h_walk = max(Matching + robot_walk, en kötü tek kutu maliyeti)`

1. **robot_walk:** sıradaki itmeden önce robotun **herhangi bir** kutunun yanına yürüme mesafesi (kutular engel). Bu hamleler yürüme olduğu için Matching'in saydığı itmelerle çakışmaz. Sadece hedefte olmayan kutulara ölçmek yanlış olurdu: sıradaki itme hedefteki bir kutuyu da oynatabilir (bir test bu hatayı yakaladı).
2. **Tek kutu tablosu:** seviye başına bir kez, her (kutu, robot) konumu için o kutuyu **tek başına** bir hedefe götürmenin tam maliyeti (yürüme + itme, duvarlar dahil), hedeflerden geriye BFS ile. Diğer kutular sadece engel olur, bu yüzden alt sınır. Hiçbir hedefe ulaşamayan kutu h = dead verir ve durum budanır.

Kabul edilebilir ve tutarlı heuristiklerin maksimumu da öyledir. Matching kısmı kutu dizilimine göre önbellekte, yürüme kısmı her durumda hesaplanıyor (robota bağlı).

Her arama bir **generator** olarak yazılı: `search(level, *, time_limit, max_states, heat, live)`.
- `live=True` olduğunda her genişletmede bir `Progress` döndürür (canlı görselleştirme bunu kullanır).
- `live=False` olduğunda hiç ara değer döndürmez; `solve(name, level)` sonucu doğrudan alır.

Yeni bir solver'ı `solvers/__init__.py` içindeki `SOLVERS` sözlüğüne eklemek yeterli; arayüz, canlı mod ve benchmark onu otomatik görür.

## Seviye formatı (XSB)

```
; Seviye adı (ilk ; satırı başlık olur)
#######
#@ $ .#
#######
```

`#` duvar · `@` robot · `$` kutu · `.` hedef · `*` hedefteki kutu · `+` hedefteki robot · boşluk zemin

`levels/` klasörüne yeni `.txt` eklemek yeterli; `tests/test_levels.py` her seviyenin BFS ile çözülebildiğini kontrol eder.
