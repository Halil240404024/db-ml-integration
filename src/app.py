import os
import time
import joblib
import pandas as pd
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from flasgger import Swagger
from sqlalchemy import create_engine, text

from ingest_data import ingest_data
from train_and_predict import run_ml_pipeline

app = Flask(__name__, template_folder="../templates")
CORS(app)

swagger_config = {
    "headers": [],
    "specs": [
        {
            "endpoint": "apispec",
            "route": "/apispec.json",
            "rule_filter": lambda rule: True,
            "model_filter": lambda tag: True,
        }
    ],
    "static_url_path": "/flasgger_static",
    "swagger_ui": True,
    "specs_route": "/apidocs/",
}

swagger_template = {
    "info": {
        "title": "Banka Müşteri Kaybı (Churn) Tahmin API",
        "description": "PostgreSQL + Scikit-Learn + Flask End-to-End ML REST API",
        "version": "1.0.0",
    }
}

swagger = Swagger(app, config=swagger_config, template=swagger_template)

DB_URL = os.getenv("DB_URL", "postgresql+psycopg2://ml_user:ml_password123@localhost:5432/bank_churn_db")
MODEL_PATH = os.getenv("MODEL_PATH", "src/best_churn_model.joblib")
engine = create_engine(DB_URL)


def bootstrap_system():
    """Veritabanı tablolarını kontrol eder, veri yoksa yükler ve modeli eğitir."""
    for attempt in range(15):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            break
        except Exception:
            print(f"PostgreSQL bekleniyor... ({attempt + 1}/15)")
            time.sleep(2)

    try:
        with engine.begin() as conn:
            table_exists = conn.execute(text("SELECT to_regclass('public.customers')")).scalar()
            if not table_exists and os.path.exists("sql/sqlinit.sql"):
                print("Tablolar bulunamadı, sql/sqlinit.sql çalıştırılıyor...")
                with open("sql/sqlinit.sql", "r", encoding="utf-8") as f:
                    conn.execute(text(f.read()))

        with engine.connect() as conn:
            customer_count = conn.execute(text("SELECT COUNT(*) FROM customers")).scalar()
        if customer_count == 0:
            print("Veritabanı boş bulundu, ETL (ingest_data) çalıştırılıyor...")
            ingest_data()

        with engine.connect() as conn:
            metric_count = conn.execute(text("SELECT COUNT(*) FROM model_metrics")).scalar()
        if metric_count == 0 or not os.path.exists(MODEL_PATH):
            print("Model bulunamadı, eğitim pipeline'ı (train_and_predict) çalıştırılıyor...")
            run_ml_pipeline()
    except Exception as e:
        print(f"Başlangıç otomasyonu uyarısı: {e}")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def health_check():
    """
    Sistem ve Veritabanı Sağlık Kontrolü
    ---
    tags:
      - Sistem
    responses:
      200:
        description: Veritabanı ve model durumu
    """
    try:
        with engine.connect() as conn:
            total_customers = conn.execute(text("SELECT COUNT(*) FROM customers")).scalar()
            total_predictions = conn.execute(text("SELECT COUNT(*) FROM predictions")).scalar()
        model_ready = os.path.exists(MODEL_PATH)
        return jsonify({
            "status": "healthy",
            "database": "connected",
            "model_loaded": model_ready,
            "total_customers": total_customers,
            "total_predictions": total_predictions
        }), 200
    except Exception as e:
        return jsonify({"status": "unhealthy", "error": str(e)}), 500


@app.route("/api/metrics", methods=["GET"])
def get_metrics():
    """
    Eğitilen Makine Öğrenmesi Modellerinin Başarı Metriklerini Getirir
    ---
    tags:
      - Model ve Metrikler
    responses:
      200:
        description: PostgreSQL model_metrics tablosundaki sonuçlar
    """
    query = text("""
        SELECT model_id, model_name, accuracy, precision_score, recall_score, f1_score, query_duration_ms
        FROM model_metrics
        ORDER BY f1_score DESC;
    """)
    with engine.connect() as conn:
        rows = conn.execute(query).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


@app.route("/api/customers", methods=["GET"])
def get_customers():
    """
    Müşteri Kayıtlarını ve Tahmin Sonuçlarını Listeler
    ---
    tags:
      - Müşteri ve Tahminler
    parameters:
      - name: limit
        in: query
        type: integer
        required: false
        default: 15
        description: Döndürülecek maksimum kayıt sayısı
    responses:
      200:
        description: Müşteri ve churn tahmin listesi
    """
    limit = request.args.get("limit", default=15, type=int)
    query = text("""
        SELECT 
            c.customer_id, c.surname, c.geography, c.gender, c.age, c.credit_score,
            c.balance, c.num_of_products, c.is_active_member, c.estimated_salary,
            p.predicted_churn, p.churn_probability
        FROM customers c
        LEFT JOIN predictions p ON c.customer_id = p.customer_id
        ORDER BY c.customer_id DESC
        LIMIT :limit;
    """)
    with engine.connect() as conn:
        rows = conn.execute(query, {"limit": limit}).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


