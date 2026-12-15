"""Zero-cost dense embeddings via signed feature hashing.

Render free (512MB) cannot host torch/sentence-transformers and hosted
embedding APIs break zero-cost. Signed hashing of word + character n-grams
into a 384-d L2-normalised vector gives a real dense embedding space
(cosine similarity, pgvector-compatible dimension) in pure Python, ~KB RAM.
Interface mirrors a neural embedder: embed(text)->list[float]; swapping in
a hosted/neural model later changes this file only. Honest limit: lexical,
not paraphrase-semantic like a transformer — hybridised with TF-IDF.
"""
import hashlib, math, re
DIM=384
_tok=re.compile(r"[a-z0-9]+")
def _features(text):
    words=_tok.findall(text.lower())
    feats=list(words)
    feats+= [f"{a}_{b}" for a,b in zip(words,words[1:])]
    for w in words:
        padded=f"#{w}#"
        feats+=[padded[i:i+3] for i in range(len(padded)-2)]
    return feats
def embed(text:str)->list[float]:
    vec=[0.0]*DIM
    for f in _features(text):
        h=int(hashlib.md5(f.encode()).hexdigest()[:8],16)
        vec[h%DIM]+= 1.0 if (h>>31)&1 else -1.0
    norm=math.sqrt(sum(v*v for v in vec)) or 1.0
    return [round(v/norm,6) for v in vec]
def cosine(a,b):
    return sum(x*y for x,y in zip(a,b)) if a and b else 0.0
def similarity(text_a,text_b): return cosine(embed(text_a),embed(text_b))
