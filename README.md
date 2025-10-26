# 🎬 Sistema de Recomendação de Filmes (MovieLens + Neo4j)

### O sistema:
- Cria um grafo com usuários, filmes e gêneros.
- Calcula similaridade de Pearson entre filmes.
- Armazena as relações (:Movie)-[:SIMILAR_TO]->(:Movie) no Neo4j.
- Faz recomendações personalizadas com KNN.
- Avalia o modelo com Precisão e Recall.

# Modelagem 

## O que são os nós e arestas do grafo? 
### Nós
- **User**: representa uma pessoa que avalia filmes.
- **Movie**: representa um filme no dataset.
- **Genrer**: representa um gênero de filme.

### Arestas
- **(:User)-[:RATED]->(:Movie)**: Cada usuário pode avaliar vários filmes.
- **(:Movie)-[:HAS_GENRE]->(:Genre)**: Relaciona cada filme com um ou mais gêneros.
- **(:Movie)-[:SIMILAR_TO]->(:Movie)**: Relação de similaridade entre dois filmes baseada na correlação de Pearson.

## Quais atributos estarão em cada tipo de nó e em cada aresta? 
### Nós (Atributos)
- **User**: { userId }.
- **Movie**: { movieId, title + year, genres }.
- **Genrer**: { name }.

### Arestas (Atributos)
- **(:User)-[:RATED]->(:Movie)**: { rating, timestamp }.
- **(:Movie)-[:HAS_GENRE]->(:Genre)**: sem atributos.
- **(:Movie)-[:SIMILAR_TO]->(:Movie)**: { corr }

## Explicação conceitual
- Cada usuário (:User) pode ter avaliado vários filmes através da relação [:RATED], com atributos de nota e data.
- Cada filme (:Movie) pode estar associado a um ou mais gêneros via [:HAS_GENRE].
- A partir das notas dadas pelos usuários, calculamos a correlação de Pearson entre filmes, criando relações [:SIMILAR_TO] com um peso corr que indica o grau de similaridade entre eles.

## Exemplo de consultas úteis: 
### Filmes de comédia avaliados com nota ≥ 4 por um usuário específico.
```sql
  MATCH (u:User {userId: 1})-[r:RATED]->(m:Movie)-[:HAS_GENRE]->(g:Genre {name: "Comedy"})
  WHERE r.rating >= 4
  RETURN count(m) AS qtd_comedias_assistidas, collect(m.title) AS filmes;
```
### Top 5 filmes mais similares a “Toy Story (1995)”.
```sql
  MATCH (m1:Movie {title: "Toy Story (1995)"})-[s:SIMILAR_TO]->(m2:Movie)
  RETURN m2.title AS similar_movie, s.corr AS correlacao
  ORDER BY s.corr DESC
  LIMIT 5;
```
### Recomendações simples para um usuário (filmes similares aos que ele mais gostou).
```sql
  MATCH (u:User {userId: 1})-[r:RATED]->(m:Movie)-[s:SIMILAR_TO]->(rec:Movie)
  WHERE r.rating >= 4
    AND NOT (u)-[:RATED]->(rec)
  RETURN rec.title AS recomendacao, AVG(s.corr * r.rating) AS score
  ORDER BY score DESC
  LIMIT 10;
```
### Quantos gêneros diferentes o usuário já assistiu
```sql
  MATCH (u:User {userId: 1})-[:RATED]->(:Movie)-[:HAS_GENRE]->(g:Genre)
  RETURN count(DISTINCT g.name) AS qtd_generos, collect(DISTINCT g.name) AS generos;
```
### Relações diretas e métricas do grafo
```sql
  MATCH (u:User)-[:RATED]->(m:Movie)
  RETURN count(DISTINCT u) AS usuarios, count(DISTINCT m) AS filmes, count(*) AS total_avaliacoes;
```

## Estrutura geral (resumo visual)
```css
(User)
  │
  ├──[:RATED {rating, timestamp}]──▶ (Movie)
  │                                     │
  │                                     ├──[:HAS_GENRE]──▶ (Genre)
  │                                     │
  │                                     └──[:SIMILAR_TO {corr}]──▶ (Movie)
  │
  └──────────────────────────────────────────────────────────────▶ (Outros Movies)
```

# Instalação e Configuração
### 1. Clonar repositório
```bash
  git clone https://github.com/PhelipeScript/recomendador-filmes.git
  cd recomendador-filmes
```
### 2. Instalar dependências
```bash
  pip install -r requirements.txt
```
### 3. Configurar Neo4j
  #### 3.1. Instale o Neo4j Desktop ou use um container Docker.
  #### 3.2. Crie um banco e configure o acesso:
  - **URI**: neo4j://127.0.0.1:7687
  - **USER**: neo4j
  - **PASSWORD**: 12345678
  #### 3.3. Verifique se o servidor está rodando.


### 4. Execute o script principal
```bash
  python main.py
```

### Dataset utilizado
- [MovieLens 32M](https://grouplens.org/datasets/movielens/)
- Limitado a 10k avaliações (Pode ser modificado no código).
