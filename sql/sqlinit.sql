-- 1. Ham müşteri verilerinin tutulacağı ana tablo (3NF uyumlu)
CREATE TABLE IF NOT EXISTS customers (
    customer_id BIGINT PRIMARY KEY,
    surname VARCHAR(100) NOT NULL,
    credit_score INT NOT NULL,
    geography VARCHAR(50) NOT NULL,
    gender VARCHAR(20) NOT NULL,
    age INT NOT NULL,
    tenure INT NOT NULL,
    balance NUMERIC(12, 2) NOT NULL,
    num_of_products INT NOT NULL,
    has_cr_card BOOLEAN NOT NULL,
    is_active_member BOOLEAN NOT NULL,
    estimated_salary NUMERIC(12, 2) NOT NULL,
    exited BOOLEAN, -- Gerçek kayıp durumu (Yeni eklenen müşteride başlangıçta NULL olabilir)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Eğitilen modellerin performans ve hız metriklerini tutan tablo
CREATE TABLE IF NOT EXISTS model_metrics (
    model_id SERIAL PRIMARY KEY,
    model_name VARCHAR(100) NOT NULL,
    accuracy NUMERIC(5, 4) NOT NULL,
    precision_score NUMERIC(5, 4) NOT NULL,
    recall_score NUMERIC(5, 4) NOT NULL,
    f1_score NUMERIC(5, 4) NOT NULL,
    query_duration_ms NUMERIC(10, 3) NOT NULL,
    trained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. Model çıktılarının veritabanına geri yazıldığı tahmin tablosu
CREATE TABLE IF NOT EXISTS predictions (
    prediction_id SERIAL PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    model_id INT NOT NULL REFERENCES model_metrics(model_id) ON DELETE CASCADE,
    predicted_churn BOOLEAN NOT NULL,
    churn_probability NUMERIC(5, 4) NOT NULL,
    predicted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Sorgu performansını optimize etmek için B-Tree indeksler
CREATE INDEX IF NOT EXISTS idx_customers_geography ON customers(geography);
CREATE INDEX IF NOT EXISTS idx_customers_exited ON customers(exited);
CREATE INDEX IF NOT EXISTS idx_predictions_customer_id ON predictions(customer_id);