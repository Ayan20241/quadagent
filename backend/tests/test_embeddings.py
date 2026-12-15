from app.embeddings import embed, similarity, DIM
from app.models import Source
from app.semantic import rank_sources
def test_embed_dim_and_norm():
    v=embed("heat pumps in cold climates"); assert len(v)==DIM
    assert abs(sum(x*x for x in v)-1)<0.01
def test_similarity_ordering():
    assert similarity("heat pump efficiency winter","winter heat pump efficiency") > similarity("heat pump efficiency winter","stock market shares rally")
def test_hybrid_ranking_sets_semantic():
    src=[Source(id="S1",title="Cooking",url="https://x/1",content="recipes pasta tomato basil"),
         Source(id="S2",title="Heat pumps",url="https://x/2",content="heat pumps work in cold climates efficiently")]
    ranked=rank_sources(src,["heat pumps cold climates"])
    assert ranked[0].id=="S2" and ranked[0].semantic_score>0
