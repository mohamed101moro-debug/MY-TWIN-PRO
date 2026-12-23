-- Reproducible bootstrap for the legacy public schema that predates tracked migrations.
-- Production already has this schema. Existing installations skip bootstrap-only
-- policies and triggers; a clean local database receives the complete baseline.

DO $bootstrap_flag$
BEGIN
  PERFORM set_config('mytwin.schema_bootstrap',
    CASE WHEN to_regclass('public.profiles') IS NULL THEN '1' ELSE '0' END, false);
END;
$bootstrap_flag$;

CREATE TABLE IF NOT EXISTS public.profiles (
  id uuid PRIMARY KEY, email text UNIQUE, full_name text,
  twin_name text DEFAULT 'توأمك', twin_gender text DEFAULT 'female',
  twin_style text DEFAULT 'supportive', tier text DEFAULT 'free', lang text DEFAULT 'ar',
  twin_energy integer DEFAULT 100, onboarded boolean DEFAULT false, onboarded_at timestamptz,
  personality_analysis jsonb, free_info jsonb, total_messages integer DEFAULT 0,
  voice_personality text DEFAULT 'friend', country_code text, birthday date, gender text,
  phone text, referral_code text, push_token text, device_platform text,
  push_token_updated_at timestamptz, push_settings jsonb, subscription_expires timestamptz,
  auto_renew boolean DEFAULT false, cancelled_at timestamptz, created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now(), last_active timestamptz DEFAULT now(),
  attachment_style varchar(50) DEFAULT 'unknown', journey_phase varchar(50) DEFAULT 'introduction',
  purchase_token text, status text NOT NULL DEFAULT 'active'
    CHECK (status IN ('active','pending_deletion','banned','suspended')),
  deleted_at timestamptz, deletion_started_at timestamptz,
  trial_used boolean NOT NULL DEFAULT false, trial_started_at timestamptz,
  trial_expires_at timestamptz, subscription_id text
);

