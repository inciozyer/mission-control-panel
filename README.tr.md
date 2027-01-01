# Görev Kontrol Paneli (Mission Control Panel)

[English](README.md) | **Türkçe**

[![CI](https://github.com/inciozyer/mission-control-panel/actions/workflows/ci.yml/badge.svg)](https://github.com/inciozyer/mission-control-panel/actions/workflows/ci.yml)

Birlikleri, İHA'ları ve tespit edilen hedefleri gerçek zamanlı izlemek için harita tabanlı bir
komuta-kontrol (C2) paneli. FastAPI, PostgreSQL/PostGIS, WebSocket ve React ile geliştirildi.

> **Durum:** `v0.7.0`. [YOLO + Kalman drone izleyicisinden](https://github.com/inciozyer/drone-nesne-takibi)
> gelen canlı izler dahil, planlanan tüm fazlar tamamlandı. Bu sürümle izleme panosu, yenilenebilir
> oturumlar, güvenlik denetim kaydı ve üretim kurulumu eklendi. Ayrıntılar: [yol haritası](#yol-haritası).

![Canlı demo](docs/images/demo.gif)

## Öne çıkanlar
- İzler WebSocket (`/ws/live`) üzerinden canlı akar: bağlanınca anlık durum (snapshot), sonra her
  güncellemede bir paket
- Senaryo tabanlı simülatör: Ankara üzerinde devriye rotasındaki İHA'lar, kara birlikleri ve
  rastgele dolaşan hedefler
- Taraf rengine göre (dost / düşman / bilinmeyen) harita sembolleri, yön, iz kuyruğu ve akıcı hareket
- Üreticiler ve tüketiciler `MessageBus` arayüzüyle birbirinden ayrılır: bellek içi ya da
  Redis Pub/Sub ([ADR 0002](docs/adr/0002-message-bus-abstraction.md))
- İzler, konum geçmişi ve olaylar PostgreSQL/PostGIS'te saklanır, şema Alembic ile yönetilir
  ([ADR 0003](docs/adr/0003-postgis-persistence-and-event-rules.md))
- Kural tabanlı olay günlüğü: yeni / kaybolan / yeniden bulunan iz, İHA'nın hedef tespiti,
  histerezisli düşman yakınlık uyarısı
- Mekânsal API: bir noktaya belirli mesafedeki izler (`ST_DWithin`), iz başına konum geçmişi
- JWT ile giriş ve Argon2 ile saklanan şifreler; **operatör / komutan / yönetici** rolleri
  ([ADR 0004](docs/adr/0004-authentication-and-mission-workflow.md))
- Kendiliğinden yenilenen ve istenince anında sonlandırılabilen oturumlar: 10 dakikalık erişim
  anahtarı, `HttpOnly` çerezde her seferinde değişen yenileme anahtarı, kopya kullanım tespiti
  ([ADR 0009](docs/adr/0009-sessions-and-security-audit.md))
- Yöneticiler için güvenlik denetim kaydı: girişler, hatalı denemeler, rol ve hesap değişiklikleri
- Harita üzerinde görev planlama: rota noktaları ve görev bölgesi çizme, İHA ya da birlik atama
- Onay akışı: taslak -> onay bekliyor -> onaylandı -> aktif -> tamamlandı; ret gerekçesi, iptal
  ve dört göz ilkesi (kimse kendi görevini onaylayamaz)
- Kullanıcı ve rol yönetimi paneli; her görev değişikliği tüm kullanıcılara ve olay günlüğüne
  canlı yansır
- Yasak bölgeler (geofence): komutanlar haritaya çizer; bölgeye giren her iz uyarı üretir
  (düşman için kritik). Sınırda gidip gelen iz, günlüğü doldurmasın diye ardışık konum onayı ister
- Görev bölgesi takibi: aktif görevdeki araç kendi bölgesinden çıkınca uyarı verilir
- Geçmişi oynatma (replay): son 5 ile 60 dakikayı ya da bir görevin tamamını 1x / 4x / 16x
  hızla oynatma; olay günlüğü oynatılan zamanı takip eder
  ([ADR 0005](docs/adr/0005-area-rules-replay-and-live-fan-out.md))
- Playwright ile uçtan uca test (iki tarayıcı: planla, onaya gönder, canlı güncellemeyi gör) ve
  1.000 eşzamanlı WebSocket istemcisiyle yük testi ([sonuçlar](docs/load-test.md))
- Gerçek sensör girişi: [YOLO + Kalman tabanlı drone video izleyicim](https://github.com/inciozyer/drone-nesne-takibi) izlerini `/ws/ingest`
  adresine gönderir (API anahtarı, her paket onaylanır). Küçük bir Python SDK'sı görüntüdeki
  kutuları kameranın konumuna göre enlem/boylama çevirir; kameranın gördüğü alan haritada
  gösterilir ([ADR 0006](docs/adr/0006-external-tracker-ingest.md), [SDK](sdk/python/README.md))
- İzlenebilirlik: iletim gecikmesi, bağlantılar, mesaj hızı ve veritabanı yazmaları için Prometheus
  metrikleri ve hazır Grafana panosu ([ADR 0008](docs/adr/0008-metrics.md))

![Yasak bölge uyarısı](docs/images/geofence-alert.png)
![Geçmişi oynatma](docs/images/replay.png)
![Drone kamerasından gelen izler](docs/images/camera-tracks.png)
![Komutanın bir görevi incelemesi](docs/images/mission-approval.png)

## Mimari

```mermaid
flowchart LR
    SIM["Simülatör<br/>İHA, birlik, hedef"] --> BUS
    CAM["Drone kamera izleyicisi<br/>YOLO + Kalman + SDK"] -- "/ws/ingest" --> BUS
    BUS{{"MessageBus<br/>Redis Pub/Sub"}}
    BUS <--> RULES["Olay motoru ve<br/>bölge takibi"]
    BUS --> REC["Kayıt servisi"] --> DB[("PostgreSQL<br/>+ PostGIS")]
    BUS --> HUB["Canlı yayın (hub)"] -- "WebSocket /ws/live" --> UI["React + Leaflet"]
    UI -- "REST /api/v1" --> API["FastAPI<br/>giriş, görevler, replay"] --> DB
    API --> BUS
    API -. "/metrics" .-> PROM["Prometheus"] --> GRAF["Grafana"]
```

Üreticiler ve tüketiciler yalnızca veri yoluyla konuşur; bu yüzden gerçek izler de simülasyon
izleriyle aynı kurallardan, kayıttan ve replay'den geçer. Tasarım gerekçeleri
[ADR](docs/adr/) belgelerindedir.

## Hızlı başlangıç

Gereken: Docker Desktop (ya da Compose ile Docker Engine).

```bash
git clone https://github.com/inciozyer/mission-control-panel.git
cd mission-control-panel
cp .env.example .env
docker compose up --build
```

- Arayüz: http://localhost:5173 (demo kullanıcılar aşağıda)
- API belgeleri (Swagger): http://localhost:8000/docs
- Sağlık kontrolü: http://localhost:8000/api/v1/health
- Canlı akış: `ws://localhost:8000/ws/live`
- İzleyici girişi: `ws://localhost:8000/ws/ingest` (geliştirmede `X-API-Key: dev-ingest-key` başlığı)

### Kameradan iz gönderme

```bash
pip install -e sdk/python
python -m c2_client.demo            # sahte drone kamerası, YOLO gerekmez
```

Gerçek bir izleyici, onaylı izlerini birkaç satır kodla gönderir; bkz.
[SDK README](sdk/python/README.md). Kameradan gelen izler **CAM** etiketiyle, kameranın
gördüğü alan ise camgöbeği renkle çizilir.

### Demo kullanıcılar

Geliştirme ortamında ilk açılışta otomatik oluşturulur (`SEED_DEMO_USERS=true`):

| Kullanıcı   | Şifre          | Yetkileri                                              |
|-------------|----------------|--------------------------------------------------------|
| `operator`  | `operator123`  | Durumu izler, görev planlar ve onaya gönderir          |
| `commander` | `commander123` | Yukarıdakiler + onaylar / reddeder / başlatır / iptal eder |
| `admin`     | `admin123`     | Yukarıdakiler + kullanıcı ve rol yönetimi, denetim kaydı |

Deneyin: `operator` ile bir görev planlayın, gizli pencerede (aynı pencerenin sekmeleri tek oturumu paylaşır) `commander` ile girip onaylayın;
operatörün ekranı canlı güncellenir. Demo yasak bölgesi *R-1*, düşman hedef T-03'ün dolaştığı
alanın üzerindedir; ilk dakikalarda kritik uyarılar görünür. Üst bardaki **Replay** düğmesiyle
bunları yeniden izleyebilirsiniz.

## Yerel geliştirme (altyapı Docker'da, uygulamalar bilgisayarda)

```bash
# PostgreSQL/PostGIS ve Redis
docker compose up -d db redis

# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows (PowerShell); Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head             # veritabanı tablolarını oluştur / güncelle
uvicorn app.main:app --reload

# Frontend (ikinci terminal)
cd frontend
npm install
npm run dev
```

## İzleme ekranı (isteğe bağlı)

Backend açıkken (Docker'da ya da elle başlatılmış) Prometheus ve Grafana'yı başlatın:

```bash
docker compose --profile monitoring up -d prometheus grafana
```

http://localhost:3000 adresini açın; pano kendiliğinden gelir, giriş gerekmez. Yük altında görmek
için `backend` klasöründe `python scripts/load_test.py --clients 200` çalıştırın.

![Yük testi sırasında Grafana panosu](docs/images/monitoring.png)

- Ana ölçü **iletim gecikmesidir**: simülatörün güncellemeyi ürettiği an ile güncellemenin istemcinin
  WebSocket'ine yazıldığı an arasındaki süre. Dış izleyicilerden gelen izler, saatleri farklı
  olabileceği için hesaba katılmaz.
- İki araca da yalnızca kendi bilgisayarınızdan ulaşılır. Canlı kurulum bunları başlatmaz ve
  `/metrics` adresini sunmaz.
- Linux'ta elle başlatılan backend için `uvicorn app.main:app --host 0.0.0.0` gerekir; aksi halde
  Prometheus konteyneri backend'e ulaşamaz.
- Durdurmak için: `docker compose --profile monitoring stop prometheus grafana`.

## Oturumlar ve denetim kaydı

- Tarayıcı erişim anahtarını arka planda yeniler; canlı görüntü kopmaz. Süreler `.env.example`
  içinde: `ACCESS_TOKEN_MINUTES`, `SESSION_IDLE_MINUTES`, `SESSION_MAX_HOURS`.
- Bir kullanıcının rolü, erişimi ya da şifresi değişince açık canlı bağlantıları dahil her yerdeki
  oturumu kapanır.
- Yöneticiler girişleri, hatalı denemeleri ve hesap değişikliklerini **Audit** sekmesinde ya da
  `GET /api/v1/audit` adresinde görür. Kayıtlar `AUDIT_RETENTION_DAYS` (90) gün sonra silinir.

![Güvenlik denetim kaydı](docs/images/audit-log.png)

## Herkese açık demo kurulumu

`docker-compose.prod.yml`, derlenmiş arayüzü otomatik HTTPS ile Caddy arkasında çalıştırır. Demo
modunda kullanıcı yönetimi salt okunurdur, ziyaretçilerin planları saatte bir temizlenir ve istek
sayısı sınırlıdır. Adımlar: [docs/deployment.md](docs/deployment.md), gerekçeler:
[ADR 0007](docs/adr/0007-public-demo.md).

## Proje yapısı

```text
backend/     FastAPI servisi (REST + WebSocket) ve senaryo simülatörü
frontend/    React + Vite + Leaflet arayüzü
sdk/python/  c2-client: GeoProjector ve dış izleyiciler için gönderici
monitoring/  Prometheus ayarı ve Grafana panosu
docs/        ADR'ler, kurulum rehberi, yük testi, görseller
```

## Testler

```bash
cd backend && pytest          # Docker çalışmıyorsa veritabanı/Redis testleri atlanır
cd frontend && npm test       # birim testleri (Vitest)
cd sdk/python && pytest       # izleyici SDK'sı
```

Uçtan uca testler gerçek bir tarayıcıyla çalışan sisteme bağlanır (backend 8000 portunda ve
Docker servisleri açık olmalı):

```bash
cd frontend
npx playwright install chromium   # bir kez
npm run e2e
```

Yük testi (backend açıkken): `cd backend && python scripts/load_test.py --clients 500`.
Sonuçlar ve testin bulduğu hata: [docs/load-test.md](docs/load-test.md).

## Yol haritası

Proje küçük ve her biri çalışır durumda teslim edilen fazlarla geliştirildi. Her faz geçen
testlerle kapandı; sürümler `v0.5.0` (faz 0-4), `v0.6.0` (faz 5) ve `v0.7.0` (faz 6) olarak etiketlidir.

| Faz | Durum | Kazandırdıkları |
|-----|-------|-----------------|
| 0. İskelet | Tamamlandı | Monorepo yapısı, FastAPI + React/Vite uygulamaları, Docker Compose, CI (lint, test, build) |
| 1. Canlı harita | Tamamlandı | İz mesajı şeması v1, Ankara senaryolu simülatör, `/ws/live` akışı, taraf sembolleri, iz kuyruğu ve akıcı hareketli Leaflet haritası |
| 2. Kalıcılık ve olaylar | Tamamlandı | Alembic ile PostgreSQL/PostGIS, Redis Pub/Sub, kayıt servisi, kural tabanlı olay günlüğü (yeni / kayıp / tespit / yakınlık), mekânsal sorgular ve iz geçmişi |
| 3. MVP: kullanıcılar ve görevler | Tamamlandı | Argon2 ile JWT girişi, operatör / komutan / yönetici rolleri, haritada görev planlama, dört göz ilkeli onay akışı, yönetici paneli |
| 4. Geçmişi oynatma ve bölge uyarıları | Tamamlandı | Yasak bölgeler ve görev bölgesi uyarıları, kayıtlı durumun yeniden oynatılması, Playwright uçtan uca testleri, WebSocket yük testi (1.000 istemci) |
| 5. Gerçek izleyici entegrasyonu | Tamamlandı | YOLO + Kalman tabanlı drone izleyiciden gelen canlı izlerin sürümlü mesaj şemasıyla alınması; görüntüdeki tespitlerin harita koordinatına çevrilmesi |
| 6. İşletim ve güvenlik | Tamamlandı | Demo modlu üretim Docker kurulumu, Prometheus metrikleri ve Grafana panosu, anında sonlandırılabilen yenilenebilir oturumlar, güvenlik denetim kaydı |

Tasarım kararları [ADR](docs/adr/) olarak kayıt altındadır.

## Lisans
MIT
