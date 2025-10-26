import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from tqdm import tqdm
from neo4j import GraphDatabase
from sklearn.metrics import confusion_matrix, precision_recall_curve
from sklearn.model_selection import train_test_split

URI = "neo4j://127.0.0.1:7687"
USER = "neo4j"
PASSWORD = "12345678"
driver = GraphDatabase.driver(URI, auth=(USER, PASSWORD))

def clear_database(tx):
    tx.run("MATCH (n) DETACH DELETE n")

def create_constraints(tx):
    tx.run("CREATE CONSTRAINT IF NOT EXISTS FOR (u:User) REQUIRE u.userId IS UNIQUE")
    tx.run("CREATE CONSTRAINT IF NOT EXISTS FOR (m:Movie) REQUIRE m.movieId IS UNIQUE")
    tx.run("CREATE CONSTRAINT IF NOT EXISTS FOR (g:Genre) REQUIRE g.name IS UNIQUE")

def create_movie(tx, movieId, title, genres):
    tx.run("""
        MERGE (m:Movie {movieId: $movieId})
        SET m.title = $title, m.genres = $genres
    """, movieId=int(movieId), title=title, genres=genres)
    
def create_movie_genres(tx, movieId, genres):
    genre_list = [g for g in genres.split('|') if g != "(no genres listed)"]
    for genre in genre_list:
        tx.run("""
            MATCH (m:Movie {movieId: $movieId})
            MERGE (g:Genre {name: $genre})
            MERGE (m)-[:HAS_GENRE]->(g)
        """, movieId=int(movieId), genre=genre)
        
def create_user(tx, userId):
    tx.run("MERGE (u:User {userId: $userId})", userId=int(userId))
    
def create_rating(tx, userId, movieId, rating, timestamp):
    tx.run("""
        MERGE (u:User {userId: $userId})
        MERGE (m:Movie {movieId: $movieId})
        MERGE (u)-[r:RATED]->(m)
        SET r.rating = $rating, r.timestamp = $timestamp
    """, userId=int(userId), movieId=int(movieId), rating=float(rating), timestamp=int(timestamp))

def create_similarity(tx, m1, m2, corr):
    tx.run("""
        MATCH (a:Movie {movieId: $m1}), (b:Movie {movieId: $m2})
        MERGE (a)-[s:SIMILAR_TO]->(b)
        SET s.corr = $corr
    """, m1=int(m1), m2=int(m2), corr=float(corr))

def predict_rating_for_user(tx, user_id, movie_id=None, k=5, recommend_mode=False):
    rated = tx.run("""
        MATCH (u:User {userId: $user_id})-[r:RATED]->(m:Movie)
        RETURN m.movieId AS movieId, r.rating AS rating
    """, user_id=user_id).data()

    if not rated:
        return [] if recommend_mode else None

    rated_dict = {r["movieId"]: r["rating"] for r in rated}

    if recommend_mode:
        candidates = tx.run("""
            MATCH (m:Movie)
            WHERE NOT ((:User {userId: $user_id})-[:RATED]->(m))
            RETURN m.movieId AS movieId, m.title AS title
        """, user_id=user_id).data()

        predictions = []
        for cand in candidates:
            sim = tx.run("""
                MATCH (m1:Movie {movieId: $movie_i})-[s:SIMILAR_TO]-(m2:Movie)
                WHERE m2.movieId IN $rated_list
                RETURN m2.movieId AS movieId, s.corr AS corr
                ORDER BY ABS(s.corr) DESC
                LIMIT $k
            """, movie_i=cand["movieId"], rated_list=list(rated_dict.keys()), k=k).data()

            if not sim:
                continue

            num = sum(s["corr"] * rated_dict[s["movieId"]] for s in sim)
            den = sum(abs(s["corr"]) for s in sim)
            if den == 0:
                continue
            predictions.append({
                "movieId": cand["movieId"],
                "title": cand["title"],
                "predicted_rating": num / den
            })

        predictions.sort(key=lambda x: x["predicted_rating"], reverse=True)
        return predictions[:10]
    
    # Previsão de uma nota específica (modo avaliação)
    sim = tx.run("""
        MATCH (m1:Movie {movieId: $movie_id})-[s:SIMILAR_TO]-(m2:Movie)
        WHERE m2.movieId IN $rated_list
        RETURN m2.movieId AS movieId, s.corr AS corr
        ORDER BY ABS(s.corr) DESC
        LIMIT $k
    """, movie_id=movie_id, rated_list=list(rated_dict.keys()), k=k).data()

    if not sim:
        return None

    num = sum(s["corr"] * rated_dict[s["movieId"]] for s in sim)
    den = sum(abs(s["corr"]) for s in sim)
    return num / den if den != 0 else None

