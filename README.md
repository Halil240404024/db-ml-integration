# db-ml-integration
Bidirectional data pipeline integrating a database system with a Machine Learning classification model.

flowchart TB
    subgraph ClientLayer["1. İstemci ve Dokümantasyon Katmanı"]
        UI["Web Arayüzü\n(templates/index.html - Fetch API)"]
        SW["Swagger UI\n(/apidocs - OpenAPI)"]
        PM["Postman / Harici İstemci\n(HTTP JSON Request)"]
    end

    subgraph DockerHost["Docker Compose Ortamı"]
        subgraph FlaskContainer["2. Uygulama Konteyneri (churn_flask_app - Python 3.12)"]
            API["Flask REST API\n(src/app.py)"]
            ETL["ETL Modülü\n(src/ingest_data.py)"]
            ML["ML Eğitim Pipeline\n(src/train_and_predict.py)"]
            MODEL[("Eğitilmiş Model\nbest_churn_model.joblib")]
        end

        subgraph DBContainer["3. Veritabanı Konteyneri (churn_postgres - PostgreSQL 16)"]
            INIT["Şema Kurulumu\n(sql/sqlinit.sql)"]
            T1[("customers\n(10.000+ Kayıt)")]
            T2[("model_metrics\n(Algoritma Skorları)")]
            T3[("predictions\n(Tahmin Logları)")]
            VOL[("Docker Volume\n(postgres_data)")]
        end
    end

    CSV[("Ham Veri Seti\nChurn_Modelling.csv")] --> ETL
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
