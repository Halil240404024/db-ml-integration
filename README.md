# Banka Müşteri Kaybı (Churn) Tahmin Platformu (`db-ml-integration`)

PostgreSQL, Scikit-Learn, Flask REST API, Swagger UI ve Web arayüzünü tek bir Docker Compose mimarisinde birleştiren uçtan uca (End-to-End) veri bilimi projesi.

## Sistem Mimarisi (End-to-End Data Flow)

```mermaid
flowchart TB
    subgraph ClientLayer["1. İstemci ve Dokümantasyon Katmanı"]
        UI["Web Arayüzü<br/>(templates/index.html - Fetch API)"]
        SW["Swagger UI<br/>(/apidocs - OpenAPI)"]
        PM["Postman / Harici İstemci<br/>(HTTP JSON Request)"]
    end

    subgraph DockerHost["Docker Compose Ortamı"]
        subgraph FlaskContainer["2. Uygulama Konteyneri (churn_flask_app - Python 3.12)"]
            API["Flask REST API<br/>(src/app.py)"]
            ETL["ETL Modülü<br/>(src/ingest_data.py)"]
            ML["ML Eğitim Pipeline<br/>(src/train_and_predict.py)"]
            MODEL[("Eğitilmiş Model<br/>best_churn_model.joblib")]
        end

        subgraph DBContainer["3. Veritabanı Konteyneri (churn_postgres - PostgreSQL 16)"]
            INIT["Şema Kurulumu<br/>(sql/sqlinit.sql)"]
            T1[("customers<br/>(10.000+ Kayıt)")]
            T2[("model_metrics<br/>(Algoritma Skorları)")]
            T3[("predictions<br/>(Tahmin Logları)")]
            VOL[("Docker Volume<br/>(postgres_data)")]
        end
    end

    CSV[("Ham Veri Seti<br/>Churn_Modelling.csv")] --> ETL
    INIT --> T1 & T2 & T3
    ETL -- "SQLAlchemy Bulk Insert" --> T1
    T1 -- "Eğitim Verisi Okuma" --> ML
    ML -- "Metrik Kaydı" --> T2
    ML -- "En İyi Modeli Kaydet" --> MODEL

    UI & SW & PM -- "POST /api/predict (JSON)" --> API
    API -- "Tahmin Üret" --> MODEL
    API -- "Atomik Transaction (INSERT)" --> T1 & T3
    T2 & T3 -- "GET /api/metrics & /api/customers" --> API
    T1 & T2 & T3 --- VOL
```

## Kurulum ve Çalıştırma

```bash
git clone [https://github.com/Halil240404024/db-ml-integration.git](https://github.com/Halil240404024/db-ml-integration.git)
cd db-ml-integration
docker compose up --build -d
```

* **Web Arayüzü:** `http://localhost:5000`
* **Swagger UI API Dokümantasyonu:** `http://localhost:5000/apidocs`
* **Youtube Linki:Sistem Sağlık Kontrolü:** `http://localhost:5000/api/health`
* **Youtube Linki:** `https://youtu.be/OworKBNiSeo?si=D5EepGYvmeIlOWHN`
* **Medium Linki:** `https://medium.com/@halilcansakalli2/postgresql-ve-scikit-learn-ile-u%C3%A7tan-uca-m%C3%BC%C5%9Fteri-kayb%C4%B1-churn-tahmin-sistemi-012f95021490?sharedUserId=halilcansakalli2`
