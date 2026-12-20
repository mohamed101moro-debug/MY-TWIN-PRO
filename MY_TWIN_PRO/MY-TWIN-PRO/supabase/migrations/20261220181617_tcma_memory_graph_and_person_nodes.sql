-- TCMA memory graph and person-node persistence.
-- Reconstructed from the live Supabase catalog for migration-ledger parity.
-- This migration is already recorded in the production ledger as 20261220181617;
-- it is restored here for reproducible fresh environments. No production DDL is run
-- by this source-file restoration.

CREATE TABLE IF NOT EXISTS public.memory_graph_nodes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL,
    memory_id text NOT NULL,
    memory_type text NOT NULL,
    content_summary text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT memory_graph_nodes_user_id_fkey
        FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE,
    CONSTRAINT memory_graph_nodes_owner_memory_key
        UNIQUE (user_id, memory_id, memory_type)
);

CREATE TABLE IF NOT EXISTS public.memory_graph_edges (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL,
    source_id text NOT NULL,
    source_type text NOT NULL,
    target_id text NOT NULL,
    target_type text NOT NULL,
    relation_type text NOT NULL,
    weight real NOT NULL DEFAULT 1.0,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT memory_graph_edges_user_id_fkey
        FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE,
    CONSTRAINT memory_graph_edges_weight_check
        CHECK (weight >= 0),
    CONSTRAINT memory_graph_edges_owner_relation_key
        UNIQUE (user_id, source_id, target_id, relation_type)
);

CREATE TABLE IF NOT EXISTS public.person_nodes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL,
    name text NOT NULL,
    specific_name text,
    relationship_type text NOT NULL DEFAULT 'unknown',
    language text NOT NULL DEFAULT 'en',
    aliases jsonb NOT NULL DEFAULT '[]'::jsonb,
    importance_score integer NOT NULL DEFAULT 30,
    mention_count integer NOT NULL DEFAULT 1,
    first_mentioned timestamptz NOT NULL DEFAULT now(),
    last_mentioned timestamptz NOT NULL DEFAULT now(),
    emotional_associations jsonb NOT NULL DEFAULT '[]'::jsonb,
    sensitive_topics_around_person jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT person_nodes_user_id_fkey
        FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE,
    CONSTRAINT person_nodes_importance_score_check
        CHECK (importance_score >= 0 AND importance_score <= 100),
    CONSTRAINT person_nodes_mention_count_check
        CHECK (mention_count >= 0),
    CONSTRAINT person_nodes_user_id_id_key
        UNIQUE (user_id, id),
    CONSTRAINT person_nodes_user_name_key
        UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS public.person_emotion_links (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL,
    person_id uuid NOT NULL,
    emotion text NOT NULL,
    emotion_memory_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT person_emotion_links_user_id_fkey
        FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE,
    CONSTRAINT person_emotion_links_person_owner_fkey
        FOREIGN KEY (user_id, person_id)
        REFERENCES public.person_nodes(user_id, id) ON DELETE CASCADE
);

ALTER TABLE public.memory_graph_nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.memory_graph_edges ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.person_nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.person_emotion_links ENABLE ROW LEVEL SECURITY;