CREATE TABLE IF NOT EXISTS public.ad_views (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  ad_type varchar(50) DEFAULT 'rewarded', ad_platform varchar(50) DEFAULT 'google',
  created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.capability_passes (
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  capability text NOT NULL DEFAULT 'general', expires_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, capability)
);
CREATE TABLE IF NOT EXISTS public.daily_usage (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id),
  usage_type varchar(100) NOT NULL, date date NOT NULL, count integer DEFAULT 0,
  updated_at timestamptz DEFAULT now(),
  CONSTRAINT daily_usage_user_id_usage_type_date_key UNIQUE (user_id, usage_type, date)
);
CREATE TABLE IF NOT EXISTS public.emotional_memory (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  expressed_text text, expressed_emotion text, real_emotion text,
  intensity real DEFAULT 0.5, confidence real DEFAULT 0.5, valence real DEFAULT 0.0,
  trigger text, cultural_context text, arabic_category text, person_links jsonb,
  importance real DEFAULT 0.5, created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.gift_codes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), code text NOT NULL UNIQUE,
  tier text DEFAULT 'premium', duration_days integer DEFAULT 30,
  used boolean DEFAULT false, used_by text, created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.identity_model (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  self_view text, traits jsonb DEFAULT '[]'::jsonb, family_role text,
  core_values jsonb DEFAULT '[]'::jsonb, aspirations jsonb DEFAULT '[]'::jsonb,
  fears jsonb DEFAULT '[]'::jsonb, created_at timestamptz DEFAULT now(),
  social_role text, religious_identity text,
  cultural_conflicts jsonb NOT NULL DEFAULT '[]'::jsonb, source_message text
);
CREATE TABLE IF NOT EXISTS public.identity_versions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  version integer NOT NULL, trigger_kind text, summary text,
  ts timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.living_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  session_identity text NOT NULL DEFAULT 'general', session_weather text NOT NULL DEFAULT 'calm',
  started_at timestamptz NOT NULL DEFAULT now(), ended_at timestamptz, duration_seconds integer,
  energy_level real DEFAULT 0.8, depth_score real DEFAULT 0.5, productivity_score real DEFAULT 0.5,
  emotional_arc jsonb DEFAULT '[]'::jsonb, dominant_emotion text,
  relationship_delta real DEFAULT 0, bond_at_start real DEFAULT 0, bond_at_end real DEFAULT 0,
  capabilities_used jsonb DEFAULT '[]'::jsonb, memories_created integer DEFAULT 0,
  sacred_moments_count integer DEFAULT 0, last_world text, last_context jsonb DEFAULT '{}'::jsonb,
  exit_reason text, session_summary text, session_title text,
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.memory_summaries (
  user_id text PRIMARY KEY, life_summary text DEFAULT '', personality_summary text DEFAULT '',
  relationship_summary text DEFAULT '', compressed_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.proactive_notifications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  title text NOT NULL, body text NOT NULL, type text DEFAULT 'general', emotion text,
  sent_at timestamptz DEFAULT now(), created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.projects (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL, type text NOT NULL,
  title text NOT NULL, preview text DEFAULT '', data jsonb DEFAULT '{}'::jsonb,
  tags text[] DEFAULT '{}'::text[], pinned boolean DEFAULT false,
  created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
-- Required by the earlier billing migration, which backfills purchase_history
-- before the later purchase-token contract migration is reached.
CREATE TABLE IF NOT EXISTS public.purchase_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL,
  product_id text NOT NULL, purchase_token text, tier text, duration_days integer,
  verified_at timestamptz DEFAULT now(), token_hash char(64), expires_at timestamptz,
  verification_status text NOT NULL DEFAULT 'verified'
    CHECK (verification_status IN ('processing','verified','failed')),
  processed_at timestamptz
);
CREATE TABLE IF NOT EXISTS public.raw_conversation_archive (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  content text NOT NULL, role text NOT NULL, emotion_primary text, emotion_intensity real,
  detected_intent text, conversation_id text, language text DEFAULT 'ar',
  metadata jsonb DEFAULT '{}'::jsonb, created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.reflection_insights (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  insight_type text DEFAULT 'general', insight_text text NOT NULL, confidence real DEFAULT 0.5,
  source_message_id text, related_person_id text, related_emotion text,
  language text DEFAULT 'ar', occurrence_count integer DEFAULT 1,
  first_observed timestamptz DEFAULT now(), last_observed timestamptz DEFAULT now(),
  created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.relationship_economy (
  user_id text PRIMARY KEY, trust real DEFAULT 0.3, intimacy real DEFAULT 0.1,
  respect real DEFAULT 0.5, shared_history real DEFAULT 0.0,
  conflict_recovery real DEFAULT 0.8, attachment text DEFAULT 'secure',
  updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.relationship_memory (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  trust real DEFAULT 50, openness real DEFAULT 50, attachment real DEFAULT 30,
  comfort real DEFAULT 50, bond_level real DEFAULT 0, stage text DEFAULT 'stranger',
  interaction_count integer DEFAULT 0, created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now(), close_circle jsonb NOT NULL DEFAULT '[]'::jsonb,
  sensitive_topics jsonb NOT NULL DEFAULT '[]'::jsonb
);
CREATE TABLE IF NOT EXISTS public.sacred_moments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id uuid NOT NULL REFERENCES public.living_sessions(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  moment_type text NOT NULL, title text NOT NULL, description text,
  importance integer DEFAULT 90, world text, related_message text,
  emotional_context jsonb DEFAULT '{}'::jsonb, memory_id text,
  occurred_at timestamptz NOT NULL DEFAULT now(), created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.session_emotional_arc (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id uuid NOT NULL REFERENCES public.living_sessions(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  emotion text NOT NULL, intensity real NOT NULL DEFAULT 0.5,
  valence text NOT NULL DEFAULT 'neutral', confidence real DEFAULT 0.7,
  trigger_message text, world text, recorded_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.session_journey (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id uuid NOT NULL REFERENCES public.living_sessions(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  from_world text, to_world text NOT NULL, trigger text NOT NULL DEFAULT 'user',
  reason text, user_message text, entered_at timestamptz NOT NULL DEFAULT now(),
  duration_in_world integer, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.subscriptions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  tier text DEFAULT 'free', start_date timestamptz DEFAULT now(),
  end_date timestamptz, sub_status text DEFAULT 'active'
);
CREATE TABLE IF NOT EXISTS public.tasks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  title text NOT NULL, due_date timestamptz, priority text DEFAULT 'medium',
  category text DEFAULT 'personal', notes text DEFAULT '', status text DEFAULT 'pending',
  created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.twin_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  type text NOT NULL, payload jsonb NOT NULL DEFAULT '{}'::jsonb,
  ts timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.twin_internal_states (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL UNIQUE,
  mood varchar(50) DEFAULT 'calm', energy_level real DEFAULT 0.8, curiosity real DEFAULT 0.7,
  bond_depth real DEFAULT 0.1, last_thought text DEFAULT '',
  pending_questions jsonb DEFAULT '[]'::jsonb, dreams jsonb DEFAULT '[]'::jsonb,
  sent_milestones jsonb DEFAULT '[]'::jsonb,
  emotions_toward_user jsonb DEFAULT '{"worry": 0.0, "longing": 0.1, "gratitude": 0.5}'::jsonb,
  personality_dna jsonb DEFAULT '{"humor": 0.50, "logic": 0.75, "empathy": 0.85, "calmness": 0.85, "curiosity": 0.80, "creativity": 0.80, "initiative": 0.60, "reflection": 0.90}'::jsonb,
  life_book jsonb DEFAULT '[]'::jsonb, goals jsonb DEFAULT '[]'::jsonb,
  self_reflections jsonb DEFAULT '[]'::jsonb, continuity_snapshot jsonb DEFAULT '{}'::jsonb,
  maturity_level varchar(50) DEFAULT 'newborn', cognitive_load double precision DEFAULT 0.0,
  curiosity_dynamics_state jsonb DEFAULT '{"phase": "gathering", "topics_explored": [], "last_question_time": null, "questions_asked_today": 0}'::jsonb,
  emotional_momentum_state jsonb DEFAULT '{"phase": "stable", "transition_path": null, "current_momentum": 0.0, "time_in_current_emotion": 0.0}'::jsonb,
  created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now(),
  last_life_intention jsonb, last_thought_at timestamptz, last_experience_at timestamptz,
  continuity_revision bigint NOT NULL DEFAULT 0,
  continuity_schema_version text NOT NULL DEFAULT 's4.0',
  total_sessions bigint NOT NULL DEFAULT 0, total_session_time bigint NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS public.twin_personalities (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL UNIQUE REFERENCES public.profiles(id) ON DELETE CASCADE,
  openness real DEFAULT 0.75, conscientiousness real DEFAULT 0.80, extraversion real DEFAULT 0.55,
  agreeableness real DEFAULT 0.85, neuroticism real DEFAULT 0.25, humor real DEFAULT 0.60,
  patience real DEFAULT 0.85, confidence real DEFAULT 0.70, empathy real DEFAULT 0.90,
  curiosity real DEFAULT 0.80, emotional_stability real DEFAULT 0.80,
  created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.user_devices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  player_id text, push_token text, platform text, last_active timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now(), purchase_token text
);
CREATE TABLE IF NOT EXISTS public.user_explorer_passes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id),
  active boolean DEFAULT false, expires_at timestamptz, updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.user_fingerprints (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL UNIQUE REFERENCES public.profiles(id) ON DELETE CASCADE,
  fingerprint_hash varchar(64), traits jsonb DEFAULT '[]'::jsonb,
  dominant_emotion varchar(50) DEFAULT 'neutral', learning_style varchar(50) DEFAULT 'visual',
  attachment_style varchar(50) DEFAULT 'unknown',
  created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.user_goals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  title text NOT NULL, status text DEFAULT 'pending', progress integer DEFAULT 0,
  category text DEFAULT 'relationship', created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now(), priority integer NOT NULL DEFAULT 1,
  deadline timestamptz
);
CREATE TABLE IF NOT EXISTS public.user_knowledge (
  user_id text PRIMARY KEY, knowledge_graph jsonb DEFAULT '{}'::jsonb,
  updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.user_knowledge_state (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id text NOT NULL,
  concept text NOT NULL, mastery real DEFAULT 0.0, updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.working_memory (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  message text, reply text, emotion varchar(50) DEFAULT 'neutral',
  created_at timestamptz DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ad_views_created_at ON public.ad_views(created_at);
CREATE INDEX IF NOT EXISTS idx_ad_views_user_id ON public.ad_views(user_id);
CREATE INDEX IF NOT EXISTS idx_daily_usage_date ON public.daily_usage(date);
CREATE INDEX IF NOT EXISTS idx_daily_usage_type ON public.daily_usage(usage_type);
CREATE INDEX IF NOT EXISTS idx_daily_usage_user_id ON public.daily_usage(user_id);
CREATE INDEX IF NOT EXISTS idx_emotional_memory_created ON public.emotional_memory(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_emotional_memory_user ON public.emotional_memory(user_id);
CREATE INDEX IF NOT EXISTS idx_identity_model_user_id_fk ON public.identity_model(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_identity ON public.living_sessions(session_identity);
CREATE INDEX IF NOT EXISTS idx_sessions_started ON public.living_sessions(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON public.living_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_weather ON public.living_sessions(session_weather);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON public.proactive_notifications(user_id);
CREATE INDEX IF NOT EXISTS idx_profiles_email ON public.profiles(email);
CREATE INDEX IF NOT EXISTS idx_purchase_history_user ON public.purchase_history(user_id);
CREATE INDEX IF NOT EXISTS idx_profiles_status_deleted_at ON public.profiles(status, deleted_at)
  WHERE status <> 'active' OR deleted_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_profiles_trial_expiry ON public.profiles(trial_expires_at)
  WHERE trial_used = true;
CREATE INDEX IF NOT EXISTS profiles_purchase_token_idx ON public.profiles(purchase_token);
CREATE INDEX IF NOT EXISTS idx_projects_type ON public.projects(type);
CREATE INDEX IF NOT EXISTS idx_projects_updated ON public.projects(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_projects_user_id ON public.projects(user_id);
CREATE INDEX IF NOT EXISTS idx_raw_archive_created ON public.raw_conversation_archive(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_raw_archive_user ON public.raw_conversation_archive(user_id);
CREATE INDEX IF NOT EXISTS idx_reflection_insights_user ON public.reflection_insights(user_id);
CREATE INDEX IF NOT EXISTS idx_relationship_memory_user_id_fk ON public.relationship_memory(user_id);
CREATE INDEX IF NOT EXISTS idx_sacred_occurred ON public.sacred_moments(occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_sacred_session ON public.sacred_moments(session_id);
CREATE INDEX IF NOT EXISTS idx_sacred_type ON public.sacred_moments(moment_type);
CREATE INDEX IF NOT EXISTS idx_sacred_user ON public.sacred_moments(user_id);
CREATE INDEX IF NOT EXISTS idx_emotion_recorded ON public.session_emotional_arc(recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_emotion_session ON public.session_emotional_arc(session_id);
CREATE INDEX IF NOT EXISTS idx_emotion_user ON public.session_emotional_arc(user_id);
CREATE INDEX IF NOT EXISTS idx_journey_entered ON public.session_journey(entered_at DESC);
CREATE INDEX IF NOT EXISTS idx_journey_session ON public.session_journey(session_id);
CREATE INDEX IF NOT EXISTS idx_journey_user ON public.session_journey(user_id);
CREATE INDEX IF NOT EXISTS idx_subscriptions_user ON public.subscriptions(user_id);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON public.tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_user ON public.tasks(user_id);
CREATE INDEX IF NOT EXISTS ix_twin_events_u ON public.twin_events(user_id, ts DESC);
CREATE INDEX IF NOT EXISTS idx_user_devices_user ON public.user_devices(user_id);
CREATE INDEX IF NOT EXISTS idx_user_explorer_passes_user_id_fk ON public.user_explorer_passes(user_id);
CREATE INDEX IF NOT EXISTS idx_user_goals_owner_created ON public.user_goals(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_user_goals_user ON public.user_goals(user_id);
CREATE INDEX IF NOT EXISTS idx_working_memory_created_at ON public.working_memory(created_at);
CREATE INDEX IF NOT EXISTS idx_working_memory_user_id ON public.working_memory(user_id);

DO $bootstrap_security$
DECLARE table_name text;
BEGIN
  IF current_setting('mytwin.schema_bootstrap', true) = '1' THEN
    FOREACH table_name IN ARRAY ARRAY[
      'profiles','ad_views','capability_passes','daily_usage','emotional_memory','gift_codes',
      'identity_model','identity_versions','living_sessions','memory_summaries',
      'proactive_notifications','projects','purchase_history','raw_conversation_archive',
      'reflection_insights','relationship_economy','relationship_memory','sacred_moments',
      'session_emotional_arc','session_journey','subscriptions','tasks','twin_events',
      'twin_internal_states','twin_personalities','user_devices','user_explorer_passes',
      'user_fingerprints','user_goals','user_knowledge','user_knowledge_state','working_memory'
    ]
    LOOP
      EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', table_name);
    END LOOP;

    EXECUTE 'CREATE POLICY "Users can delete their own ad_views" ON public.ad_views FOR DELETE TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can insert their own ad_views" ON public.ad_views FOR INSERT TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can select their own ad_views" ON public.ad_views FOR SELECT TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can update their own ad_views" ON public.ad_views FOR UPDATE TO authenticated USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY passes_own_insert ON public.capability_passes FOR INSERT TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY passes_own_select ON public.capability_passes FOR SELECT TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY passes_own_update ON public.capability_passes FOR UPDATE TO authenticated USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can delete their own twin_internal_states" ON public.twin_internal_states FOR DELETE TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can insert their own twin_internal_states" ON public.twin_internal_states FOR INSERT TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can select their own twin_internal_states" ON public.twin_internal_states FOR SELECT TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can update their own twin_internal_states" ON public.twin_internal_states FOR UPDATE TO authenticated USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can delete their own twin_personalities" ON public.twin_personalities FOR DELETE TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can insert their own twin_personalities" ON public.twin_personalities FOR INSERT TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can select their own twin_personalities" ON public.twin_personalities FOR SELECT TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can update their own twin_personalities" ON public.twin_personalities FOR UPDATE TO authenticated USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can delete their own user_fingerprints" ON public.user_fingerprints FOR DELETE TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can insert their own user_fingerprints" ON public.user_fingerprints FOR INSERT TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can select their own user_fingerprints" ON public.user_fingerprints FOR SELECT TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can update their own user_fingerprints" ON public.user_fingerprints FOR UPDATE TO authenticated USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can delete their own working_memory" ON public.working_memory FOR DELETE TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can insert their own working_memory" ON public.working_memory FOR INSERT TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can select their own working_memory" ON public.working_memory FOR SELECT TO authenticated USING ((SELECT auth.uid()) = user_id)';
    EXECUTE 'CREATE POLICY "Users can update their own working_memory" ON public.working_memory FOR UPDATE TO authenticated USING ((SELECT auth.uid()) = user_id) WITH CHECK ((SELECT auth.uid()) = user_id)';
  END IF;
END;
$bootstrap_security$;

DO $bootstrap_functions$
BEGIN
  IF current_setting('mytwin.schema_bootstrap', true) = '1' THEN
    EXECUTE $ddl$
      CREATE OR REPLACE FUNCTION public.rls_auto_enable()
      RETURNS event_trigger LANGUAGE plpgsql SECURITY DEFINER
      SET search_path TO 'pg_catalog'
      AS $body$
      DECLARE cmd record;
      BEGIN
        FOR cmd IN SELECT * FROM pg_event_trigger_ddl_commands()
          WHERE command_tag IN ('CREATE TABLE','CREATE TABLE AS','SELECT INTO')
            AND object_type IN ('table','partitioned table')
        LOOP
          IF cmd.schema_name = 'public' THEN
            EXECUTE format('ALTER TABLE IF EXISTS %s ENABLE ROW LEVEL SECURITY', cmd.object_identity);
            EXECUTE format('REVOKE TRUNCATE, TRIGGER, REFERENCES, MAINTAIN ON TABLE %s FROM PUBLIC, anon, authenticated', cmd.object_identity);
          END IF;
        END LOOP;
      END;
      $body$;
    $ddl$;
    EXECUTE $ddl$
      CREATE OR REPLACE FUNCTION public.calculate_session_duration()
      RETURNS trigger LANGUAGE plpgsql SET search_path TO 'public','pg_temp'
      AS $body$
      BEGIN
        IF NEW.ended_at IS NOT NULL AND NEW.started_at IS NOT NULL THEN
          NEW.duration_seconds := EXTRACT(EPOCH FROM (NEW.ended_at - NEW.started_at))::INTEGER;
        END IF;
        RETURN NEW;
      END;
      $body$;
    $ddl$;
    EXECUTE $ddl$
      CREATE OR REPLACE FUNCTION public.update_twin_session_stats()
      RETURNS trigger LANGUAGE plpgsql SET search_path TO 'public','pg_temp'
      AS $body$
      BEGIN
        UPDATE public.twin_internal_states
           SET total_sessions = COALESCE(total_sessions,0) + 1,
               total_session_time = COALESCE(total_session_time,0) + COALESCE(NEW.duration_seconds,0),
               updated_at = now()
         WHERE user_id = NEW.user_id;
        RETURN NEW;
      END;
      $body$;
    $ddl$;
    IF NOT EXISTS (SELECT 1 FROM pg_event_trigger WHERE evtname='ensure_rls') THEN
      EXECUTE 'CREATE EVENT TRIGGER ensure_rls ON ddl_command_end WHEN TAG IN (''CREATE TABLE'', ''CREATE TABLE AS'', ''SELECT INTO'') EXECUTE FUNCTION public.rls_auto_enable()';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='trg_session_duration'
      AND tgrelid='public.living_sessions'::regclass AND NOT tgisinternal) THEN
      EXECUTE 'CREATE TRIGGER trg_session_duration BEFORE UPDATE ON public.living_sessions FOR EACH ROW EXECUTE FUNCTION public.calculate_session_duration()';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='trg_update_session_stats'
      AND tgrelid='public.living_sessions'::regclass AND NOT tgisinternal) THEN
      EXECUTE 'CREATE TRIGGER trg_update_session_stats AFTER UPDATE ON public.living_sessions FOR EACH ROW WHEN (OLD.ended_at IS NULL AND NEW.ended_at IS NOT NULL) EXECUTE FUNCTION public.update_twin_session_stats()';
    END IF;
  END IF;
END;
$bootstrap_functions$;

RESET mytwin.schema_bootstrap;
