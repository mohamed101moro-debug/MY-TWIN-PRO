import React, { useEffect, useState, useRef } from 'react';
import { View, Text, StyleSheet, Animated, Easing, TouchableOpacity } from 'react-native';
import { router } from 'expo-router';
import { authService } from '../src/services/authService';
import AmbientField from '../src/world/AmbientField';
import SoulPulse from '../src/renderers/zones/SoulPulse';

type RestorePhase = 'searching' | 'reconnecting' | 'new_connection' | 'offline' | 'pending_deletion';

export default function SessionRestore() {
  const [phase, setPhase] = useState<RestorePhase>('searching');
  const [deletionDate, setDeletionDate] = useState('');
  const [restoreLoading, setRestoreLoading] = useState(false);
  const [restoreError, setRestoreError] = useState('');
  const opacity = useRef(new Animated.Value(0)).current;
  const textOpacity = useRef(new Animated.Value(0)).current;
  const attemptRef = useRef(0);
  const navigationTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    Animated.timing(opacity, {
      toValue: 1,
      duration: 2000,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: true,
    }).start();

    void searchPresence();
    return () => {
      attemptRef.current += 1;
      if (navigationTimer.current) clearTimeout(navigationTimer.current);
    };
  }, []);

  const searchPresence = async () => {
    const attempt = ++attemptRef.current;
    if (navigationTimer.current) clearTimeout(navigationTimer.current);
    setPhase('searching');
    textOpacity.setValue(0);
    try {
      const result = await authService.checkSessionRestore();
      if (attempt !== attemptRef.current) return;
      if (result.canRestore && result.token) {
        setPhase('reconnecting');
        Animated.timing(textOpacity, {
          toValue: 1,
          duration: 1500,
          easing: Easing.out(Easing.cubic),
          useNativeDriver: true,
        }).start();
        navigationTimer.current = setTimeout(() => {
          if (attempt === attemptRef.current) router.replace('/living-world');
        }, 3000);
      } else if (result.reason === 'pending_deletion') {
        setPhase('pending_deletion');
        setDeletionDate(result.deletion_date || '');
        Animated.timing(textOpacity, { toValue: 1, duration: 500, useNativeDriver: true }).start();
      } else if (result.reason === 'temporarily_unavailable') {
        setPhase('offline');
        Animated.timing(textOpacity, { toValue: 1, duration: 500, useNativeDriver: true }).start();
      } else {
        setPhase('new_connection');
        Animated.timing(textOpacity, {
          toValue: 1,
          duration: 1500,
          easing: Easing.out(Easing.cubic),
          useNativeDriver: true,
        }).start();
        navigationTimer.current = setTimeout(() => {
          if (attempt === attemptRef.current) router.replace('/genesis');
        }, 3500);
      }
    } catch (e) {
      if (attempt !== attemptRef.current) return;
      setPhase('offline');
      Animated.timing(textOpacity, {
        toValue: 1,
        duration: 500,
        easing: Easing.out(Easing.cubic),
        useNativeDriver: true,
      }).start();
    }
  };

  const handleRestoreAccount = async () => {
    if (restoreLoading) return;
    setRestoreLoading(true);
    setRestoreError('');
    try {
      await authService.restorePendingAccount();
      router.replace('/living-world');
    } catch (error: any) {
      setRestoreError(String(error?.message || 'تعذر استعادة الحساب الآن.'));
    } finally {
      setRestoreLoading(false);
    }
  };

  const getMessage = () => {
    if (phase === 'searching') return 'أبحث عن آخر لحظة كنا فيها معًا...';
    if (phase === 'reconnecting') return 'وجدتك.';
    if (phase === 'offline') return 'الاتصال غير متاح الآن';
    if (phase === 'pending_deletion') return 'حسابك في فترة انتظار الحذف';
    return 'هل نبدأ؟';
  };

  const getSubMessage = () => {
    if (phase === 'searching') return undefined;
    if (phase === 'reconnecting') return 'لم تبتعد كثيرًا.';
    if (phase === 'offline') return 'جلستك محفوظة. تحقق من الإنترنت ثم أعد المحاولة.';
    if (phase === 'pending_deletion') return deletionDate ? `موعد الحذف النهائي: ${new Date(deletionDate).toLocaleString()}. يمكنك استعادة حسابك قبل ذلك.` : 'يمكنك استعادة حسابك قبل بدء الحذف النهائي.';
    return 'لنبدأ من البداية.';
  };

  return (
    <View style={styles.container}>
      <AmbientField/>
      <View style={styles.pulseContainer}>
        <SoulPulse/>
      </View>
      <Animated.View style={[styles.messageContainer, { opacity }]}>
        <Animated.Text style={[styles.message, { opacity: textOpacity }]}>
          {getMessage()}
        </Animated.Text>
        {getSubMessage() && (
          <Animated.Text style={[styles.subMessage, { opacity: textOpacity }]}>
            {getSubMessage()}
          </Animated.Text>
        )}
        {phase === 'pending_deletion' && (
          <TouchableOpacity onPress={handleRestoreAccount} disabled={restoreLoading} style={styles.retryButton}>
            <Text style={styles.retryText}>{restoreLoading ? 'جارٍ استعادة الحساب...' : 'استعادة حسابي'}</Text>
          </TouchableOpacity>
        )}
        {!!restoreError && <Text style={styles.subMessage}>{restoreError}</Text>}
        {phase === 'offline' && (
          <TouchableOpacity onPress={searchPresence} style={styles.retryButton}>
            <Text style={styles.retryText}>إعادة المحاولة</Text>
          </TouchableOpacity>
        )}
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#0A0014',
  },
  pulseContainer: {
    position: 'absolute',
    top: '40%',
  },
  messageContainer: {
    position: 'absolute',
    bottom: '20%',
    alignItems: 'center',
    paddingHorizontal: 32,
  },
  message: {
    color: '#E8E0F0',
    fontSize: 24,
    fontWeight: '300',
    textAlign: 'center',
    letterSpacing: 1,
  },
  retryButton: { marginTop: 24, paddingHorizontal: 24, paddingVertical: 12, borderRadius: 22, borderWidth: 1, borderColor: '#A78BFA', backgroundColor: '#1B1030' },
  retryText: { color: '#E8E0F0', fontSize: 14, fontWeight: '600' },
  subMessage: {
    color: '#A78BFA',
    fontSize: 16,
    fontWeight: '200',
    textAlign: 'center',
    marginTop: 12,
    letterSpacing: 0.5,
  },
});
