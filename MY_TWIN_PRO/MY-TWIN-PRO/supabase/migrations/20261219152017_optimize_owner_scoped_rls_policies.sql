-- Harden and optimize owner-scoped policies.
-- Restrict direct row access to authenticated users and evaluate auth.uid() once per statement.
-- UPDATE policies also enforce ownership on the resulting row to prevent user_id reassignment.

ALTER POLICY "Users can delete their own ad_views" ON public.ad_views
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can insert their own ad_views" ON public.ad_views
  TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can select their own ad_views" ON public.ad_views
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can update their own ad_views" ON public.ad_views
  TO authenticated USING ((SELECT auth.uid()) = user_id)
  WITH CHECK ((SELECT auth.uid()) = user_id);

ALTER POLICY passes_own_insert ON public.capability_passes
  TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id);
ALTER POLICY passes_own_select ON public.capability_passes
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY passes_own_update ON public.capability_passes
  TO authenticated USING ((SELECT auth.uid()) = user_id)
  WITH CHECK ((SELECT auth.uid()) = user_id);

ALTER POLICY "Users can delete their own twin_internal_states" ON public.twin_internal_states
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can insert their own twin_internal_states" ON public.twin_internal_states
  TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can select their own twin_internal_states" ON public.twin_internal_states
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can update their own twin_internal_states" ON public.twin_internal_states
  TO authenticated USING ((SELECT auth.uid()) = user_id)
  WITH CHECK ((SELECT auth.uid()) = user_id);

ALTER POLICY "Users can delete their own twin_personalities" ON public.twin_personalities
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can insert their own twin_personalities" ON public.twin_personalities
  TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can select their own twin_personalities" ON public.twin_personalities
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can update their own twin_personalities" ON public.twin_personalities
  TO authenticated USING ((SELECT auth.uid()) = user_id)
  WITH CHECK ((SELECT auth.uid()) = user_id);

ALTER POLICY "Users can delete their own user_fingerprints" ON public.user_fingerprints
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can insert their own user_fingerprints" ON public.user_fingerprints
  TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can select their own user_fingerprints" ON public.user_fingerprints
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can update their own user_fingerprints" ON public.user_fingerprints
  TO authenticated USING ((SELECT auth.uid()) = user_id)
  WITH CHECK ((SELECT auth.uid()) = user_id);

ALTER POLICY "Users can delete their own working_memory" ON public.working_memory
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can insert their own working_memory" ON public.working_memory
  TO authenticated WITH CHECK ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can select their own working_memory" ON public.working_memory
  TO authenticated USING ((SELECT auth.uid()) = user_id);
ALTER POLICY "Users can update their own working_memory" ON public.working_memory
  TO authenticated USING ((SELECT auth.uid()) = user_id)
  WITH CHECK ((SELECT auth.uid()) = user_id);