def evaluate_model(session, test_df, threshold=4.0, k=5):
    y_true, y_pred, y_score = [], [], []

    for _, row in tqdm(test_df.iterrows(), total=len(test_df)):
        user_id, movie_id, true_rating = int(row["userId"]), int(row["movieId"]), row["rating"]
        pred = session.execute_read(predict_rating_for_user, user_id, movie_id, k)
        if pred is None:
            continue
        y_true.append(true_rating >= threshold)
        y_pred.append(pred >= threshold)
        y_score.append(pred)

    if not y_true:
        print("⚠️ Nenhuma previsão foi possível.")
        return None, None

    cm = confusion_matrix(y_true, y_pred)
    tp, fp, fn, tn = cm[1, 1], cm[0, 1], cm[1, 0], cm[0, 0]
    precision = tp / (tp + fp + 1e-10)
    recall = tp / (tp + fn + 1e-10)

    print("\n📊 Matriz de Confusão:\n", cm)
    print(f"🎯 Precisão: {precision:.3f}")
    print(f"📈 Recall:   {recall:.3f}")

    precisions, recalls, _ = precision_recall_curve(y_true, y_score)

    plt.figure(figsize=(6, 5))
    plt.plot(recalls, precisions, marker='.')
    plt.title("Precision-Recall Curve")
    plt.xlabel("Recall")
    plt.ylabel("Precision")
    plt.grid(True)
    plt.show()
    

    return precision, recall


print("🧹 Limpando o banco de dados...")
with driver.session() as s:
    s.execute_write(clear_database)
    s.execute_write(create_constraints)

movies = pd.read_csv("movies.csv")
ratings = pd.read_csv("ratings.csv").head(10000)
print(f"🎬 Filmes: {len(movies)}, Avaliações: {len(ratings)}")

user_movie_matrix = ratings.pivot_table(index='userId', columns='movieId', values='rating')
movie_corr = user_movie_matrix.corr(method='pearson', min_periods=5)

movie_corr.index.name = 'movieId1'
movie_corr.columns.name = 'movieId2'
corr_pairs = movie_corr.stack().reset_index().rename(columns={0: "corr"})

corr_pairs = corr_pairs[corr_pairs["movieId1"] != corr_pairs["movieId2"]]
corr_pairs = corr_pairs.dropna()
corr_pairs = corr_pairs[corr_pairs["corr"].abs() > 0.3]
print(f"✅ {len(corr_pairs)} pares de filmes similares encontrados.")

with driver.session() as s:
    print("🎬 Inserindo filmes e gêneros...")
    subset_movies = movies[movies["movieId"].isin(ratings["movieId"].unique())]
    for _, r in tqdm(subset_movies.iterrows(), total=len(subset_movies)):
        s.execute_write(create_movie, r.movieId, r.title, r.genres)
        s.execute_write(create_movie_genres, r.movieId, r.genres)

    print("👤 Inserindo usuários e avaliações...")
    for _, r in tqdm(ratings.iterrows(), total=len(ratings)):
        s.execute_write(create_user, r.userId)
        s.execute_write(create_rating, r.userId, r.movieId, r.rating, r.timestamp)

    print("🔗 Criando relações SIMILAR_TO...")
    for _, r in tqdm(corr_pairs.iterrows(), total=len(corr_pairs)):
        s.execute_write(create_similarity, r["movieId1"], r["movieId2"], r["corr"])

with driver.session() as s:
    print("\n🎯 Recomendações para o usuário 1:")
    recs = s.execute_read(predict_rating_for_user, 1, recommend_mode=True)
    for r in recs:
        print(f"⭐ {r['title']} — nota prevista {r['predicted_rating']:.2f}")

    print("\n🧪 Avaliando o modelo...")
    train_df, test_df = train_test_split(ratings, test_size=0.2, random_state=8)
    precision, recall = evaluate_model(s, test_df)

driver.close()
