import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import type { Session } from '../../../packages/core/src/model.ts';
import { halve, moodLine, moodOf } from '../../dashboard/public/robot.js';

const faces = JSON.parse(
  readFileSync(new URL('../../../assets/robot/faces.json', import.meta.url), 'utf8'),
);

function session(over: Partial<Session> = {}): Session {
  return {
    status: 'idle',
    attention: null,
    endedAt: null,
    project: 'web',
    ...over,
  } as Session;
}
const base = { live: true, sessions: [] as Session[], questions: 0, actions: 0 };
const att = (kind: string) =>
  ({ kind, reason: '', since: '2026-12-18T00:00:00Z' }) as Session['attention'];

describe('dashboard robot mood', () => {
  it('follows the urgency order', () => {
    expect(moodOf({ ...base, live: false, busy: true })).toBe('offline');
    expect(moodOf({ ...base, busy: true, actions: 1 })).toBe('thinking');
    expect(moodOf({ ...base, flash: 'happy', actions: 1 })).toBe('happy');
    expect(moodOf({ ...base, actions: 1, questions: 1 })).toBe('alert');
    expect(moodOf({ ...base, sessions: [session({ attention: att('approval') })] })).toBe('alert');
    expect(moodOf({ ...base, questions: 1 })).toBe('asking');
    expect(moodOf({ ...base, sessions: [session({ attention: att('input') })] })).toBe('asking');
    const failed = session({ status: 'failed', attention: att('error') });
    expect(moodOf({ ...base, sessions: [failed, session({ status: 'working' })] })).toBe('sad');
    // A dismissed failure no longer makes it sad.
    expect(moodOf({ ...base, sessions: [session({ status: 'failed' })] })).toBe('idle');
    expect(moodOf({ ...base, sessions: [session({ status: 'working' })] })).toBe('thinking');
    expect(moodOf(base)).toBe('sleepy');
    expect(moodOf({ ...base, sessions: [session({ status: 'completed' })] })).toBe('happy');
    expect(moodOf({ ...base, sessions: [session({ attention: att('review') })] })).toBe('happy');
    expect(moodOf({ ...base, sessions: [session(), session({ status: 'completed' })] })).toBe(
      'idle',
    );
  });

  it('ignores ended sessions', () => {
    const ended = session({ status: 'failed', endedAt: '2026-12-18T00:00:00Z' });
    expect(moodOf({ ...base, sessions: [ended] })).toBe('sleepy');
  });

  it('says something for every mood, with counts', () => {
    for (const mood of Object.keys(faces.moods)) expect(moodLine(mood as never, base)).toBeTruthy();
    const two = [session({ status: 'working' }), session({ status: 'starting' })];
    expect(moodLine('thinking', { ...base, sessions: two })).toBe(
      '2 agents at work. I’m watching.',
    );
    expect(moodLine('asking', { ...base, questions: 1 })).toMatch(/^1 question for you/);
    expect(moodLine('sad', { ...base, sessions: [session({ attention: att('error') })] })).toBe(
      'A session failed: web.',
    );
  });

  it('has a well-formed face for every mood, and halves it for icons', () => {
    for (const [mood, face] of Object.entries<{ pixels: string[] }>(faces.moods)) {
      expect(face.pixels, mood).toHaveLength(faces.rows);
      for (const row of face.pixels)
        expect(row, mood).toMatch(new RegExp(`^[.#o]{${faces.cols}}$`));
    }
    expect(halve(['#...', '....', '..o.', '...#'])).toEqual(['#.', '.#']);
  });
});
