CREATE TABLE IF NOT EXISTS customers (
    customer_id BIGSERIAL PRIMARY KEY,
    surname VARCHAR(100) NOT NULL,
    credit_score INT CHECK (credit_score BETWEEN 300 AND 850),
    geography VARCHAR(50),
    gender VARCHAR(20),
    age INT CHECK (age BETWEEN 18 AND 120),
    tenure INT CHECK (tenure >= 0),
    balance NUMERIC(12,2) CHECK (balance >= 0),
    num_of_products INT CHECK (num_of_products >= 1),
    has_cr_card BOOLEAN,
    is_active_member BOOLEAN,
    estimated_salary NUMERIC(12,2) CHECK (estimated_salary >= 0),
    exited BOOLEAN,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS model_metrics (
    model_id SERIAL PRIMARY KEY,
    model_name VARCHAR(100) NOT NULL,
    accuracy NUMERIC(5,4),
    precision_score NUMERIC(5,4),
    recall_score NUMERIC(5,4),
    f1_score NUMERIC(5,4),
    query_duration_ms NUMERIC(10,3),
    trained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id SERIAL PRIMARY KEY,
    customer_id BIGINT REFERENCES customers(customer_id) ON DELETE CASCADE,
    model_id INT REFERENCES model_metrics(model_id) ON DELETE CASCADE,
    predicted_churn BOOLEAN NOT NULL,
    churn_probability NUMERIC(5,4) NOT NULL,
    predicted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_customers_geography ON customers(geography);
CREATE INDEX IF NOT EXISTS idx_customers_exited ON customers(exited);
CREATE INDEX IF NOT EXISTS idx_predictions_customer_id ON predictions(customer_id);