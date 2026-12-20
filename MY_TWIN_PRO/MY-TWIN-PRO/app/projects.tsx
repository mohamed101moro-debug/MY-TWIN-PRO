import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator, Alert, KeyboardAvoidingView, Platform, RefreshControl,
  ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { ChevronRight, CheckSquare, Briefcase, Plus, RefreshCw, X } from 'lucide-react-native';
import { useAppTheme } from '../engine/colors';
import { useRTL } from '../lib/useRTL';
import { useTwinStore } from '../store/useTwinStore';
import { ProjectItem, ProjectState, useProjectStore } from '../store/useProjectStore';

const STATES: ProjectState[] = ['planning', 'working', 'completed', 'archived', 'cancelled'];

export default function ProjectsScreen() {
  const router = useRouter();
  const rtl = useRTL();
  const { colors } = useAppTheme();
  const userId = useTwinStore(state => state.userId) || '';
  const projects = useProjectStore(state => state.projects);
  const ownerId = useProjectStore(state => state.ownerId);
  const loading = useProjectStore(state => state.loading);
  const error = useProjectStore(state => state.error);
  const fetchProjects = useProjectStore(state => state.fetchProjects);
  const addProject = useProjectStore(state => state.addProject);
  const updateProject = useProjectStore(state => state.updateProject);
  const deleteProject = useProjectStore(state => state.deleteProject);
  const clearProjects = useProjectStore(state => state.clearProjects);
  const [title, setTitle] = useState('');
  const [preview, setPreview] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (userId) void fetchProjects(userId);
    else clearProjects();
  }, [userId, fetchProjects, clearProjects]);

  const visibleProjects = useMemo(
    () => ownerId === userId && userId ? projects : [],
    [ownerId, userId, projects],
  );

  const refresh = useCallback(() => {
    if (userId) void fetchProjects(userId);
  }, [userId, fetchProjects]);

  const create = useCallback(async () => {
    const cleanTitle = title.trim();
    if (!cleanTitle || saving || !userId) return;
    setSaving(true);
    try {
      const saved = await addProject({
        type: 'tool',
        title: cleanTitle,
        preview: preview.trim(),
        data: {},
        tags: [],
        pinned: false,
      });
      if (!saved) throw new Error('تعذر تأكيد حفظ المشروع');
      setTitle('');
      setPreview('');
    } catch (cause) {
      Alert.alert(rtl.isRTL ? 'تعذر الحفظ' : 'Save failed', cause instanceof Error ? cause.message : String(cause));
    } finally {
      setSaving(false);
    }
  }, [title, preview, saving, userId, addProject, rtl.isRTL]);

  const confirmDelete = useCallback((project: ProjectItem) => {
    Alert.alert(
      rtl.isRTL ? 'حذف المشروع' : 'Delete project',
      rtl.isRTL ? 'سيتم حذف المشروع نهائيًا من حسابك.' : 'This project will be permanently deleted from your account.',
      [
        { text: rtl.isRTL ? 'إلغاء' : 'Cancel', style: 'cancel' },
        {
          text: rtl.isRTL ? 'حذف' : 'Delete',
          style: 'destructive',
          onPress: () => { void deleteProject(project.id, userId); },
        },
      ],
    );
  }, [rtl.isRTL, deleteProject, userId]);

  const advanceState = useCallback(async (project: ProjectItem) => {
    const index = STATES.indexOf(project.state);
    const next = STATES[(index + 1 + STATES.length) % STATES.length];
    await updateProject(project.id, { state: next });
  }, [updateProject]);

  const surface = colors.card || '#17152A';
  const textColor = colors.text || '#FFFFFF';
  const muted = colors.textSecondary || '#A7A3B5';
  const accent = colors.accent || '#9B87F5';

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: colors.bg || '#090714' }]}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <View style={styles.header}>
          <TouchableOpacity onPress={() => router.back()} style={styles.iconButton} accessibilityRole="button">
            <ChevronRight size={21} color={textColor} style={{ transform: [{ scaleX: -1 }] }} />
          </TouchableOpacity>
          <View style={styles.headerTitle}>
            <Briefcase size={20} color={accent} />
            <Text style={[styles.title, { color: textColor }]}>{rtl.isRTL ? 'مشاريعي' : 'My Projects'}</Text>
          </View>
          <TouchableOpacity onPress={refresh} style={styles.iconButton} accessibilityRole="button">
            <RefreshCw size={18} color={textColor} />
          </TouchableOpacity>
        </View>

        <ScrollView
          contentContainerStyle={styles.content}
          refreshControl={<RefreshControl refreshing={loading} onRefresh={refresh} tintColor={accent} />}
          keyboardShouldPersistTaps="handled"
        >
          <View style={[styles.form, { backgroundColor: surface, borderColor: colors.border || '#343047' }]}>
            <Text style={[styles.sectionTitle, { color: textColor }]}>{rtl.isRTL ? 'مشروع جديد' : 'New project'}</Text>
            <TextInput
              value={title}
              onChangeText={setTitle}
              placeholder={rtl.isRTL ? 'اسم المشروع' : 'Project title'}
              placeholderTextColor={muted}
              style={[styles.input, { color: textColor, borderColor: colors.border || '#343047', textAlign: rtl.textAlign }]}
              maxLength={180}
              returnKeyType="next"
            />
            <TextInput
              value={preview}
              onChangeText={setPreview}
              placeholder={rtl.isRTL ? 'وصف مختصر (اختياري)' : 'Short description (optional)'}
              placeholderTextColor={muted}
              style={[styles.input, styles.description, { color: textColor, borderColor: colors.border || '#343047', textAlign: rtl.textAlign }]}
              maxLength={2000}
              multiline
            />
            <TouchableOpacity
              onPress={create}
              disabled={!title.trim() || saving || !userId}
              style={[styles.createButton, { backgroundColor: accent, opacity: !title.trim() || saving || !userId ? 0.5 : 1 }]}
              accessibilityRole="button"
            >
              {saving ? <ActivityIndicator color="#FFFFFF" /> : <Plus size={18} color="#FFFFFF" />}
              <Text style={styles.createText}>{rtl.isRTL ? 'حفظ المشروع' : 'Save project'}</Text>
            </TouchableOpacity>
          </View>

          {error ? <Text style={styles.error}>{error}</Text> : null}
          <Text style={[styles.sectionTitle, { color: textColor }]}>{rtl.isRTL ? 'المشاريع المحفوظة' : 'Saved projects'} ({visibleProjects.length})</Text>
          {!userId ? (
            <Text style={[styles.empty, { color: muted }]}>{rtl.isRTL ? 'سجّل الدخول لعرض مشاريعك.' : 'Sign in to view your projects.'}</Text>
          ) : loading && visibleProjects.length === 0 ? (
            <ActivityIndicator color={accent} style={styles.loader} />
          ) : visibleProjects.length === 0 ? (
            <Text style={[styles.empty, { color: muted }]}>{rtl.isRTL ? 'لا توجد مشاريع محفوظة بعد.' : 'No saved projects yet.'}</Text>
          ) : visibleProjects.map(project => (
            <View key={project.id} style={[styles.projectCard, { backgroundColor: surface, borderColor: colors.border || '#343047' }]}>
              <View style={styles.projectMain}>
                <Text style={[styles.projectTitle, { color: textColor }]}>{project.title}</Text>
                {project.preview ? <Text style={[styles.preview, { color: muted }]}>{project.preview}</Text> : null}
                <Text style={[styles.meta, { color: muted }]}>{project.state} · {Math.round(project.progress)}%</Text>
              </View>
              <View style={styles.actions}>
                <TouchableOpacity onPress={() => void advanceState(project)} style={styles.smallButton} accessibilityRole="button">
                  <CheckSquare size={16} color={accent} />
                  <Text style={[styles.actionText, { color: accent }]}>{rtl.isRTL ? 'تغيير الحالة' : 'Change state'}</Text>
                </TouchableOpacity>
                <TouchableOpacity onPress={() => confirmDelete(project)} style={styles.smallButton} accessibilityRole="button">
                  <X size={16} color="#EF6A78" />
                  <Text style={[styles.actionText, { color: '#EF6A78' }]}>{rtl.isRTL ? 'حذف' : 'Delete'}</Text>
                </TouchableOpacity>
              </View>
            </View>
          ))}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  flex: { flex: 1 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 12 },
  headerTitle: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 18, fontWeight: '700' },
  iconButton: { padding: 9, borderRadius: 12 },
  content: { padding: 16, gap: 14, paddingBottom: 36 },
  form: { borderWidth: 1, borderRadius: 18, padding: 14, gap: 10 },
  sectionTitle: { fontSize: 15, fontWeight: '700' },
  input: { borderWidth: 1, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 11, fontSize: 14 },
  description: { minHeight: 70, textAlignVertical: 'top' },
  createButton: { minHeight: 44, borderRadius: 12, flexDirection: 'row', gap: 8, justifyContent: 'center', alignItems: 'center' },
  createText: { color: '#FFFFFF', fontSize: 14, fontWeight: '700' },
  error: { color: '#EF6A78', fontSize: 12 },
  empty: { textAlign: 'center', paddingVertical: 20, fontSize: 13 },
  loader: { paddingVertical: 24 },
  projectCard: { borderWidth: 1, borderRadius: 16, padding: 14, gap: 10 },
  projectMain: { gap: 5 },
  projectTitle: { fontSize: 15, fontWeight: '700' },
  preview: { fontSize: 13, lineHeight: 20 },
  meta: { fontSize: 11 },
  actions: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  smallButton: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 6 },
  actionText: { fontSize: 12, fontWeight: '600' },
});
