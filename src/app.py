import joblib
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

# Sayfa yapılandırması
st.set_page_config(
    page_title="Banka Müşteri Kaybı (Churn) Karar Destek Sistemi",
    page_icon="🏦",
    layout="wide"
)

DB_URL = "postgresql+psycopg2://ml_user:ml_password123@localhost:5432/bank_churn_db"
MODEL_PATH = "src/best_churn_model.joblib"

@st.cache_resource
def get_engine():
    return create_engine(DB_URL)

@st.cache_resource
def load_model_bundle():
    return joblib.load(MODEL_PATH)

engine = get_engine()
model_bundle = load_model_bundle()
pipeline = model_bundle["pipeline"]
active_model_id = model_bundle["model_id"]
active_model_name = model_bundle["model_name"]

st.title("🏦 PostgreSQL & Makine Öğrenmesi Entegrasyonu: Müşteri Kaybı Tahmini")
st.markdown(
    f"**Aktif Model:** `{active_model_name}` (Model ID: `{active_model_id}`) | "
    "**Veritabanı:** `PostgreSQL 16 (Docker)` | **Veri Akışı:** Çift Yönlü (SQL ↔ ML Pipeline)"
)

st.divider()

# ---------------------------------------------------------
# 1. BÖLÜM: MODEL PERFORMANS METRİKLERİ (PostgreSQL'den Canlı)
# ---------------------------------------------------------
st.subheader("Model Performans Karşılaştırması ve Sorgu Hızı")

with engine.connect() as conn:
    metrics_df = pd.read_sql(text("SELECT * FROM model_metrics ORDER BY f1_score DESC;"), conn)

if not metrics_df.empty:
    best_row = metrics_df.iloc[0]
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Accuracy (Doğruluk)", f"%{best_row['accuracy'] * 100:.2f}")
    col2.metric("Precision (Kesinlik)", f"%{best_row['precision_score'] * 100:.2f}")
    col3.metric("Recall (Duyarlılık)", f"%{best_row['recall_score'] * 100:.2f}")
    col4.metric("F1-Score", f"{best_row['f1_score']:.4f}")
    col5.metric("SQL Okuma Süresi", f"{best_row['query_duration_ms']} ms")

    st.dataframe(metrics_df, use_container_width=True, hide_index=True)

st.divider()

# ---------------------------------------------------------
# 2. BÖLÜM: CANLI MÜŞTERİ EKLEME VE ANLIK TAHMİN (Uçtan Uca Test)
# ---------------------------------------------------------
st.subheader("Canlı Uçtan Uca Test: Yeni Müşteri Ekle ve Tahmin Et")
st.caption("Bu form gönderildiğinde kayıt önce PostgreSQL 'customers' tablosuna yazılır, ardından model tahmini üretilip 'predictions' tablosuna geri kaydedilir.")

with st.form("new_customer_form"):
    c1, c2, c3, c4 = st.columns(4)
    surname = c1.text_input("Soyad (Surname)", value="Yilmaz")
    geography = c2.selectbox("Ülke (Geography)", ["France", "Germany", "Spain"])
    gender = c3.selectbox("Cinsiyet (Gender)", ["Male", "Female"])
    age = c4.number_input("Yaş (Age)", min_value=18, max_value=100, value=45)

    c5, c6, c7, c8 = st.columns(4)
    credit_score = c5.number_input("Kredi Skoru", min_value=300, max_value=850, value=610)
    tenure = c6.number_input("Banka Kıdemi (Yıl)", min_value=0, max_value=10, value=3)
    balance = c7.number_input("Hesap Bakiyesi ($)", min_value=0.0, max_value=300000.0, value=125000.0, step=1000.0)
    estimated_salary = c8.number_input("Tahmini Maaş ($)", min_value=0.0, max_value=300000.0, value=85000.0, step=1000.0)

    c9, c10, c11 = st.columns(3)
    num_of_products = c9.selectbox("Ürün Sayısı", [1, 2, 3, 4], index=0)
    has_cr_card = c10.checkbox("Kredi Kartı Var mı?", value=True)
    is_active_member = c11.checkbox("Aktif Üye mi?", value=False)

    submitted = st.form_submit_button("Veritabanına Kaydet ve Churn Tahmini Üret", type="primary")

