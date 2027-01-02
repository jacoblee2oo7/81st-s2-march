import { Image } from 'expo-image';
import { router } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import {
  TacticalBadge,
  TacticalGlassView,
  TacticalPillButton,
  triggerHaptic,
} from '@/components/TacticalGlass';
import {
  dispatchMapCommand,
  generateQuizQuestion,
  getQuizScore,
  recordQuizAttempt,
  resetQuizScore,
  studyFocusState,
  subscribeQuizScore,
  type QuizQuestion,
} from '@/data/s2Store';

export function NativeQuizCard({
  domain,
  onClose,
}: {
  domain: 'terrain' | 'nais' | 'vehicles' | 'units' | 'mixed';
  onClose?: () => void;
}) {
  const [prevDomain, setPrevDomain] = useState(domain);
  const [question, setQuestion] = useState<QuizQuestion>(() => generateQuizQuestion(domain));
  const [picked, setPicked] = useState<string | null>(null);
  const [score, setScore] = useState(getQuizScore);

  if (prevDomain !== domain) {
    setPrevDomain(domain);
    setQuestion(generateQuizQuestion(domain));
    setPicked(null);
  }

  useEffect(() => subscribeQuizScore(() => setScore(getQuizScore())), []);

  const pct = score.total > 0 ? Math.round((100 * score.correct) / score.total) : 0;

  const handlePick = (opt: string) => {
    if (picked !== null) return;
    setPicked(opt);
    const ok = opt === question.answer;
    recordQuizAttempt(ok);
    triggerHaptic(ok ? 'success' : 'error');
  };

  return (
    <TacticalGlassView variant="regular" borderRadius={20} contentStyle={styles.card}>
      <View style={styles.topRow}>
        <TacticalBadge label={`${question.domain} · DRILL`} tone="cyan" />
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <TacticalBadge label={`Score: ${score.correct}/${score.total} (${pct}%)`} tone="amber" />
          {score.total > 0 ? (
            <TacticalPillButton
              label="Reset"
              onPress={() => {
                triggerHaptic('selection');
                resetQuizScore();
              }}
            />
          ) : null}
        </View>
      </View>

      {question.imageUri ? (
        <View style={styles.photoBox}>
          <Image source={{ uri: question.imageUri }} style={styles.photo} contentFit="contain" />
        </View>
      ) : null}

      <Text style={styles.prompt}>{question.prompt}</Text>

      <View style={styles.optsCol}>
        {question.options.map((opt) => {
          const isPicked = picked === opt;
          const isRight = opt === question.answer;
          const showCorrect = picked !== null && isRight;
          const showWrong = picked !== null && isPicked && !isRight;
          return (
            <Pressable
              key={opt}
              disabled={picked !== null}
              onPress={() => handlePick(opt)}
              style={[
                styles.optBtn,
                showCorrect && styles.optCorrect,
                showWrong && styles.optWrong,
              ]}>
              <Text style={styles.optText}>{opt}</Text>
            </Pressable>
          );
        })}
      </View>

      {picked !== null ? (
        <View style={styles.explainBox}>
          <Text style={[styles.verdict, { color: picked === question.answer ? '#4ade80' : '#f87171' }]}>
            {picked === question.answer ? '✓ CORRECT' : '✗ REVIEW DOCTRINAL CUE'}
          </Text>
          <Text style={styles.explainTxt}>{question.explain}</Text>
          <View style={styles.actionRow}>
            <TacticalPillButton
              label="Next Question →"
              ember
              onPress={() => {
                setQuestion(generateQuizQuestion(domain));
                setPicked(null);
              }}
            />
            {question.studyLink ? (
              <TacticalPillButton
                label={question.studyLink.label}
                onPress={() => {
                  const sl = question.studyLink!;
                  if (sl.passId) studyFocusState.passId = sl.passId;
                  if (sl.ktId) studyFocusState.ktId = sl.ktId;
                  if (sl.naiCode) studyFocusState.naiCode = sl.naiCode;
                  if (sl.vehicleId) studyFocusState.vehicleId = sl.vehicleId;
                  if (onClose) onClose();
                  router.navigate(sl.route);
                }}
              />
            ) : null}
            {question.mapCmd ? (
              <TacticalPillButton
                label="View on Live Map →"
                onPress={() => {
                  if (question.mapCmd) {
                    dispatchMapCommand(question.mapCmd);
                    router.navigate('/map');
                  }
                }}
              />
            ) : null}
            {onClose ? <TacticalPillButton label="Close Drill" onPress={onClose} /> : null}
          </View>
        </View>
      ) : onClose ? (
        <View style={styles.actionRow}>
          <TacticalPillButton label="← Exit Drill" onPress={onClose} />
        </View>
      ) : null}
    </TacticalGlassView>
  );
}

const styles = StyleSheet.create({
  card: {
    padding: 16,
    gap: 12,
  },
  topRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 8,
  },
  photoBox: {
    width: '100%',
    height: 186,
    borderRadius: 12,
    backgroundColor: '#ffffff',
    padding: 6,
    overflow: 'hidden',
  },
  photo: {
    width: '100%',
    height: '100%',
  },
  prompt: {
    color: '#ffffff',
    fontSize: 16.5,
    fontWeight: '800',
    lineHeight: 22,
  },
  optsCol: {
    gap: 8,
  },
  optBtn: {
    paddingHorizontal: 14,
    paddingVertical: 12,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.28)',
    backgroundColor: 'rgba(255, 255, 255, 0.09)',
  },
  optCorrect: {
    backgroundColor: 'rgba(22, 163, 74, 0.34)',
    borderColor: '#4ade80',
  },
  optWrong: {
    backgroundColor: 'rgba(220, 38, 38, 0.34)',
    borderColor: '#f87171',
  },
  optText: {
    color: '#ffffff',
    fontSize: 13.5,
    fontWeight: '700',
    lineHeight: 18,
  },
  explainBox: {
    padding: 12,
    borderRadius: 12,
    backgroundColor: 'rgba(15, 23, 42, 0.48)',
    borderWidth: 1,
    borderColor: 'rgba(56, 189, 248, 0.4)',
    gap: 8,
  },
  verdict: {
    fontSize: 12.5,
    fontWeight: '800',
  },
  explainTxt: {
    color: '#ede8dc',
    fontSize: 13,
    lineHeight: 18.5,
  },
  actionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 4,
  },
});
