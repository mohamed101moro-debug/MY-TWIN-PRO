-- Query and ownership indexes for TCMA graph and person-node access paths.
-- Reconstructed from the live Supabase catalog for migration-ledger parity.
-- This migration is already recorded in production as 20261220182436.
-- No production DDL is run by this source-file restoration.

CREATE INDEX IF NOT EXISTS idx_memory_graph_edges_owner_source
    ON public.memory_graph_edges (user_id, source_id);

CREATE INDEX IF NOT EXISTS idx_memory_graph_edges_owner_target
    ON public.memory_graph_edges (user_id, target_id);

CREATE INDEX IF NOT EXISTS idx_memory_graph_nodes_owner_type
    ON public.memory_graph_nodes (user_id, memory_type);

CREATE INDEX IF NOT EXISTS idx_person_emotion_links_owner_person
    ON public.person_emotion_links (user_id, person_id);

CREATE INDEX IF NOT EXISTS idx_person_nodes_owner_importance
    ON public.person_nodes (user_id, importance_score DESC);
