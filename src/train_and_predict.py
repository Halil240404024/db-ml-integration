import time
import os
import joblib
import pandas as pd
from sqlalchemy import create_engine, text
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, classification_report

DB_URL = os.getenv("DB_URL", "postgresql+psycopg2://ml_user:ml_password123@localhost:5432/bank_churn_db")
MODEL_PATH = "src/best_churn_model.joblib"

def run_ml_pipeline():
    engine = create_engine(DB_URL)

    # ---------------------------------------------------------
    # 1. VERİYİ DOĞRUDAN POSTGRESQL'DEN SQL SORGUSUYLA ÇEKME
    # ---------------------------------------------------------
    print("1. PostgreSQL veritabanından veriler SQL sorgusu ile çekiliyor...")
    query = """
        SELECT 
            customer_id, credit_score, geography, gender, age, tenure,
            balance, num_of_products, has_cr_card, is_active_member,
            estimated_salary, exited
        FROM customers
        WHERE exited IS NOT NULL;
    """
    
    start_query = time.perf_counter()
    df = pd.read_sql(query, engine)
    query_duration_ms = round((time.perf_counter() - start_query) * 1000, 3)
    
    print(f"   -> {len(df)} kayıt {query_duration_ms} ms içinde veritabanından çekildi.\n")

    # ---------------------------------------------------------
    # 2. VERİ ÖN İŞLEME (PREPROCESSING) VE EĞİTİM/TEST AYRIMI
    # ---------------------------------------------------------
    print("2. Veri ön işleme (One-Hot Encoding & StandardScaler) hazırlanıyor...")
    
    # Tahminleri veritabanına geri yazarken eşleştirmek için customer_id'yi saklıyoruz
    customer_ids = df["customer_id"]
    X = df.drop(columns=["customer_id", "exited"])
    y = df["exited"].astype(int)

    categorical_cols = ["geography", "gender"]
    numeric_cols = [
        "credit_score", "age", "tenure", "balance",
        "num_of_products", "has_cr_card", "is_active_member", "estimated_salary"
    ]

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), numeric_cols),
            ("cat", OneHotEncoder(drop="first", handle_unknown="ignore"), categorical_cols)
        ]
    )

    # Veriyi %80 Eğitim, %20 Test olarak böl (Sınıf dengesini korumak için stratify=y)
    X_train, X_test, y_train, y_test, id_train, id_test = train_test_split(
        X, y, customer_ids, test_size=0.20, random_state=42, stratify=y
    )
    print(f"   -> Eğitim seti: {len(X_train)} kayıt | Test seti: {len(X_test)} kayıt\n")

    # ---------------------------------------------------------
    # 3. MODELLERİN EĞİTİLMESİ VE PERFORMANS KARŞILAŞTIRMASI
    # ---------------------------------------------------------
    models = {
        "Logistic Regression": LogisticRegression(max_iter=1000, random_state=42),
        "Random Forest": RandomForestClassifier(n_estimators=150, max_depth=10, random_state=42)
    }

    results = []
    best_model_name = None
    best_f1 = -1.0
    best_pipeline = None

    print("3. Modeller eğitiliyor ve değerlendiriliyor...\n")
    for name, classifier in models.items():
        pipeline = Pipeline(steps=[
            ("preprocessor", preprocessor),
            ("classifier", classifier)
        ])
        
        pipeline.fit(X_train, y_train)
        y_pred = pipeline.predict(X_test)

        acc = round(float(accuracy_score(y_test, y_pred)), 4)
        prec = round(float(precision_score(y_test, y_pred)), 4)
        rec = round(float(recall_score(y_test, y_pred)), 4)
        f1 = round(float(f1_score(y_test, y_pred)), 4)

        results.append({
            "model_name": name,
            "accuracy": acc,
            "precision_score": prec,
            "recall_score": rec,
            "f1_score": f1,
            "query_duration_ms": query_duration_ms
        })

        print(f"--- {name} Sonuçları ---")
        print(f"Accuracy : {acc:.4f} | Precision: {prec:.4f} | Recall: {rec:.4f} | F1-Score: {f1:.4f}")
        print(classification_report(y_test, y_pred, target_names=["Kaldı (0)", "Terk Etti (1)"]))

        if f1 > best_f1:
            best_f1 = f1
            best_model_name = name
            best_pipeline = pipeline

    # ---------------------------------------------------------
    # 4. SONUÇLARIN POSTGRESQL'E GERİ YAZILMASI (ÇİFT YÖNLÜ AKIŞ)
    # ---------------------------------------------------------
    print(f"4. En yüksek F1-Score ({best_f1:.4f}) '{best_model_name}' modelinden elde edildi.")
    print("   Metrikler ve tahmin sonuçları PostgreSQL tablolarına geri yazılıyor...")

    with engine.begin() as conn:
        # Tekrar çalıştırıldığında temiz kayıt tutmak için önceki çalıştırma çıktılarını sıfırla
        conn.execute(text("TRUNCATE TABLE predictions, model_metrics RESTART IDENTITY CASCADE;"))

        best_model_id = None
        for res in results:
            insert_metric_sql = text("""
                INSERT INTO model_metrics (model_name, accuracy, precision_score, recall_score, f1_score, query_duration_ms)
                VALUES (:model_name, :accuracy, :precision_score, :recall_score, :f1_score, :query_duration_ms)
                RETURNING model_id;
            """)
            inserted_id = conn.execute(insert_metric_sql, res).scalar()
            if res["model_name"] == best_model_name:
                best_model_id = inserted_id

    # En iyi model ile test seti tahminlerini ve olasılıklarını üret
    test_preds = best_pipeline.predict(X_test)
    test_probs = best_pipeline.predict_proba(X_test)[:, 1]

    predictions_df = pd.DataFrame({
        "customer_id": id_test.values,
        "model_id": best_model_id,
        "predicted_churn": [bool(p) for p in test_preds],
        "churn_probability": [round(float(prob), 4) for prob in test_probs]
    })

    predictions_df.to_sql("predictions", engine, if_exists="append", index=False, method="multi", chunksize=500)

    # Canlı web arayüzünde (Adım 4) kullanmak için modeli ve model_id'yi kaydet
    joblib.dump({"pipeline": best_pipeline, "model_id": best_model_id, "model_name": best_model_name}, MODEL_PATH)

    print(f"   -> '{best_model_name}' (model_id={best_model_id}) için {len(predictions_df)} tahmin 'predictions' tablosuna yazıldı!")
    print("   -> Çift yönlü veritabanı-ML döngüsü başarıyla tamamlandı.")

if __name__ == "__main__":
    run_ml_pipeline()