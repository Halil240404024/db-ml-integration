import time
import pandas as pd
from sqlalchemy import create_engine, text

# PostgreSQL bağlantı adresi (TCP/IP üzerinden Docker konteynerine bağlanır)
DB_URL = "postgresql+psycopg2://ml_user:ml_password123@localhost:5432/bank_churn_db"
CSV_PATH = "data/Churn_Modelling.csv"

def ingest_data():
    start_time = time.time()
    engine = create_engine(DB_URL)

    # Video çekimi veya tekrar çalıştırma sırasında mükerrer kayıt hatasını önle
    with engine.connect() as conn:
        existing_count = conn.execute(text("SELECT COUNT(*) FROM customers;")).scalar()
        if existing_count > 0:
            print(f"Bilgi: Veritabanında zaten {existing_count} müşteri kaydı mevcut. Yükleme atlandı.")
            return

    print("1. Ham CSV dosyası okunuyor...")
    df = pd.read_csv(CSV_PATH)

    # Gereksiz satır numarası sütununu çıkar ve sütunları SQL şemasıyla eşle
    df = df.drop(columns=["RowNumber"], errors="ignore")
    df = df.rename(columns={
        "CustomerId": "customer_id",
        "Surname": "surname",
        "CreditScore": "credit_score",
        "Geography": "geography",
        "Gender": "gender",
        "Age": "age",
        "Tenure": "tenure",
        "Balance": "balance",
        "NumOfProducts": "num_of_products",
        "HasCrCard": "has_cr_card",
        "IsActiveMember": "is_active_member",
        "EstimatedSalary": "estimated_salary",
        "Exited": "exited"
    })

    # 0 ve 1 değerlerini PostgreSQL BOOLEAN veri tipine dönüştür
    for col in ["has_cr_card", "is_active_member", "exited"]:
        df[col] = df[col].astype(bool)

    print("2. Veriler PostgreSQL 'customers' tablosuna aktarılıyor...")
    df.to_sql("customers", engine, if_exists="append", index=False, method="multi", chunksize=1000)

    elapsed_ms = (time.time() - start_time) * 1000
    print(f"Başarılı! Toplam {len(df)} kayıt {elapsed_ms:.2f} ms içinde PostgreSQL'e aktarıldı.")

if __name__ == "__main__":
    ingest_data()