if submitted:
    with engine.begin() as conn:
        # Yeni benzersiz customer_id üret
        next_id = conn.execute(text("SELECT COALESCE(MAX(customer_id), 15600000) + 1 FROM customers;")).scalar()

        # 1. Adım: Yeni müşteriyi 'customers' tablosuna INSERT et
        insert_customer_sql = text("""
            INSERT INTO customers (
                customer_id, surname, credit_score, geography, gender, age, tenure,
                balance, num_of_products, has_cr_card, is_active_member, estimated_salary, exited
            ) VALUES (
                :customer_id, :surname, :credit_score, :geography, :gender, :age, :tenure,
                :balance, :num_of_products, :has_cr_card, :is_active_member, :estimated_salary, NULL
            );
        """)
        conn.execute(insert_customer_sql, {
            "customer_id": next_id,
            "surname": surname,
            "credit_score": int(credit_score),
            "geography": geography,
            "gender": gender,
            "age": int(age),
            "tenure": int(tenure),
            "balance": float(balance),
            "num_of_products": int(num_of_products),
            "has_cr_card": bool(has_cr_card),
            "is_active_member": bool(is_active_member),
            "estimated_salary": float(estimated_salary)
        })

        # 2. Adım: Model ile anlık tahmin üret
        input_df = pd.DataFrame([{
            "credit_score": int(credit_score),
            "geography": geography,
            "gender": gender,
            "age": int(age),
            "tenure": int(tenure),
            "balance": float(balance),
            "num_of_products": int(num_of_products),
            "has_cr_card": bool(has_cr_card),
            "is_active_member": bool(is_active_member),
            "estimated_salary": float(estimated_salary)
        }])

        pred_class = bool(pipeline.predict(input_df)[0])
        pred_prob = round(float(pipeline.predict_proba(input_df)[0][1]), 4)

        # 3. Adım: Tahmin sonucunu 'predictions' tablosuna geri yaz
        insert_pred_sql = text("""
            INSERT INTO predictions (customer_id, model_id, predicted_churn, churn_probability)
            VALUES (:customer_id, :model_id, :predicted_churn, :churn_probability);
        """)
        conn.execute(insert_pred_sql, {
            "customer_id": next_id,
            "model_id": active_model_id,
            "predicted_churn": pred_class,
            "churn_probability": pred_prob
        })

    if pred_class:
        st.error(f"🚨 Müşteri ID: **{next_id}** ({surname}) — **YÜKSEK KAYIP RİSKİ!** (Terk Etme Olasılığı: **%{pred_prob * 100:.2f}**)")
    else:
        st.success(f"✅ Müşteri ID: **{next_id}** ({surname}) — **DÜŞÜK KAYIP RİSKİ (Müşteri Kalıcı).** (Terk Etme Olasılığı: **%{pred_prob * 100:.2f}**)")

st.divider()

# ---------------------------------------------------------
# 3. BÖLÜM: VERİTABANINA KAYDEDİLEN TAHMİNLER (JOIN Sorgusu)
# ---------------------------------------------------------
st.subheader("Veritabanındaki Son Tahmin Kayıtları")

filter_col1, filter_col2 = st.columns(2)
selected_geo = filter_col1.selectbox("Ülkeye Göre Filtrele (B-Tree İndeksli Sütun)", ["Tümü", "France", "Germany", "Spain"])
only_high_risk = filter_col2.checkbox("Sadece Yüksek Riskli (Tahmin = True) Müşterileri Göster", value=False)

base_query = """
    SELECT 
        p.prediction_id,
        c.customer_id,
        c.surname,
        c.geography,
        c.age,
        c.balance,
        c.exited AS gercek_durum,
        p.predicted_churn AS model_tahmini,
        p.churn_probability AS kayip_olasiligi,
        p.predicted_at
    FROM predictions p
    JOIN customers c ON p.customer_id = c.customer_id
    WHERE 1=1
"""
params = {}
if selected_geo != "Tümü":
    base_query += " AND c.geography = :geo"
    params["geo"] = selected_geo
if only_high_risk:
    base_query += " AND p.predicted_churn = TRUE"

base_query += " ORDER BY p.prediction_id DESC LIMIT 25;"

with engine.connect() as conn:
    joined_df = pd.read_sql(text(base_query), conn, params=params)

st.dataframe(joined_df, use_container_width=True, hide_index=True)