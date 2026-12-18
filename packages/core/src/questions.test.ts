import { describe, expect, it } from 'vitest';
import type { Question } from './index.ts';
import { answerSubmissionSchema, resolveAnswers } from './index.ts';

const q = (over: Partial<Question> = {}): Question => ({
  id: 'q0',
  header: 'Lib',
  question: 'Which library?',
  options: [
    { label: 'React', description: '' },
    { label: 'Vue', description: '' },
  ],
  multiSelect: false,
  allowOther: true,
  ...over,
});

describe('resolveAnswers', () => {
  it('maps option indices and free text to labels', () => {
    const res = resolveAnswers(
      [q(), q({ id: 'q1', multiSelect: true }), q({ id: 'q2' })],
      [{ option: 1 }, { options: [0, 1, 1] }, { text: 'Svelte' }],
    );
    expect(res).toEqual({
      ok: true,
      answers: [
        { questionId: 'q0', labels: ['Vue'], text: null },
        { questionId: 'q1', labels: ['React', 'Vue'], text: null },
        { questionId: 'q2', labels: [], text: 'Svelte' },
      ],
    });
  });

  it('rejects wrong counts, out-of-range indices, multi on single, and disallowed text', () => {
    expect(resolveAnswers([q()], []).ok).toBe(false);
    expect(resolveAnswers([q()], [{ option: 2 }]).ok).toBe(false);
    expect(resolveAnswers([q()], [{ options: [0, 1] }]).ok).toBe(false);
    expect(resolveAnswers([q({ allowOther: false })], [{ text: 'x' }]).ok).toBe(false);
  });

  it('validates the submission envelope strictly', () => {
    expect(answerSubmissionSchema.safeParse({ answers: [{ option: 0 }] }).success).toBe(true);
    expect(answerSubmissionSchema.safeParse({ answers: [{ option: -1 }] }).success).toBe(false);
    expect(answerSubmissionSchema.safeParse({ answers: [{ text: '   ' }] }).success).toBe(false);
    expect(answerSubmissionSchema.safeParse({ answers: [{ option: 0, text: 'x' }] }).success).toBe(
      false,
    );
    expect(
      answerSubmissionSchema.safeParse({ answers: [{ option: 0 }], source: 'Bad Source' }).success,
    ).toBe(false);
  });
});