@app.route("/api/predict", methods=["POST"])
def predict_churn():
    """
    Yeni Müşteri İçin Canlı Kayıp (Churn) Tahmini Yapar ve PostgreSQL'e Kaydeder
    ---
    tags:
      - Müşteri ve Tahminler
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - credit_score
            - geography
            - gender
            - age
            - tenure
            - balance
            - num_of_products
            - has_cr_card
            - is_active_member
            - estimated_salary
          properties:
            surname:
              type: string
              example: "Yilmaz"
            credit_score:
              type: integer
              example: 619
            geography:
              type: string
              example: "France"
            gender:
              type: string
              example: "Female"
            age:
              type: integer
              example: 42
            tenure:
              type: integer
              example: 2
            balance:
              type: number
              example: 85000.50
            num_of_products:
              type: integer
              example: 1
            has_cr_card:
              type: integer
              example: 1
            is_active_member:
              type: integer
              example: 0
            estimated_salary:
              type: number
              example: 101348.88
    responses:
      201:
        description: Tahmin üretildi ve veritabanına kaydedildi
      400:
        description: Eksik veya hatalı veri girişi
    """
    if not os.path.exists(MODEL_PATH):
        return jsonify({"error": "Eğitilmiş model bulunamadı. Önce eğitim pipeline'ını çalıştırın."}), 500

    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Geçerli bir JSON gövdesi gönderilmelidir."}), 400

    required_fields = [
        "credit_score", "geography", "gender", "age", "tenure",
        "balance", "num_of_products", "has_cr_card", "is_active_member", "estimated_salary"
    ]
    missing = [f for f in required_fields if f not in data]
    if missing:
        return jsonify({"error": f"Eksik alanlar: {', '.join(missing)}"}), 400

    try:
        model_bundle = joblib.load(MODEL_PATH)
        pipeline = model_bundle["pipeline"]
        model_id = model_bundle["model_id"]
        model_name = model_bundle["model_name"]

        surname = str(data.get("surname") or "API_Customer").strip()

        input_df = pd.DataFrame([{
            "credit_score": int(data["credit_score"]),
            "geography": str(data["geography"]),
            "gender": str(data["gender"]),
            "age": int(data["age"]),
            "tenure": int(data["tenure"]),
            "balance": float(data["balance"]),
            "num_of_products": int(data["num_of_products"]),
            "has_cr_card": int(data["has_cr_card"]),
            "is_active_member": int(data["is_active_member"]),
            "estimated_salary": float(data["estimated_salary"])
        }])
        # Alan Bütünlüğü (Domain Integrity) Kontrolü
        row = input_df.iloc[0]
        if not (300 <= row["credit_score"] <= 850):
            return jsonify({"error": "Kredi skoru 300 ile 850 arasında olmalıdır."}), 400
        if not (18 <= row["age"] <= 120):
            return jsonify({"error": "Yaş 18 ile 120 arasında olmalıdır."}), 400
        if row["tenure"] < 0:
            return jsonify({"error": "Müşteri süresi negatif olamaz."}), 400
        if row["balance"] < 0:
            return jsonify({"error": "Hesap bakiyesi negatif olamaz."}), 400
        if row["num_of_products"] < 1:
            return jsonify({"error": "Ürün sayısı en az 1 olmalıdır."}), 400
        if row["estimated_salary"] < 0:
            return jsonify({"error": "Tahmini maaş negatif olamaz."}), 400
        
        pred = int(pipeline.predict(input_df)[0])
        prob = round(float(pipeline.predict_proba(input_df)[0][1]), 4)

        with engine.begin() as conn:
            next_id = conn.execute(text("SELECT COALESCE(MAX(customer_id), 15000000) + 1 FROM customers")).scalar()
            conn.execute(text("""
                INSERT INTO customers (
                    customer_id, surname, credit_score, geography, gender, age, tenure,
                    balance, num_of_products, has_cr_card, is_active_member, estimated_salary
                ) VALUES (
                    :customer_id, :surname, :credit_score, :geography, :gender, :age, :tenure,
                    :balance, :num_of_products, :has_cr_card, :is_active_member, :estimated_salary
                )
            """), {
                "customer_id": next_id,
                "surname": surname,
                "credit_score": int(data["credit_score"]),
                "geography": str(data["geography"]),
                "gender": str(data["gender"]),
                "age": int(data["age"]),
                "tenure": int(data["tenure"]),
                "balance": float(data["balance"]),
                "num_of_products": int(data["num_of_products"]),
                "has_cr_card": bool(int(data["has_cr_card"])),
                "is_active_member": bool(int(data["is_active_member"])),
                "estimated_salary": float(data["estimated_salary"])
            })

            conn.execute(text("""
                INSERT INTO predictions (customer_id, model_id, predicted_churn, churn_probability)
                VALUES (:customer_id, :model_id, :predicted_churn, :churn_probability)
            """), {
                "customer_id": next_id,
                "model_id": model_id,
                "predicted_churn": bool(pred),
                "churn_probability": prob
            })

        return jsonify({
            "customer_id": next_id,
            "surname": surname,
            "model_used": model_name,
            "predicted_churn": bool(pred),
            "churn_probability": prob,
            "risk_label": "Yüksek Kayıp Riski (Terk Edebilir)" if pred == 1 else "Düşük Risk (Müşteri Kalıcı)"
        }), 201
    except Exception as e:
        return jsonify({"error": f"Tahmin veya veritabanı kayıt hatası: {str(e)}"}), 500


if __name__ == "__main__":
    bootstrap_system()
    app.run(host="0.0.0.0", port=5000, debug=False)